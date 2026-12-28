# Setting up a synthetic CPU lab host

[Day-to-day dispatch](README.md) · [Measured versions and pins](RESULTS.md)

This recipe sets up a dedicated Ubuntu 24.04 host with rootless Docker, a capped workspace, pinned public sources and a nightly timer. Start with a supported machine that is already secured, and run each step from an administrator session. Dispatch accounts can start fixed jobs only. Never copy a checkout, production backup, model credentials, GitHub token, private key or provider token to the lab.

## Rootless Docker

Patch with `apt-get update` and `apt-get --no-remove dist-upgrade` after reviewing the simulation. Keep unattended security updates enabled. Drain work before patching or rebooting. Verify kernel, clock, mount and limits afterwards.

1. Install Git, curl, ca-certificates, GnuPG, Python 3.12 with venv, uidmap, dbus-user-session, slirp4netns, fuse-overlayfs and jq. Use the [official Docker Ubuntu signed repository](https://docs.docker.com/engine/install/ubuntu/). Verify the signing key independently. The bootstrap key fingerprint was `9DC858229FC7DD38854AE2D88D81803C0EBFCD88`.
2. On this dedicated host mask the system `docker.service`, `docker.socket` and `containerd.service` before installing docker-ce, docker-ce-cli, containerd.io, docker-ce-rootless-extras, docker-buildx-plugin and docker-compose-plugin. Retain the package AppArmor profile. No Docker group grants, TCP daemon, inbound worker port or public database bindings.
3. The workspace is a **32 GiB loop-mounted ext4 filesystem** on the existing disk, backed by a root-only file. Its fstab entry is `/var/lib/lab-cpu.ext4 /srv/lab ext4 loop,nosuid,nodev,nofail 0 0`. Keep the unmounted directory root-only. The mounted root is 0711. Check with `mountpoint /srv/lab` before any writes. Never format an existing backing file.
4. Use a locked regular user `lab-cpu` with its own group, no sudo, no login shell, 0700 home `/srv/lab/cpu`, 65,536 subordinate UIDs and GIDs and private `tmp`, `runs` and `.cache` directories. Both the daemon and each trial run under that user's cgroup v2 slice. The workspace covers Docker data, cache, source, venv, per-job scratch and reports.
5. The host started with no reserved client ports. `/etc/sysctl.d/85-lab-ports.conf` sets `net.ipv4.ip_local_reserved_ports = 32768-33791` to [exclude that range from automatic client use](https://docs.kernel.org/networking/ip-sysctl.html#ip-variables) while allowing RootlessKit's explicit binds. Preserve any existing reservations on rebuild. This reduces collisions, with no guarantee once the allocator moves beyond the range.

Use the actual numeric UID in these drop-in directory names. Apply with `systemctl daemon-reload` before enabling linger. Check [rootless setup](https://docs.docker.com/engine/security/rootless/) and [cgroup delegation](https://docs.docker.com/engine/security/rootless/tips/).

```ini
# /etc/systemd/system/user-<uid>.slice.d/limits.conf
[Slice]
CPUQuota=350%
MemoryHigh=9G
MemoryMax=11G
MemorySwapMax=0
TasksMax=3072
```

```ini
# /etc/systemd/system/user@<uid>.service.d/lab.conf
[Unit]
RequiresMountsFor=/srv/lab
ConditionPathIsMountPoint=/srv/lab
[Service]
Delegate=cpu cpuset io memory pids
```

The following helper is for administrators only. Run after `loginctl enable-linger lab-cpu`. Never grant the helper to an operator or worker.

```sh
lab_service() {
    uid=$(id -u lab-cpu) || return
    (cd /srv/lab && sudo -n -H -u lab-cpu env -i \
        HOME=/srv/lab/cpu USER=lab-cpu LOGNAME=lab-cpu PATH=/usr/local/bin:/usr/bin:/bin \
        XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@")
}
```

At setup, place `{"log-driver":"local","log-opts":{"max-size":"10m","max-file":"2"}}` in the service user's `.config/docker/daemon.json`. Run `lab_service sh -c 'cd "$HOME" && dockerd-rootless-setuptool.sh install'`, then `lab_service systemctl --user enable --now docker`. Verify `lab_service docker context show` says rootless and `lab_service docker info` shows rootless security, cgroup v2 and the data directory under the mounted home. Confirm the system socket is absent. A machine reboot tested persistence.

## Staging a trusted release

Use only reviewed public commits. Check the full SHAs independently against GitHub and the approved source. The [dispatcher](run.py) embeds the allowlist. It accepts no SHA argument. A new pin needs source review, launcher review, dependency and image review, tests and a matching dispatcher update. Drain the service before changing any files.

For a **fresh** mount with rootless Docker ready, copy the audited [version lock](requirements.lock) alone to `/srv/lab/requirements.lock` as root, readable by the service user. The lock captures Linux package versions, without distribution hashes. The original deployment froze the installed environment after resolving the pinned direct requirements. Rebuilds can constrain that resolution as follows.

```bash
set -euo pipefail
mountpoint -q /srv/lab
test ! -e /srv/lab/release
install -d -m 0700 -o lab-cpu -g lab-cpu /srv/lab/release
lab_service systemd-run --user --pipe --collect --wait -p RuntimeMaxSec=600 \
    -p WorkingDirectory=/srv/lab/release /bin/bash -se <<'SETUP'
set -euo pipefail
umask 077
export TMPDIR="$HOME/tmp" GIT_TERMINAL_PROMPT=0
fetch_public_pin() {
    git init -q "$1"
    git -C "$1" -c credential.helper= fetch -q --depth=1 \
        "https://github.com/verygoodplugins/$1.git" "$2"
    git -C "$1" checkout -q --detach FETCH_HEAD
    test "$(git -C "$1" rev-parse HEAD)" = "$2"
    test -z "$(git -C "$1" status --porcelain)"
}
fetch_public_pin automem-evals 9bc903e9d468c6aca7e6b1f57f313e806b4d077a
fetch_public_pin automem db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb
python3.12 -m venv venv
. venv/bin/activate
cd automem-evals
python -m pip install -c /srv/lab/requirements.lock -r experiments/decay_batching/requirements.txt
python -m pip check
python -m pip freeze > ../requirements.lock
diff -u /srv/lab/requirements.lock ../requirements.lock
python -B -m unittest discover -s experiments/local_pilot
docker compose --env-file /dev/null -p lab-cache -f experiments/decay_batching/compose.yaml pull
SETUP
chown -R root:lab-cpu /srv/lab/release
chmod -R u=rwX,g=rX,o= /srv/lab/release
for repo in /srv/lab/release/automem{,-evals}; do
    lab_service git config --global --add safe.directory "$repo"
done
```

Install the audited [entry point](automem-lab) to `/usr/local/bin/automem-lab` and [run.py](run.py) and [capacity.py](capacity.py) under `/usr/local/lib/automem-lab/`. Use root-owned 0755 files and directories. Compare SHA-256 sums with the reviewed files. Validate [lab-commands](lab-commands) using `visudo -cf` and install as `/etc/sudoers.d/lab-commands`, root-owned mode 0440. Validate `visudo -c`. Confirm the dispatch account can run only the listed commands, then run [the acceptance sequence](README.md#dispatch-from-the-operator-mac).

## Failed trials

Use an administrator session and the `lab_service` helper. `lab_service journalctl --user -u lab-benchmark.service -n 40` shows recent unit failures. Inspect the specific attempt's `trial.log` under `/srv/lab/cpu/runs` privately. Review `lab_service docker ps -a`, `lab_service docker volume ls`, `lab_service docker network ls`, `ss -lnt` and `df -h /srv/lab`. For throttling, read `cpu.stat`, `memory.events` and `pids.events` under the service slice. Record the cause before retrying.

If the deadline or a crash left objects behind, ensure the unit is stopped and match the exact project from the log to its Compose labels. Only then run `lab_service docker compose --env-file /dev/null -p "$PROJECT" -f /srv/lab/release/automem-evals/experiments/decay_batching/compose.yaml down -v` for that project. Never prune the daemon. Verify no remaining objects or unexpected listeners. Export the reviewed report from that attempt before any removal. A failed trial must remain excluded from published timing data.

## Timer maintenance

Use an administrator session and the `lab_service` helper above. Review [run.py](run.py), [the service](automem-nightly.service) and [the timer](automem-nightly.timer). Deploy only those three files from a trusted copy into the paths below. Keep the existing five-command sudo policy. The internal nightly entry point runs only as the service account. Store any rollback copies privately and compare checksums before activation.

```bash
# Run as an administrator from the staged, reviewed file directory with the lab idle.
install -o root -g root -m 0755 run.py /usr/local/lib/automem-lab/run.py
install -o root -g root -m 0644 automem-nightly.service automem-nightly.timer /etc/systemd/user/
lab_service systemd-analyze --user verify /etc/systemd/user/automem-nightly.{timer,service}
lab_service systemctl --user daemon-reload
lab_service systemctl --user enable --now automem-nightly.timer
lab_service systemctl --user list-timers automem-nightly.timer
```

To test immediately in an idle slot, run `lab_service systemctl --user start automem-nightly.service`. Verify `lab_service systemctl --user show automem-nightly.service -p Result -p ExecMainStatus`, the current nightly receipt via the normal status command and the empty object inventory. For problems inspect both `automem-nightly.service` and `lab-benchmark.service` in the user journal. Check GitHub connectivity, available quota, date, service status and the recorded stage. An old receipt can be a missed timer or a busy slot. Do not select a different revision after a failure.

To pause or revoke scheduling, run `lab_service systemctl --user disable --now automem-nightly.timer`. Let any in-flight benchmark finish before replacing code. Check that the timer is inactive and the dispatcher is idle. No GitHub secret or self-hosted runner needs revocation.

## Trial the annual job

Use the administrator session and `lab_service` helper above. Leave the default timer
and sudo policy intact. Reserve the lab away from 03:00 UTC, confirm it is idle and
verify the existing release, image digests, mount and free space. Review the launcher,
Python files and fixed public sources first. Preserve the existing root-owned scripts
for rollback. Stage from the reviewed lab directory, never a PR checkout on the VM.

The annual source is an additional Git object in the existing evals repository.
Keep both current checkouts detached at their original pins. The annual worker
exports only the pinned synthetic pilot modules, grouped probe and stock scorer.
The Compose file and installed dependencies stay the same.

```bash
set -euo pipefail
mountpoint -q /srv/lab
repo=/srv/lab/release/automem-evals
pin=47af3cc38fac9a62c351710bf4b54f634a186908
test "$(git -C "$repo" rev-parse HEAD)" = 9bc903e9d468c6aca7e6b1f57f313e806b4d077a
umask 022
GIT_TERMINAL_PROMPT=0 git -C "$repo" -c credential.helper= fetch --no-tags --no-write-fetch-head \
    --depth=1 https://github.com/verygoodplugins/automem-evals.git "$pin:refs/lab/annual"
test "$(git -C "$repo" rev-parse "$pin^{commit}")" = "$pin"
git -C "$repo" diff --exit-code HEAD "$pin" -- experiments/decay_batching/{compose.yaml,requirements.txt}
install -o root -g root -m 0755 annual.py capacity.py run.py /usr/local/lib/automem-lab/
for f in annual.py capacity.py run.py; do cmp "$f" "/usr/local/lib/automem-lab/$f"; done
lab_service git -C "$repo" cat-file -e "$pin^{commit}"
lab_service systemd-run --user --wait --collect --unit=lab-benchmark.service \
    -p RuntimeMaxSec=20min -p UMask=0077 --working-directory="$repo" \
    /srv/lab/release/venv/bin/python -IB /usr/local/lib/automem-lab/run.py nightly-annual
```

The manual run replaces the latest nightly receipt. Save the previous receipt first.
Check `lab_cpu status` and `lab_cpu report` after the unit exits. Require a new
complete three-stage receipt and empty inventory. Repeat the last command in a fresh
slot. Allow the schedule change only after two clean combined trials below 900 seconds
each. If either fails, retain the two-stage timer and follow the failed-trial procedure.

After explicit schedule approval, install [annual.conf](annual.conf) as root, mode 0644,
at `/etc/systemd/user/automem-nightly.service.d/annual.conf`. Verify the unit with
`lab_service systemd-analyze --user verify /etc/systemd/user/automem-nightly.service`,
then use `lab_service systemctl --user daemon-reload` and inspect the effective ExecStart
with `lab_service systemctl --user cat automem-nightly.service`. To roll back, remove
only that drop-in while idle, reload and verify that ExecStart ends in `nightly`.
