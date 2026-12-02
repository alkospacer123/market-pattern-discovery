"""Offline-only PG10.3.3 recovery candidate; never contacts FINAM or Tasks."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from contextlib import closing
from hashlib import sha1
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "V20-08" / "v20-08-protect3-flat-recovery.py"
SPEC = importlib.util.spec_from_file_location("v20_protect3_flat_recovery_candidate", SCRIPT)
recovery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recovery)


class FakeHost:
    def __init__(self, root, hashes):
        self.root = root
        self.hashes = hashes
        self.state = "Running"
        self.now = datetime(2026, 12, 2, 6, 0, tzinfo=timezone.utc)
        self.events = []
        self.stop_calls = self.start_calls = self.backup_calls = 0
        self.flat_positions = self.flat_active = self.processes = 0
        self.fail_stop = self.fail_backup = self.fail_start = False
        self.stop_partial_ready = False
        self.start_marker = None

    def result(self, stdout="", code=0):
        return SimpleNamespace(returncode=code, stdout=stdout)

    def marker(self):
        with closing(sqlite3.connect(recovery.paths(self.root)["db"])) as db:
            row = db.execute("SELECT value FROM state WHERE key='execution_halt'").fetchone()
            return json.loads(row[0])

    def __call__(self, args, **kwargs):
        if args[:3] == ["git.exe", "hash-object", "--no-filters"]:
            return self.result(self.hashes[Path(args[-1])])
        if "Stop-ScheduledTask" in args[-1]:
            self.stop_calls += 1
            self.events.append("stop")
            if self.fail_stop:
                return self.result(code=1)
            self.state = "Ready"
            if self.stop_partial_ready:
                return self.result(code=1)
            return self.result()
        if "Start-ScheduledTask" in args[-1]:
            self.start_calls += 1
            self.events.append("start")
            if self.fail_start:
                return self.result(code=1)
            self.start_marker = self.marker()
            self.state = "Running"
            log = recovery.paths(self.root)["log"]
            with log.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"robot": recovery.ROBOT, "state": "HALTED_NO_NEW_ENTRIES",
                                         "utc": self.now.isoformat()}) + "\n")
            return self.result()
        if "Get-ScheduledTask" in args[-1]:
            return self.result(self.state + "\n")
        if "Get-CimInstance" in args[-1]:
            return self.result(str(self.processes) + "\n")
        if args[0] == "powershell.exe" and "-mode" in args:
            mode = args[args.index("-mode") + 1]
            if mode == "verify":
                return self.result("v20_08_4_v20-inside=PASS_VERIFY_NO_FINAM\n")
            if mode == "readonly":
                return self.result(
                    "v20_08_4_readonly=v20-inside ACCOUNT_BOUND\n"
                    f"v20_08_4_positions={self.flat_positions}\n"
                    f"v20_08_4_active_orders={self.flat_active}\n"
                    "v20_08_4_order_posts=zero\n")
            if mode == "backup":
                self.backup_calls += 1
                self.events.append("backup")
                if self.fail_backup:
                    return self.result(code=1)
                assert self.state == "Ready" and self.marker() == recovery.MARKER
                source = recovery.paths(self.root)["db"]
                with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(self.root / "backup.sqlite3")) as dst:
                    src.backup(dst)
                return self.result("v20_08_5_backup=PASS path=C:\\synthetic-backup\n")
        raise AssertionError("UNEXPECTED_COMMAND")


class FlatRecoveryTests(unittest.TestCase):
    def case(self):
        temporary = TemporaryDirectory(prefix="v20-flat-recovery-test-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / "v20lab"
        p = recovery.paths(root)
        hashes = {}
        for path, content in (
            (p["runtime"] / "finam_live.py", b"live"),
            (p["runtime"] / "finam_execution.py", b"execution"),
            (p["runtime"] / "r070_linked_sltp.py", b"r070"),
            (p["launcher"], b"launcher"), (p["operator"], b"operator"),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            hashes[path] = sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        for key in ("log", "switch", "lock", "prepared"):
            p[key].parent.mkdir(parents=True, exist_ok=True)
            p[key].write_bytes(b"")
        p["switch"].write_text(json.dumps({"state": "HALTED"}), encoding="utf-8")
        p["lock"].write_bytes(b"0")
        account = "a" * 64
        p["prepared"].write_text(json.dumps({
            "schema": "v20.08.4.live_prepared.v1", "source_commit": recovery.EXPECTED_SOURCE,
            "status": "PASS_3_OF_3_OFFLINE_PREPARED",
            "robots": [{"robot": recovery.ROBOT, "account_sha256": account}],
        }), encoding="utf-8")
        p["log"].write_text(json.dumps({"robot": recovery.ROBOT, "state": "HALTED_NO_NEW_ENTRIES",
                                        "utc": FakeHost(root, hashes).now.isoformat()}) + "\n",
                            encoding="utf-8")
        p["db"].parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(p["db"])) as db:
            db.executescript("""
CREATE TABLE state(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE intents(idempotency_key TEXT PRIMARY KEY,payload TEXT NOT NULL,status TEXT NOT NULL,broker_order_id TEXT,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE fills(fill_id TEXT PRIMARY KEY,broker_order_id TEXT NOT NULL,trade_id TEXT NOT NULL,quantity TEXT NOT NULL,price TEXT NOT NULL,fee TEXT,timestamp TEXT NOT NULL,payload TEXT NOT NULL);
""")
            def state(key, value):
                db.execute("INSERT INTO state VALUES(?,?)", (key, json.dumps(value)))
            state("database_identity", {"schema_id": recovery.SCHEMA, "robot_id": recovery.ROBOT,
                                        "strategy": recovery.STRATEGY, "account_sha256": account,
                                        "mode": recovery.MODE})
            state("execution_halt", recovery.MARKER)
            state("risk_reservations", {})
            state("session_entries", {"2026-12-01": ["synthetic-imo", "synthetic-gld"]})
            for key, symbol, direction, cleanup, status, broker in (
                ("synthetic-imo", "IMOEXF", "SHORT", "BROKER_FLAT_NO_ACTIVE_STOP", "RECONCILED", "entry-imo"),
                ("synthetic-gld", "GLDRUBF", "LONG", "STOP_EXECUTED_FINAM_FLAT", "RECONCILED", "entry-gld"),
                ("synthetic-never", "USDRUBF", "SHORT", "PREPOST_ABORT_NO_FINAM_ORDER", "CANCELLED", None),
            ):
                payload = {"kind": "ENTRY", "robot_id": recovery.ROBOT, "account_sha256": account,
                           "mode": recovery.ENTRY_MODE, "symbol": symbol, "finam_symbol": symbol + "@RTSX",
                           "direction": direction, "quantity": 2, "entry_at": "2026-12-01T10:00:00"}
                db.execute("INSERT INTO intents(idempotency_key,payload,status,broker_order_id) VALUES(?,?,?,?)",
                           (key, json.dumps(payload), status, broker))
                state("flat_cleanup:" + key, {"status": cleanup, "account_sha256": account})
                if status == "RECONCILED":
                    stop = {"kind": "STOP", "entry_key": key, "account_sha256": account,
                            "wire": {"symbol": symbol + "@RTSX"}}
                    db.execute("INSERT INTO intents(idempotency_key,payload,status,broker_order_id) VALUES(?,?,?,?)",
                               (key + ":stop", json.dumps(stop), "RECONCILED", "stop-" + key))
            state("entry_submission:synthetic-imo", {"account_sha256": account,
                                                     "submitted_at": "2026-12-01T08:00:00+00:00"})
            state("r070_protect3:synthetic-imo", {
                "entry_key": "synthetic-imo", "account_sha256": account,
                "symbol": "IMOEXF@RTSX", "state": "CANCEL_ACK_UNVERIFIED"})
            fill = {"fill_id": "fill-imo", "broker_order_id": "entry-imo", "trade_id": "trade-imo",
                    "entry_key": "synthetic-imo", "account_sha256": account,
                    "quantity": "2", "price": "2333.5", "timestamp": "2026-12-01T08:00:11Z"}
            db.execute("INSERT INTO fills VALUES(?,?,?,?,?,?,?,?)",
                       ("fill-imo", "entry-imo", "trade-imo", "2", "2333.5", "", fill["timestamp"],
                        json.dumps(fill)))
            db.commit()
        host = FakeHost(root, hashes)
        host.runtime_blobs = {name: hashes[p["runtime"] / name] for name in recovery.RUNTIME_BLOBS}
        host.launcher_blob = hashes[p["launcher"]]
        host.operator_blob = hashes[p["operator"]]
        return root, host

    def run_case(self, host, mode="recover"):
        with patch.object(recovery, "HOST", "SYNTHETIC-HOST"), patch.dict(
                os.environ, {"COMPUTERNAME": "SYNTHETIC-HOST"}), patch.multiple(
                recovery, RUNTIME_BLOBS=host.runtime_blobs,
                LAUNCHER_BLOB=host.launcher_blob, OPERATOR_BLOB=host.operator_blob):
            return recovery.run(mode, root=host.root, runner=host, now=lambda: host.now)

    def test_verify_recover_history_backup_and_repeat_refusal(self):
        root, host = self.case()
        path = recovery.paths(root)["db"]
        before = recovery.verify_database(path, "a" * 64)
        self.run_case(host, "verify")
        self.assertEqual(host.stop_calls, 0)
        self.assertEqual(host.backup_calls, 0)
        self.assertEqual(host.start_calls, 0)
        self.assertEqual(host.marker(), recovery.MARKER)
        self.run_case(host)
        self.assertIsNone(host.marker())
        self.assertEqual(host.events, ["stop", "backup", "start"])
        self.assertIsNone(host.start_marker)
        self.assertEqual(host.stop_calls, host.start_calls, 1)
        self.assertEqual(recovery.verify_database(path, "a" * 64, None), before)
        with closing(sqlite3.connect(root / "backup.sqlite3")) as db:
            self.assertEqual(json.loads(db.execute(
                "SELECT value FROM state WHERE key='execution_halt'").fetchone()[0]), recovery.MARKER)
        stops = host.stop_calls
        starts = host.start_calls
        with self.assertRaisesRegex(recovery.RecoveryBlocked, "DURABLE_HALT_NOT_EXPECTED"):
            self.run_case(host)
        self.assertEqual((host.stop_calls, host.start_calls), (stops, starts))

    def test_every_mismatch_fails_without_marker_or_history_write(self):
        cases = ("wrong_marker", "position", "active_order", "risk", "missing_cleanup",
                 "unsettled", "wrong_scope", "armed", "task_ready", "stale", "installed",
                 "writer_alive", "backup_failure", "stop_failure", "stop_partial_ready", "r070", "fill")
        for kind in cases:
            with self.subTest(kind=kind):
                root, host = self.case()
                path = recovery.paths(root)["db"]
                with closing(sqlite3.connect(path)) as db:
                    if kind == "wrong_marker":
                        db.execute("UPDATE state SET value=? WHERE key='execution_halt'", ('"OTHER"',))
                    elif kind == "risk":
                        db.execute("UPDATE state SET value=? WHERE key='risk_reservations'",
                                   (json.dumps({"synthetic-imo": {"quantity": 2}}),))
                    elif kind == "missing_cleanup":
                        db.execute("DELETE FROM state WHERE key='flat_cleanup:synthetic-imo'")
                    elif kind == "unsettled":
                        db.execute("UPDATE intents SET status='UNCERTAIN' WHERE idempotency_key='synthetic-imo:stop'")
                    elif kind == "r070":
                        db.execute("UPDATE state SET value=? WHERE key='r070_protect3:synthetic-imo'",
                                   (json.dumps({"entry_key": "synthetic-imo", "symbol": "IMOEXF@RTSX",
                                                "account_sha256": "b" * 64}),))
                    elif kind == "fill":
                        payload = db.execute("SELECT payload FROM fills").fetchone()[0]
                        value = json.loads(payload)
                        value["account_sha256"] = "b" * 64
                        db.execute("UPDATE fills SET payload=?", (json.dumps(value),))
                    db.commit()
                if kind == "position": host.flat_positions = 1
                elif kind == "active_order": host.flat_active = 1
                elif kind == "wrong_scope":
                    prepared = recovery.paths(root)["prepared"]
                    value = json.loads(prepared.read_text())
                    value["robots"][0]["account_sha256"] = "b" * 64
                    prepared.write_text(json.dumps(value))
                elif kind == "armed":
                    recovery.paths(root)["switch"].write_text('{"state":"ARMED"}')
                elif kind == "task_ready": host.state = "Ready"
                elif kind == "stale":
                    log = recovery.paths(root)["log"]
                    log.write_text(json.dumps({"robot": recovery.ROBOT, "state": "HALTED_NO_NEW_ENTRIES",
                        "utc": (host.now - timedelta(seconds=61)).isoformat()}) + "\n")
                elif kind == "installed":
                    host.hashes[recovery.paths(root)["runtime"] / "finam_live.py"] = "0" * 40
                elif kind == "writer_alive": host.processes = 1
                elif kind == "backup_failure": host.fail_backup = True
                elif kind == "stop_failure": host.fail_stop = True
                elif kind == "stop_partial_ready": host.stop_partial_ready = True
                marker_before = host.marker()
                with self.assertRaises((recovery.RecoveryBlocked, RuntimeError)):
                    self.run_case(host)
                self.assertEqual(host.marker(), marker_before)
                self.assertEqual(host.backup_calls, 1 if kind == "backup_failure" else 0)
                expected_starts = 1 if kind in {"backup_failure", "stop_partial_ready"} else 0
                self.assertEqual(host.start_calls, expected_starts)

    def test_derived_entry_modes_match_actual_prepare_entry(self):
        from V20_TradingSystem_M15.v20_runtime.finam_live import V20LiveJournal
        from V20_TradingSystem_M15.v20_runtime.tests import test_finam_trial_transport as fixture
        with TemporaryDirectory() as temporary:
            root = Path(temporary) / "v20lab"
            root.mkdir()
            reader = fixture.V20FinamReadAdapter(
                api=fixture.FakeFinam(), robot_id=fixture.ROBOT,
                account_id=fixture.ACCOUNT, expected_account_hash=fixture.HASH)
            reader.authenticate()
            with patch("V20_TradingSystem_M15.v20_runtime.finam_execution.datetime",
                       fixture.OfflineTestClock):
                with V20LiveJournal(root, fixture.ROBOT, fixture.ACCOUNT) as journal:
                    key, _ = fixture.TrialBoundaryTests.entry(
                        SimpleNamespace(reader=reader), journal)
                    payload = journal.store.intent(key)["payload"]
                    identity = dict(journal.identity)
        self.assertEqual(payload["mode"], "PRETRADE_NOT_AUTHORIZED")
        self.assertEqual(identity["mode"], "V20_PRETRADE_UNAUTHORIZED")
        self.assertEqual(recovery.ENTRY_MODE, payload["mode"])
        self.assertEqual(recovery.MODE, identity["mode"])

    def test_real_windows_process_detection_has_no_self_match(self):
        if os.name != "nt":
            self.skipTest("native Windows disposable process only")
        import subprocess
        import sys
        import time
        robot = "pg1033-disposable-" + str(os.getpid())
        module = "V20_TradingSystem_M15.v20_runtime.finam_live"
        with TemporaryDirectory(prefix="pg10-3-process-") as temporary:
            root = Path(temporary)
            package = root / "V20_TradingSystem_M15" / "v20_runtime"
            package.mkdir(parents=True)
            for parent in (root / "V20_TradingSystem_M15", package):
                (parent / "__init__.py").write_bytes(b"")
            (package / "finam_live.py").write_text("import time\ntime.sleep(30)\n",
                                                   encoding="utf-8")
            env = dict(os.environ, PYTHONPATH=str(root), PYTHONDONTWRITEBYTECODE="1")
            process = subprocess.Popen(
                [sys.executable, "-B", "-m", module, "--robot", robot],
                cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 10
                while True:
                    try:
                        recovery.no_worker_process(subprocess.run, robot=robot,
                                                   python_path=sys.executable)
                    except recovery.RecoveryBlocked:
                        break
                    if time.monotonic() >= deadline:
                        self.fail("DISPOSABLE_PROCESS_NOT_DETECTED")
                    time.sleep(0.05)
            finally:
                process.terminate()
                process.wait(10)
            recovery.no_worker_process(subprocess.run, robot=robot,
                                       python_path=sys.executable)

    def test_start_failure_is_not_retried_and_history_remains_intact(self):
        root, host = self.case()
        host.fail_start = True
        with self.assertRaises(recovery.RecoveryBlocked):
            self.run_case(host)
        self.assertEqual(host.start_calls, 1)
        self.assertEqual(host.state, "Ready")
        self.assertIsNone(host.marker())


if __name__ == "__main__":
    unittest.main()
