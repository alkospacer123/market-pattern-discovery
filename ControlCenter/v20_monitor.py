"""Autonomous V20 monitor entrypoint; no Streamlit or operator-control imports."""
from datetime import datetime, timezone
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

PANEL_ROOT = Path(__file__).resolve().parent
if str(PANEL_ROOT) not in sys.path:
    sys.path.insert(0, str(PANEL_ROOT))

from cc.deployment_paths import data_root
from cc.manual_gate import export_gate
from cc.v20_dpapi import unprotect_file
from cc.v20_file_gate import file_gate
from cc.v20_manual_export import refresh_once
from cc.v20_monitor import (AGENT_SCHEMA, CODE, MAX_OUTBOX_FILES, MSK, append_jsonl, atomic_json,
    ROBOTS, STOP_CONFIRM_TTL, request_key, active_request_keys,
    cancel_agent_request, cancel_gate, commit_notification_plan, daily_due, daily_event, daily_event_id,
    enqueue_agent_requests, load_state, merge_delivery, parse_time, plan_notifications,
    process_cycle, process_outbox, prune_history, read_control_events, read_history, read_json, smtp_deliver,
    utc_text)
from cc.v20_receiver import acquire

MONITOR_POLICY = "cc.v20.monitor-policy.v1"
DIAGNOSTICS_TASK = "ControlCenter-V20-Diagnostics"
AUTONOMOUS_ROOT = Path("C:/Control Center/autonomous")


def monitor_paths():
    root = data_root()
    return {"monitor": root / "monitoring", "history": root / "monitoring" / "history",
            "outbox": root / "monitoring" / "outbox", "requests": root / "engineering" / "requests",
            "audit": root / "control-audit" / "v20-control.jsonl",
            "policy": root / "private" / "v20-monitor-policy.json",
            "activation": root / "engineering" / "activation.json"}


def default_policy():
    return {"schema_id": MONITOR_POLICY, "email_enabled": False, "agent_enabled": False,
            "diagnostics_task": DIAGNOSTICS_TASK}


def load_policy(path):
    path = Path(path)
    if not path.exists():
        return default_policy()
    value = read_json(path, 16384)
    required = {"schema_id", "email_enabled", "agent_enabled", "diagnostics_task"}
    if (type(value) is not dict or not required <= set(value)
            or value["schema_id"] != MONITOR_POLICY
            or type(value["email_enabled"]) is not bool or type(value["agent_enabled"]) is not bool
            or value["diagnostics_task"] != DIAGNOSTICS_TASK):
        raise ValueError("MONITOR_POLICY_INVALID")
    if value["email_enabled"]:
        expected = required | {"host", "port", "security", "sender", "recipients", "username", "secret_file"}
        if set(value) != expected:
            raise ValueError("MONITOR_EMAIL_POLICY_INVALID")
        if (type(value["host"]) is not str or not 1 <= len(value["host"]) <= 253
                or type(value["port"]) is not int or not 1 <= value["port"] <= 65535
                or value["security"] not in ("starttls", "ssl")
                or type(value["sender"]) is not str or not 3 <= len(value["sender"]) <= 320
                or any(c in value["sender"] for c in "\r\n")
                or type(value["recipients"]) is not list or not 1 <= len(value["recipients"]) <= 5
                or any(type(item) is not str or not 3 <= len(item) <= 320
                       or any(c in item for c in "\r\n") for item in value["recipients"])
                or type(value["username"]) is not str or len(value["username"]) > 320
                or any(c in value["username"] for c in "\r\n")
                or Path(value["secret_file"]) != data_root() / "private" / "v20-monitor-smtp.dpapi"):
            raise ValueError("MONITOR_EMAIL_POLICY_INVALID")
        value["password"] = unprotect_file(value["secret_file"]).decode("utf-8")
    return value


def agent_activation(path, autonomous_root=AUTONOMOUS_ROOT):
    path = Path(path)
    if not path.exists():
        return None
    root = str(autonomous_root)
    if root not in sys.path:
        sys.path.insert(0, root)
    from activation import validate_activation
    return validate_activation(path, autonomous_root)


def queued_requests(root):
    result = []
    for path in sorted(Path(root).glob("*.json")):
        value = read_json(path, 131072)
        if (value.get("schema_id") == AGENT_SCHEMA and value.get("status") in ("QUEUED", "RUNNING")
                and re.fullmatch(r"[a-f0-9]{24}", path.stem)):
            retry_at = value.get("next_retry_at")
            if retry_at is not None:
                try:
                    if parse_time(retry_at) > datetime.now(timezone.utc):
                        continue
                except (TypeError, ValueError):
                    continue
            result.append((value.get("created_at", ""), path))
    return [path for _, path in sorted(result)]


def start_diagnostics(task_name):
    executable = Path(os.environ["SYSTEMROOT"]) / "System32" / "schtasks.exe"
    result = subprocess.run([str(executable), "/Run", "/TN", task_name],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=10, check=False,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.returncode


def diagnostics_task_snapshot(task_name):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", task_name):
        raise ValueError("DIAGNOSTICS_TASK_INVALID")
    command = ("$task=Get-ScheduledTask -TaskName '" + task_name + "' -TaskPath ([string][char]92) -ErrorAction Stop;"
               "$info=Get-ScheduledTaskInfo -TaskName '" + task_name + "' -TaskPath ([string][char]92) -ErrorAction Stop;"
               "$last=$null;if($info.LastTaskResult -ne 267011 -and $info.LastRunTime){"
               "$last=[DateTimeOffset]::new($info.LastRunTime).ToUniversalTime().ToString('o')};"
               "[pscustomobject]@{state=[string]$task.State;enabled=[bool]$task.Settings.Enabled;"
               "last_run_utc=$last;last_result=[int]$info.LastTaskResult}|ConvertTo-Json -Compress")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            capture_output=True, text=True, timeout=10, check=False)
    if result.returncode != 0:
        raise ValueError("DIAGNOSTICS_TASK_STATUS_FAILED")
    value = json.loads(result.stdout)
    if (type(value) is not dict or type(value.get("state")) is not str
            or type(value.get("enabled")) is not bool or type(value.get("last_result")) is not int
            or (value.get("last_run_utc") is not None and type(value["last_run_utc"]) is not str)):
        raise ValueError("DIAGNOSTICS_TASK_STATUS_INVALID")
    value["state"] = value["state"].upper()
    return value


def _worker_accepted(request_path, *, request=None, previous_started_at=None, not_before=None):
    request = request if request is not None else read_json(request_path, 131072)
    if (request.get("status") not in ("RUNNING", "COMPLETED", "FAILED", "CANCELLED")
            or type(request.get("started_at")) is not str or not request["started_at"]
            or request.get("phase") not in ("PREPARING", "GITHUB_VERIFY", "KIMI_STARTED", "PR_VERIFY")):
        return False
    try:
        started = parse_time(request["started_at"])
        if previous_started_at is not None and started <= parse_time(previous_started_at):
            return False
        if not_before is not None and started < parse_time(not_before):
            return False
    except (TypeError, ValueError):
        return False
    return True


def _confirm_launch(task_name, request_path, before, timeout=10, task_reader=diagnostics_task_snapshot,
                    previous_started_at=None):
    deadline = time.monotonic() + timeout
    while True:
        after = task_reader(task_name)
        with cancel_gate(request_path.parent) as cancel_acquired:
            if not cancel_acquired:
                raise ValueError("LAUNCH_CANCEL_LOCK_BUSY")
            request = read_json(request_path, 131072)
            before_run = before.get("last_run_utc")
            after_run = after.get("last_run_utc")
            task_started = False
            if after_run is not None:
                task_started = (before_run is None or parse_time(after_run) > parse_time(before_run))
            accepted = _worker_accepted(request_path, request=request,
                                        previous_started_at=previous_started_at,
                                        not_before=request["created_at"])
            cancelled = (request.get("status") == "CANCELLED"
                         or (request_path.parent / "cancel-pending" / request_path.name).exists())
            if cancelled:
                return {"task_started": task_started, "worker_accepted": accepted, "cancelled": True,
                        "task_state": after["state"], "last_run_utc": after_run}
            if task_started and accepted:
                return {"task_started": True, "worker_accepted": True, "cancelled": False,
                        "task_state": after["state"], "last_run_utc": after_run}
        if time.monotonic() >= deadline:
            return {"task_started": task_started, "worker_accepted": accepted, "cancelled": False,
                    "task_state": after["state"], "last_run_utc": after_run}
        time.sleep(0.2)


def _record_launch(root, request, attempt_id, phase, result, *, return_code=None,
                   error_class=None, task_started=False, worker_accepted=False):
    now = datetime.now(timezone.utc)
    document = {"schema_id": "cc.v20.agent-launch.v1",
                "event_id": "agent-launch:" + attempt_id + ":" + phase,
                "attempt_id": attempt_id, "type": "AGENT_LAUNCH", "phase": phase,
                "at": utc_text(now), "request_id": request["request_id"],
                "robot": request["robot"], "kind": request["kind"], "code": request["code"],
                "result": result, "return_code": return_code, "error_class": error_class,
                "task_started": task_started, "worker_accepted": worker_accepted}
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    append_jsonl(root / ("monitor-" + now.strftime("%Y%m%d") + ".jsonl"), document)
    prune_history(root)


def launch_diagnostics(policy, paths, *, activation, starter, task_reader):
    queued = queued_requests(paths["requests"])
    if not queued:
        return "NOT_REQUESTED"
    request_path = queued[0]
    request = read_json(request_path, 131072)
    if not policy.get("agent_enabled") or activation is False:
        return "NOT_ACTIVATED"
    if activation is None:
        try:
            activation = agent_activation(paths["activation"])
        except (OSError, ValueError):
            activation = None
    log_root = Path(paths["monitor"]) / "launch-attempts"
    if activation is None:
        _record_launch(log_root, request, uuid.uuid4().hex, "PRECHECK", "NOT_ACTIVATED",
                       error_class="ACTIVATION_UNAVAILABLE")
        return "NOT_ACTIVATED"
    task_name = policy["diagnostics_task"]
    try:
        before = task_reader(task_name)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        _record_launch(log_root, request, uuid.uuid4().hex, "PRECHECK", "START_FAILED",
                       error_class="TASK_STATUS_UNAVAILABLE")
        return "START_FAILED"
    if not before["enabled"]:
        _record_launch(log_root, request, uuid.uuid4().hex, "PRECHECK", "START_FAILED",
                       error_class="TASK_DISABLED")
        return "START_FAILED"
    if before.get("state") == "RUNNING":
        _record_launch(log_root, request, uuid.uuid4().hex, "PRECHECK", "ALREADY_RUNNING",
                       task_started=True, worker_accepted=_worker_accepted(request_path))
        return "ALREADY_RUNNING"
    if (request.get("status") == "RUNNING" and request.get("phase") in ("KIMI_STARTED", "PR_VERIFY")
            and not (request_path.parent / "cancel-pending" / request_path.name).exists()):
        _record_launch(log_root, request, uuid.uuid4().hex, "PRECHECK", "RECOVERY_REQUIRED",
                       worker_accepted=True)
        return "RECOVERY_REQUIRED"
    attempt_id = uuid.uuid4().hex
    with file_gate(Path(paths["requests"]).parent / "agent.lock") as acquired:
        if not acquired:
            _record_launch(log_root, request, attempt_id, "PRECHECK", "AGENT_BUSY",
                           error_class="AGENT_LOCK_BUSY")
            return "AGENT_BUSY"
        request = read_json(request_path, 131072)
        if request.get("status") == "CANCELLED":
            _record_launch(log_root, request, attempt_id, "PRECHECK", "CANCELLED")
            return "CANCELLED"
        if request.get("status") not in ("QUEUED", "RUNNING"):
            return "ALREADY_ACCEPTED"
        cancel_pending = (request_path.parent / "cancel-pending" / request_path.name).exists()
        if (request.get("status") == "RUNNING" and request.get("phase") in ("KIMI_STARTED", "PR_VERIFY")
                and not cancel_pending):
            _record_launch(log_root, request, attempt_id, "PRECHECK", "RECOVERY_REQUIRED",
                           worker_accepted=True)
            return "RECOVERY_REQUIRED"
        previous_started_at = request.get("started_at")
        _record_launch(log_root, request, attempt_id, "COMMAND", "ATTEMPTING")
        try:
            return_code = starter(task_name)
        except (OSError, subprocess.TimeoutExpired) as error:
            error_class = "TIMEOUT" if isinstance(error, subprocess.TimeoutExpired) else "OS_ERROR"
            _record_launch(log_root, request, attempt_id, "RESULT", "START_FAILED",
                           error_class=error_class)
            return "START_FAILED"
    if return_code != 0:
        result = "START_FAILED_" + str(return_code)
        _record_launch(log_root, request, attempt_id, "RESULT", result,
                       return_code=return_code, error_class="SCHTASKS_RETURN_CODE")
        return result
    try:
        confirmation = _confirm_launch(task_name, request_path, before, task_reader=task_reader,
                                       previous_started_at=previous_started_at)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        _record_launch(log_root, request, attempt_id, "RESULT", "START_UNCONFIRMED",
                       return_code=return_code, error_class="TASK_READBACK_UNAVAILABLE")
        return "START_UNCONFIRMED"
    if confirmation["cancelled"]:
        result = "CANCELLED"
        error_class = "RECOVERY_CANCELLED"
    elif confirmation["task_started"] and confirmation["worker_accepted"]:
        result = "STARTED"
        error_class = None
    else:
        result = "START_UNCONFIRMED"
        error_class = ("WORKER_ACCEPTANCE_MISSING" if confirmation["task_started"]
                       else "TASK_START_UNPROVEN")
    _record_launch(log_root, request, attempt_id, "RESULT", result,
                   return_code=return_code, error_class=error_class,
                   task_started=confirmation["task_started"],
                   worker_accepted=confirmation["worker_accepted"])
    return result


def recent_history(root):
    events = []
    for path in sorted(Path(root).glob("monitor-*.jsonl"))[-3:]:
        events.extend(read_history(path))
    return events


def replay_pending_history(state, history_root, state_path):
    pending = state.get("pending_history", [])
    if not pending:
        return
    known = set()
    for path in sorted(Path(history_root).glob("monitor-*.jsonl")):
        known.update(event["event_id"] for event in read_history(path))
    for event in pending:
        if event["event_id"] in known:
            continue
        date = parse_time(event["at"]).strftime("%Y%m%d")
        append_jsonl(Path(history_root) / ("monitor-" + date + ".jsonl"), event)
        known.add(event["event_id"])
    state["pending_history"] = []
    atomic_json(state_path, state)


def replay_pending_notifications(state, outbox_root, state_path):
    pending = state.get("pending_notifications", [])
    if not pending:
        return
    for event in pending:
        path = Path(outbox_root) / (sha256(event["event_id"].encode("ascii")).hexdigest() + ".json")
        commit_notification_plan([(path, event)], parse_time(event["at"]))
    state["pending_notifications"] = []
    atomic_json(state_path, state)


def run_once(now=None, *, refresh=refresh_once, receiver=acquire, starter=start_diagnostics,
             paths=None, policy=None, activation=None, smtp_factory=None, force_daily=False,
             task_reader=diagnostics_task_snapshot):
    injected_now = now is not None
    clock = now or datetime.now(timezone.utc)
    if clock.astimezone(MSK).hour < 7:
        return {"result": "MONITOR_NIGHT_SKIP"}
    paths = paths or monitor_paths()
    for key in ("monitor", "history", "outbox", "requests"):
        Path(paths[key]).mkdir(parents=True, exist_ok=True)
    with file_gate(Path(paths["monitor"]) / "monitor.lock") as acquired:
        if not acquired:
            return {"result": "MONITOR_BUSY"}
        # Read under the same gate as an operator policy change.
        policy = policy if policy is not None else load_policy(paths["policy"])
        state_path = Path(paths["monitor"]) / "state.json"
        state = load_state(state_path)
        replay_pending_history(state, paths["history"], state_path)
        replay_pending_notifications(state, paths["outbox"], state_path)
        from cc.v20_monitor import reconcile_state
        reconcile_state(state, paths["outbox"], paths["requests"])
        error = None
        if refresh is not None:
            with export_gate() as gate:
                if not gate:
                    error = "MANUAL_REFRESH_BUSY"
                else:
                    try:
                        outcome = refresh()
                    except Exception:
                        outcome = "READONLY_EXPORT_UNAVAILABLE"
                    if outcome != "READONLY_EXPORT_PASS":
                        error = outcome if CODE.fullmatch(outcome or "") else "READONLY_EXPORT_FAILED"
        now = now or datetime.now(timezone.utc)
        try:
            reports = receiver(now) if error is None and receiver is not None else None
        except Exception:
            error = "RECEIVER_UNAVAILABLE"
            reports = None
        try:
            controls = read_control_events(paths["audit"])
        except Exception:
            controls = []
        events = process_cycle(state, reports, now, refresh_error=error, control_events=controls,
                               agent_enabled=policy.get("agent_enabled") is True)
        history = recent_history(paths["history"])
        history.extend(events)
        delivery = None
        if policy.get("email_enabled") and len(list(Path(paths["outbox"]).glob("*.json"))) >= MAX_OUTBOX_FILES:
            delivery = process_outbox(paths["outbox"], policy, smtp_factory=smtp_factory)
        planned, suppressed = plan_notifications(paths["outbox"], events,
                                                enabled=policy.get("email_enabled"))
        if force_daily or daily_due(state, now):
            placeholder = {"event_id": daily_event_id(now), "type": "DAILY"}
            daily_planned, daily_suppressed = plan_notifications(paths["outbox"], [placeholder],
                enabled=policy.get("email_enabled"), reserved=[path for path, _ in planned])
            daily = daily_event(state, history, now,
                                notification_status=placeholder["notification_status"],
                                agent_status={"enabled": policy.get("agent_enabled"),
                                              "receipt": Path(paths["activation"]).is_file()},
                                include_html=True)
            events.append(daily)
            if daily_planned:
                planned.append((daily_planned[0][0], daily))
            suppressed.extend(daily_suppressed)
        for event in events:
            if event["type"] == "ALERT":
                state["incidents"][event["incident_id"]]["alert_delivery"] = event["notification_status"]
            elif event["type"] == "DAILY":
                state["daily_delivery"] = event["notification_status"]
        state["pending_notifications"] = [event for _, event in planned]
        state.setdefault("pending_history", []).extend(
            {key: value for key, value in event.items() if key != "body_html"} for event in events)
        atomic_json(state_path, state)
        replay_pending_history(state, paths["history"], state_path)
        commit_notification_plan(planned, now)
        if planned:
            state["pending_notifications"] = []
            atomic_json(state_path, state)
        enqueue_agent_requests(paths["requests"], events)
        closed = {request_key(state["incidents"][event["incident_id"]]) for event in events
                  if event["type"] in ("RECOVERY", "SUPERSEDED")}
        for key in sorted(closed - active_request_keys(state)):
            cancel_agent_request(paths["requests"], key)
        # Diagnostics Task has a two-hour execution limit. Do not start it
        # in the last two hours before midnight; defer to the next active day.
        launch_clock = now if injected_now else datetime.now(timezone.utc)
        if policy.get("agent_enabled") is not True:
            agent_start = "NOT_REQUESTED"
        elif 7 <= launch_clock.astimezone(MSK).hour < 22:
            agent_start = launch_diagnostics(policy, paths, activation=activation,
                                             starter=starter, task_reader=task_reader)
        else:
            agent_start = "OUTSIDE_ENGINEERING_WINDOW"
        delivery = merge_delivery(delivery, process_outbox(paths["outbox"], policy, smtp_factory=smtp_factory))
        delivery["suppressed"] = suppressed
        if not policy.get("email_enabled"):
            delivery["disabled"] += suppressed
        prune_history(paths["history"])
        return {"result": "MONITOR_PASS" if error is None else "MONITOR_SOURCE_ERROR",
                "source_error": error, "events": [event["event_id"] for event in events],
                "agent": agent_start, "delivery": delivery}


def confirm_planned_stop(paths, selection, proof, now):
    """Operator attestation after a successful V20 stop. Never run a trading command."""
    targets = [r for r in ROBOTS if selection in ("all", r[4:].lower())]
    expected = {"v20_08_5_" + r.lower().replace("_", "-") + "=HALTED_NEW_ENTRIES_WORKER_UNTOUCHED"
                for r in targets}
    lines = [line.strip() for line in proof.splitlines() if line.strip()]
    if not targets or len(lines) != len(expected) or set(lines) != expected:
        raise ValueError("MONITOR_STOP_OUTPUT_MISMATCH")
    with file_gate(paths["monitor"] / "monitor.lock") as acquired:
        if not acquired:
            raise ValueError("MONITOR_BUSY")
        path = paths["monitor"] / "state.json"
        state = load_state(path)
        for robot in targets:
            row = state["robots"].get(robot, {})
            prev = row.get("assessment", {})
            if (row.get("operator_stop_at") or prev.get("kill_switch") != "ARMED"
                    or not now - STOP_CONFIRM_TTL <= parse_time(prev["assessment_at"]) < now):
                raise ValueError("MONITOR_STOP_BASELINE_MISMATCH")
            row["operator_stop_at"] = utc_text(now)
        atomic_json(path, state)
    return {"result": "OPERATOR_STOP_RECORDED", "robots": targets, "at": utc_text(now)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--confirm-planned-stop", choices=("all", "shallow", "obv", "inside"),
                      help="After authorized V20 stop only: confirm successful stdout piped on stdin")
    mode.add_argument("--verify", action="store_true", help="Validate configuration without source I/O")
    mode.add_argument("--email-test", action="store_true", help="Send one explicit operator-approved SMTP test")
    args = parser.parse_args(argv)
    paths = monitor_paths()
    if args.confirm_planned_stop:
        if sys.stdin.isatty():
            raise ValueError("MONITOR_STOP_PIPE_REQUIRED")
        proof = sys.stdin.read(4097)
        if len(proof) > 4096:
            raise ValueError("MONITOR_STOP_OUTPUT_TOO_LONG")
        print(json.dumps(confirm_planned_stop(paths, args.confirm_planned_stop, proof,
                                             datetime.now(timezone.utc)), sort_keys=True))
        return 0
    if args.email_test:
        policy = load_policy(paths["policy"])
        if not policy["email_enabled"]:
            raise ValueError("MONITOR_EMAIL_NOT_CONFIGURED")
        document = {"subject": "Control Center SMTP test", "body": "Одно явное тестовое письмо монитора. Без V20/FINAM данных и без участия ИИ.\n",
                    "message_id": "smtp-test-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "@control-center.local"}
        result = smtp_deliver(policy, document)
        print(json.dumps({"smtp_test": result}))
        return 0 if result == "SENT" else 1
    if args.verify:
        policy = load_policy(paths["policy"])
        activation = agent_activation(paths["activation"]) if paths["activation"].exists() else None
        print(json.dumps({"result": "MONITOR_CONFIG_PASS", "email_enabled": policy["email_enabled"],
                          "agent_enabled": policy["agent_enabled"], "agent_activated": activation is not None},
                         sort_keys=True))
        return 0
    result = run_once(paths=paths)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["result"] in ("MONITOR_PASS", "MONITOR_SOURCE_ERROR", "MONITOR_BUSY", "MONITOR_NIGHT_SKIP") else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("CC_MONITOR_ERROR=" + type(error).__name__, flush=True)
        raise SystemExit(2) from None

