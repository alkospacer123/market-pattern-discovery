# V20 Control Center — autonomous monitoring and engineering

Status: **Stage-1 files installed on Intel (20/20 identities); stage-2 SMTP configured under alkos CurrentUser DPAPI (`smtp.yandex.ru:465`, SSL), email test NOT_RUN; no Tasks registered; email_enabled=true; agent_enabled=false; agent not activated**. Backup: `C:\Control Center\cc-monitor-backup-20261207T093109Z`; actual evidence and rollout limits are in `ControlCenter/STATUS.md` and `ControlCenter/JOURNAL.md`.

## Boundaries

The existing V20 READONLY chain and its identities remain unchanged: `export_gate → refresh_once → pinned exporter → CC-owned snapshots → receiver → cc.v20.readonly.v1`. The 300-second TTL and `deployment/v20_jsonl_history.py` SHA256 `b6274466a50ed28fc0e36354399821e9f98d588e9543b4f9e372618fd8c4845c` are invariant.

No Streamlit control import, CC-07 dispatch, FINAM API, SQLite/DPAPI access, V20 source/Task mutation, automatic Merge/install, ARM/HALT or broker action is allowed. Existing operator controls and Tasks are separate and are not modified. Local Task/cycle/heartbeat evidence does not prove FINAM positions, orders, FLAT or SLTP.

## Minimal topology

`ControlCenter-V20-Monitor` runs at 00:07 and every 30 minutes, plus 18:00 `Russian Standard Time`. Two supported hourly trigger definitions cover `:07` and `:37`; a separate daily trigger covers 18:00. It uses the existing exporter and receiver, records durable state in `data/monitoring`, and writes agent requests in `data/engineering/requests`. The 18:00 slot date, not the actual catch-up date, is used for the outbox key, so a missed report does not suppress the next scheduled report.

`ControlCenter-V20-Diagnostics` has no schedule. The monitor starts only this exact new Task after two consecutive matching unhealthy observations. The worker handles one queued incident at a time. Short self-recovered faults do not reach the worker.

Monitor and worker have independent crash-released file gates. `IgnoreNew`, durable request IDs, atomic JSON and JSONL outboxes prevent parallel or duplicate work after reboot. Durable state records notification disposition (`QUEUED`, `DISABLED`, or `OUTBOX_FULL`) and bounded (64-entry) `pending_history`/`pending_notifications` replay lists. The latter retains every planned ALERT, RECOVERY, SUPERSEDED or DAILY notification until its outbox file is actually written. Replay creates only missing files and never overwrites an existing notification; the intent is cleared atomically before SMTP. This covers crashes before and after outbox writes without duplicate delivery. Notification placement is planned without writing outbox, then state and pending events are committed atomically. JSONL history is written with `event_id` deduplication and the replay list is cleared before outbox writes, SMTP or model calls. A crash before history therefore replays the event, a crash after history does not duplicate it, and a crash before outbox preserves the same incident/daily delivery ID for reconciliation. Existing state without these optional fields remains valid. Existing `sent/unknown/failed` terminal records with the same event ID are idempotent: a duplicate pending file is removed without resending. Disabled email creates no new outbox records. At the 256-file limit new notifications are marked `OUTBOX_FULL` in durable state/history rather than raising an exception or creating an unbounded backlog; they are not blindly replayed after recovery. Active incidents remain visible in the daily report with a suppressed-notification count. Daily output is limited to the latest 100 events, while the full monitor JSONL history retains the complete incident sequence. Existing pending records are drained with daily priority before new enqueue attempts, and delivery summaries are merged. Closed incidents are pruned to 128 entries so state remains below its 1 MiB limit. Recovery or a superseding incident closes the old incident and cancels its queued request under the same worker lock. A separate bounded-wait `cancel.lock` serializes cancel markers with request-state transitions and is never held during Kimi or GitHub calls. The worker revalidates the actual request before GitHub verification, `KIMI_STARTED`, PR verification and the terminal write. Once `KIMI_STARTED` is committed, recovery leaves a pending cancellation rather than overwriting RUNNING behind the worker's back. Both monitor and worker reconcile queued/completed markers under the same lock after a crash, including a crash between terminal write and marker processing. A closed incident in durable monitor state also reapplies cancellation after restart. A missing daily outbox record retains its original catch-up slot after restart rather than suppressing or moving the report to the next day.

## Incident rules

- A FAULT without a transition to HALTED produces email and an engineering request only after two consecutive observations of the same incident kind/code. A first FAULT produces neither. A FAULT that recovers before the second observation produces only a `RECOVERY_OBSERVED` entry in durable state/JSONL, never email or an agent launch; that entry is excluded from outbox and daily email.
- A confirmed unexpected HALTED produces ALERT and `AGENT_REQUEST` on the first matching observation, with the existing incident deduplication preventing a second launch. Alert and agent thresholds are separate fields.
- A protective HALT is recognized even when the latest cycle is FAULT, but only with a `HALT_*` code matching `last_error_code`, `engine_state` in HALTED/FAULT, `kill_switch=HALTED`, RUNNING task, healthy heartbeat, a matching current cycle and trusted status reason. `FAULT_*`, stale timestamps, mismatched code/cycle and contradictory exposure state do not confirm it.
- Expected operator `verified_pause` in the bounded CC-07 audit remains healthy, including a FAULT-coded protective cycle. Baseline HALTED is not assumed unexpected. Fresh ARMED/HALTED cycles, including contract `UNKNOWN` caused by missing exposure fields, are not incidents.
- Persistent PENDING, stale heartbeat/source, unexpected UNKNOWN and ARMED without RUNNING keep their existing alert/diagnosis thresholds. ALERT/RECOVERY emails are deduplicated by incident ID. Daily email is deterministic and does not invoke Kimi.
- Only a 2xx response after `DATA` is `SENT`: explicit 4xx is `RETRY`, 5xx/other final response is `FAILED`, and a transport exception after `DATA` is `DELIVERY_UNKNOWN`, never blindly resent. Both implicit SSL and STARTTLS use `ssl.create_default_context()` with certificate and hostname verification.

## Engineering isolation

The agent runs with full engineering capabilities inside a Windows AppContainer, not on the host runtime. Its package SID and the user SID must both grant access. Every incident has a distinct AppContainer profile and ACL only on its own incident directory, agent home and read-only tool directories. `requests`, `activation.json`, `agent.lock` and other incidents receive no package ACE. Host-side incident paths reject junctions/reparse points before any write. Production CC/V20 roots receive no such ACE and are not edited to create one.

`autonomous/sandbox.py` creates a scrubbed AppContainer process, restricts input through a bounded JSON child request, captures stdout/stderr inside the allowed directory and assigns the process to a Job Object with `KILL_ON_JOB_CLOSE`. Output is streamed with a 1 MiB cap per stream; overflow returns 125 rather than filling disk or host memory. Sampled watchdogs with separate limits cover both the incident directory and the writable `agent_home`; post-exit size checks return 125 on detected overrun, including direct file writes that bypass the streams. The sampled watchdog is not a byte-exact NTFS quota. Timeout terminates the whole job tree. There is no inherited runtime file handle, arbitrary request command or shell-generated path.

The host clones the existing `alkospacer123/market-pattern-discovery` repository into the incident, verifies current MAIN and creates `agent/<24-hex-incident-id>-fix`. The durable request, not `source-info.json`, retains the original `cc.v20.engineering-request.v1` schema, `upstream_main` and branch. The agent works locally with the full engineering toolset and ends with `PR_REQUEST_READY` or `NO_FIX_REQUIRED`. It never receives GitHub credentials and has no fork or repository to push. `autonomous/publisher.py` reconstructs the file changes into a clean host-only clone, ignoring agent Git metadata and rejecting reparse points, path collisions and oversized source metadata. `.git` and case variants such as `.GIT` are excluded from the manifest on Windows. Every Git operation, including push, pins `core.hooksPath` to an empty host-only directory; agent-controlled hooks cannot execute with publisher credentials. It then creates a commit and pushes only `agent/<incident-id>-fix:refs/heads/agent/<incident-id>-fix` without force or mirror. No Git config controlled by the agent is trusted by the host publisher.

Before modifying the clean tree, `reconstruct_changes()` compares both manifests and raises `PUBLISH_GITHUB_METADATA_FORBIDDEN` for any addition, modification or deletion under a case-insensitive `.github` path component. Case-only path changes are detected by their original spelling even when file content is unchanged. This covers workflows and local actions before `git add`, commit, push or PR creation. Unchanged `.github` files are retained, while ordinary fixes and the existing incident-branch/Draft PR flow continue unchanged.

The audited MAIN `85c0cd59310a8f6d34ec2c45beeb9731ba4942cc` has eight workflow files and no local actions. All use only `contents: read`; none uses `pull_request_target`. PR code does execute in tests, but every checkout sets `persist-credentials: false`, all external actions are pinned to full commit SHAs, and workflows do not reference `secrets.*`. The repository Actions secrets API returned `total_count=0`. The sole explicit `${{ github.token }}` use is `GH_READ_TOKEN` for a READONLY API request under the same read-only permission. Consequently the Actions token available to an engineering PR cannot write MAIN. The repository allows all actions and does not enforce SHA pinning globally, so the reviewed workflow pins remain part of the boundary rather than a claimed organization-wide policy.

GitHub Free Private does not provide server-side MAIN protection here: the actual branch-protection API returns HTTP 403 and the existing account has `push/admin`. Therefore the sandbox must not receive that account's token. `GH_CONFIG_DIR` is a fresh empty incident directory, scrubbed environment contains no ambient tokens or credential helper, and `publisher-home`/`publisher-work` receive no package ACE. Only the host publisher can use the existing account through `publisher-home/gh`, whose login and repository `pull/push` permissions are checked before clone and publication. No additional account, organization, repository or service is introduced. If host-mediated publication is not accepted, the alternatives are GitHub Pro branch protection or owner-only publication; an owner token inside the sandbox is not an acceptable alternative.

The host creates a Draft PR in the same repository with base `main` and the exact incident branch. Supported `gh pr view` fields include `headRefOid`/`baseRefOid`, without `baseRepository`. REST independently confirms base/head repository full names, branch and exact `head.sha`. `gh pr checks` plus latest-by-name check-runs must be nonempty and completed with `success` or an applicable `skipped` conclusion on that exact commit; empty, pending, stale or failing results are rejected. CI polling is bounded to 3600 seconds. Before clone, push and PR creation the worker checks the cancellation marker under the shared `cancel.lock`; an already recorded recovery returns CANCELLED without that external write. A later cancellation remains pending without Merge or a blind retry. Worker phases remain `PREPARING → GITHUB_VERIFY → KIMI_STARTED → PR_VERIFY`. A restart during read-only preparation can be retried; a restart after model start is `RESTART_OUTCOME_UNKNOWN`, not a blind retry.

The host `publisher-home/gitconfig` uses the GitHub URL helper `gh auth git-credential` and an empty generic reset-helper, binding publication to the existing host-controlled account. The agent's fresh `github-empty` directory must remain empty; any existing content fails closed without being read. `NO_FIX_REQUIRED` is accepted without a PR. Otherwise the PR must be Draft/OPEN with matching same-repository REST identity and successful exact-HEAD check-runs. Separate host GitHub and Kimi authorization remain owner-controlled activation gates.

## Activation is fail-closed

Defaults are `email_enabled=false`, `agent_enabled=false`; no activation receipt is shipped. `agent_enabled=true` alone is insufficient. `autonomous/verify_isolation.py` must first prove, on the actual Intel:

- runtime public-file read is denied and write-open is denied without writing any bytes;
- engineering write succeeds;
- a real child is killed by timeout;
- output overflow is rejected and direct writes trip separate incident-directory and `agent_home` watchdogs;
- GitHub credentials and ambient tokens are absent in the sandbox; the fresh empty `GH_CONFIG_DIR` and publisher paths are denied;
- the existing host GitHub account and repository `pull/push` permissions satisfy host-only publication;
- the publisher guard rejects every ref except the exact incident branch, excludes `.git` case variants and pins empty hooks for every Git operation;
- GitHub CLI host smoke and a bounded Kimi smoke work.

Only then may an operator create `data/engineering/activation.json` with `--approve`. The v2 receipt binds the exact policy/worker/sandbox/child/runbook/`publisher.py` hashes, host login, publisher guard and all checks. Old v1/fork receipts are invalid. Hash mismatch, missing check or altered permission disables activation. Do not activate for testing, administration convenience or before SMTP is ready.

## Package contents

The deterministic ZIP contains only new files under:

- `panel/`: monitor entrypoint and CC modules;
- `autonomous/`: worker, sandbox, verifier, policy and runbook;
- `deployment/`: preview/install/rollback, Task registration, email configuration and this guide;
- `v20-monitor-manifest.json`: exact raw SHA256/Git blob identities and source commit.

`Install-V20Monitor.ps1` defaults to PREVIEW. Install supports new files only: an existing different target is a STOP, not an overwrite. It never restarts the panel or V20 and never registers Tasks. `-ProvisionAgent` copies Python, Kimi, GitHub CLI and Git into `agent-tools` and configures ACLs only on new CC directories. Every file in those tool trees is hashed and compared, not just the entry executables.

`Register-V20MonitorTasks.ps1` defaults to preview. Registration requires interactive credentials for monitor `alkos` (Password/Highest, required by the existing exporter owner assignment and SID checks) and diagnostics `ccpanel` (Password/Limited). The diagnostics account must be enabled and non-admin. New Task names must not already exist.

SMTP is configured separately by `Set-V20MonitorEmail.ps1`; the application password is protected with CurrentUser DPAPI in `data/private`. No credential is included in source, artifact, logs or email. An actual email is sent only by the separate `--email-test` operator command or after the monitor is deliberately enabled.

## Preview and installation route (separate owner authorization required)

1. Verify exact PR HEAD, required CI and package SHA256; confirm installed CC/V20 identities and existing Task XML without changing them.
2. Extract the package and run `Install-V20Monitor.ps1 -mode preview -PackageRoot <extracted>`.
3. Run install with a new `-BackupRoot`; use `-ProvisionAgent` only for the agent rollout. No existing target may differ.
4. Configure SMTP and perform one explicitly approved `--email-test`. Provision the existing GitHub account only in host-only `publisher-home/gh` (without exposing it to the sandbox), and separate Kimi authentication in the agent home. Do not create a fork or another repository/account.
5. Run `autonomous/verify_isolation.py`; use `--approve` only after every physical check passes.
6. Register the two new Tasks using the previewed registration script. Start with monitor checks, then daily/alerts; enable `agent_enabled` only after isolation evidence and successful incident drills.
7. Check two consecutive scheduled observations, one 18:00 report, no duplicate after restart, and unchanged existing Task XML/V20 hashes. Do not create artificial LIVE faults.

Rollback uses the install backup manifest and current hashes. Targets are recomputed only through `package_path` and `InstallRoot`; each path must also belong to the backup's required `allowed_package_paths` list. Missing allowlists, altered backup targets and changed installed hashes are rejected. Tasks are removed only when their complete static registration definitions match the receipt, so changed or foreign Tasks are not deleted. State, histories, credentials, backups and PR evidence are retained. No V20 file or existing Task is a rollback target.

## Required tests

- Fresh ARMED/HALTED, expected/unexpected HALT, protective `HALT_*` with FAULT cycle, unconfirmed/stale/mismatched halt evidence, second-observation FAULT, transient journal-only recovery without email/daily email, persistent PENDING/source/task/UNKNOWN and recovery.
- Incident/outbox deduplication after restart, daily 18:00/catch-up, disabled email and a full 256/256 queue without monitoring/history interruption, crash before/after JSONL and before/after outbox for ALERT/RECOVERY/SUPERSEDED/DAILY, replay dedup by event ID, current-cycle suppression count, bounded daily output, parallel monitor/worker prevention and cancellation before start.
- SMTP direct/raised 2xx, 4xx and 5xx responses, post-DATA unknown and terminal rejection; certificate/hostname verification in SSL and STARTTLS; email independence from Kimi.
- Real AppContainer runtime-shaped ACL denial, engineering write, stdout/stderr, exact child timeout, no process-tree survivor and paced/fast direct-write overrun detection in both incident and `agent_home`.
- Durable worker recovery and request schema preservation, shared-lock cancellation after selection without a Kimi call, cancellation during terminal write and lock-free COMPLETED reconciliation after crash, recovery-state commit before cancellation, host GitHub identity, no-fix, Kimi failure, PR view and exact-HEAD CI acceptance.
- Clean host reconstruction that ignores agent Git metadata, fixed incident-only refspec, `git push --dry-run` only to a disposable local remote, rejection of `main`/force/mirror, empty incident GitHub config and explicit AppContainer environment without host tokens.
- Rejection of `.github` workflow/local-action additions, modifications and deletions, including an actual NTFS case-only rename with unchanged content, before clean-tree mutation or any publication; an ordinary fix with unchanged `.github` must still reconstruct and follow the mocked incident-branch/Draft PR path.
- Deterministic package identity, new-file install and allowlisted/hash-checked rollback; PowerShell syntax, preview paths and rollback of both new Tasks on receipt-write failure using synthetic Task cmdlets.

Physical Intel SMTP delivery, Kimi/GitHub authentication, Task registration and agent activation are separate acceptance gates and remain **NOT_RUN** until individually authorized and evidenced.
