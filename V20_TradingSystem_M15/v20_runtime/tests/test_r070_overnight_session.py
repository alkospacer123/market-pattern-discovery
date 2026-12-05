"""OBV overnight/weekend Protect3 regressions, sanitized and offline only."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

import pandas as pd

from TradingSystemLab.stage8_robot.broker import compact_client_order_id
from TradingSystemLab.stage8_robot.production_broker_state import BrokerOrderView
from TradingSystemLab.stage8_robot.production_runtime import RuntimeAction
from V20_TradingSystem_M15.v20_runtime.account_risk import RiskReservation
from V20_TradingSystem_M15.v20_runtime.finam_execution import (
    LiveAccountSnapshot, V20FinamReadAdapter,
)
from V20_TradingSystem_M15.v20_runtime.finam_live import (
    V20LiveJournal, V20LiveTransport,
)
from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import (
    examine_r070_protect3_after_restart,
    prepare_r070_linked_sltp_draft,
    prepare_r070_protect3_from_v20_readonly,
    review_r070_protect3_m15_boundary,
    stage_r070_protect3_cancel_first_once,
)
from V20_TradingSystem_M15.v20_runtime.finam_execution import V20M15Boundary
from V20_TradingSystem_M15.v20_runtime.tp6_protect3 import (
    TP6Protect3Unsafe, levels_from_finam_fills,
)


class OvernightProtect3Tests(unittest.TestCase):
    def levels(self):
        return levels_from_finam_fills(
            direction="LONG", fills=[(1, "9758.2"), (8, "9758.3")],
            initial_stop="9713.8", tick="0.1")

    def review(self, previous, current, high="9823.7"):
        levels = self.levels()
        frame = pd.DataFrame([{
            "Datetime": previous, "Open": Decimal("9822.3"),
            "High": Decimal(high), "Low": Decimal("9790"),
            "Close": Decimal("9790"), "Volume": 1441,
        }])
        boundary = V20M15Boundary(
            "GLDRUBF", current, frame, Decimal("9818.5"),
            current.replace(tzinfo=ZoneInfo("Europe/Moscow")).astimezone(
                timezone.utc) + timedelta(seconds=12))
        return review_r070_protect3_m15_boundary(
            levels=levels, boundary=boundary,
            entry_open_msk=datetime(2026, 12, 2, 13, 30),
            broker_stop_proved=True,
            currently_proved_stop=levels.initial_stop)

    def test_actual_overnight_is_no_change_not_a_stale_trigger_or_halt(self):
        review = self.review(
            datetime(2026, 12, 2, 23, 45), datetime(2026, 12, 3, 7, 0),
            high="9999")
        self.assertEqual(review.status, "SESSION_BOUNDARY_NO_CHANGE")
        self.assertIsNone(review.eligible_m15_open_msk)
        self.assertIsNone(review.proposed_stop)
        weekend = self.review(
            datetime(2026, 12, 4, 23, 45), datetime(2026, 12, 7, 7, 0))
        self.assertEqual(weekend.status, "SESSION_BOUNDARY_NO_CHANGE")
        saturday = self.review(
            datetime(2026, 12, 4, 23, 45), datetime(2026, 12, 5, 10, 0),
            high="99999")
        self.assertEqual(saturday.status, "SESSION_BOUNDARY_NO_CHANGE")
        self.assertIsNone(saturday.eligible_m15_open_msk)
        self.assertIsNone(saturday.proposed_stop)
        for previous, current in (
            (datetime(2026, 12, 3, 18, 30), datetime(2026, 12, 3, 19, 0)),
            (datetime(2026, 12, 3, 18, 30), datetime(2026, 12, 3, 19, 15)),
            (datetime(2026, 12, 3, 13, 45), datetime(2026, 12, 3, 14, 15)),
        ):
            with self.subTest(declared_break=(previous, current)):
                self.assertEqual(
                    self.review(previous, current).status,
                    "SESSION_BOUNDARY_NO_CHANGE")

    def test_unexplained_or_damaged_gaps_remain_fail_closed(self):
        cases = (
            (datetime(2026, 12, 3, 10, 0), datetime(2026, 12, 3, 10, 30)),
            (datetime(2026, 12, 1, 12, 0), datetime(2026, 12, 3, 7, 0)),
            (datetime(2026, 12, 1, 23, 45), datetime(2026, 12, 3, 7, 0)),
            (datetime(2026, 12, 4, 23, 45), datetime(2026, 12, 6, 7, 0)),
            (datetime(2026, 12, 3, 23, 45), datetime(2026, 12, 4, 10, 0)),
            (datetime(2026, 12, 4, 23, 45), datetime(2026, 12, 6, 10, 0)),
            (datetime(2026, 12, 5, 23, 45), datetime(2026, 12, 6, 10, 0)),
            (datetime(2026, 12, 4, 23, 45), datetime(2026, 12, 5, 9, 45)),
            (datetime(2026, 12, 4, 23, 45), datetime(2026, 12, 5, 10, 15)),
            (datetime(2026, 12, 2, 23, 45), datetime(2026, 12, 3, 6, 45)),
        )
        for previous, current in cases:
            with self.subTest(previous=previous, current=current):
                with self.assertRaisesRegex(
                        TP6Protect3Unsafe, "COMPLETED_M15_NOT_ADJACENT"):
                    self.review(previous, current)

    def fixture(self):
        account = "synthetic-obv-overnight"
        account_hash = sha256(account.encode()).hexdigest()
        robot = "v20-obv"
        key = f"v20:{robot}:{account_hash[:16]}:43cb1d0f9176128bba"
        levels = self.levels()
        action = RuntimeAction(
            "PROTECTIVE_STOP_INSTALL", key + ":stop", "GLDRUBF",
            "GLDRUBF@RTSX", "LONG", 9, key, None,
            Decimal("9757.6"), levels.initial_stop, 9,
            price_step=Decimal("0.1"))
        wire = prepare_r070_linked_sltp_draft(action=action, levels=levels)
        entry_order = BrokerOrderView(
            "2030875041102203733", "FILLED", False, "REGULAR",
            "GLDRUBF@RTSX", compact_client_order_id(key), "", "SIDE_BUY",
            {"symbol": "GLDRUBF@RTSX", "quantity": {"value": "9"},
             "side": "SIDE_BUY", "type": "ORDER_TYPE_MARKET"})
        old = BrokerOrderView(
            "50554988", "WATCHING", True, "SLTP", "GLDRUBF@RTSX",
            wire["client_order_id"], wire["comment"], wire["side"], wire.copy())
        reservation = RiskReservation(
            account, key, "GLDRUBF", "LONG", 9,
            Decimal("9757.6"), Decimal("9713.1"),
            Decimal("22.22248852097257"), Decimal("0.1"), Decimal("0.1"),
            Decimal("1539.55992"), Decimal("3.64"), Decimal("433.26"),
            Decimal("13856.03928"), Decimal("30796.92"), Decimal("32.76"))
        fills = []
        for quantity, price in ((1, "9758.2"), (8, "9758.3")):
            trade_hash = sha256(f"fill-{quantity}-{price}".encode()).hexdigest()
            fills.append({
                "fill_id": "finam:" + account_hash + ":" + trade_hash,
                "broker_trade_id_sha256": trade_hash,
                "quantity": str(quantity), "price": price,
                "trade_id": key, "entry_key": key,
                "broker_order_id": entry_order.order_id,
                "account_sha256": account_hash,
            })
        intents = {
            key: {"status": "RECONCILED", "broker_order_id": entry_order.order_id,
                  "payload": {
                      "account_sha256": account_hash, "kind": "ENTRY",
                      "symbol": "GLDRUBF", "finam_symbol": "GLDRUBF@RTSX",
                      "direction": "LONG", "quantity": 9,
                      "entry_at": "2026-12-02T13:30:00",
                      "atr14": "22.22248852097257",
                      "reference_entry": "9757.6"}},
            key + ":stop": {
                "status": "ACK", "broker_order_id": old.order_id,
                "payload": {"account_sha256": account_hash, "kind": "STOP",
                            "entry_key": key, "observed_position_quantity": 9,
                            "wire": wire}},
        }
        data = {
            "protected_fill:" + key: {
                "account_sha256": account_hash,
                "broker_order_id": entry_order.order_id,
                "broker_stop_id": old.order_id, "broker_stop_percent": "100",
                "filled_quantity": 9, "average_exact": "439123/45",
                "installed_stop": "9713.8",
                "risk_assessment": {"status": "PASS", "stop_conforms": True}},
            "risk_reservations": {key: reservation.record()},
            "r070_protect3_release_authorization": {
                "schema": "r070.protect3.live_approval.v1",
                "source_commit": "b" * 40, "robot": robot,
                "account_sha256": account_hash, "owner_approved": True},
        }
        store = Mock()
        store.get.side_effect = lambda k, default=None: data.get(k, default)
        store.put.side_effect = lambda k, value: data.__setitem__(k, value)
        store.transaction.side_effect = lambda: nullcontext()
        store.intent.side_effect = lambda k: intents.get(k)
        store.fills_for_order.side_effect = lambda _order_id: fills.copy()
        journal = V20LiveJournal.__new__(V20LiveJournal)
        journal.store = store
        journal.robot_id = robot
        journal.account_hash = account_hash
        journal.instance_root = Path("C:/offline/obv-overnight")
        journal.live_runtime = True
        reader = V20FinamReadAdapter.__new__(V20FinamReadAdapter)
        reader.robot_id = robot
        reader.account_hash = account_hash
        reader.account_id = account
        reader._fresh = Mock()
        reader.api = Mock()
        sender = V20LiveTransport.__new__(V20LiveTransport)
        sender.journal, sender.reader = journal, reader
        sender.source = "b" * 40
        sender.auth_path = Path("C:/offline/no-live-authorization.json")
        sender._permit = Mock(return_value={})
        now = datetime(2026, 12, 3, 4, 0, 12, tzinfo=timezone.utc)
        snapshot = LiveAccountSnapshot(
            robot, account_hash, now, Decimal("30796.92"), Decimal("10000"),
            {"GLDRUBF@RTSX": 9}, (entry_order, old))
        return SimpleNamespace(
            journal=journal, reader=reader, sender=sender, store=store,
            data=data, key=key, levels=levels, wire=wire, old=old,
            entry_order=entry_order, snapshot=snapshot)

    def prepare(self, fixture, boundary, now, quote_response=None):
        snapshot = replace(fixture.snapshot, observed_at=now)
        return prepare_r070_protect3_from_v20_readonly(
            journal=fixture.journal, reader=fixture.reader, snapshot=snapshot,
            entry_key=fixture.key, now=now, boundary=boundary,
            quote_response=quote_response)

    def quote(self, now):
        return {"symbol": "GLDRUBF@RTSX", "quote": {
            "symbol": "GLDRUBF@RTSX", "timestamp": now.isoformat(),
            "bid": {"value": "9908.4"}, "ask": {"value": "9908.5"}}}

    def test_full_incident_chain_recovers_to_one_exact_protect3(self):
        f = self.fixture()
        overnight = V20M15Boundary(
            "GLDRUBF", datetime(2026, 12, 3, 7, 0),
            pd.DataFrame([{
                "Datetime": datetime(2026, 12, 2, 23, 45),
                "Open": 9822.3, "High": 9823.7, "Low": 9790,
                "Close": 9790, "Volume": 1441}]),
            Decimal("9818.5"), f.snapshot.observed_at)
        review, plan = self.prepare(f, overnight, f.snapshot.observed_at)
        self.assertEqual(review.status, "SESSION_BOUNDARY_NO_CHANGE")
        self.assertIsNone(plan)
        repeated_review, repeated_plan = self.prepare(
            f, overnight, f.snapshot.observed_at)
        self.assertEqual(repeated_review.status, "SESSION_BOUNDARY_NO_CHANGE")
        self.assertIsNone(repeated_plan)
        f.reader.api._request.assert_not_called()
        f.store.put.assert_not_called()
        f.reader.api.cancel_order.assert_not_called()
        f.reader.api.place_sltp_order.assert_not_called()

        at0945 = datetime(2026, 12, 3, 6, 45, 23, tzinfo=timezone.utc)
        first_trigger = V20M15Boundary(
            "GLDRUBF", datetime(2026, 12, 3, 9, 45),
            pd.DataFrame([{
                "Datetime": datetime(2026, 12, 3, 9, 30),
                "Open": 9836.0, "High": 9896.9, "Low": 9831.8,
                "Close": 9883.0, "Volume": 31995}]),
            Decimal("9883.0"), at0945)
        review, plan = self.prepare(f, first_trigger, at0945)
        self.assertEqual(review.status, "PROTECT3_REPLACE_WINDOW_PENDING_NO_CHANGE")
        self.assertIsNone(plan)
        f.reader.api._request.assert_not_called()
        f.reader.api.cancel_order.assert_not_called()
        f.reader.api.place_sltp_order.assert_not_called()
        f.store.put.assert_not_called()

        at1000 = datetime(2026, 12, 3, 7, 0, 15, tzinfo=timezone.utc)
        next_trigger = V20M15Boundary(
            "GLDRUBF", datetime(2026, 12, 3, 10, 0),
            pd.DataFrame([{
                "Datetime": datetime(2026, 12, 3, 9, 45),
                "Open": 9883.0, "High": 9908.5, "Low": 9871.3,
                "Close": 9877.5, "Volume": 16380}]),
            Decimal("9878.8"), at1000)
        review, plan = self.prepare(f, next_trigger, at1000, self.quote(at1000))
        self.assertEqual(review.status, "LOCK_1R_DUE_NEXT_M15_BROKER_REPLACE_BLOCKED")
        self.assertEqual(plan.new_wire["sl_price"], {"value": "9802.8"})
        self.assertEqual(plan.new_wire["tp_price"], {"value": "10025.3"})
        self.assertEqual(plan.new_wire["quantity_sl"], {"value": "100"})
        self.assertEqual(plan.new_wire["quantity_tp"], {"value": "100"})

        cancelled = replace(f.old, active=False, status="CANCELLED")
        successor = BrokerOrderView(
            "new-obv-9802", "WATCHING", True, "SLTP", "GLDRUBF@RTSX",
            plan.new_wire["client_order_id"], plan.new_wire["comment"],
            plan.new_wire["side"], plan.new_wire.copy())
        before = replace(f.snapshot, observed_at=at1000)
        after_cancel = replace(before, orders=(f.entry_order, cancelled))
        after_new = replace(
            before, orders=(f.entry_order, cancelled, successor))
        f.reader.snapshot = Mock(side_effect=(before, after_cancel, after_new, after_new))
        f.reader.api.place_sltp_order.return_value = {"order_id": successor.order_id}
        with patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth",
            return_value={}), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
            return_value=({"state": "ARMED"}, None)):
            self.assertEqual(stage_r070_protect3_cancel_first_once(
                journal=f.journal, reader=f.reader, entry_key=f.key, plan=plan,
                broker_api=f.reader.api, observed_at=at1000,
                authorized_live_sender=f.sender), successor.order_id)
        self.assertEqual(f.reader.api.cancel_order.call_count, 1)
        self.assertEqual(f.reader.api.place_sltp_order.call_count, 1)
        record = f.data["r070_protect3:" + f.key]
        self.assertEqual(record["state"], "PROTECTED")
        self.assertEqual(record["new_broker_id"], successor.order_id)
        self.assertEqual(record["new_wire"]["sl_price"], {"value": "9802.8"})
        self.assertEqual(record["new_wire"]["tp_price"], {"value": "10025.3"})
        f.reader.snapshot = Mock(return_value=after_new)
        self.assertEqual(examine_r070_protect3_after_restart(
            journal=f.journal, reader=f.reader, entry_key=f.key,
            observed_at=at1000), "CANDIDATE_PROTECTED_BROKER_SNAPSHOT_ONLY")
        with patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth",
            return_value={}), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
            return_value=({"state": "ARMED"}, None)):
            with self.assertRaisesRegex(
                    TP6Protect3Unsafe, "ALREADY_ATTEMPTED_NO_REPLAY"):
                stage_r070_protect3_cancel_first_once(
                    journal=f.journal, reader=f.reader, entry_key=f.key, plan=plan,
                    broker_api=f.reader.api, observed_at=at1000,
                    authorized_live_sender=f.sender)
        self.assertEqual(f.reader.api.cancel_order.call_count, 1)
        self.assertEqual(f.reader.api.place_sltp_order.call_count, 1)

    def test_persistent_bad_gap_has_no_pending_or_broker_or_durable_write(self):
        f = self.fixture()
        now = datetime(2026, 12, 3, 7, 30, 15, tzinfo=timezone.utc)
        damaged = V20M15Boundary(
            "GLDRUBF", datetime(2026, 12, 3, 10, 30),
            pd.DataFrame([{
                "Datetime": datetime(2026, 12, 3, 10, 0),
                "Open": 9883.0, "High": 9999.0, "Low": 9871.3,
                "Close": 9998.0, "Volume": 16380}]),
            Decimal("9883.0"), now)
        for _ in range(2):
            with self.assertRaisesRegex(
                    TP6Protect3Unsafe, "COMPLETED_M15_NOT_ADJACENT"):
                self.prepare(f, damaged, now)
        f.reader.api.cancel_order.assert_not_called()
        f.reader.api.place_sltp_order.assert_not_called()
        f.store.put.assert_not_called()
        self.assertNotIn("r070_protect3:" + f.key, f.data)
        self.assertTrue(f.old.active)

    def test_other_halt_still_blocks_replacement_before_any_write(self):
        f = self.fixture()
        at1000 = datetime(2026, 12, 3, 7, 0, 15, tzinfo=timezone.utc)
        boundary = V20M15Boundary(
            "GLDRUBF", datetime(2026, 12, 3, 10, 0),
            pd.DataFrame([{
                "Datetime": datetime(2026, 12, 3, 9, 45),
                "Open": 9883.0, "High": 9908.5, "Low": 9871.3,
                "Close": 9877.5, "Volume": 16380}]),
            Decimal("9878.8"), at1000)
        _, plan = self.prepare(f, boundary, at1000, self.quote(at1000))
        with patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live._safe_auth",
            return_value={}), patch(
            "V20_TradingSystem_M15.v20_runtime.finam_live.load_kill_switch",
            return_value=({"state": "HALTED"}, None)):
            with self.assertRaisesRegex(
                    TP6Protect3Unsafe, "SWITCH_NOT_ARMED"):
                stage_r070_protect3_cancel_first_once(
                    journal=f.journal, reader=f.reader, entry_key=f.key, plan=plan,
                    broker_api=f.reader.api, observed_at=at1000,
                    authorized_live_sender=f.sender)
        f.reader.api.cancel_order.assert_not_called()
        f.reader.api.place_sltp_order.assert_not_called()
        f.store.put.assert_not_called()
        self.assertNotIn("r070_protect3:" + f.key, f.data)


if __name__ == "__main__":
    unittest.main()
