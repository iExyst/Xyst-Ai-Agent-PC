# Reusable Docker session design

Hermes' Docker backend reuses a mutable container for a task session. X.A.A.'s
`docker-local-v1` keeps its disposable-per-command default and now offers an
explicit, default-off `docker_session_reuse` grant for a durable run/task
session. The grant retains X.A.A.'s restricted container policy; it does not
enable host mounts, arbitrary environment forwarding, or direct project writes.
The implementation is present in the command journal, Docker transport,
stopped-run recovery worker, and desktop consent control. It is implemented and
available only by owner grant; full Hermes session parity remains unverified.

## Contract boundary

Keep session reuse opt-in. Existing grants default to the prior disposable
behavior. A session is
private to one run and one specialist task (or the parent run when no specialist
owns the command). It uses a cryptographically random, durable session ID which
is not model supplied. Each command keeps its own execution ID, intent, output
receipt, timeout, cancellation, and idempotency record.

The initial session profile must retain X.A.A.'s enforced image digest, local
daemon endpoint, read-only image root, non-root user, capability drop, CPU,
memory, PID and bounded writable scratch limits. Network stays denied by
default; the existing explicit bridge grant remains a separate per-run decision.
Do not add host bind mounts or arbitrary environment forwarding as an incidental
part of session reuse. Those capabilities need independent owner grants and
their own canonicalization, secret-redaction, and acceptance requirements.

Each profile database allows at most four non-closed reusable sessions. The
journal checks and inserts its reservation inside the same SQLite
`BEGIN IMMEDIATE` transaction, serializing competing runs in that database.
`reserved`, `creating`, `ready`, `busy`, `stopping`, and `unknown` sessions
consume a profile slot; a slot is released only after cleanup is confirmed and
the row becomes `closed`. Reusing an existing ready session does not create a
second container.

An additional local-daemon budget allows at most four X.A.A.-labeled containers
across X.A.A. data profiles, including reusable sessions and disposable
per-command containers. Before every new container creation, the engine takes
a cross-process admission lock, inventories containers carrying
`com.xyst.xaa.profile` with `docker ps --all --no-trunc`, and creates only if
fewer than four exist. Inventory errors or malformed IDs fail closed. Stopped
containers continue to reserve capacity until Docker confirms their removal.
Each container is limited to 128 MiB, 0.5 CPU cores, and 32 processes, bounding
four containers on one daemon at 512 MiB, 2 CPU cores, and 128 processes.

On Windows, X.A.A. uses the global named mutex
`Global\XAA-Docker-Resource-Budget-v1` so cooperating X.A.A. processes under
different local accounts serialize inventory and creation. POSIX uses a
per-user file lock under `~/.xaa` by default. The global mutex acceptance
[46330412888](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/46330412888)
verified that a disposable standard account waits while another account holds
the lock and acquires it after release. End-to-end container inventory and
creation by two accounts against the same daemon remain unverified. Accounts
using different Docker endpoints have separate inventories, and external
clients do not honor X.A.A.'s lock or budget.

The container workspace may persist between commands inside the session, but it
must remain isolated from the project directory. A separate default-off owner
grant can export a tar archive after a successful command. The archive is capped
at 8 MiB, must contain at most 4096 regular files with at most 32 MiB of declared
content, and rejects traversal paths, duplicate paths, links, special files, and
privileged mode bits. The app validates the tar structure and digest before
storing it as an untrusted run artifact. Download and inspect it through the
artifact panel; session files are never copied directly into the project.

## Durable lifecycle

Persist a session reservation before asking Docker to create a container. Store
only the session identity, owning run/task, daemon and image profile digests,
policy version, lifecycle state, timestamps, and container identity. Container
labels bind the daemon object to the saved session and profile. Each command
retains its own execution identity in the durable intent. Use explicit states
for reserved, creating, ready, busy, stopping, closed, and
unknown; state transitions and active-command ownership must be transactional.

On restart, inspect the saved container and labels before any action. Never
replay an interrupted command because a container is still present. The current
recovery path removes the saved session and preserves the existing command
reconciliation behavior; it does not restore a session for reuse after an
ambiguous result. Do not make a session available to another run or specialist
after an ambiguous result.

Run transitions durably mark sessions for cleanup; the stopped-run recovery
worker removes labeled containers and closes records only after observing
removal. An unconfirmed container remains a durable cleanup obligation. Current
acceptance does not yet prove every crash point or app shutdown edge. Aggregate
reusable-session reservations are capped per profile as described above. A
cross-profile cap covers reusable sessions and disposable containers; hosted
acceptance [45892002828](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45892002828)
passed 21 live-engine cases for that budget. Windows global-lock acceptance
[46330412888](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/46330412888)
passed the two-account contention and reacquisition check. Actual container
operations through two installed accounts against one shared daemon remain
open, as does coordination with external Docker clients.

## Acceptance status

Hosted Docker run [45778101064](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45778101064)
passed all 12 live-engine cases using Docker 28.0.4 and the pinned Python image
([JUnit evidence](../../.acceptance/hosted-docker-session-45778101064/junit.xml)).
The tested slice covers sequential-command workspace persistence, isolation
between distinct session IDs, default-denied network and the explicit bridge
grant, timeout and cancellation cleanup, bounded command output, process/CPU
limits, manager-restart cleanup without command replay, and orphan cleanup.

The archive validator and owner grant have local unit, controller, API download,
desktop build, and browser coverage. Hosted Docker run [45783624096](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45783624096)
passed all 13 live-engine transport cases, including archive content, receipt, and project isolation checks
([JUnit evidence](../../.acceptance/hosted-docker-session-45783624096/docker-local-acceptance-45783624096/junit.xml)). The newer hosted Docker run [45787095885](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45787095885)
passed 14 live-engine cases, adding the SQLite-backed command controller, repeated session commands, archived artifact receipt and contents, and stopped-run recovery
([JUnit evidence](../../.acceptance/hosted-docker-coordinator-45787095885/docker-local-acceptance-45787095885/junit.xml)).
Hosted Docker run [45793528249](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45793528249)
passed all 14 live-engine cases and extends coordinator evidence to task isolation:
two specialist tasks in one run received distinct sessions, task B could not read
task A's private file, and stopped-run recovery cleaned the parent and both task
sessions ([JUnit evidence](../../.acceptance/hosted-docker-task-session-45793528249/docker-local-acceptance-45793528249/junit.xml)).
The prior coordinator scenario also verifies a second run receives a separate
session with no access to the first run's private file, archive receipt, and
run-stop cleanup. Exact-source Windows CI [45793528115](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45793528115)
passed on `5fdf666a` with 1,783 Python tests and 43 skipped, plus configured
browser, static, type, desktop, API-contract, and process-recovery checks.

The per-profile aggregate session cap is now enforced transactionally in the
durable journal. Two local regressions prove that concurrent reservations do
not exceed four and cleanup-pending sessions hold capacity until confirmed
removal. Hosted Docker run [45830773729](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45830773729)
passed all 20 live-engine cases; the new case created four limited containers
through distinct runs, rejected a fifth, and confirmed recovery removed all
four ([JUnit evidence](../../.acceptance/hosted-docker-session-budget-45830773729/junit.xml)).
That acceptance covers the per-profile reusable-session cap: four sessions in
one profile, totaling at most 512 MiB, two CPU cores, and 128 processes. It is
separate from the cross-profile daemon container cap described above, which
also includes disposable per-command containers.
Exact-source Windows CI [45830773688](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45830773688)
passed on `ad1ffc59` with 1,786 Python tests and 49 skipped, plus configured
browser/UI, static, type, API-contract, and process-recovery checks.

The wider acceptance gate remains open for installed Windows coordinator,
grant, and artifact behavior; end-to-end cross-account container operations
against one shared daemon; live daemon credential handling; and cleanup after every grant-revocation and
failed-execution path. A focused
Windows unit regression verifies Docker CLI launches use a private temporary
configuration and omit inherited Docker authentication/configuration, SSH-agent,
cloud-secret, and user-profile environment variables; server-side daemon
credential behavior remains unverified. Exact-source Windows workflow
[45796858646](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45796858646)
passed on `413f243b` with 1,784 Python tests and 43 skipped, plus the configured
browser, static, type, desktop, API-contract, and process-recovery checks. Docker
is not installed on the development Windows host, so its live acceptance runs
on the hosted Docker runner.

A new hosted acceptance case now kills the worker process group while a journaled
Docker session command is active, then invokes stopped-run recovery and checks
that the call is sealed without replay. The embedded worker and local collection
checks pass. GitHub rejected manual dispatch because its default-branch copy of
`engine.yml` lacks `workflow_dispatch`, so a path-filtered Docker workflow now
runs the live suite when these transport or acceptance files change. The first
hosted run passed the 14 existing cases but caught an invalid 45-second grant in
the new fixture before worker startup; the fixture now uses the supported
30-second limit. Corrected hosted Docker run
[45803924172](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45803924172)
passed all 15 live-engine cases on Docker 28.0.4 and the pinned Python image.
The process-death scenario killed the active worker group, observed the durable
busy session, removed its container through stopped-run recovery, and confirmed
the pending call was sealed without completion or replay
([JUnit evidence](../../.acceptance/hosted-docker-worker-crash-45803924172/junit.xml)).
Exact-source Windows workflow [45803924142](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45803924142) passed on `b0ac2756` with 1,784 Python tests and 44 skipped, plus configured browser/Edge, static, type, desktop, API-contract, and process-recovery checks.

Hosted Docker run [45806572862](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45806572862) passed all 16 live-engine cases. The host-sentinel case could not read the exact host file path, and the host file remained unchanged ([JUnit evidence](../../.acceptance/hosted-docker-host-sentinel-45806572862/junit.xml)). Docker-dependent cases skip locally because this Windows host has no Docker daemon.
A second process-death acceptance now pauses the Docker CLI after daemon-side
container creation but before the engine receives the container ID. It verifies
recovery finds and removes the labeled object from the saved session identity
while the journal remains in `creating` with no container ID. Local collection and static checks pass. Hosted Docker run [45808657231](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45808657231) passed all 17 live-engine cases on Docker 28.0.4. The create-before-registration case observed the saved `creating` state without a container ID, then confirmed startup cleanup removed the labeled object without command replay ([JUnit evidence](../../.acceptance/hosted-docker-create-crash-45808657231/junit.xml)). Exact-source Windows run [45808657304](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45808657304) passed on `3fae4af6` with 1,784 Python tests passed and 46 skipped plus configured browser/Edge, static, type, desktop, contract, and process-recovery checks.

The process-death acceptance also covers a command that exits and emits its
marker while the worker is held inside the output callback, before the transport
can return a result to the coordinator. The active-command case remains
separate. Hosted Docker workflow [45812311641](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45812311641)
passed all 18 live-engine cases on Docker 28.0.4 and the pinned Python image,
including both process-death boundaries ([JUnit evidence](../../.acceptance/hosted-docker-output-crash-45812311641/junit.xml)).
Exact-source Windows workflow [45812311537](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45812311537)
passed on `9e9af403` with 1,784 Python tests passed and 47 skipped, plus the
configured desktop, browser/Edge, static, type, API-contract, and process-
recovery checks. The separate live-Docker workflow is required for daemon
coverage because this Windows development host has no Docker daemon.

A further hosted case now interrupts stopped-run cleanup after Docker reports
the session container removed but before the worker receives the close result.
Recovery should seal the durable `stopping` row as `closed` without replaying
the already finished command. The first hosted attempt passed 18 other live
cases but hit a test assertion against a field absent from the public command
result; the test now checks the durable session state. The second attempt
passed those 18 cases but caught a worker fixture passing a string instead of
a `Path` to `RunStore`, before cleanup began. Corrected hosted Docker workflow
[45816309726](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45816309726)
passed all 19 live-engine cases on Docker 28.0.4 and the pinned Python image,
including the close-interruption recovery ([JUnit evidence](../../.acceptance/hosted-docker-close-crash-45816309726/junit.xml)).
Exact-source Windows workflow [45816309785](https://github.com/iExyst/Xyst-Ai-Agent-PC/actions/runs/45816309785)
passed on `f2f2204c` with 1,784 Python tests and 48 skipped, plus the configured
desktop, browser/Edge, static, type, API-contract, and process-recovery checks.
The installer job was skipped; this verifies source and desktop behavior, not a
newly built installer.

Session changes must not be copied into the project directly and should reach
it only through owner review.

The disposable-per-command profile remains the default. Reusable sessions are
available only when the owner opts in, and they should not be described as full
Hermes parity until the remaining lifecycle and parity gates pass.
