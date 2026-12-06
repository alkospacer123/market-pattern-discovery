"""Deterministic V20 incidents, durable notification outbox and daily reports."""
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import smtplib
import ssl

from .v20_contract import ROBOTS, heartbeat_health

MSK = timezone(timedelta(hours=3))
MONITOR = "CC_MONITOR"
STATE_SCHEMA = "cc.v20.monitor-state.v1"
OUTBOX_SCHEMA = "cc.v20.notification.v1"
AGENT_SCHEMA = "cc.v20.engineering-request.v1"
CODE = re.compile(r"[A-Z][A-Z0-9_]{0,99}")
IDS = re.compile(r"[a-z0-9-]{1,80}")
MAX_STATE_BYTES = 1024 * 1024
MAX_OUTBOX_FILES = 256


def utc_text(value):
    return value.astimezone(timezone.utc).isoformat()


def parse_time(value):
    if type(value) is not str or len(value) > 48:
        raise ValueError("MONITOR_TIME_INVALID")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("MONITOR_TIME_NAIVE")
    return result.astimezone(timezone.utc)


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("MONITOR_DUPLICATE_KEY")
        result[key] = value
    return result


def _bad_constant(value):
    raise ValueError("MONITOR_NONFINITE")


def _iso(value):
    return utc_text(value) if isinstance(value, datetime) else value


def read_json(path, maximum=MAX_STATE_BYTES):
    raw = Path(path).read_bytes()
    if not 0 < len(raw) <= maximum:
        raise ValueError("MONITOR_JSON_SIZE")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                      parse_constant=_bad_constant)


def atomic_json(path, value):
    path = Path(path)
    data = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")
    temporary = path.with_name(path.name + ".tmp-" + str(os.getpid()))
    try:
        with temporary.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def append_jsonl(path, value):
    data = (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")
    with Path(path).open("ab") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def initial_state():
    return {"schema_id": STATE_SCHEMA, "robots": {}, "incidents": {},
            "daily_enqueued_date": None}


def load_state(path):
    path = Path(path)
    if not path.exists():
        return initial_state()
    value = read_json(path)
    if (type(value) is not dict or set(value) != {"schema_id", "robots", "incidents",
            "daily_enqueued_date"} or value["schema_id"] != STATE_SCHEMA
            or type(value["robots"]) is not dict or type(value["incidents"]) is not dict
            or not set(value["robots"]) <= set(ROBOTS) | {MONITOR}
            or value["daily_enqueued_date"] is not None
            and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value["daily_enqueued_date"])):
        raise ValueError("MONITOR_STATE_INVALID")
    return value


def confirmed_armed(report, now):
    last = report.get("events", ())[-1:]
    return (report.get("reason") == "LOCAL_REPORT"
            and report.get("status") == "UNKNOWN"
            and report.get("engine_state") == "UNKNOWN"
            and report.get("status_reason") in ("SOURCE_ENGINE_STATE", "LOCAL_EXPOSURE_DATA_MISSING")
            and report.get("task_state") == "RUNNING"
            and report.get("kill_switch") == "ARMED"
            and heartbeat_health(report, now) == "HEALTHY"
            and bool(last) and last[0]["result"] in ("PASS", "PENDING")
            and last[0]["cycle"] == report.get("cycle"))


def confirmed_halted(report, now):
    last = report.get("events", ())[-1:]
    return (report.get("reason") == "LOCAL_REPORT"
            and report.get("status") == "HALTED"
            and report.get("engine_state") == "HALTED"
            and report.get("task_state") == "RUNNING"
            and report.get("kill_switch") == "HALTED"
            and heartbeat_health(report, now) == "HEALTHY"
            and bool(last) and last[0]["result"] in ("PASS", "PENDING", "HALTED")
            and last[0]["cycle"] == report.get("cycle"))


def evidence(robot, report, now):
    last = list(report.get("events", ()))[-10:]
    return {"robot": robot, "observed_at": _iso(report.get("observed_at")),
            "heartbeat_at": _iso(report.get("heartbeat_at")),
            "task_state": report.get("task_state", "UNKNOWN"),
            "kill_switch": report.get("kill_switch", "UNKNOWN"),
            "cycle": report.get("cycle"), "positions_local": report.get("positions_local"),
            "stops_local": report.get("stops_local"),
            "unresolved_local": report.get("unresolved_local"),
            "last_error_code": report.get("last_error_code", "UNKNOWN"),
            "events": [{"at": _iso(event["at"]), "cycle": event["cycle"],
                        "result": event["result"], "code": event["code"]} for event in last],
            "assessment_at": utc_text(now)}


def assessment(robot, kind, code, report, now, *, healthy=False, alert_after=2):
    result = evidence(robot, report, now)
    result.update(kind=kind, code=code, healthy=healthy, alert_after=alert_after)
    return result


def assess_report(robot, report, now, previous=None, control_events=()):
    if report.get("reason") != "LOCAL_REPORT":
        return assessment(robot, "SOURCE", report.get("reason", "SOURCE_UNAVAILABLE"),
                          report, now)
    last = report.get("events", ())[-1:]
    latest = last[0] if last else None
    if report.get("status") == "FAULT" or latest and latest["result"] == "FAULT":
        code = report.get("last_error_code")
        if code in (None, "NONE", "UNKNOWN") and latest:
            code = latest["code"]
        return assessment(robot, "FAULT", code or report.get("status_reason", "FAULT"),
                          report, now, alert_after=1)
    pulse = heartbeat_health(report, now)
    if report.get("status") == "STALE" or pulse == "STALE":
        return assessment(robot, "HEARTBEAT", report.get("status_reason", "STALE_LOCAL_REPORT"),
                          report, now)
    if report.get("task_state") != "RUNNING" and report.get("kill_switch") == "ARMED":
        return assessment(robot, "TASK", "TASK_" + report.get("task_state", "UNKNOWN"),
                          report, now, alert_after=1)
    if confirmed_halted(report, now):
        was_armed = previous and previous.get("kind") in ("ARMED", "HEALTHY")
        expected = False
        if was_armed:
            before = parse_time(previous["observed_at"]) - timedelta(seconds=5)
            after = report["observed_at"] + timedelta(seconds=60)
            expected = any(event.get("robot") == robot.lower().replace("_", "-")
                           and event.get("phase") == "finished"
                           and event.get("result") == "verified_pause"
                           and before <= parse_time(event["utc"]) <= after
                           for event in control_events)
        if (was_armed and not expected) or previous and previous.get("kind") == "HALTED_UNEXPECTED":
            return assessment(robot, "HALTED_UNEXPECTED", "UNEXPECTED_HALTED",
                              report, now, alert_after=1)
        return assessment(robot, "HALTED", "HALTED_NO_NEW_ENTRIES", report, now, healthy=True)
    if report.get("status") == "HEALTHY":
        return assessment(robot, "HEALTHY", "LOCAL_HEALTH_GATES_PASS",
                          report, now, healthy=True)
    if latest and latest["result"] == "PENDING":
        return assessment(robot, "PENDING", latest["code"], report, now)
    if confirmed_armed(report, now):
        return assessment(robot, "ARMED", latest["code"], report, now, healthy=True)
    if report.get("task_state") != "RUNNING":
        return assessment(robot, "TASK", "TASK_" + report.get("task_state", "UNKNOWN"),
                          report, now)
    return assessment(robot, "UNKNOWN", report.get("status_reason", "UNKNOWN"), report, now)


def monitor_ok(now):
    return assessment(MONITOR, "MONITOR_OK", "READONLY_EXPORT_PASS", {}, now, healthy=True)


def monitor_failure(code, now):
    if not CODE.fullmatch(code or ""):
        code = "READONLY_EXPORT_UNAVAILABLE"
    return assessment(MONITOR, "SOURCE", code, {}, now)


def _incident_id(robot, kind, code, first_seen):
    return sha256(f"{robot}|{kind}|{code}|{first_seen}".encode("ascii")).hexdigest()[:24]


def _close(incident, now, reason):
    incident["active"] = False
    incident["closed_at"] = utc_text(now)
    incident["closed_reason"] = reason


def process_assessment(state, current, now):
    robot = current["robot"]
    robots = state["robots"]
    previous = robots.get(robot, {})
    active_id = previous.get("active_incident_id")
    active = state["incidents"].get(active_id) if active_id else None
    events = []
    if current["healthy"]:
        if active and active.get("active"):
            _close(active, now, "RECOVERED")
            if active.get("alerted"):
                events.append({"event_id": "recovery:" + active["incident_id"],
                               "type": "RECOVERY", "robot": robot,
                               "incident_id": active["incident_id"], "kind": active["kind"],
                               "code": active["code"], "at": utc_text(now),
                               "evidence": current})
        robots[robot] = {"assessment": current, "active_incident_id": None}
        return events
    if active and active.get("active") and active["kind"] == current["kind"] \
            and active["code"] == current["code"]:
        incident = active
    else:
        if active and active.get("active"):
            _close(active, now, "SUPERSEDED")
        incident_id = _incident_id(robot, current["kind"], current["code"], utc_text(now))
        incident = {"incident_id": incident_id, "robot": robot, "kind": current["kind"],
                    "code": current["code"], "first_seen": utc_text(now), "last_seen": utc_text(now),
                    "count": 0, "active": True, "alerted": False, "agent_requested": False,
                    "closed_at": None, "closed_reason": None, "evidence": current}
        state["incidents"][incident_id] = incident
    incident["count"] += 1
    incident["last_seen"] = utc_text(now)
    incident["evidence"] = current
    if incident["count"] >= current["alert_after"] and not incident["alerted"]:
        incident["alerted"] = True
        events.append({"event_id": "alert:" + incident["incident_id"], "type": "ALERT",
                       "robot": robot, "incident_id": incident["incident_id"],
                       "kind": incident["kind"], "code": incident["code"], "at": utc_text(now),
                       "evidence": current})
    if incident["count"] >= 2 and not incident["agent_requested"]:
        incident["agent_requested"] = True
        events.append({"event_id": "agent:" + incident["incident_id"], "type": "AGENT_REQUEST",
                       "robot": robot, "incident_id": incident["incident_id"],
                       "kind": incident["kind"], "code": incident["code"], "at": utc_text(now),
                       "evidence": current})
    robots[robot] = {"assessment": current, "active_incident_id": incident["incident_id"]}
    return events


def process_cycle(state, reports, now, *, refresh_error=None, control_events=()):
    events = []
    if refresh_error:
        events.extend(process_assessment(state, monitor_failure(refresh_error, now), now))
    else:
        events.extend(process_assessment(state, monitor_ok(now), now))
        for robot in ROBOTS:
            if robot not in reports:
                continue
            previous = state["robots"].get(robot, {}).get("assessment")
            current = assess_report(robot, reports[robot], now, previous, control_events)
            events.extend(process_assessment(state, current, now))
    return events


def incident_mail(event):
    robot = event["robot"]
    title = "ВОССТАНОВЛЕНИЕ" if event["type"] == "RECOVERY" else "АВАРИЯ"
    evidence = event["evidence"]
    lines = [f"{title}: {robot} / {event['kind']} / {event['code']}", "",
             f"Время события: {event['at']}",
             f"Инцидент: {event['incident_id']}",
             f"observed_at: {evidence.get('observed_at')}",
             f"heartbeat_at: {evidence.get('heartbeat_at')}",
             f"Task: {evidence.get('task_state')} · kill switch: {evidence.get('kill_switch')}",
             f"Цикл: {evidence.get('cycle')} · последний код: {evidence.get('last_error_code')}", "",
             "Это локальное наблюдение V20/CC, не подтверждение FINAM FLAT, заявок или SLTP.",
             "Автоматических торговых действий, ARM/HALT, Merge и установки не выполнялось."]
    return ("CC RECOVERY" if event["type"] == "RECOVERY" else "CC ALERT") + \
        f" {robot} {event['code']}", "\n".join(lines) + "\n"


def daily_due(state, now):
    local = now.astimezone(MSK)
    return (local.hour, local.minute) >= (18, 0) and state["daily_enqueued_date"] != local.date().isoformat()


def daily_event(state, history, now):
    local = now.astimezone(MSK)
    date = local.date().isoformat()
    state["daily_enqueued_date"] = date
    cutoff = now - timedelta(hours=24)
    recent = [event for event in history if parse_time(event["at"]) >= cutoff]
    active = [incident for incident in state["incidents"].values() if incident.get("active")]
    lines = [f"Control Center — ежедневный отчёт за {date} (18:00 МСК)", "",
             f"Сформирован: {utc_text(now)}; событий за 24 ч: {len(recent)}; активных инцидентов: {len(active)}",
             "Отчёт сформирован детерминированным кодом, без участия ИИ.", ""]
    for robot in ROBOTS:
        current = state["robots"].get(robot, {}).get("assessment")
        if not current:
            lines.append(f"{robot}: НЕТ ДАННЫХ")
            continue
        lines.extend([f"{robot}: {current['kind']} / {current['code']}",
                      f"  observed_at={current.get('observed_at')} heartbeat_at={current.get('heartbeat_at')}",
                      f"  Task={current.get('task_state')} switch={current.get('kill_switch')} cycle={current.get('cycle')}"])
    lines.extend(["", "Инциденты за 24 часа:"])
    if not recent:
        lines.append("  нет")
    for event in recent:
        lines.append(f"  {event['at']} {event['type']} {event['robot']} {event['kind']} {event['code']}")
    lines.extend(["", "Позиции, заявки, SLTP и финансовый результат этим отчётом не подтверждаются.",
                  "Автоматических торговых действий, ARM/HALT, Merge и установки не выполнялось."])
    return {"event_id": "daily:" + date, "type": "DAILY", "robot": MONITOR,
            "incident_id": None, "kind": "DAILY", "code": "DAILY_18_MSK",
            "at": utc_text(now), "subject": f"CC Daily {date}",
            "body": "\n".join(lines) + "\n"}


def notification(event, now):
    if event["type"] == "DAILY":
        subject, body = event["subject"], event["body"]
    else:
        subject, body = incident_mail(event)
    safe_id = event["event_id"].replace(":", "-")
    return {"schema_id": OUTBOX_SCHEMA, "event_id": event["event_id"], "type": event["type"],
            "subject": subject, "body": body, "queued_at": utc_text(now), "attempts": 0,
            "message_id": safe_id + "@control-center.local"}


def enqueue_notifications(root, events, now):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for event in events:
        if event["type"] not in ("ALERT", "RECOVERY", "DAILY"):
            continue
        existing = list(root.glob("*.json"))
        if len(existing) >= MAX_OUTBOX_FILES:
            raise ValueError("MONITOR_OUTBOX_FULL")
        path = root / (sha256(event["event_id"].encode("ascii")).hexdigest() + ".json")
        if not path.exists():
            atomic_json(path, notification(event, now))


def read_history(path, maximum=2048):
    path = Path(path)
    if not path.exists():
        return []
    result = []
    with path.open("rb") as stream:
        for raw in stream:
            if len(result) >= maximum:
                raise ValueError("MONITOR_HISTORY_FULL")
            if raw.strip():
                result.append(json.loads(raw, object_pairs_hook=_pairs))
    return result


def read_control_events(path, tail_bytes=65536):
    path = Path(path)
    if not path.exists() or path.stat().st_size > 4 * 1024 * 1024:
        return []
    with path.open("rb") as stream:
        stream.seek(0, os.SEEK_END)
        size = stream.tell()
        stream.seek(max(0, size - tail_bytes), os.SEEK_SET)
        raw = stream.read()
    lines = raw.splitlines()[1:] if size > tail_bytes else raw.splitlines()
    result = []
    for line in lines[-256:]:
        try:
            row = json.loads(line, object_pairs_hook=_pairs)
            if (row.get("schema") == "cc.v20.audit.v1" and row.get("phase") == "finished"
                    and row.get("result") in ("verified_pause", "verified_stop")
                    and row.get("robot") in ("v20-shallow", "v20-obv", "v20-inside")):
                parse_time(row["utc"])
                result.append(row)
        except (ValueError, UnicodeError, AttributeError):
            continue
    return result


def smtp_deliver(policy, document, *, smtp_factory=None, timeout=15):
    if not policy.get("email_enabled"):
        return "DISABLED"
    message = EmailMessage()
    message["From"] = policy["sender"]
    message["To"] = ", ".join(policy["recipients"])
    message["Subject"] = document["subject"]
    message["Message-ID"] = "<" + document["message_id"] + ">"
    message.set_content(document["body"], subtype="plain", charset="utf-8")
    factory = smtp_factory
    if factory is None:
        factory = smtplib.SMTP_SSL if policy["security"] == "ssl" else smtplib.SMTP
    stage = "connect"
    client = None
    try:
        client = factory(policy["host"], policy["port"], timeout=timeout)
        stage = "starttls"
        if policy["security"] == "starttls":
            client.starttls(context=ssl.create_default_context())
        stage = "login"
        if policy.get("username"):
            client.login(policy["username"], policy["password"])
        stage = "envelope"
        code, text = client.mail(policy["sender"])
        if not 200 <= code < 300:
            raise smtplib.SMTPResponseException(code, text)
        for recipient in policy["recipients"]:
            code, text = client.rcpt(recipient)
            if not 200 <= code < 300:
                raise smtplib.SMTPResponseException(code, text)
        stage = "data"
        try:
            client.data(message.as_string())
        except smtplib.SMTPDataError:
            return "FAILED"
        except Exception:
            return "UNKNOWN"
        return "SENT"
    except Exception:
        return "RETRY"
    finally:
        if client is not None:
            try:
                client.quit()
            except Exception:
                try:
                    client.close()
                except Exception:
                    pass


def process_outbox(root, policy, *, smtp_factory=None, limit=4):
    root = Path(root)
    sent, retry, unknown, failed, disabled = [], [], [], [], []
    for path in sorted(root.glob("*.json"))[:limit]:
        document = read_json(path, 131072)
        result = smtp_deliver(policy, document, smtp_factory=smtp_factory)
        if result == "RETRY":
            document["attempts"] += 1
            if document["attempts"] >= 10:
                result = "FAILED"
            else:
                atomic_json(path, document)
        if result == "SENT":
            destination = root.parent / "sent" / path.name
        elif result == "UNKNOWN":
            destination = root.parent / "unknown" / path.name
        elif result == "FAILED":
            destination = root.parent / "failed" / path.name
        else:
            destination = None
        if destination is not None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                raise ValueError("MONITOR_DELIVERY_RECORD_EXISTS")
            os.replace(path, destination)
        for collection, match in ((sent, "SENT"), (retry, "RETRY"), (unknown, "UNKNOWN"),
                                  (failed, "FAILED"), (disabled, "DISABLED")):
            if result == match:
                collection.append(document["event_id"])
    return {"sent": sent, "retry": retry, "unknown": unknown, "failed": failed, "disabled": disabled}


def agent_request(event):
    return {"schema_id": AGENT_SCHEMA, "status": "QUEUED", "request_id": event["incident_id"],
            "created_at": event["at"], "robot": event["robot"], "kind": event["kind"],
            "code": event["code"], "evidence": event["evidence"], "cancelled_at": None}


def enqueue_agent_requests(root, events):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for event in events:
        if event["type"] != "AGENT_REQUEST":
            continue
        path = root / (event["incident_id"] + ".json")
        if not path.exists():
            atomic_json(path, agent_request(event))


def cancel_agent_request(root, incident_id):
    path = Path(root) / (incident_id + ".json")
    if not path.exists():
        return
    value = read_json(path, 131072)
    if value.get("status") == "QUEUED":
        value["status"] = "CANCELLED"
        value["cancelled_at"] = datetime.now(timezone.utc).isoformat()
        atomic_json(path, value)


def prune_history(root, keep=35):
    files = sorted(Path(root).glob("monitor-*.jsonl"))
    for path in files[:-keep]:
        path.unlink()
