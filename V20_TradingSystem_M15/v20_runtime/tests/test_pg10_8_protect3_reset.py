"""Protect3 reset against the real derived V20 worker, temporary SQLite, no broker."""
from contextlib import redirect_stdout, closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
from urllib.error import HTTPError

from V20_TradingSystem_M15.v20_runtime import finam_live as live
from V20_TradingSystem_M15.v20_runtime import finam_execution as execution
from V20_TradingSystem_M15.v20_runtime.tests import test_r070_v20_protection_handoff as handoff


@unittest.skipUnless(os.environ.get("V20_DERIVED_INCIDENT_TEST") == "1", "derived worker only")
class Protect3Reset(unittest.TestCase):
    def setUp(self):
        d, old, proof, wire = handoff.R070V20HandoffTests().prepared_restart()
        self.d, self.old = d, old
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "V20Lab"
        self.root.mkdir()
        self.key = k = d.entry_key
        self.j = j = live.V20LiveJournal(self.root, d.reader.robot_id, d.reader.account_id)
        self.addCleanup(j.close)
        self.switch = live.emergency_halt(j.instance_root)
        self.store = store = j.store
        for name in (k, k + ":stop"):
            row = d.store.intent(name)
            payload = dict(row["payload"], mode="PRETRADE_NOT_AUTHORIZED", robot_id=j.robot_id,
                           account_sha256=j.account_hash)
            if name == k:
                payload.update(entry_at="2026-11-16T13:00:00")
            store.persist_intent(name, payload)
            store.transition_intent(name, row["status"], row["broker_order_id"])

        store.put("risk_reservations", d.store.get("risk_reservations"))
        now = datetime.now(timezone.utc)
        self.history = {"trades": [dict(trade_id="trade-" + str(i), symbol=old.symbol,
            account_id=d.reader.account_id, order_id=d.entry.order_id, currency="RUB",
            side="SIDE_BUY", timestamp=(now-timedelta(seconds=10-i)).isoformat(),
            price={"value":"100"}, size={"value":"1"}) for i in range(2)]}
        start = (now - timedelta(minutes=5)).isoformat()
        store.put("entry_submission:" + k, dict(account_sha256=j.account_hash, submitted_at=start))
        target = execution.Target(d.reader.account_id, k, d.entry.order_id, old.symbol,
                                  "SIDE_BUY", 2, execution.Decimal("0.1"))
        history = execution.analyze_history(self.history, target, start, now.isoformat(), 1000)
        for fill, fact in zip(d.store.fills_for_order(d.entry.order_id), history["matched_unique_fills"]):
            store.persist_fill(dict(fill, timestamp=str(fact["utc_seconds"]) + ":" + str(fact["nanoseconds"]),
                                    broker_trade_id_sha256=fact["trade_id_sha256"]))
        store.put("protected_fill:" + k, dict(proof, fill_set_sha256=history["fill_set_sha256"]))
        self.slot = "r070_protect3:" + k
        new = live.compact_client_order_id(k + ":protect3:1r")
        self.rec = dict(schema="r070.protect3.cancel_first.candidate.v1",
                        state="CANCEL_OUTCOME_UNKNOWN", account_sha256=j.account_hash,
                        robot=j.robot_id, symbol=old.symbol, entry_key=k, old_broker_id=old.order_id,
                        position_quantity=2, new_client_order_id=new, new_broker_id=None,
                        new_wire=dict(wire, client_order_id=new, comment=k + ":protect3:1r",
                                      sl_price={"value": "102"}))
        store.put(self.slot, self.rec)
        store.put("execution_halt", "PROTECT3_UNPROTECTED_OR_UNKNOWN")
        self.snap = replace(d.snapshot, observed_at=datetime.now(timezone.utc))
        self.raw = dict(account_id=d.reader.account_id, order_id=old.order_id, status="WATCHING",
                        sltp_order=wire)
        self.net = Mock()
        self.net.order.return_value = self.raw
        self.net.trades.return_value = self.history
        reader = execution.V20FinamReadAdapter.__new__(execution.V20FinamReadAdapter)
        reader.robot_id, reader.account_id = j.robot_id, d.reader.account_id
        reader.account_hash, reader.api, reader._bound = j.account_hash, self.net, True
        reader.authenticate = Mock()
        reader.snapshot = Mock(side_effect=lambda **kw: self.snap)
        self.reader = reader
        for item in (patch.object(live, "_P3_REQUESTS", self.root),
                     patch.object(live, "_safe_auth"), patch.object(live, "FinamAPI"),
                     patch.object(live, "V20FinamReadAdapter", return_value=reader),
                     patch.object(live, "_load_registry", return_value=d.registry),
                     patch.object(execution, "_load_registry", return_value=d.registry),
                     patch("TradingSystemLab.stage8_robot.production_runtime._load_registry",
                           return_value=d.registry),
                     patch.dict(os.environ, V20_FINAM_ACCOUNT=reader.account_id,
                                V20_FINAM_ACCOUNT_SHA256=reader.account_hash,
                                V20_FINAM_TOKEN="synthetic")):
            item.start()
            self.addCleanup(item.stop)
        self.request = "c" * 32
        self.case = self.invoke("info").split("=")[1]
        self.assertFalse(self.net.mock_calls)
        now = datetime.now(timezone.utc)
        self.permit = dict(schema="cc.v20.release.v1", approved=True, action="reset", robot=j.robot_id,
                           request_id=self.request, p3_case=self.case, issued_utc=now.isoformat(),
                           expires_utc=(now + timedelta(seconds=90)).isoformat(),
                           p3_verdict="CANCEL_NOT_APPLIED_NO_PENDING")

    def invoke(self, request=None):
        if request is None:
            request = self.request
            (self.root / (request + ".release.json")).write_text(json.dumps(self.permit))
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(live.operator_switch(root=self.root, robot=self.j.robot_id,
                             source="1"*40, arm=False, p3_request=request), 0)
        return out.getvalue().strip()

    def unchanged(self):
        self.assertEqual(self.store.get(self.slot), self.rec)
        self.assertEqual(self.store.get("execution_halt"), "PROTECT3_UNPROTECTED_OR_UNKNOWN")
        self.assertIsNone(self.store.get("p3_last_reset:" + self.key))
        self.assertEqual(live.load_kill_switch(self.j.instance_root), (self.switch, None))
        self.assertTrue(all(call[0] in ("order", "trades") for call in self.net.mock_calls))

    def test_exact_original_and_next_bar_only(self):
        self.assertEqual(self.invoke(), "p3_reset=RESTORED_HALTED_v20-shallow_" + self.request)
        self.net.order.assert_called_once_with(self.reader.account_id, self.old.order_id)
        self.assertEqual([x[0] for x in self.net.mock_calls], ["order", "trades"])
        self.assertEqual(live.load_kill_switch(self.j.instance_root), (self.switch, None))
        self.assertIsNone(self.store.get("execution_halt"))
        self.assertIsNone(self.store.get(self.slot))
        saved = self.store.get("p3_reset:" + self.case)
        self.assertEqual(saved["original"], self.rec)
        backup = self.j.state_path.with_name("before-p3-" + self.request + ".sqlite3")
        with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as db:
            prior = db.execute("SELECT value FROM state WHERE key=?", (self.slot,)).fetchone()
            self.assertEqual(json.loads(prior[0]), self.rec)
        self.assertEqual(live._verify_protected_arm(self.j, self.reader, self.snap,
                                                   datetime.now(timezone.utc)), "BROKER_PROTECTED")
        now = datetime.fromisoformat(saved["resolved"])
        msk = now.astimezone(live.ZoneInfo("Europe/Moscow")).replace(tzinfo=None)
        start = msk.replace(minute=msk.minute//15*15, second=0, microsecond=0)
        for minutes in (0, 15, 30):
            bar = SimpleNamespace(at_msk=start + timedelta(minutes=minutes))
            self.assertEqual(live._p3_new_decision(self.j, self.key, bar,
                             now + timedelta(minutes=minutes)), minutes == 30)
        with self.assertRaises(live.V20FinamBlocked):
            self.invoke()

    def test_watching_without_resolution_or_wrong_request(self):
        original = self.permit.copy()
        for change in (dict(p3_verdict="WATCHING"), dict(p3_case="b"*64), dict(action="start"),
                       dict(robot="v20-inside"), dict(expires_utc=original["issued_utc"])):
            self.permit = dict(original, **change)
            with self.assertRaises(live.V20FinamBlocked):
                self.invoke()
            self.unchanged()
        self.assertFalse(self.net.mock_calls)

    def test_partial_or_pending_or_missing_order(self):
        for change in (dict(status="PENDING_CANCEL"), dict(status="CANCELED"),
                       dict(filled_quantity={"value":"1"}), dict(order_id="foreign"),
                       dict(account_id="foreign"), dict(triggered_order_id="child")):
            self.net.order.return_value = dict(self.raw, **change)
            with self.assertRaises(live.V20FinamBlocked):
                self.invoke()
            self.unchanged()

    def test_stale_changed_volume_duplicate_or_changed_stop(self):
        from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import TP6Protect3Unsafe
        s = self.snap
        bad_stop = replace(self.old, request=dict(self.old.request, sl_price={"value":"1"}))
        for variant in (replace(s, observed_at=s.observed_at-timedelta(seconds=99)),
                        replace(s, positions={self.old.symbol:1}), replace(s, orders=()),
                        replace(s, orders=s.orders+(self.old,)), replace(s, orders=(bad_stop,))):
            self.snap = variant
            with self.assertRaises((live.V20FinamBlocked, TP6Protect3Unsafe)):
                self.invoke()
            self.unchanged()

    def test_intervening_execution_and_incomplete_history(self):
        rows = self.history["trades"]
        for changed in (rows[:1], rows + [dict(rows[0], order_id="intervening")]):
            self.net.trades.return_value = {"trades": changed}
            with self.assertRaisesRegex(live.V20FinamBlocked, "P3_TRADES_CHANGED"):
                self.invoke()
            self.unchanged()

    def test_account_gate_rolls_back_after_transition(self):
        self.snap = replace(self.snap, positions=dict(self.snap.positions, foreign=1))
        with self.assertRaisesRegex(live.V20FinamBlocked, "UNOWNED_BROKER_POSITION"):
            self.invoke()
        self.unchanged()

    def test_other_phase_and_arm_refuse(self):
        with self.assertRaisesRegex(live.V20FinamBlocked, "DURABLE_HALT"):
            live.operator_switch(root=self.root, robot=self.j.robot_id, source="1"*40, arm=True)
        for phase in ("CANCEL_ACK_UNVERIFIED","NEW_POST_OUTCOME_UNKNOWN","NEW_ACK_UNVERIFIED"):
            self.store.put(self.slot, dict(self.rec, state=phase))
            with self.assertRaisesRegex(live.V20FinamBlocked, "P3_NOT_ORIGINAL_CANCEL"):
                self.invoke()
        self.assertFalse(self.net.mock_calls)

    def test_no_retry_delete(self):
        for status in (401, 429, 503, "timeout"):
            def send(req, timeout):
                if req.get_method() == "DELETE":
                    calls.append(req.get_method())
                    if status == "timeout":
                        raise TimeoutError
                    raise HTTPError(req.full_url, status, "synthetic", {}, None)
                return SimpleNamespace(read=lambda:b'{"token":"test"}', headers={})
            calls = []
            api = live.V20FinamAPI("synthetic", transport=send, limiter=Mock())
            with self.assertRaises(live.FinamError):
                api.cancel_order("sandbox", "old")
            self.assertEqual(calls, ["DELETE"])

    def test_timeout_halts_on_first_cycle_without_replay(self):
        from V20_TradingSystem_M15.v20_runtime import r070_linked_sltp as p3, r088_hold5
        from decimal import Decimal
        self.store.put(self.slot, None)
        self.store.put("execution_halt", None)
        now = self.d.now
        self.snap = replace(self.snap, observed_at=now)
        sender = SimpleNamespace(reader=self.reader, journal=self.j)
        plan = p3.R070Protect3CancelFirstPlan(
            old_order_id=self.old.order_id, symbol=self.old.symbol, direction="LONG",
            position_quantity=2, old_wire=self.old.request, new_wire=self.rec["new_wire"],
            stop_1r=Decimal(102), tp_6r=Decimal(112))
        stage = p3.stage_r070_protect3_cancel_first_once
        fake = Mock()
        fake.cancel_order.side_effect = live.FinamTimeout("synthetic")

        def offline(**kwargs):
            kwargs.pop("authorized_live_sender")
            kwargs["broker_api"] = fake
            kwargs["journal"] = self.d.journal
            self.d.journal.store = self.store
            return stage(**kwargs)

        with patch.object(live, "read_finam_m15_boundary"), patch.object(
            r088_hold5, "hold5_from_broker_boundary", return_value="HOLD_UNTIL_SIXTH_OBSERVED_SESSION"
        ), patch.object(
            p3, "prepare_r070_protect3_from_v20_readonly", return_value=(None, plan)
        ), patch.object(p3, "stage_r070_protect3_cancel_first_once", side_effect=offline):
            for _ in range(2):
                with self.assertRaisesRegex(live.V20FinamBlocked, "R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR"):
                    live._follow_existing(sender, now, self.snap)
                self.assertEqual(self.store.get(self.slot)["state"], "CANCEL_OUTCOME_UNKNOWN")
                self.assertEqual(self.store.get("execution_halt"), "PROTECT3_UNPROTECTED_OR_UNKNOWN")
        fake.cancel_order.assert_called_once_with(self.reader.account_id, self.old.order_id)
        fake.place_sltp_order.assert_not_called()

    def test_protect3_window_msk(self):
        from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import _replacement_window_open
        for hour, minute, allowed in ((7, 15, False), (7, 30, True), (9, 45, True),
                                      (18, 0, True), (23, 15, True), (23, 30, False)):
            self.assertEqual(_replacement_window_open(datetime(2026, 12, 22, hour, minute)), allowed)

    def closed(self):
        self.permit["p3_verdict"] = "CHECK_TERMINAL"
        self.snap = replace(self.snap, positions={}, orders=())
        self.net.order.return_value = dict(self.raw, status="TP_EXECUTED", triggered_order_id="exit")
        row = dict(self.history["trades"][0], side="SIDE_SELL", order_id="exit",
                   timestamp=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat())
        self.history["trades"].extend(dict(row, trade_id="exit"+str(i)) for i in range(2))

    def test_terminal_full_exit_reset_without_arm(self):
        self.closed()
        self.invoke()
        self.assertIsNone(self.store.get("execution_halt"))
        self.assertNotIn(self.key, self.store.get("risk_reservations"))
        self.assertEqual(self.store.get("flat_cleanup:" + self.key)["status"], "STOP_EXECUTED_FINAM_FLAT")
        self.assertEqual(live.load_kill_switch(self.j.instance_root), (self.switch, None))
        self.assertEqual([x[0] for x in self.net.mock_calls], ["order", "trades"])

    def test_terminal_conflicts(self):
        old = self.snap
        self.closed()
        flat = self.snap
        for changed in (old, replace(flat, orders=old.orders), replace(flat, positions=old.positions)):
            self.snap = changed
            with self.assertRaises(live.V20FinamBlocked):
                self.invoke()
            self.unchanged()
        self.snap = flat
        rows = self.history["trades"]
        for changed in (rows[:-1], rows[:-1]+[dict(rows[-1], order_id="other")], rows+[rows[-1]]):
            self.net.trades.return_value = {"trades": changed}
            with self.assertRaises(live.V20FinamBlocked):
                self.invoke()
            self.unchanged()

    def test_settled_seconds_and_currency_only(self):
        self.closed()
        rows = self.history["trades"]
        for row in rows[:2]:
            row["currency"] = "XXX"
            row["timestamp"] = datetime.fromisoformat(row["timestamp"]).replace(microsecond=0).isoformat()
        for change in (dict(price={"value": "101"}), dict(trade_id="wrong"),
                       dict(timestamp=(datetime.fromisoformat(rows[0]["timestamp"])-timedelta(seconds=1)).isoformat())):
            self.net.trades.return_value = {"trades": [dict(rows[0], **change)] + rows[1:]}
            with self.assertRaises(live.V20FinamBlocked):
                self.invoke()
            self.unchanged()
        self.net.trades.return_value = self.history
        self.invoke()
        self.assertIsNone(self.store.get("execution_halt"))

    def test_terminal_preserves_another_open_position(self):
        self.closed()
        k = self.key + "-second"
        fs = "IMOEXF@FUT"
        self.d.registry["IMOEXF"] = dict(self.d.registry["USDRUBF"], finam_symbol=fs)
        wire = dict(self.old.request, comment=k+":stop", symbol=fs,
                    client_order_id=live.compact_client_order_id(k+":stop"))
        stop = replace(self.old, symbol=fs, order_id="second-stop", comment=wire["comment"],
                       client_order_id=wire["client_order_id"], request=wire)
        for suffix, oid in (("", "second-entry"), (":stop", stop.order_id)):
            row = self.store.intent(self.key + suffix)
            payload = dict(row["payload"], symbol="IMOEXF", finam_symbol=fs)
            if suffix:
                payload.update(entry_key=k, wire=wire)
            self.store.persist_intent(k + suffix, payload)
            self.store.transition_intent(k + suffix, row["status"], oid)
        proof = dict(self.store.get("protected_fill:" + self.key),
                     broker_order_id="second-entry", broker_stop_id=stop.order_id)
        self.store.put("protected_fill:" + k, proof)
        self.snap = replace(self.snap, positions={fs:2}, orders=())
        with self.assertRaises(live.V20FinamBlocked):
            self.invoke()
        self.unchanged()
        self.assertIsNone(self.store.get("flat_cleanup:" + self.key))
        self.snap = replace(self.snap, orders=(stop,))
        self.request = "e"*32
        self.permit["request_id"] = self.request
        self.invoke()
        self.assertIsNone(self.store.get("flat_cleanup:" + k))
        self.assertEqual(self.store.get("protected_fill:" + k), proof)
        self.assertEqual(live.load_kill_switch(self.j.instance_root), (self.switch, None))

    def check_terminal_between_info_and_reset(self, status):
        self.closed()
        self.net.order.return_value["status"] = status
        self.snap = replace(self.snap, orders=(replace(self.old, active=False, status=status),))
        sender = SimpleNamespace(journal=self.j, reader=self.reader, auth_path=None, source="1"*40)
        case = "p3_case=" + self.case
        self.assertEqual(self.invoke("info"), case)
        reserved = self.store.get("risk_reservations")
        for _ in range(2):
            with self.assertRaisesRegex(live.V20FinamBlocked, "^R070_PROTECT3_REPLACEMENT_UNCERTAIN_OPERATOR$"):
                live.run_cycle(sender, datetime.now(timezone.utc))
            self.unchanged()
            self.assertIsNone(self.store.get("flat_cleanup:" + self.key))
            self.assertEqual(self.store.get("risk_reservations"), reserved)
            self.assertEqual(self.invoke("info"), case)
        self.assertEqual(self.invoke(), "p3_reset=RESTORED_HALTED_v20-shallow_" + self.request)
        self.assertEqual(self.store.get("p3_reset:" + self.case)["verdict"], status)
        self.assertEqual(self.store.get("flat_cleanup:" + self.key)["status"], "STOP_EXECUTED_FINAM_FLAT")
        self.assertNotIn(self.key, self.store.get("risk_reservations"))
        self.assertIsNone(self.store.get("execution_halt"))
        self.assertEqual(live.run_cycle(sender, datetime.now(timezone.utc)), "HALTED_NO_NEW_ENTRIES")
        self.assertEqual(live.load_kill_switch(self.j.instance_root), (self.switch, None))
        self.assertEqual([x[0] for x in self.net.mock_calls], ["order", "trades"])

    def test_sl_in_orders_between_info_and_reset(self):
        self.check_terminal_between_info_and_reset("SL_EXECUTED")

    def test_tp_in_orders_between_info_and_reset(self):
        self.check_terminal_between_info_and_reset("TP_EXECUTED")

    def test_sl_without_unresolved_cancel_still_cleans_up(self):
        self.closed()
        self.store.put(self.slot, None)
        self.store.put("execution_halt", None)
        self.snap = replace(self.snap, orders=(replace(self.old, active=False, status="SL_EXECUTED"),))
        sender = SimpleNamespace(journal=self.j, reader=self.reader, auth_path=None, source="1"*40)
        self.assertEqual(live.run_cycle(sender, datetime.now(timezone.utc)), "HALTED_NO_NEW_ENTRIES")
        self.assertTrue(self.store.get("flat_cleanup:" + self.key))
        self.assertNotIn(self.key, self.store.get("risk_reservations"))
        self.assertFalse(self.net.mock_calls)
