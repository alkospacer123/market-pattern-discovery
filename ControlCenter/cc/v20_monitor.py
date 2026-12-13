"""Deterministic V20 incidents, durable notification outbox and daily reports."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import smtplib
import ssl
import time

from .v20_contract import ROBOTS, TTL, heartbeat_health
from .v20_file_gate import file_gate

MSK = timezone(timedelta(hours=3))
MONITOR = "CC_MONITOR"
STATE_SCHEMA = "cc.v20.monitor-state.v1"
OUTBOX_SCHEMA = "cc.v20.notification.v1"
AGENT_SCHEMA = "cc.v20.engineering-request.v1"
CODE = re.compile(r"[A-Z][A-Z0-9_]{0,99}")
IDS = re.compile(r"[a-z0-9-]{1,80}")
MAX_STATE_BYTES = 1024 * 1024
MAX_OUTBOX_FILES = 256
MAX_DAILY_EVENTS = 100


@contextmanager
def cancel_gate(requests_root):
    deadline = time.monotonic() + 5
    while True:
        with file_gate(Path(requests_root) / "cancel.lock") as acquired:
            if acquired:
                yield True
                return
            if time.monotonic() >= deadline:
                yield False
                return
            time.sleep(0.02)


def utc_text(value):
    return value.astimezone(timezone.utc).isoformat()


def parse_time(value):
    if type(value) is not str or len(value) > 48:
        raise ValueError("MONITOR_TIME_INVALID")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("MONITOR_TIME_NAIVE")
    return result.astimezone(timezone.utc)


def _msk(value):
    if value in (None, ""):
        return "—"
    try:
        parsed = value if isinstance(value, datetime) else parse_time(value)
        return parsed.astimezone(MSK).strftime("%d.%m.%Y %H:%M:%S МСК")
    except (TypeError, ValueError):
        return str(value)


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
    if len(data) > MAX_STATE_BYTES:
        raise ValueError("MONITOR_JSON_TOO_LARGE")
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
            "daily_enqueued_date": None, "daily_delivery": None,
            "pending_history": [], "pending_notifications": []}


def load_state(path):
    path = Path(path)
    if not path.exists():
        return initial_state()
    value = read_json(path)
    required = {"schema_id", "robots", "incidents", "daily_enqueued_date"}
    if (type(value) is not dict or not required <= set(value)
            or not set(value) <= required | {"daily_delivery", "pending_history", "pending_notifications"}
            or value["schema_id"] != STATE_SCHEMA
            or type(value["robots"]) is not dict or type(value["incidents"]) is not dict
            or not set(value["robots"]) <= set(ROBOTS) | {MONITOR}
            or value["daily_enqueued_date"] is not None
            and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value["daily_enqueued_date"])
            or value.get("daily_delivery") not in (None, "QUEUED", "DISABLED", "OUTBOX_FULL")
            or type(value.get("pending_history", [])) is not list
            or len(value.get("pending_history", [])) > 64
            or type(value.get("pending_notifications", [])) is not list
            or len(value.get("pending_notifications", [])) > 64):
        raise ValueError("MONITOR_STATE_INVALID")
    return value


def prune_incidents(state, keep=128):
    closed = sorted((incident for incident in state["incidents"].values()
                     if not incident.get("active")),
                    key=lambda incident: incident.get("closed_at") or "", reverse=True)
    for incident in closed[keep:]:
        state["incidents"].pop(incident["incident_id"], None)


def reconcile_state(state, outbox_root, requests_root=None):
    outbox_root = Path(outbox_root)
    daily_date = state.get("daily_enqueued_date")
    if daily_date and state.get("daily_delivery") not in ("DISABLED", "OUTBOX_FULL"):
        name = sha256(("daily:" + daily_date).encode("ascii")).hexdigest() + ".json"
        if not any((outbox_root.parent / folder / name).exists()
                   for folder in ("outbox", "sent", "unknown", "failed")):
            previous = parse_time(daily_date + "T00:00:00+00:00").date() - timedelta(days=1)
            state["daily_enqueued_date"] = previous.isoformat()
    for incident in state["incidents"].values():
        request_path = Path(requests_root) / (incident["incident_id"] + ".json") if requests_root else None
        if (request_path and not incident.get("active") and incident.get("agent_requested")
                and request_path.exists()
                and read_json(request_path, 131072).get("status") in ("QUEUED", "RUNNING", "COMPLETED")):
            cancel_agent_request(requests_root, incident["incident_id"])
        if incident.get("alerted") and incident.get("alert_delivery") not in ("DISABLED", "OUTBOX_FULL"):
            name = sha256(("alert:" + incident["incident_id"]).encode("ascii")).hexdigest() + ".json"
            if not any((outbox_root.parent / folder / name).exists()
                       for folder in ("outbox", "sent", "unknown", "failed")):
                incident["alerted"] = False
        if requests_root and incident.get("agent_requested") and not (Path(requests_root) /
                (incident["incident_id"] + ".json")).exists():
            incident["agent_requested"] = False
    prune_incidents(state)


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
    if not last:
        return False
    latest = last[0]
    ordinary = latest["result"] in ("PASS", "PENDING", "HALTED") and report.get("last_error_code") == "NONE"
    protective = (latest["result"] == "FAULT" and latest["code"].startswith("HALT_")
                  and report.get("last_error_code") == latest["code"])
    return (report.get("reason") == "LOCAL_REPORT"
            and report.get("status") in ("HALTED", "FAULT")
            and report.get("engine_state") in ("HALTED", "FAULT")
            and report.get("status_reason") in ("SOURCE_ENGINE_STATE", "LOCAL_EXPOSURE_DATA_MISSING")
            and report.get("task_state") == "RUNNING"
            and report.get("kill_switch") == "HALTED"
            and heartbeat_health(report, now) == "HEALTHY"
            and latest["cycle"] == report.get("cycle")
            and (ordinary or protective))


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


STOP_CONFIRM_TTL = timedelta(minutes=40)


def ordinary_stop(report, now):
    if (not confirmed_halted(report, now) or report["engine_state"] != "HALTED"
            or report["status"] != "HALTED" or report["last_error_code"] != "NONE"):
        return False
    last = report["events"][-1]
    return (last["result"] == "HALTED" and last["code"] == "HALTED_NO_NEW_ENTRIES"
            and not any(item["result"] == "FAULT" for item in report["events"]))


def matches_operator_stop(previous, report, now, confirmation):
    if not confirmation or not previous or previous.get("kill_switch") != "ARMED":
        return False
    try:
        at = parse_time(confirmation)
        return (ordinary_stop(report, now)
                and at - STOP_CONFIRM_TTL <= parse_time(previous["assessment_at"]) < at
                and at <= report["heartbeat_at"] <= report["observed_at"] <= now <= at + STOP_CONFIRM_TTL)
    except (ValueError, KeyError, TypeError, OverflowError):
        return False


def _last_control(robot, control_events, previous, report):
    observed = report.get("observed_at")
    if not observed:
        return None
    lower = previous.get("observed_at") if previous else None
    matching = []
    for row in control_events:
        if row.get("robot") != robot.lower().replace("_", "-") or row.get("phase") != "finished":
            continue
        at = parse_time(row["utc"])
        if (not lower or parse_time(lower) < at) and at <= observed:
            matching.append((at, row["result"]))
    return max(matching, default=(None, None))[1]


def assess_report(robot, report, now, previous=None, control_events=(), stop_confirmation=None):
    if report.get("reason") != "LOCAL_REPORT":
        return assessment(robot, "SOURCE", report.get("reason", "SOURCE_UNAVAILABLE"),
                          report, now)
    last = report.get("events", ())[-1:]
    latest = last[0] if last else None
    pulse = heartbeat_health(report, now)
    control = _last_control(robot, control_events, previous, report)
    if confirmed_halted(report, now):
        # A protective fault always takes priority over an operator event.
        if latest["result"] == "FAULT":
            return assessment(robot, "HALTED_UNEXPECTED", latest["code"], report, now, alert_after=1)
        # A protective HALT can be followed by ordinary halted cycles before polling.
        # Only use evidence newer than the last observation, never replay old faults.
        lower = previous.get("observed_at") if previous else None
        if lower:
            since = parse_time(lower)
            for item in reversed(report["events"]):
                if (item["result"] == "FAULT" and item["code"].startswith("HALT_")
                        and since < item["at"] <= report["observed_at"]):
                    return assessment(robot, "HALTED_UNEXPECTED", item["code"], report, now, alert_after=1)
        if not control and matches_operator_stop(previous, report, now, stop_confirmation):
            return assessment(robot, "HALTED", "HALTED_NO_NEW_ENTRIES", report, now,
                              healthy=True) | {"operator_stop_at": stop_confirmation}
        # A successful START can fall entirely between two HALTED observations.
        was_armed = control == "verified_start" or previous and previous.get("kill_switch") == "ARMED"
        continuing = previous and previous.get("kind") == "HALTED_UNEXPECTED"
        expected = control in ("verified_pause", "verified_reset_running_halted")
        if (was_armed or continuing) and not expected:
            code = previous["code"] if continuing else "UNEXPECTED_HALTED"
            return assessment(robot, "HALTED_UNEXPECTED", code, report, now, alert_after=1)
        return assessment(robot, "HALTED", "HALTED_NO_NEW_ENTRIES", report, now, healthy=True)
    # A fresh observation of a stopped task can contain a legitimately old cycle.
    if (report.get("task_state") == "READY" and report.get("kill_switch") == "HALTED"
            and report.get("status") not in ("STALE", "FAULT")
            and not (latest and latest["result"] == "FAULT")
            and report.get("last_error_code") == "NONE"
            and (control in ("verified_reset_ready_halted", "verified_stop")
                 or not control and previous and previous.get("kind") == "STOPPED")):
        return assessment(robot, "STOPPED", "OPERATOR_HALTED", report, now, healthy=True)
    if (report.get("status") != "STALE" and report.get("task_state") == "READY"
            and report.get("kill_switch") == "ARMED"):
        return assessment(robot, "TASK", "TASK_READY", report, now, alert_after=1)
    if report.get("status") == "FAULT" or latest and latest["result"] == "FAULT":
        code = report.get("last_error_code")
        if code in (None, "NONE", "UNKNOWN") and latest:
            code = latest["code"]
        return assessment(robot, "FAULT", code or report.get("status_reason", "FAULT"),
                          report, now, alert_after=2)
    if report.get("status") == "STALE" or pulse == "STALE":
        return assessment(robot, "HEARTBEAT", "STALE_LOCAL_REPORT",
                          report, now)
    if report.get("task_state") != "RUNNING" and report.get("kill_switch") == "ARMED":
        return assessment(robot, "TASK", "TASK_" + report.get("task_state", "UNKNOWN"),
                          report, now, alert_after=1)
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
            elif active.get("kind") == "FAULT":
                events.append({"event_id": "recovery-observed:" + active["incident_id"],
                               "type": "RECOVERY_OBSERVED", "robot": robot,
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
            if active.get("alerted"):
                events.append({"event_id": "superseded:" + active["incident_id"],
                               "type": "SUPERSEDED", "robot": robot,
                               "incident_id": active["incident_id"], "kind": active["kind"],
                               "code": active["code"], "at": utc_text(now), "evidence": current})
        incident_id = _incident_id(robot, current["kind"], current["code"], utc_text(now))
        incident = {"incident_id": incident_id, "robot": robot, "kind": current["kind"],
                    "code": current["code"], "first_seen": utc_text(now), "last_seen": utc_text(now),
                    "window_start": (previous.get("assessment") or {}).get("assessment_at"),
                    "count": 0, "active": True, "alerted": False, "agent_requested": False,
                    "closed_at": None, "closed_reason": None, "evidence": current}
        state["incidents"][incident_id] = incident
    incident["count"] += 1
    incident["last_seen"] = utc_text(now)
    incident["evidence"] = current
    # Historical maintenance state is no longer an escalation exception.
    if incident.get("maintenance_pending"):
        incident["maintenance_pending"] = False
    if incident["count"] >= current["alert_after"] and not incident["alerted"]:
        incident["alerted"] = True
        events.append({"event_id": "alert:" + incident["incident_id"], "type": "ALERT",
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
            # process_assessment replaces this row on observation. An unavailable
            # export must not consume a one-shot confirmation or extend its TTL.
            row = state["robots"].get(robot, {})
            current = assess_report(robot, reports[robot], now, row.get("assessment"),
                                    control_events, row.get("operator_stop_at"))
            if current.get("operator_stop_at"):
                events.append({"event_id": "planned:" + robot + ":" + current["operator_stop_at"],
                               "type": "PLANNED_STOP", "robot": robot, "kind": current["kind"],
                               "code": current["code"], "at": utc_text(now), "evidence": current})
            events.extend(process_assessment(state, current, now))
    # Capture only assessments from this cycle. Missing or failed reports are
    # explicitly unknown; never substitute a stale previous assessment.
    fleet = {robot: (state["robots"][robot]["assessment"]
                     if not refresh_error and robot in reports else None)
             for robot in ROBOTS}
    for event in events:
        if event["type"] == "ALERT":
            event["fleet_context"] = fleet
            incident = state["incidents"][event["incident_id"]]
            event["first_seen"] = incident["first_seen"]
            event["window_start"] = incident.get("window_start")
    return events


_ROBOT_LABELS = {"V20_SHALLOW": "Shallow", "V20_OBV": "OBV", "V20_INSIDE": "Inside",
                 "CC_MONITOR": "Monitor"}
_EMAIL_CSS = """
body{margin:0;background:#f3f5f7;color:#17202a;font-family:Arial,Helvetica,sans-serif}
.container{max-width:640px;margin:0 auto;padding:12px}
.card{background:#ffffff;border:1px solid #d9dfe6;border-radius:8px;padding:12px;margin:10px 0}
h1{font-size:20px;line-height:1.25;margin:4px 0 10px}h2{font-size:16px;margin:0 0 8px}
p{margin:6px 0}.small{font-size:13px;color:#52606d}
.item{border-top:1px solid #89939d;padding:10px 0}.card{line-height:1.45;overflow-wrap:anywhere;word-wrap:break-word}
.brief{font-size:15px}.code{font-size:13px}
.code{font-family:Consolas,monospace;word-break:break-word}
.reason{font-family:Consolas,monospace;font-size:17px;font-weight:bold;word-break:break-word;margin:8px 0}
.badge{display:inline-block;padding:2px 6px;border-radius:4px;font-size:12px;font-weight:bold}
.good{background:#e7f6ec;color:#176b35}.warn{background:#fff4ce;color:#7a5300}
.bad{background:#fde8e8;color:#a61b1b}.muted{background:#eceff1;color:#455a64}
@media(prefers-color-scheme:dark){
body{background:#111418!important;color:#e6e9ed!important}.card{background:#1b2027!important;border-color:#38404a!important}
.small{color:#b0bac5!important}
.good{background:#123c28!important;color:#7ee2a5!important}.warn{background:#4a3a10!important;color:#ffd978!important}
.bad{background:#4b1f24!important;color:#ff9d9d!important}.muted{background:#2c333b!important;color:#c4ccd5!important}
}
@media(max-width:480px){.container{padding:6px}.card{padding:8px}h1{font-size:18px}}
"""


def _h(value):
    return escape("—" if value is None else str(value), quote=True)


def _badge(value, tone):
    return f'<span class="badge {tone}">{_h(value)}</span>'


def _detail(label, value):
    return f'<p><span class="small">{_h(label)}</span><br>{_h(value)}</p>'


def _email_page(title, content):
    return ("<!doctype html><html lang=\"ru\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<meta name=\"color-scheme\" content=\"light dark\">"
            "<meta name=\"supported-color-schemes\" content=\"light dark\">"
            f"<title>{_h(title)}</title><style>{_EMAIL_CSS}</style></head><body>"
            f"<div class=\"container\">{content}</div></body></html>")


def _closed_halted(event):
    return event["type"] == "RECOVERY" and event["evidence"].get("kill_switch") == "HALTED"


def _incident_title(event):
    if _closed_halted(event):
        return "ТРЕВОГА ЗАКРЫТА · HALTED · НОВЫЕ ВХОДЫ ЗАПРЕЩЕНЫ"
    return "ВОССТАНОВЛЕНИЕ" if event["type"] == "RECOVERY" else \
        "ИНЦИДЕНТ ЗАМЕНЁН" if event["type"] == "SUPERSEDED" else "АВАРИЯ"


def _assessment_tone(current, incident=None):
    if not current:
        return "muted"
    if (incident and incident.get("active") and incident.get("alerted")
            and incident.get("kind") == current.get("kind")
            and incident.get("code") == current.get("code")):
        return "bad"
    if current.get("healthy") is True:
        return "muted" if current.get("kind") in ("HALTED", "STOPPED") else "good"
    if current.get("kind") in ("UNKNOWN", "SOURCE") and not incident:
        return "muted"
    return "warn"


def _explanation(code):
    return {
        "WEEKEND_NO_NEW_ENTRIES": "Выходной, новых входов нет",
        "MOEX_CLOSED_PROTECTED_MONITOR": "Рынок закрыт, работает наблюдение",
        "WAIT_NEXT_M15_OPEN": "Ожидание следующей свечи M15",
        "NO_FROZEN_SIGNAL": "Нет сигнала для входа",
        "HALTED_NO_NEW_ENTRIES": "Новые входы запрещены",
        "OPERATOR_HALTED": "Остановлен оператором",
        "UNEXPECTED_HALTED": "Запрет входов без подтверждённой команды",
        "TASK_READY": "Задача остановлена при разрешённых входах",
        "STALE_LOCAL_REPORT": "Данные робота устарели",
        "READONLY_EXPORT_PASS": "Данные прочитаны",
        "SESSION_ENTRY_LIMIT_REACHED": "Достигнут лимит входов на сессию",
        "BROKER_FLAT_NO_ACTIVE_STOP": "По локальной записи нет позиции и активного стопа",
        "BROKER_RECONCILED_PROTECTION_PASS": "Робот сообщил о проверке защиты",
        "LOCAL_EXPOSURE_DATA_MISSING": "Нет локальных данных о позиции и защите",
        "HALT_RISK": "Защитная остановка по риску",
        "LOCAL_HEALTH_GATES_PASS": "Локальные проверки пройдены",
        "READONLY_EXPORT_UNAVAILABLE": "Источник данных недоступен",
    }.get(code, "Код наблюдения")


def _investigation(event):
    ev = event.get("evidence") or {}
    context = event.get("diagnosis") or {}
    lines = [
        f"Разбери инцидент {event['incident_id']} у {event['robot']}.",
        f"Первое обнаружение — {_msk(event.get('first_seen') or event['at'])}. "
        f"Тревога — {_msk(event['at'])}. Точный момент сбоя не установлен.",
        f"{event['kind']} / {event['code']}. {_explanation(event['code'])}.",
        f"Task и переключатель — {ev.get('task_state') or 'UNKNOWN'} / {ev.get('kill_switch') or 'UNKNOWN'}.",
        f"Наблюдение — {_msk(ev.get('observed_at'))}. Последний heartbeat — {_msk(ev.get('heartbeat_at'))}.",
        f"Цикл {ev.get('cycle') if ev.get('cycle') is not None else '—'}. "
        f"Последний код ошибки — {ev.get('last_error_code') or 'UNKNOWN'}.",
    ]
    recent = ev.get("events") or []
    if recent:
        last = recent[-1]
        lines.append(f"Последняя запись в снимке — {_msk(last.get('at'))}, "
                     f"{last.get('result')} / {last.get('code')}.")
    lines.extend(["", "Состояние роботов при том же опросе"])
    for robot in ROBOTS:
        row = (event.get("fleet_context") or {}).get(robot)
        detail = (f"{row.get('task_state') or 'UNKNOWN'} / {row.get('kill_switch') or 'UNKNOWN'}, "
                  f"{row.get('code') or 'UNKNOWN'}"
                  if row else "нет свежего снимка")
        lines.append(f"{_ROBOT_LABELS[robot]} — {detail}")
    lines.extend(["", *context.get("lines", ["Расширенная история недоступна."])])
    if not context.get("timeline") and recent:
        lines.extend(f"{_msk(item.get('at'))} · {item.get('code')}" for item in recent)
    lines.extend(["", "Причина не установлена. Проверь последовательность команд, циклов и выхода процесса. "
                  "Отдели подтверждённые факты от версий, перечисли недостающие данные и предложи "
                  "исправление с проверкой на копии. Состояние FINAM не подтверждено. "
                  "Только анализ, без управления роботами и установки."])
    return "\n".join(lines)


def _incident_html(event):
    title = _incident_title(event)
    tone = "warn" if _closed_halted(event) or event["type"] == "SUPERSEDED" else (
        "good" if event["type"] == "RECOVERY" else "bad")
    evidence = event.get("evidence") or {}
    robot = event["robot"]
    label = _ROBOT_LABELS.get(robot, robot)
    content = [
        f'<div class="card"><div class="small">Control Center · {_h(title)}</div>'
        f'<h1>{_h(label)}</h1>'
        f'<p>{_badge(event["kind"], tone)}</p><div class="reason">{_h(event["code"])}</div></div>',
        '<div class="card"><h2>Диагностика</h2>',
        _detail("Время события", _msk(event["at"])),
        _detail("Номер инцидента", event["incident_id"]),
        _detail("Проверка", _msk(evidence.get("observed_at"))),
        _detail("Последняя активность", _msk(evidence.get("heartbeat_at"))),
        _detail("Задача", evidence.get("task_state")),
        _detail("Переключатель", evidence.get("kill_switch")),
        _detail("Цикл", evidence.get("cycle")),
        _detail("Последний код", evidence.get("last_error_code")),
    ]
    for key, label_text in (("positions_local", "Позиции по локальным данным"),
                            ("stops_local", "Стопы по локальным данным"),
                            ("unresolved_local", "Неурегулированные операции по локальным данным")):
        if key in evidence:
            content.append(_detail(label_text, evidence.get(key)))
    content.append("</div>")
    diagnostics = list(evidence.get("events") or ())[-5:]
    if diagnostics:
        content.append('<div class="card"><h2>Последние события цикла</h2>')
        for item in diagnostics:
            content.append(f'<div class="item">{_h(_msk(item.get("at")))}<br>'
                           f'Цикл {_h(item.get("cycle"))} · {_h(item.get("result"))}<br>'
                           f'<span class="code">{_h(item.get("code"))}</span></div>')
        content.append("</div>")
    if event["type"] == "ALERT":
        content.append('<div class="card"><h2>Задание для профильного чата</h2>'
                       f'<div class="brief">{_h(_investigation(event)).replace(chr(10), "<br>")}</div></div>')
    content.append('<div class="card small">Локальное наблюдение V20/CC, не подтверждение FINAM FLAT, '
                   "заявок или SLTP.<br>Автоматических торговых действий, ARM/HALT, Merge и установки не выполнялось.</div>")
    return _email_page(f"{title} · {label}", "".join(content))


def incident_mail(event):
    robot = event["robot"]
    title = _incident_title(event)
    evidence = event["evidence"]
    lines = [f"{title}: {robot} / {event['kind']} / {event['code']}", "",
             f"Время события: {_msk(event['at'])}",
             f"Инцидент: {event['incident_id']}",
             f"observed_at: {_msk(evidence.get('observed_at'))}",
             f"heartbeat_at: {_msk(evidence.get('heartbeat_at'))}",
             f"Task: {evidence.get('task_state')} · kill switch: {evidence.get('kill_switch')}",
             f"Цикл: {evidence.get('cycle')} · последний код: {evidence.get('last_error_code')}", "",
             "Это локальное наблюдение V20/CC, не подтверждение FINAM FLAT, заявок или SLTP.",
             "Автоматических торговых действий, ARM/HALT, Merge и установки не выполнялось."]
    if event["type"] == "ALERT":
        lines.extend(["", "Задание для профильного чата", _investigation(event)])
    label = {"RECOVERY": "CC RECOVERY", "SUPERSEDED": "CC INCIDENT"}.get(event["type"], "CC ALERT")
    if _closed_halted(event):
        label = "CC HALTED"
    return f"{label} {robot} {event['code']}", "\n".join(lines) + "\n"


def _daily_slot(now):
    local = now.astimezone(MSK)
    return local.date() if local.hour >= 18 else (local - timedelta(days=1)).date()


def daily_due(state, now):
    slot = _daily_slot(now).isoformat()
    if state["daily_enqueued_date"] == slot:
        return False
    if state["daily_enqueued_date"] is None:
        return now.astimezone(MSK).hour >= 18
    return state["daily_enqueued_date"] < slot


def daily_event_id(now):
    return "daily:" + _daily_slot(now).isoformat()


def _daily_html(state, recent, displayed, active, suppressed, now, date,
                notification_status):
    monitor = state["robots"].get(MONITOR, {}).get("assessment")
    monitor_id = state["robots"].get(MONITOR, {}).get("active_incident_id")
    monitor_incident = state["incidents"].get(monitor_id) if monitor_id else None
    monitor_tone = _assessment_tone(monitor, monitor_incident)
    content = [
        '<div class="card"><div class="small">Control Center · 18:00 МСК</div>'
        f'<h1>Ежедневный отчёт<br>{_h(date)}</h1>'
        f'<p class="small">Сформирован {_h(_msk(now))}</p>'
        f'<p>Активных инцидентов <b>{len(active)}</b> · Событий за 24 ч <b>{len(recent)}</b></p>'
        f'<p>Пропущено из-за отключения почты или полной очереди <b>{suppressed}</b></p>'
        '<p class="small">С 00:00 до 07:00 МСК опросов нет. За этот период возможны пропуски.</p></div>',
        '<div class="card"><h2>Мониторинг</h2>',
    ]
    if monitor:
        content.append(f'<p>{_badge(monitor["kind"], monitor_tone)} {_h(_explanation(monitor["code"]))}</p>'
                       f'<p class="small code">{_h(monitor["code"])}</p>')
    else:
        content.append('<p>Нет данных</p>')
    content.append('</div><h2>Состояние роботов</h2>')
    for robot in ROBOTS:
        item = state["robots"].get(robot, {})
        current = item.get("assessment")
        content.append(f'<div class="card robot"><h2>{_h(_ROBOT_LABELS[robot])}</h2>')
        if not current:
            content.append('<p>Нет данных</p></div>')
            continue
        tone = _assessment_tone(current, state["incidents"].get(item.get("active_incident_id")))
        content.append(f'<p>{_badge(current["kind"], tone)} {_h(_explanation(current["code"]))}</p>'
                       f'<p class="small code">{_h(current["code"])}</p>'
                       f'<p>Задача и переключатель · {_h(current.get("task_state"))} / {_h(current.get("kill_switch"))}</p>'
                       f'<p>Цикл {_h(current.get("cycle"))}</p>'
                       f'<p class="small">Проверка · {_h(_msk(current.get("observed_at")))}</p>'
                       f'<p class="small">Последняя активность · {_h(_msk(current.get("heartbeat_at")))}</p></div>')
    content.append('<div class="card"><h2>Активные инциденты</h2>')
    if not active:
        content.append(f'<p>{_badge("НЕТ АКТИВНЫХ ИНЦИДЕНТОВ", "good")}</p>')
    for incident in active:
        tone = "bad" if incident.get("alerted") else "warn"
        content.append(f'<div class="item"><b>{_h(_ROBOT_LABELS.get(incident["robot"], incident["robot"]))}</b> '
                       f'{_badge(incident["kind"], tone)}<p class="code">{_h(incident["code"])}</p>'
                       f'<p>Наблюдений {_h(incident.get("count"))} · {_h(_msk(incident.get("last_seen")))}</p></div>')
    content.append('</div><div class="card"><h2>События за 24 часа</h2>')
    if not displayed:
        content.append('<p class="small">Нет зарегистрированных событий.</p>')
    if len(displayed) < len(recent):
        content.append(f'<p class="small">Показаны последние {len(displayed)} из {len(recent)}.</p>')
    for event in displayed:
        label = _ROBOT_LABELS.get(event["robot"], event["robot"])
        status = event.get("notification_status")
        note = {"OUTBOX_FULL": " · очередь заполнена", "DISABLED": " · почта отключена"}.get(status, "")
        kind = {"ALERT": "Тревога", "RECOVERY": "Восстановление", "SUPERSEDED": "Смена инцидента",
                "PLANNED_STOP": "Плановая остановка", "DAILY": "Сводка"}.get(event["type"], event["type"])
        content.append(f'<div class="item">{_h(_msk(event["at"]))}<br><b>{_h(label)}</b> · {_h(kind)}{note}'
                       f'<br><span class="code">{_h(event["code"])}</span></div>')
    content.append('</div><div class="card small">Позиции, заявки, SLTP и финансовый результат отчётом не подтверждаются.'
                   '<br>Автоматических торговых действий, ARM/HALT, Merge и установки не выполнялось.</div>')
    return _email_page(f"Control Center · Daily {date}", "".join(content))


def daily_event(state, history, now, *, notification_status=None, agent_status=None, include_html=False):
    date = _daily_slot(now).isoformat()
    state["daily_enqueued_date"] = date
    state["daily_delivery"] = None
    cutoff = now - timedelta(hours=24)
    # Older callers may still pass agent_status. Do not expose it or count retired jobs.
    recent = [event for event in history
              if event["type"] != "RECOVERY_OBSERVED" and not event["type"].startswith("AGENT_")
              and parse_time(event["at"]) >= cutoff]
    active = [incident for incident in state["incidents"].values() if incident.get("active")]
    suppressed = (sum(event.get("notification_status") in ("DISABLED", "OUTBOX_FULL") for event in recent)
                  + int(notification_status in ("DISABLED", "OUTBOX_FULL")))
    displayed = recent[-MAX_DAILY_EVENTS:]
    monitor = state["robots"].get(MONITOR, {}).get("assessment")
    monitor_text = f"{monitor['kind']} / {monitor['code']}" if monitor else "НЕТ ДАННЫХ"
    lines = [f"Control Center — ежедневный отчёт за {date} (18:00 МСК)", "",
             f"Сформирован {_msk(now)} · событий за 24 ч: {len(recent)} · активных инцидентов: {len(active)}",
             f"Пропущено из-за отключения почты или полной очереди: {suppressed}",
             "00:00–07:00 МСК — мониторинг отключён; непрерывное покрытие за 24 ч не подтверждается.",
             f"Мониторинг: {monitor_text}", ""]
    for robot in ROBOTS:
        current = state["robots"].get(robot, {}).get("assessment")
        if not current:
            lines.append(f"{robot}: НЕТ ДАННЫХ")
            continue
        lines.extend([f"{_ROBOT_LABELS[robot]}: {current['kind']} / {current['code']} · {_explanation(current['code'])}",
                      f"  observed_at={_msk(current.get('observed_at'))} heartbeat_at={_msk(current.get('heartbeat_at'))}",
                      f"  Task={current.get('task_state')} switch={current.get('kill_switch')} cycle={current.get('cycle')}"])
    lines.extend(["", "Активные инциденты:"])
    if not active:
        lines.append("  нет")
    for incident in active:
        lines.append(f"  {_msk(incident['last_seen'])} {incident['robot']} {incident['kind']} "
                     f"{incident['code']} count={incident['count']}")
    lines.extend(["", "События за 24 часа:"])
    if not recent:
        lines.append("  нет")
    if len(displayed) < len(recent):
        lines.append(f"  Показаны последние {len(displayed)} из {len(recent)}; полная история сохранена в JSONL.")
    for event in displayed:
        suffix = " email=" + event["notification_status"] if event.get("notification_status") in ("DISABLED", "OUTBOX_FULL") else ""
        lines.append(f"  {_msk(event['at'])} {event['type']} {event['robot']} {event['kind']} {event['code']}{suffix}")
    lines.extend(["", "Позиции, заявки, SLTP и финансовый результат этим отчётом не подтверждаются.",
                  "Автоматических торговых действий, ARM/HALT, Merge и установки не выполнялось."])
    result = {"event_id": daily_event_id(now), "type": "DAILY", "robot": MONITOR,
              "incident_id": None, "kind": "DAILY", "code": "DAILY_18_MSK",
              "at": utc_text(now), "subject": f"CC Daily {date}",
              "body": "\n".join(lines) + "\n", "notification_status": notification_status}
    if include_html:
        result["body_html"] = _daily_html(state, recent, displayed, active, suppressed, now, date,
                                         notification_status)
    return result


def notification(event, now):
    if event["type"] == "DAILY":
        subject, body = event["subject"], event["body"]
        body_html = event.get("body_html")
    else:
        subject, body = incident_mail(event)
        body_html = _incident_html(event)
    safe_id = event["event_id"].replace(":", "-")
    result = {"schema_id": OUTBOX_SCHEMA, "event_id": event["event_id"], "type": event["type"],
              "subject": subject, "body": body, "queued_at": utc_text(now), "attempts": 0,
              "message_id": safe_id + "@control-center.local"}
    if body_html is not None:
        result["body_html"] = body_html
    return result


def plan_notifications(root, events, *, enabled=True, reserved=()):
    root = Path(root)
    occupied = set(root.glob("*.json")) | set(reserved)
    planned, suppressed = [], []
    for event in events:
        if event["type"] not in ("ALERT", "RECOVERY", "DAILY", "SUPERSEDED"):
            continue
        path = root / (sha256(event["event_id"].encode("ascii")).hexdigest() + ".json")
        if not enabled:
            event["notification_status"] = "DISABLED"
            suppressed.append(event["event_id"])
        elif path in occupied:
            event["notification_status"] = "QUEUED"
        elif len(occupied) >= MAX_OUTBOX_FILES:
            event["notification_status"] = "OUTBOX_FULL"
            suppressed.append(event["event_id"])
        else:
            event["notification_status"] = "QUEUED"
            occupied.add(path)
            planned.append((path, event))
    return planned, suppressed


def commit_notification_plan(planned, now):
    for path, event in planned:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            atomic_json(path, notification(event, now))


def enqueue_notifications(root, events, now):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    planned, suppressed = plan_notifications(root, events)
    commit_notification_plan(planned, now)
    return suppressed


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
                    and row.get("result") in ("verified_pause", "verified_stop", "verified_start",
                                              "verified_reset_ready_halted", "verified_reset_running_halted")
                    and row.get("robot") in ("v20-shallow", "v20-obv", "v20-inside")):
                parse_time(row["utc"])
                result.append(row)
        except (ValueError, UnicodeError, AttributeError, KeyError, TypeError):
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
    if document.get("body_html") is not None:
        message.add_alternative(document["body_html"], subtype="html", charset="utf-8")
    factory = smtp_factory
    if factory is None:
        factory = smtplib.SMTP_SSL if policy["security"] == "ssl" else smtplib.SMTP
    stage = "connect"
    client = None
    try:
        context = ssl.create_default_context()
        if policy["security"] == "ssl":
            client = factory(policy["host"], policy["port"], timeout=timeout, context=context)
        else:
            client = factory(policy["host"], policy["port"], timeout=timeout)
        stage = "starttls"
        if policy["security"] == "starttls":
            client.starttls(context=context)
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
            code, text = client.data(message.as_string())
            if not 200 <= code < 300:
                return "RETRY" if 400 <= code < 500 else "FAILED"
        except smtplib.SMTPDataError as error:
            return "RETRY" if 400 <= error.smtp_code < 500 else "FAILED"
        except Exception:
            return "UNKNOWN"
        return "SENT"
    except smtplib.SMTPResponseException as error:
        return "FAILED" if error.smtp_code >= 500 else "RETRY"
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


def _delivery_existing(root, path, event_id):
    found = []
    for folder in ("sent", "unknown", "failed"):
        destination = root.parent / folder / path.name
        if destination.exists():
            document = read_json(destination, 131072)
            if document.get("event_id") != event_id:
                raise ValueError("MONITOR_DELIVERY_RECORD_CONFLICT")
            found.append(folder)
    if len(found) > 1:
        raise ValueError("MONITOR_DELIVERY_STATE_CONFLICT")
    return found[0] if found else None


def process_outbox(root, policy, *, smtp_factory=None, limit=4):
    root = Path(root)
    sent, retry, unknown, failed, disabled = [], [], [], [], []
    priority = {"DAILY": 0, "ALERT": 1, "RECOVERY": 2, "SUPERSEDED": 3}
    documents = []
    for path in root.glob("*.json"):
        document = read_json(path, 131072)
        documents.append((priority.get(document["type"], 4), document["queued_at"], document["event_id"], path))
    for _, _, _, path in sorted(documents)[:limit]:
        document = read_json(path, 131072)
        existing = _delivery_existing(root, path, document["event_id"])
        if existing is not None:
            {"sent": sent, "unknown": unknown, "failed": failed}[existing].append(document["event_id"])
            path.unlink()
            continue
        if document.get("delivery_stage") == "SENDING":
            destination = root.parent / "unknown" / path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                raise ValueError("MONITOR_DELIVERY_RECORD_EXISTS")
            os.replace(path, destination)
            unknown.append(document["event_id"])
            continue
        document["delivery_stage"] = "SENDING"
        atomic_json(path, document)
        result = smtp_deliver(policy, document, smtp_factory=smtp_factory)
        document["delivery_stage"] = result
        if result == "DISABLED":
            atomic_json(path, document)
        if result == "RETRY":
            document["attempts"] += 1
            if document["attempts"] >= 10:
                result = "FAILED"
                document["delivery_stage"] = result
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
                existing_document = read_json(destination, 131072)
                if existing_document.get("event_id") != document["event_id"]:
                    raise ValueError("MONITOR_DELIVERY_RECORD_CONFLICT")
            else:
                os.replace(path, destination)
        for collection, match in ((sent, "SENT"), (retry, "RETRY"), (unknown, "UNKNOWN"),
                                  (failed, "FAILED"), (disabled, "DISABLED")):
            if result == match:
                collection.append(document["event_id"])
    return {"sent": sent, "retry": retry, "unknown": unknown, "failed": failed, "disabled": disabled}


def merge_delivery(left, right):
    if left is None:
        return right
    return {key: left.get(key, []) + right.get(key, []) for key in ("sent", "retry", "unknown", "failed", "disabled")}


def agent_request(event):
    return {"schema_id": AGENT_SCHEMA, "status": "QUEUED", "request_id": event["incident_id"],
            "created_at": event["at"], "robot": event["robot"], "kind": event["kind"],
            "code": event["code"], "evidence": event["evidence"],
            "fleet_context": event.get("fleet_context", {robot: None for robot in ROBOTS}),
            "cancelled_at": None}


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
    def cancel(value, cancelled_at):
        value["status"] = "CANCELLED"
        value["cancelled_at"] = cancelled_at
        value["failure"] = "CANCELLED_BY_RECOVERY"
        value.setdefault("finished_at", cancelled_at)
        if "pr_verified" in value:
            value["pr_verified"] = False
        atomic_json(Path(root) / (incident_id + ".json"), value)

    with file_gate(Path(root).parent / "agent.lock") as worker_acquired:
        with cancel_gate(root) as acquired:
            if not acquired:
                raise ValueError("MONITOR_REQUEST_LOCK_BUSY")
            path = Path(root) / (incident_id + ".json")
            pending = Path(root) / "cancel-pending" / (incident_id + ".json")
            if not path.exists():
                if pending.exists():
                    pending.unlink()
                return "BUSY" if not worker_acquired else "ABSENT"
            value = read_json(path, 131072)
            if worker_acquired:
                if value.get("status") in ("QUEUED", "COMPLETED"):
                    cancelled_at = (read_json(pending, 131072)["cancel_requested_at"]
                                    if pending.exists() else datetime.now(timezone.utc).isoformat())
                    cancel(value, cancelled_at)
                if pending.exists() and value.get("status") != "RUNNING":
                    pending.unlink()
                return value.get("status")
            cancelled_at = datetime.now(timezone.utc).isoformat()
            pending.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(pending, {"schema_id": "cc.v20.cancel-request.v1", "request_id": incident_id,
                                  "status": "CANCEL_REQUESTED", "cancel_requested_at": cancelled_at})
            if value.get("status") in ("QUEUED", "COMPLETED"):
                cancel(value, cancelled_at)
            elif value.get("status") not in ("RUNNING", "CANCELLED"):
                pending.unlink()
            return "BUSY"


def prune_history(root, keep=35):
    files = sorted(Path(root).glob("monitor-*.jsonl"))
    for path in files[:-keep]:
        path.unlink()

