# Infrastructure handoff for the AutoMem evaluation lab

[Local team](KICKOFF.md) · [Evaluation plan](README.md) · [First Docker test](../decay_batching/README.md)

**Existing host** — Start with the [operator runbook](lab/README.md), [synthetic results](lab/RESULTS.md) and [host setup](lab/HOST.md). The original setup instructions below describe a fresh machine. The existing operator alias now has only five dispatch commands.

**First deliverable** — A clean CPU server that can reproduce the synthetic decay comparison from an approved commit, with a documented path for a local inference worker. No private dataset or model is needed for acceptance. This guide describes a proposed deployment. It does not create resources, enable Actions or install a worker.

## Owner setup

Give the infrastructure agent its own local workspace or OS account. Let it administer **one dedicated lab machine** through SSH. Keep billing, recovery and organization ownership with a human. The operator that holds root access can read anything placed on this machine, so keep private data off it during setup.

1. **Create an empty project.** In [Hetzner Cloud](https://console.hetzner.cloud/) or an equivalent provider, create a separate project named `automem-evals-lab`. Enable account MFA and keep a recovery path through the provider console. Choose a permitted region. Record who pays, a maximum spend, a stop date and who will remove resources. For a first trial, use one hourly x86-64 Ubuntu 24.04 LTS server with 4 dedicated vCPUs and 16 GB RAM, such as a CCX23. Check availability, taxes, IPv4, storage and [current prices](https://www.hetzner.com/cloud/general-purpose/) before launch. A budget alert may not cap charges.
2. **Choose who creates the server.** The simplest route is to create it yourself during signup. The agent then needs only host access. If the agent should create the server, give its isolated provisioning environment a short-lived read/write capability for the empty project. For Hetzner, issue a project API token in Security and configure an isolated [hcloud](https://github.com/hetznercloud/cli) context locally with `hcloud context create automem-evals-lab` using the interactive prompt. Restrict the context file to that OS account. The token can create billable resources and destroy project resources. Specify the exact permitted size, quantity, region and budget before starting. Revoke the token at the provider after bootstrap, then remove the context. Keep it off the VM and out of GitHub.
3. **Set up one dedicated key.** Generate the key in the local operator environment, set a passphrase and unlock it for the agent session. Use a fresh path. Keep a separate owner recovery key. Only the public key belongs on the server.

```sh
ssh-keygen -t ed25519 -a 64 -f "$HOME/.ssh/automem-lab" -C automem-lab-admin
ssh-add -t 14400 "$HOME/.ssh/automem-lab"
```

4. **Restrict access before boot.** Attach a provider firewall allowing inbound TCP 22 only from the operator's trusted address or private network. Cover both IPv4 and IPv6. Keep database, API, model, queue and Docker ports closed to the internet. Use the owner key in the provider's SSH key selector. On a new cloud-init capable Ubuntu image, use the following user data after replacing the placeholder with the contents of the dedicated `.pub` file. Alternatively create this account over the owner SSH session. Preserve and test owner access.

```yaml
#cloud-config
users:
  - default
  - name: lab-admin
    shell: /bin/bash
    lock_passwd: true
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    ssh_authorized_keys:
      - "REPLACE_WITH_THE_COMPLETE_LAB_ADMIN_PUBLIC_KEY"
ssh_pwauth: false
```

This is intentional root-equivalent access for one trusted administrator on the dedicated host. Never give these rights to public workflows, untrusted PR code or the long-running inference worker. Revoke or reduce admin privileges after setup. An agent process with the unlocked key or the ability to read credentials can exercise their full permissions.

5. **Verify the host.** Get the server's Ed25519 host fingerprint through the provider console with `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. On the local operator machine, add an SSH alias in `~/.ssh/config`. Replace the address and verify the first connection fingerprint against the console. Do not disable host key checking.

```sshconfig
Host automem-lab
    HostName REPLACE_WITH_SERVER_ADDRESS
    User lab-admin
    IdentityFile ~/.ssh/automem-lab
    IdentitiesOnly yes
    ForwardAgent no
```

```sh
ssh automem-lab 'cloud-init status --wait && id && sudo -n true'
```

6. **Start the infrastructure agent** in the isolated local environment with access to that alias, the reviewed branch checkout and the prompt below. Confirm its actual session can run the SSH smoke check. For a remote agent service that cannot see the local SSH agent, provision a separate revocable identity in that service or run the operator locally. Do not paste credentials, private keys, signed URLs or database contents into prompts.

## Infrastructure agent prompt

> Read AGENTS.md and experiments/local_pilot/INFRASTRUCTURE.md. You own the CPU lab and its GitHub integration. Use the verified SSH alias automem-lab and the exact reviewed evals commit I provide. You may administer this lab host. Only provision a new machine if I separately authorize a project, price, region, machine count and stop date. Keep the owner recovery path intact. Start with synthetic data only.
>
> Configure a reproducible Docker and Python environment. Run the fixed-clock decay comparison and stock sizing trial. Record timings, storage, memory, CPU and the effective image digests. Plan a hosted GitHub PR check with no secrets and an independently approved path to run trusted revisions in the lab. Agree on the worker contract with the local team. Demonstrate a synthetic queued job, retry and deduplication if the worker exists, otherwise supply a fixture and identify the gap. Return a sanitized runbook, commands, results, access-revocation steps and outstanding decisions.
>
> Keep production data and credentials off the host. Do not attach this machine as a public self-hosted runner, enable automatic deployment from PRs, publish artifacts, edit organization settings or incur additional charges. Prepare changes in an isolated branch for review. If access is missing, continue with the local infrastructure files and report the exact capability needed.

## GitHub access and trust boundaries

| Activity | Where it runs | Minimum access |
|---|---|---|
| Fetch public AutoMem and evals revisions | Lab VM | Anonymous HTTPS reads |
| Edit infrastructure, tests and reports | Agent's separate development checkout | Local Git, plus permission to push a feature branch when authorized |
| Propose changes to workflow files | Development checkout | Selected-repository GitHub App or fine-grained credential with Contents write and Workflows write, plus Pull requests write if opening a PR |
| Inspect workflow results | Development checkout | Actions read if authenticated access is required |
| Run PR checks | Ephemeral GitHub-hosted Linux runner | `pull_request`, `permissions: contents: read`, checkout with `persist-credentials: false`, zero secrets |
| Run a reviewed candidate privately | Isolated lab project | Exact owner-approved commit IDs and a trusted operator, separate from PR execution |

Use a dedicated GitHub App installation or fine-grained token limited to `verygoodplugins/automem-evals`. Add `verygoodplugins/automem` only if separately working on product PR checks. Install it through the operator's secret store. Keep the credential off the server. Repository administrators retain control of Actions policy, protected environments and required checks. Record any one-time settings they need to apply. Public repositories can test their own PRs on [standard hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners). A workflow in the evals repo will not automatically see product PRs.

For a first PR check use the inventory unit tests and small synthetic fixtures. Pin third-party actions and the companion repository by full SHA. Use a timeout, cancel superseded jobs and log only aggregates. Avoid secrets, `pull_request_target` with PR code, untrusted scripts in privileged jobs and untrusted artifacts or caches in the lab. Follow [GitHub's runner guidance](https://docs.github.com/en/actions/reference/security/secure-use). The public checks and the private queue must remain separate even if an agent manages both.

## Agent bring-up and acceptance

1. Confirm the machine ID, region, CPU, disk, free RAM, time sync, host firewall and owner login. Patch Ubuntu. Install Git, curl, Python 3.12 with venv and [Docker Engine with Compose v2](https://docs.docker.com/engine/install/ubuntu/). Prefer rootless Docker where practical. Membership in the normal Docker group is root-equivalent. Keep unrelated workloads off the VM.
2. Create a separate unprivileged service account, private workspace and cache with bounded disk usage. Bind services to loopback or internal networks. Check published Docker ports explicitly because Docker can bypass host firewall rules. Keep Docker's remote API disabled. Restrict write access to trusted provisioning and runner code.
3. From an empty workspace under the lab operator account with local Docker access, set `EVALS_SHA` to the **full reviewed commit** supplied by the owner. Verify it independently against GitHub. Start the server's work on detached, clean revisions.

```bash
set -euo pipefail
: "${EVALS_SHA:?Supply the reviewed 40-character evals commit}"
[[ "$EVALS_SHA" =~ ^[0-9a-f]{40}$ ]]
git clone https://github.com/verygoodplugins/automem-evals.git
git clone https://github.com/verygoodplugins/automem.git
git -C automem-evals switch --detach "$EVALS_SHA"
git -C automem switch --detach db9150a52d4ff1bb4bc2d9b9e1d3d7b1cd0eb9fb
cd automem-evals
test "$(git rev-parse HEAD)" = "$EVALS_SHA"
python3.12 -m venv .venv-decay
source .venv-decay/bin/activate
python -m pip install -r experiments/decay_batching/requirements.txt
python -B -m unittest discover -s experiments/local_pilot
bash experiments/decay_batching/run.sh compare
bash experiments/decay_batching/run.sh timing
```

4. Confirm all four fixed-clock passes processed 2,500 records each with matching graph and vector scores. Confirm two timing passes per size at 500, 2,500 and 5,000. Check no leftover containers or volumes for either printed project name. Save reports outside Git before temporary storage is recycled. Record time, peak RAM, CPU, disk use, image digests, package versions, commits and any throttling. Compare the [observed results](../decay_batching/README.md) as context. Do not require a fixed speedup.
5. Check whether three isolated stacks can coexist within the budget. Run latency tests serially. Report the estimated hourly and monthly spend, retention needs and cleanup owner. Use a trusted operator to schedule approved revisions with explicit time and cost limits. Keep the first run synthetic. Moving private data off the local machine is a separate owner decision covering region, access, encryption, retention and deletion.

## Handshake with local inference

The [local queue and worker](inference/README.md#handoff-to-the-cpu-lab) implement the v1 envelope and acknowledgement contract. Run `python3.12 -B -m experiments.local_pilot.inference.fixture` for a synthetic local check. The worker has no listener. Remote dispatch still requires private transport with authentication and narrowly scoped worker credentials. A private VPN or SSH local forwarding to a loopback queue is sufficient for a pilot. Use a separate tunnel identity restricted to forwarding to the queue. Keep oMLX, Docker and administrator access unavailable to remote workers.

* The coordinator owns simulated time, snapshots, dependencies, task IDs and a durable lease ledger. Jobs contain approved operation types, request digests, model revision, context version, seed, limits and a scoped input reference. Reject arbitrary commands, URLs and tool invocation. Never let a public PR enqueue a job.
* The Mac owns admission control and the inference result cache. Resolve input references only inside approved datasets. Keep prompts and outputs local by default. Where data must stay local, run the private coordinator there too. Send only synthetic work or explicitly approved aggregates across the boundary.
* The worker returns a versioned receipt with job ID, request digest, status, result reference, token counts and timing. Apply one result per job. Test disconnects after completion but before acknowledgement, expired leases, duplicates and incompatible model versions. Block dependent simulated events until the correct receipt arrives.
* The evaluation lead receives the run manifest, resource measurements, aggregate comparison and exact reproduction commands. Keep host addresses, credential paths, private references and raw logs in a private operations record.

## Close or transfer the lab

Before the agreed end time, pause new jobs, drain or checkpoint work, export approved reports and hand over any remaining leases. Confirm the owner can still log in independently. Revoke obsolete GitHub, cloud and SSH access, remove temporary sudo access and rotate any credentials the administrator could read. Rebuild a fresh trusted image before a more sensitive workload. If the trial ends, have the authorized owner delete the disposable server and review any retained volumes, snapshots, backups and IPs. A powered-off server can still be billed. Confirm the provider's resource list and billing after cleanup.
