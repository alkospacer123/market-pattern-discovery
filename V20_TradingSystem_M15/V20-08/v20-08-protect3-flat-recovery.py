"""Recover ONLY the closed Inside Protect3 incident after fresh FLAT proof.

The historical one-time recovery scripts remain unchanged. This candidate never
creates/cancels orders, changes the strategy/runtime, or ARM. ``verify`` is
read-only. ``recover`` requires separate owner authorization, stops the Inside
worker, proves no writer, creates the standard backup and replaces exactly the
known durable marker with JSON null in one transaction. No other state changes
are accepted. The worker is started once, still HALTED, for postflight only.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time

ROOT = Path(r"C:\V20Lab")
HOST = "URIU-PC"
ROBOT = "v20-inside"
STRATEGY = "INSIDE_DAY_RELEASE"
SCHEMA = "v20.h1_state_store.real_intents.v1"
MODE = "V20_PRETRADE_UNAUTHORIZED"
ENTRY_MODE = "PRETRADE_NOT_AUTHORIZED"
MARKER = "PROTECT3_UNPROTECTED_OR_UNKNOWN"
EXPECTED_SOURCE = "dd55f201b3e9a92ce5fa3f927289f5a5ef89366d"
UNSETTLED = {"INTENT_PERSISTED", "SUBMITTED", "UNCERTAIN"}
RUNTIME_BLOBS = {
    "finam_live.py": "bbfe328ad4022efba9ce1a95a8b8b5dfcbcbded5",
    "finam_execution.py": "40ebb639cb012700e5d347ceb74fb6e2404c9607",
    "r070_linked_sltp.py": "4cffa8bb8dae684bb89e3f296fad24dc03042fdb",
}
LAUNCHER_BLOB = "1f5394203aab6c7c23f7dac95dc1ede99c871f25"
OPERATOR_BLOB = "83cc20df33abadf0895bb42bf9508de8ab45c08e"
CLEANUPS = {"STOP_EXECUTED_FINAM_FLAT", "BROKER_FLAT_NO_ACTIVE_STOP",
            "PREPOST_ABORT_NO_FINAM_ORDER"}


class RecoveryBlocked(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise RecoveryBlocked("V20_PROTECT3_FLAT_RECOVERY_" + reason)


def paths(root):
    root = Path(root)
    instance = root / "robots" / "inside"
    runtime = root / "pretrade-08" / "live-runtime-08" / "V20_TradingSystem_M15" / "v20_runtime"
    stage = root / "pretrade-08" / "live-08"
    return {
        "db": instance / "state" / "v20-real-intents.sqlite3",
        "log": instance / "logs" / "live-m15.jsonl",
        "switch": instance / "safety" / "stage8-trading-kill-switch.json",
        "lock": instance / "v20-instance.lock",
        "prepared": stage / "LIVE_PREPARED.json",
        "launcher": stage / "v20-08-live-launch.ps1",
        "operator": stage / "v20-08-live-operator.ps1",
        "runtime": runtime,
    }


def command(runner, args, *, timeout=30):
    try:
        result = runner(list(args), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RecoveryBlocked("V20_PROTECT3_FLAT_RECOVERY_COMMAND_UNAVAILABLE") from exc
    require(result.returncode == 0, "COMMAND_FAILED")
    return result.stdout or ""


def installed_identity(root, runner):
    p = paths(root)
    files = [(p["runtime"] / name, blob) for name, blob in RUNTIME_BLOBS.items()]
    files.extend(((p["launcher"], LAUNCHER_BLOB), (p["operator"], OPERATOR_BLOB)))
    for path, blob in files:
        require(path.is_file() and not path.is_symlink(), "INSTALLED_PATH_INVALID")
        actual = command(runner, ["git.exe", "hash-object", "--no-filters", "--", str(path)],
                         timeout=15).strip().lower()
        require(actual == blob, "INSTALLED_IDENTITY_MISMATCH")
    for key in ("db", "log", "switch", "lock", "prepared"):
        path = p[key]
        require(path.is_file() and not path.is_symlink(), "REQUIRED_PATH_INVALID")


def prepared_scope(root):
    path = paths(root)["prepared"]
    value = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(value, dict) and value.get("schema") == "v20.08.4.live_prepared.v1"
            and value.get("source_commit") == EXPECTED_SOURCE
            and value.get("status") == "PASS_3_OF_3_OFFLINE_PREPARED", "PREPARED_SOURCE_INVALID")
    rows = [row for row in value.get("robots", []) if row.get("robot") == ROBOT]
    require(len(rows) == 1 and re.fullmatch(r"[0-9a-f]{64}", rows[0].get("account_sha256", "")),
            "ACCOUNT_SCOPE_INVALID")
    return rows[0]["account_sha256"]


def switch_halted(root):
    path = paths(root)["switch"]
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(value, dict) and value.get("state") == "HALTED", "SWITCH_NOT_HALTED")


def task_state(runner):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                             "(Get-ScheduledTask -TaskName 'v20-inside' -TaskPath '\\').State"])
    return output.strip()


def launcher_verify(root, runner):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "Bypass", "-File", str(paths(root)["launcher"]),
                             "-mode", "verify", "-robot", ROBOT])
    require("v20_08_4_v20-inside=PASS_VERIFY_NO_FINAM" in output, "LAUNCHER_VERIFY_FAILED")


def broker_flat(root, runner):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "Bypass", "-File", str(paths(root)["launcher"]),
                             "-mode", "readonly", "-robot", ROBOT], timeout=90)
    lines = set(output.splitlines())
    for exact in ("v20_08_4_readonly=v20-inside ACCOUNT_BOUND",
                  "v20_08_4_positions=0", "v20_08_4_active_orders=0",
                  "v20_08_4_order_posts=zero"):
        require(exact in lines, "FINAM_NOT_FLAT_OR_ZERO_ACTIVE")
    print("v20_protect3_flat_recovery_finam=PASS_GET_ONLY_FLAT_ZERO_ACTIVE", flush=True)


def fresh_halted_cycle(root, now):
    rows = []
    for line in paths(root)["log"].read_text(encoding="utf-8-sig").splitlines()[-12:]:
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if value.get("robot") == ROBOT:
            rows.append(value)
    require(bool(rows), "WORKER_CYCLE_MISSING")
    latest = rows[-1]
    require(latest.get("state") == "HALTED_NO_NEW_ENTRIES", "WORKER_CYCLE_NOT_HALTED")
    moment = datetime.fromisoformat(latest["utc"])
    age = now - moment.astimezone(timezone.utc)
    require(timedelta(seconds=-5) <= age <= timedelta(seconds=60), "WORKER_CYCLE_STALE")
    return moment


def history_digest(conn):
    import hashlib
    payload = {
        "state": {key: json.loads(value) for key, value in conn.execute(
            "SELECT key,value FROM state ORDER BY key") if key != "execution_halt"},
        "intents": conn.execute(
            "SELECT idempotency_key,payload,status,broker_order_id,updated_at FROM intents ORDER BY idempotency_key").fetchall(),
        "fills": conn.execute("SELECT * FROM fills ORDER BY fill_id").fetchall(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def inspect_state(conn, prepared_hash, expected_marker):
    require(conn.execute("PRAGMA integrity_check").fetchone() == ("ok",), "DATABASE_INTEGRITY_INVALID")
    state = {key: json.loads(value) for key, value in conn.execute("SELECT key,value FROM state")}
    identity = state.get("database_identity")
    require(identity == {"schema_id": SCHEMA, "robot_id": ROBOT, "strategy": STRATEGY,
                         "account_sha256": prepared_hash, "mode": MODE}, "IDENTITY_OR_SCOPE_INVALID")
    require(state.get("execution_halt") == expected_marker, "DURABLE_HALT_NOT_EXPECTED")
    require(state.get("risk_reservations") in ({}, None), "RISK_RESERVATIONS_NOT_RELEASED")
    rows = conn.execute(
        "SELECT idempotency_key,payload,status,broker_order_id FROM intents ORDER BY idempotency_key").fetchall()
    require(bool(rows), "INTENTS_MISSING")
    entries = {}
    for key, raw, status, broker_id in rows:
        require(isinstance(key, str) and key and status not in UNSETTLED, "UNSETTLED_INTENT")
        payload = json.loads(raw)
        require(isinstance(payload, dict) and payload.get("kind") in
                {"ENTRY", "STOP", "FROZEN_EXIT", "STOP_CANCEL"}, "INTENT_KIND_INVALID")
        if payload["kind"] == "ENTRY":
            require(payload.get("account_sha256") == prepared_hash
                    and payload.get("robot_id") == ROBOT and payload.get("mode") == ENTRY_MODE
                    and status in {"RECONCILED", "CANCELLED"}, "ENTRY_STATE_INVALID")
            marker = state.get("flat_cleanup:" + key)
            require(isinstance(marker, dict) and marker.get("account_sha256") == prepared_hash
                    and marker.get("status") in CLEANUPS, "ENTRY_CLEANUP_MISSING")
            if status == "RECONCILED":
                require(isinstance(broker_id, str) and bool(broker_id)
                        and marker["status"] != "PREPOST_ABORT_NO_FINAM_ORDER", "ENTRY_BROKER_PROOF_INVALID")
            else:
                require(broker_id is None and marker["status"] == "PREPOST_ABORT_NO_FINAM_ORDER",
                        "CANCELLED_ENTRY_NOT_NEVER_POSTED")
            entries[key] = payload
    for key, raw, status, broker_id in rows:
        payload = json.loads(raw)
        if payload["kind"] == "ENTRY":
            continue
        suffix = {"STOP": ":stop", "FROZEN_EXIT": ":frozen-exit",
                  "STOP_CANCEL": ":cancel-after-flat"}[payload["kind"]]
        require(key.endswith(suffix), "CHILD_KEY_INVALID")
        entry_key = key[:-len(suffix)]
        require(entry_key in entries and payload.get("entry_key") == entry_key
                and payload.get("account_sha256") == prepared_hash, "CHILD_ENTRY_OR_SCOPE_INVALID")
    for key, value in state.items():
        if not key.startswith("r070_protect3:"):
            continue
        entry_key = key.split(":", 1)[1]
        require(entry_key in entries and isinstance(value, dict)
                and value.get("entry_key") == entry_key
                and value.get("account_sha256") == prepared_hash
                and value.get("symbol") == entries[entry_key].get("finam_symbol"), "R070_HISTORY_INVALID")
    for (raw,) in conn.execute("SELECT payload FROM fills"):
        fill = json.loads(raw)
        require(fill.get("account_sha256") == prepared_hash
                and fill.get("entry_key") in entries, "FILL_SCOPE_INVALID")
    return history_digest(conn)


def verify_database(path, prepared_hash, expected_marker=MARKER):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        return inspect_state(conn, prepared_hash, expected_marker)


def recover_database(path, prepared_hash, expected_history):
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=12)) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            before = inspect_state(conn, prepared_hash, MARKER)
            require(before == expected_history, "HISTORY_CHANGED_BEFORE_WRITE")
            changed = conn.execute("UPDATE state SET value=? WHERE key='execution_halt' AND value=?",
                                   (json.dumps(None), json.dumps(MARKER)))
            require(changed.rowcount == 1, "MARKER_CHANGED_DURING_RECOVERY")
            require(inspect_state(conn, prepared_hash, None) == before, "HISTORY_CHANGED_BY_RECOVERY")
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
    require(verify_database(path, prepared_hash, None) == expected_history,
            "READBACK_HISTORY_MISMATCH")


def no_worker_process(runner, *, robot=ROBOT, python_path=None):
    require(re.fullmatch(r"[a-z0-9-]+", robot) is not None, "PROCESS_SCOPE_INVALID")
    expected = python_path or str(ROOT / ".venv-raw" / "scripts" / "python.exe")
    expected = expected.replace("'", "''")
    # Executable identity excludes the querying PowerShell itself. CommandLine
    # matching alone would see the query text and could report a false worker.
    script = ("$expected='" + expected + "';$rows=@(Get-CimInstance Win32_Process|Where-Object {"
              "$_.ExecutablePath -and $_.ExecutablePath -ieq $expected"
              " -and $_.CommandLine -and $_.CommandLine.Contains('V20_TradingSystem_M15.v20_runtime.finam_live')"
              " -and $_.CommandLine -match '(?i)(?:^|\\s)-m(?:\\s|$)'"
              " -and $_.CommandLine -match '(?i)--robot(?:=|\\s+)" + robot + "(?:\\s|$)'"
              "});$rows.Count")
    require(command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]).strip() == "0",
            "WORKER_PROCESS_STILL_ACTIVE")


def stop_worker(root, runner):
    command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                     "Stop-ScheduledTask -TaskName 'v20-inside' -TaskPath '\\'"])
    for _ in range(15):
        if task_state(runner) == "Ready":
            no_worker_process(runner)
            return
        time.sleep(1)
    raise RecoveryBlocked("V20_PROTECT3_FLAT_RECOVERY_WORKER_NOT_QUIESCENT")


def standard_backup(root, runner):
    output = command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-ExecutionPolicy", "Bypass", "-File", str(paths(root)["operator"]),
                             "-mode", "backup", "-robot", "all"], timeout=90)
    require("v20_08_5_backup=PASS path=" in output, "BACKUP_FAILED")
    print(output.strip(), flush=True)


def start_worker(runner):
    command(runner, ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                     "Start-ScheduledTask -TaskName 'v20-inside' -TaskPath '\\'"])


def run(mode, *, root=ROOT, runner=subprocess.run, now=lambda: datetime.now(timezone.utc)):
    require(mode in {"verify", "recover"}, "MODE_INVALID")
    require(os.name == "nt" and os.environ.get("COMPUTERNAME", "").upper() == HOST,
            "WRONG_HOST")
    require(Path(root).name.casefold() == "v20lab" and Path(root).is_absolute(), "ROOT_INVALID")
    installed_identity(root, runner)
    scope = prepared_scope(root)
    switch_halted(root)
    launcher_verify(root, runner)
    require(task_state(runner) == "Running", "TASK_NOT_RUNNING")
    fresh_halted_cycle(root, now())
    broker_flat(root, runner)
    history = verify_database(paths(root)["db"], scope)
    if mode == "verify":
        print("v20_protect3_flat_recovery_verify=PASS_READONLY_NO_STATE_CHANGES", flush=True)
        return
    stop_initiated = False
    start_attempted = False
    try:
        stop_initiated = True
        stop_worker(root, runner)
        # The existing worker lock is held for its whole lifecycle. Acquire the
        # same lock only after Task/process proof and retain it through the write.
        from TradingSystemLab.stage8_robot.operations import InstanceLock
        with InstanceLock(paths(root)["lock"]):
            standard_backup(root, runner)
            broker_flat(root, runner)
            recover_database(paths(root)["db"], scope, history)
        start_attempted = True
        start_worker(runner)
        require(task_state(runner) == "Running", "TASK_NOT_RUNNING_AFTER_RECOVERY")
        switch_halted(root)
        launcher_verify(root, runner)
        started = now()
        for _ in range(45):
            latest = fresh_halted_cycle(root, now())
            if latest >= started - timedelta(seconds=5):
                break
            time.sleep(1)
        else:
            raise RecoveryBlocked("V20_PROTECT3_FLAT_RECOVERY_POSTFLIGHT_STALE")
        broker_flat(root, runner)
        require(verify_database(paths(root)["db"], scope, None) == history, "POSTFLIGHT_HISTORY_CHANGED")
        print("v20_protect3_flat_recovery=PASS_ONE_MARKER_ONLY_WORKER_RUNNING_HALTED_NO_ARM", flush=True)
    finally:
        # Stop can take effect before a later readiness proof fails. Restore
        # only from proved Ready/no-process state, never blindly or twice.
        if stop_initiated and not start_attempted and task_state(runner) == "Ready":
            no_worker_process(runner)
            start_attempted = True
            start_worker(runner)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("verify", "recover"), default="verify")
    args = parser.parse_args()
    try:
        run(args.mode)
    except RecoveryBlocked as exc:
        print(str(exc), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
