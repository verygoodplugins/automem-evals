"""Run one reviewed synthetic trial inside the bounded lab-cpu user slice."""
import json
import math
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess as sp
import sys
import tempfile
import time
from datetime import datetime, timezone

RELEASE = Path("/srv/lab/release")
EVALS = "9bc903e9d468c6aca7e6b1f57f313e806b4d077a"
ANNUAL = "47af3cc38fac9a62c351710bf4b54f634a186908"
PRODUCT = "db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb"
PROBE = RELEASE / "automem-evals/experiments/decay_batching"
SLICE = Path(f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice")
RUNS = Path.home() / "runs"


def output(*args):
    return sp.check_output(args, text=True, timeout=30).strip()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def validate(mode, rows):
    if mode == "annual":
        expected = dict(days=365, rate=0.01, memories=5000, passes=364,
                        jobs=dict(decay=364, creative=52, cluster=12, forget=0, identity=0),
                        probes=105, scored=728649, verified=728649, final_pairs=4990,
                        cache_hits=5155, supported=103, abstained=2,
                        evidence=dict(answerable=103, required_id_found=103,
                                      required_text_found=103, unanswerable=2, forbidden_id_found=0),
                        rank_digest="c4b653a4ef3098f603c2ccc142dfa28d6157b2f839dd9c6581fd81aac01e672b")
        require(rows == dict(expected, replay_s=rows["replay_s"]) and
                math.isfinite(rows["replay_s"]) and rows["replay_s"] > 0,
                "Incomplete annual replay or changed reference")
        return
    if mode == "compare":
        require([(r["mode"], r["n"], r["matched_scores"]) for r in rows] ==
                [(m, 2500, 2500) for m in ("bulk", "stock", "bulk", "bulk")],
                "Incomplete fixed-clock parity")
    elif mode == "timing":
        require([(r["n"], r["pass_number"]) for r in rows] ==
                [(n, p) for n in (500, 2500, 5000) for p in (1, 2)],
                "Incomplete sizing sweep")
    else:
        require(mode == "capacity" and rows == {"stacks": 3, "records_each": 5000,
                "loopback_ports": 6}, "Incomplete stack check")
        return
    require(all(math.isfinite(r["duration_s"]) and r["duration_s"] > 0 for r in rows),
            "Bad duration")


def inventory():
    return {kind: len(output("docker", *args).splitlines()) for kind, args in {
        "containers": ("ps", "-aq"), "volumes": ("volume", "ls", "-q"),
        "networks": ("network", "ls", "--filter", "type=custom", "-q")}.items()}


def counters():
    result = {}
    for filename in ("cpu.stat", "memory.events"):
        for line in (SLICE / filename).read_text().splitlines():
            key, value = line.split()
            result[key] = int(value)
    return result


def footprint():
    return int((SLICE / "memory.current").read_text()), shutil.disk_usage(RELEASE).used


def preflight():
    require(Path("/srv/lab").is_mount() and shutil.disk_usage(RELEASE).free > 4 * 2**30,
            "Check workspace mount and free space")
    require(str(SLICE.relative_to("/sys/fs/cgroup")) in Path("/proc/self/cgroup").read_text(),
            "Outside service slice")
    require((SLICE / "memory.max").read_text().strip() == str(11 * 2**30)
            and (SLICE / "cpu.max").read_text().split() == ["350000", "100000"],
            "Unexpected isolation")
    require(output("timedatectl", "show", "-p", "NTPSynchronized", "--value") == "yes",
            "Clock not synchronized")
    require(output("docker", "context", "show") == "rootless"
            and "name=rootless" in output("docker", "info", "--format", "{{.SecurityOptions}}"),
            "Unexpected daemon")
    require(not any(inventory().values()), "Busy or stale projects, inspect before retry")
    for repo, pin in (("automem-evals", EVALS), ("automem", PRODUCT)):
        git = ("git", "-C", RELEASE / repo)
        require(output(*git, "rev-parse", "HEAD") == pin
                and output(*git, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
                and not output(*git, "status", "--porcelain"), "Unexpected checkout")
    images = output("docker", "compose", "--env-file", "/dev/null", "-f",
                    PROBE / "compose.yaml", "config", "--images").splitlines()
    require(len(images) == 2 and all("@sha256:" in image for image in images), "Unpinned image")
    return {image: output("docker", "image", "inspect", image, "--format",
                         "{{.Id}} {{.Os}}/{{.Architecture}}") for image in images}


def watch(process, start, peaks, errors):
    # Check live bindings once. run.sh also checks both Compose port lookups.
    checked = False
    while process.poll() is None:
        ram, disk = footprint()
        peaks[0] = max(peaks[0], ram)
        peaks[1] = max(peaks[1], disk)
        if not checked and time.monotonic() - start > 2:
            ports = output("docker", "ps", "--format", "{{.Ports}}")
            bindings = [p.strip() for p in ports.replace("\n", ",").split(",") if "->" in p]
            if any(not p.startswith("127.0.0.1:") for p in bindings):
                errors.append("Unexpected published port")
                process.terminate()
            checked = len(bindings) >= 2
        time.sleep(0.25)
    if not checked:
        errors.append("No live loopback bindings observed")


def trial(mode):
    require(mode in ("compare", "timing", "capacity", "annual"), "Unsupported trial")
    run = Path(tempfile.mkdtemp(dir=RUNS, prefix=datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ-") + mode + "-"))
    images = preflight()
    scratch = run / "scratch"
    scratch.mkdir(mode=0o700)
    env = dict(HOME=str(Path.home()), PATH=f"{RELEASE}/venv/bin:/usr/bin:/bin",
               XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}", TMPDIR=str(scratch),
               AUTOMEM_REPO=str(RELEASE / "automem"), PYTHONDONTWRITEBYTECODE="1")
    cmd = (["bash", PROBE / "run.sh", mode] if mode in ("compare", "timing") else
           [sys.executable, "-IB", Path(__file__).with_name(mode + ".py"), scratch])
    before = counters()
    peaks = list(footprint())
    baseline = peaks.copy()
    start = time.monotonic()
    errors = []
    with (run / "trial.log").open("w") as log:
        proc = sp.Popen(cmd, env=env, stdout=log, stderr=sp.STDOUT)
        try:
            watch(proc, start, peaks, errors)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=45)
    elapsed = time.monotonic() - start
    delta = {key: value - before[key] for key, value in counters().items()}
    leftovers = inventory()
    require(not any(leftovers.values()), "Project cleanup incomplete")
    require(proc.returncode == 0 and not errors, f"Trial failed, see private log. {errors}")
    require(not delta["oom"] and not delta["oom_kill"], "OOM during trial")
    filename = "comparison" if mode == "compare" else mode
    (path,) = scratch.rglob(filename + ".json")
    rows = json.loads(path.read_text())
    validate(mode, rows)
    report = dict(mode=mode, evals=EVALS, product=PRODUCT, images=images,
                  python=platform.python_version(), kernel=platform.release(),
                  docker=output("docker", "version", "--format", "{{.Server.Version}}"),
                  compose=output("docker", "compose", "version", "--short"),
                  wall_s=round(elapsed, 3), cpu_s=delta["usage_usec"] / 1e6,
                  throttled_periods=delta["nr_throttled"], throttled_us=delta["throttled_usec"],
                  memory_high_events=delta["high"], ram_peak_bytes=peaks[0],
                  disk_start_bytes=baseline[1], disk_peak_bytes=peaks[1],
                  leftovers=leftovers, results=rows)
    if mode == "annual":
        report.update(annual_evals=ANNUAL)
    (run / "report.tmp").write_text(json.dumps(report, indent=2) + "\n")
    (run / "report.tmp").rename(run / "report.json")
    shutil.rmtree(scratch)
    return run.name, rows


def verify_github_pins(annual=False):
    # The server only checks the presence of exact public commits. Never evaluate
    # a response as a ref, file, command, credential or workflow instruction.
    pins = [("automem-evals", EVALS), ("automem", PRODUCT)]
    if annual:
        pins.append(("automem-evals", ANNUAL))
    for repo, pin in pins:
        sha = output("/usr/bin/curl", "-q", "--fail", "--silent", "--show-error",
                     "--connect-timeout", "5", "--max-time", "12", "--max-filesize", "128",
                     "-H", "Accept: application/vnd.github.sha",
                     f"https://api.github.com/repos/verygoodplugins/{repo}/commits/{pin}")
        require(sha == pin, "Public commit does not match approved pin")


def nightly(annual=False):
    start = time.monotonic()
    receipt = RUNS.parent / "nightly.json"
    summary = dict(started=datetime.now(timezone.utc).isoformat(), phase="pins",
                   evals=EVALS, product=PRODUCT)

    def save(state):
        tmp = receipt.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(summary, state=state)) + "\n")
        tmp.replace(receipt)

    if annual:
        summary["annual_evals"] = ANNUAL
    save("running")
    try:
        verify_github_pins(annual)
        summary["phase"] = "compare"
        save("running")
        name, rows = trial("compare")
        summary.update(compare=name, stock_s=rows[1]["duration_s"],
                       grouped_median_s=median(r["duration_s"] for r in rows if r["mode"] == "bulk"),
                       phase="timing")
        save("running")
        name, rows = trial("timing")
        summary.update(timing=name, stock_5000_s=[r["duration_s"] for r in rows if r["n"] == 5000])
        if annual:
            summary["phase"] = "annual"
            save("running")
            require(time.monotonic() - start < 240, "Insufficient time before service deadline")
            name, result = trial("annual")
            summary.update(annual=name, annual_result=result)
        summary.update(phase="complete", finished=datetime.now(timezone.utc).isoformat(),
                       elapsed_s=round(time.monotonic() - start, 3))
    except Exception:
        save("failed")
        raise
    save("passed")


def main(mode):
    if mode in ("nightly", "nightly-annual"):
        nightly(annual=mode == "nightly-annual")
        return
    if mode in ("status", "report"):
        latest = sorted(RUNS.glob("*-*"), reverse=True)
        if mode == "status":
            state = sp.run(["systemctl", "--user", "is-active", "lab-benchmark.service"],
                           text=True, capture_output=True).stdout.strip()
            receipt = RUNS.parent / "nightly.json"
            last = json.loads(receipt.read_text()) if receipt.is_file() else None
            print(json.dumps(dict(state=state, nightly=last, objects=inventory(), free=shutil.disk_usage(RELEASE).free,
                                  latest=latest[0].name if latest else None)))
        else:
            require(latest and (latest[0] / "report.json").is_file(),
                    "No complete report for latest attempt")
            print((latest[0] / "report.json").read_text(), end="")
        return
    require(mode in ("compare", "timing", "capacity"), "Unsupported operation")
    trial(mode)


if __name__ == "__main__":
    main(sys.argv[1])
