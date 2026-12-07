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

PANEL_ROOT = Path(__file__).resolve().parent
if str(PANEL_ROOT) not in sys.path:
    sys.path.insert(0, str(PANEL_ROOT))

from cc.deployment_paths import data_root
from cc.manual_gate import export_gate
from cc.v20_dpapi import unprotect_file
from cc.v20_file_gate import file_gate
from cc.v20_manual_export import refresh_once
from cc.v20_monitor import (AGENT_SCHEMA, CODE, MAX_OUTBOX_FILES, append_jsonl, atomic_json,
    cancel_agent_request, commit_notification_plan, daily_due, daily_event, daily_event_id,
    enqueue_agent_requests, load_state, merge_delivery, parse_time, plan_notifications,
    process_cycle, process_outbox, prune_history, read_control_events, read_history, read_json, smtp_deliver)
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
            result.append(path)
    return result


def start_diagnostics(task_name):
    executable = Path(os.environ["SYSTEMROOT"]) / "System32" / "schtasks.exe"
    result = subprocess.run([str(executable), "/Run", "/TN", task_name],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=10, check=False,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return result.returncode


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
             paths=None, policy=None, activation=None, smtp_factory=None, force_daily=False):
    paths = paths or monitor_paths()
    for key in ("monitor", "history", "outbox", "requests"):
        Path(paths[key]).mkdir(parents=True, exist_ok=True)
    policy = policy if policy is not None else load_policy(paths["policy"])
    with file_gate(Path(paths["monitor"]) / "monitor.lock") as acquired:
        if not acquired:
            return {"result": "MONITOR_BUSY"}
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
        events = process_cycle(state, reports, now, refresh_error=error, control_events=controls)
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
        for event in events:
            if event["type"] in ("RECOVERY", "SUPERSEDED"):
                cancel_agent_request(paths["requests"], event["incident_id"])
        agent_start = "NOT_REQUESTED"
        if queued_requests(paths["requests"]):
            if policy.get("agent_enabled") and activation is not False:
                activation = activation if activation is not None else agent_activation(paths["activation"])
                if activation is not None:
                    try:
                        result = starter(policy["diagnostics_task"])
                        agent_start = "STARTED" if result == 0 else "START_FAILED_" + str(result)
                    except (OSError, subprocess.TimeoutExpired):
                        agent_start = "START_FAILED"
                else:
                    agent_start = "NOT_ACTIVATED"
            else:
                agent_start = "NOT_ACTIVATED"
        delivery = merge_delivery(delivery, process_outbox(paths["outbox"], policy, smtp_factory=smtp_factory))
        delivery["suppressed"] = suppressed
        if not policy.get("email_enabled"):
            delivery["disabled"] += suppressed
        prune_history(paths["history"])
        return {"result": "MONITOR_PASS" if error is None else "MONITOR_SOURCE_ERROR",
                "source_error": error, "events": [event["event_id"] for event in events],
                "agent": agent_start, "delivery": delivery}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Validate configuration without source I/O")
    parser.add_argument("--email-test", action="store_true", help="Send one explicit operator-approved SMTP test")
    args = parser.parse_args(argv)
    paths = monitor_paths()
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
    return 0 if result["result"] in ("MONITOR_PASS", "MONITOR_SOURCE_ERROR", "MONITOR_BUSY") else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("CC_MONITOR_ERROR=" + type(error).__name__, flush=True)
        raise SystemExit(2) from None
