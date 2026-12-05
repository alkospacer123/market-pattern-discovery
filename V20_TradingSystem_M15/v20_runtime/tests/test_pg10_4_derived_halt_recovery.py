"""PG10.4 full DERIVED outer-loop incident regressions, offline only."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from TradingSystemLab.stage8_robot.finam_api import FinamError, Response
from TradingSystemLab.stage8_robot.production_broker_state import BrokerOrderView
from V20_TradingSystem_M15.v20_runtime.finam_live import (
    load_kill_switch, run, write_kill_switch,
)
from V20_TradingSystem_M15.v20_runtime.r070_linked_sltp import (
    stage_r070_protect3_cancel_first_once,
)
from V20_TradingSystem_M15.v20_runtime.tests.test_r070_overnight_session import (
    OvernightProtect3Tests,
)


class EndCycle(BaseException):
    pass


class DerivedHaltRecoveryTests(OvernightProtect3Tests):
    def initialize_outer(self, fixture, root):
        instance = root / "robots" / "obv"
        (instance / "safety").mkdir(parents=True)
        (instance / "logs").mkdir()
        fixture.journal.instance_root = instance
        fixture.journal.lock = Mock()
        fixture.sender.auth_path = instance / "safety/v20-live-authorization.json"
        auth = {
            "schema": "v20.08.4.live_authorization.v1",
            "robot_id": "v20-obv",
            "account_sha256": fixture.journal.account_hash,
            "source_commit": "b" * 40,
            "owner_approved": True,
            "execution_mode": "V20_FROZEN_M15_LIVE",
            "risk_fraction": "0.015",
            "initial_stop_atr": "2",
            "signals": "FROZEN_COMPLETED_M15_NEXT_OPEN",
            "symbols": ["CNYRUBF", "GLDRUBF", "IMOEXF", "USDRUBF"],
            "roundtrip_cost_rub": {
                "USDRUBF": "8.34", "CNYRUBF": "2.02",
                "GLDRUBF": "3.64", "IMOEXF": "4.16",
            },
        }
        fixture.sender.auth_path.write_text(json.dumps(auth), encoding="utf-8")
        entry_intent = fixture.store.intent(fixture.key)
        fixture.store.all_intents = Mock(return_value=[{
            "idempotency_key": fixture.key,
            "status": "RECONCILED",
            "broker_order_id": fixture.entry_order.order_id,
            "payload": {
                **entry_intent["payload"],
                "mode": "PRETRADE_NOT_AUTHORIZED",
                "robot_id": "v20-obv",
            },
        }])
        fixture.reader.authenticate = Mock()
        fixture.reader._bound = True
        write_kill_switch(instance, "ARMED", allow_arm=True)
        return instance

    def outer_patches(self, fixture):
        env = {
            "V20_FINAM_ACCOUNT": fixture.reader.account_id,
            "V20_FINAM_TOKEN": "synthetic-token",
            "V20_FINAM_ACCOUNT_SHA256": fixture.reader.account_hash,
        }
        return (
            patch.dict("os.environ", env),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal.__new__",
                  return_value=fixture.journal),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveJournal.__init__",
                  return_value=None),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamAPI",
                  return_value=fixture.reader.api),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter.__new__",
                  return_value=fixture.reader),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20FinamReadAdapter.__init__",
                  return_value=None),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport.__new__",
                  return_value=fixture.sender),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport.__init__",
                  return_value=None),
            patch("V20_TradingSystem_M15.v20_runtime.finam_live.V20LiveTransport._permit",
                  return_value={}),
        )

    def test_actual_derived_outer_full_obv_chain_with_armed_initialized_once(self):
        fixture = self.fixture()
        with TemporaryDirectory(prefix="pg10-4-obv-outer-") as tmp:
            instance = self.initialize_outer(fixture, Path(tmp) / "V20Lab")
            fixture.broker_orders = (fixture.entry_order, fixture.old)
            fixture.quote_calls = []
            fixture.bars = {
                0: [
                    {"timestamp": "2026-12-02T20:45:00+00:00",
                     "open": {"value": "9822.3"}, "high": {"value": "9823.7"},
                     "low": {"value": "9790.0"}, "close": {"value": "9790.0"},
                     "volume": {"value": "1441"}},
                    {"timestamp": "2026-12-03T04:00:00+00:00",
                     "open": {"value": "9818.5"}},
                ],
                1: [
                    {"timestamp": "2026-12-03T06:30:00+00:00",
                     "open": {"value": "9836.0"}, "high": {"value": "9896.9"},
                     "low": {"value": "9831.8"}, "close": {"value": "9883.0"},
                     "volume": {"value": "31995"}},
                    {"timestamp": "2026-12-03T06:45:00+00:00",
                     "open": {"value": "9883.0"}},
                ],
                2: [
                    {"timestamp": "2026-12-03T06:45:00+00:00",
                     "open": {"value": "9883.0"}, "high": {"value": "9908.5"},
                     "low": {"value": "9871.3"}, "close": {"value": "9877.5"},
                     "volume": {"value": "16380"}},
                    {"timestamp": "2026-12-03T07:00:00+00:00",
                     "open": {"value": "9878.8"}},
                ],
                3: [
                    {"timestamp": "2026-12-03T06:45:00+00:00",
                     "open": {"value": "9883.0"}, "high": {"value": "9908.5"},
                     "low": {"value": "9871.3"}, "close": {"value": "9877.5"},
                     "volume": {"value": "16380"}},
                    {"timestamp": "2026-12-03T07:00:00+00:00",
                     "open": {"value": "9878.8"}},
                ],
            }
            for rows in fixture.bars.values():
                rows.insert(0, {
                    "timestamp": "2026-12-02T10:30:00+00:00",
                    "open": {"value": "9757.6"}, "high": {"value": "9772.1"},
                    "low": {"value": "9746.5"}, "close": {"value": "9749.3"},
                    "volume": {"value": "14009"},
                })

            def snapshot(*, now):
                return replace(fixture.snapshot, observed_at=now,
                               orders=tuple(fixture.broker_orders))

            fixture.reader.snapshot = Mock(side_effect=snapshot)

            def request(method, path, *args, **kwargs):
                self.assertEqual(method, "GET")
                self.assertIn("/bars?", path)
                return Response(200, {"symbol": "GLDRUBF@RTSX",
                                      "bars": fixture.bars[fixture.step]}, None)

            fixture.reader.api._request = Mock(side_effect=request)

            def cancel(_account, order_id):
                self.assertEqual(order_id, fixture.old.order_id)
                cancelled = replace(fixture.old, active=False, status="CANCELLED")
                fixture.broker_orders = (fixture.entry_order, cancelled)
                return {}

            fixture.reader.api.cancel_order = Mock(side_effect=cancel)

            def post(_account, wire):
                successor = BrokerOrderView(
                    "new-obv-9802", "WATCHING", True, "SLTP", "GLDRUBF@RTSX",
                    wire["client_order_id"], wire["comment"], wire["side"], wire.copy())
                cancelled = fixture.broker_orders[1]
                fixture.broker_orders = (fixture.entry_order, cancelled, successor)
                return {"order_id": successor.order_id}

            fixture.reader.api.place_sltp_order = Mock(side_effect=post)
            times = [
                datetime(2026, 12, 3, 4, 0, 12, tzinfo=timezone.utc),
                datetime(2026, 12, 3, 6, 45, 23, tzinfo=timezone.utc),
                datetime(2026, 12, 3, 7, 0, 15, tzinfo=timezone.utc),
                datetime(2026, 12, 3, 7, 0, 45, tzinfo=timezone.utc),
            ]
            fixture.step = 0

            class Clock(datetime):
                @classmethod
                def now(cls, tz=None):
                    value = times[fixture.step]
                    return value if tz else value.replace(tzinfo=None)

            def quote(**kwargs):
                fixture.quote_calls.append(times[fixture.step])
                return Decimal("9908.4")

            def sleep(_seconds):
                if fixture.step == len(times) - 1:
                    raise EndCycle
                fixture.step += 1

            patches = self.outer_patches(fixture)
            with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.datetime", Clock
            ), patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                side_effect=sleep,
            ), patch(
                "V20_TradingSystem_M15.v20_runtime.r070_linked_sltp.read_r070_protect3_quote_from_finam",
                side_effect=quote,
            ):
                with self.assertRaises(EndCycle):
                    run(root=instance.parents[1], robot="v20-obv", source="b" * 40)

            states = [json.loads(line)["state"] for line in
                      (instance / "logs/live-m15.jsonl").read_text(
                          encoding="utf-8").splitlines()]
            self.assertEqual(fixture.step, 3)
            self.assertEqual(fixture.quote_calls, [times[2]], states)
            self.assertEqual(fixture.reader.api.cancel_order.call_count, 1)
            self.assertEqual(fixture.reader.api.place_sltp_order.call_count, 1)
            record = fixture.data["r070_protect3:" + fixture.key]
            self.assertEqual(record["state"], "PROTECTED")
            self.assertEqual(record["new_wire"]["sl_price"], {"value": "9802.8"})
            self.assertEqual(record["new_wire"]["tp_price"], {"value": "10025.3"})
            self.assertEqual(record["new_wire"]["quantity_sl"], {"value": "100"})
            self.assertEqual(record["new_wire"]["quantity_tp"], {"value": "100"})
            active = [o for o in fixture.broker_orders if o.active]
            self.assertEqual(len(active), 1)
            self.assertEqual(active[0].status, "WATCHING")
            self.assertEqual(active[0].request["sl_price"], {"value": "9802.8"})
            self.assertEqual(active[0].request["tp_price"], {"value": "10025.3"})
            self.assertEqual(load_kill_switch(instance)[0]["state"], "ARMED")
            states = [json.loads(line)["state"] for line in
                      (instance / "logs/live-m15.jsonl").read_text(
                          encoding="utf-8").splitlines()]
            self.assertEqual(states, [
                "WAIT_NEXT_M15_OPEN", "WAIT_NEXT_M15_OPEN",
                "R070_PROTECT3_REPLACED_NEEDS_NEXT_BROKER_CHECK",
                "WAIT_NEXT_M15_OPEN",
            ])

    def test_actual_derived_outer_friday_saturday_gap_keeps_armed_without_writes(self):
        fixture = self.fixture()
        fixture.store.intent(fixture.key)["payload"]["entry_at"] = "2026-12-04T17:15:00"
        with TemporaryDirectory(prefix="pg10-4-obv-saturday-") as tmp:
            instance = self.initialize_outer(fixture, Path(tmp) / "V20Lab")
            fixture.reader.snapshot = Mock(
                side_effect=lambda *, now: replace(fixture.snapshot, observed_at=now))
            fixture.reader.api._request = Mock(return_value=Response(
                200, {"symbol": "GLDRUBF@RTSX", "bars": [
                    {"timestamp": "2026-12-04T14:15:00+00:00",
                     "open": {"value": "9758.0"}, "high": {"value": "9770.0"},
                     "low": {"value": "9750.0"}, "close": {"value": "9765.0"},
                     "volume": {"value": "200"}},
                    {"timestamp": "2026-12-04T20:30:00+00:00",
                     "open": {"value": "9800.0"}, "high": {"value": "9820.0"},
                     "low": {"value": "9795.0"}, "close": {"value": "9810.0"},
                     "volume": {"value": "100"}},
                    {"timestamp": "2026-12-04T20:45:00+00:00",
                     "open": {"value": "9790.0"}, "high": {"value": "11000.0"},
                     "low": {"value": "9790.0"}, "close": {"value": "9790.0"},
                     "volume": {"value": "1441"}},
                    {"timestamp": "2026-12-05T07:00:00+00:00",
                     "open": {"value": "10130.0"}},
                ]}, None))
            fixture.reader.api.cancel_order = Mock()
            fixture.reader.api.place_sltp_order = Mock()
            observed = datetime(2026, 12, 5, 7, 0, 14, 912980, tzinfo=timezone.utc)

            class Clock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return observed if tz else observed.replace(tzinfo=None)

            patches = self.outer_patches(fixture)
            with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.datetime", Clock
            ):
                result = run(root=instance.parents[1], robot="v20-obv",
                             source="b" * 40, once=True)

            self.assertEqual(result, 0)
            self.assertEqual(load_kill_switch(instance)[0]["state"], "ARMED")
            fixture.reader.api._request.assert_called_once()
            request = fixture.reader.api._request.call_args.args
            self.assertEqual(request[0], "GET")
            self.assertIn("/bars?", request[1])
            fixture.reader.api.cancel_order.assert_not_called()
            fixture.reader.api.place_sltp_order.assert_not_called()
            fixture.store.put.assert_not_called()
            states = [json.loads(line)["state"] for line in
                      (instance / "logs/live-m15.jsonl").read_text(
                          encoding="utf-8").splitlines()]
            self.assertEqual(states, ["WEEKEND_NO_NEW_ENTRIES"])

    def test_actual_derived_outer_get_only_499_recovers_without_rearm(self):
        for failure in ("account", "orders"):
            with self.subTest(failure=failure), TemporaryDirectory(
                    prefix="pg10-4-499-") as tmp:
                fixture = self.fixture()
                instance = self.initialize_outer(fixture, Path(tmp) / "V20Lab")
                calls = []

                def snapshot(*, now):
                    calls.append("account")
                    if len(calls) == 1 and failure == "account":
                        raise FinamError("HTTP_499:/v1/accounts/synthetic")
                    calls.append("orders")
                    if len(calls) == 2 and failure == "orders":
                        raise FinamError("HTTP_499:/v1/accounts/synthetic/orders")
                    return replace(fixture.snapshot, observed_at=now)

                fixture.reader.snapshot = Mock(side_effect=snapshot)
                fixture.reader.api.cancel_order = Mock()
                fixture.reader.api.place_sltp_order = Mock()
                times = [
                    datetime(2026, 12, 3, 10, 13, 45, tzinfo=timezone.utc),
                    datetime(2026, 12, 3, 10, 13, 48, tzinfo=timezone.utc),
                ]
                fixture.step = 0

                class Clock(datetime):
                    @classmethod
                    def now(cls, tz=None):
                        value = times[fixture.step]
                        return value if tz else value.replace(tzinfo=None)

                def sleep(_seconds):
                    if fixture.step == 1:
                        raise EndCycle
                    fixture.step += 1

                patches = self.outer_patches(fixture)
                with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.datetime", Clock
                ), patch(
                    "V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                    side_effect=sleep,
                ):
                    with self.assertRaises(EndCycle):
                        run(root=instance.parents[1], robot="v20-obv", source="b" * 40)

                expected_calls = (["account", "account", "orders"] if failure == "account"
                                  else ["account", "orders", "account", "orders"])
                self.assertEqual(calls, expected_calls)
                self.assertEqual(fixture.reader.api.cancel_order.call_count, 0)
                self.assertEqual(fixture.reader.api.place_sltp_order.call_count, 0)
                self.assertEqual(load_kill_switch(instance)[0]["state"], "ARMED")
                states = [json.loads(line)["state"] for line in
                          (instance / "logs/live-m15.jsonl").read_text(
                              encoding="utf-8").splitlines()]
                self.assertEqual(states, [
                    "FAULT_FINAM_SNAPSHOT_HTTP_499", "WAIT_NEXT_M15_OPEN"])

    def test_persistent_499_has_only_bounded_cadence_faults_and_halted_is_not_rearmed(self):
        fixture = self.fixture()
        with TemporaryDirectory(prefix="pg10-4-499-persistent-") as tmp:
            instance = self.initialize_outer(fixture, Path(tmp) / "V20Lab")
            write_kill_switch(instance, "HALTED")
            fixture.reader.snapshot = Mock(
                side_effect=FinamError("HTTP_499:/v1/accounts/synthetic/orders"))
            fixture.reader.api.cancel_order = Mock()
            fixture.reader.api.place_sltp_order = Mock()
            sleeps = []

            def sleep(seconds):
                sleeps.append(seconds)
                if len(sleeps) == 3:
                    raise EndCycle

            patches = self.outer_patches(fixture)
            with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], patches[7], patch(
                "V20_TradingSystem_M15.v20_runtime.finam_live.time.sleep",
                side_effect=sleep,
            ):
                with self.assertRaises(EndCycle):
                    run(root=instance.parents[1], robot="v20-obv", source="b" * 40)

            self.assertEqual(sleeps, [3, 3, 3])
            self.assertEqual(load_kill_switch(instance)[0]["state"], "HALTED")
            fixture.reader.api.cancel_order.assert_not_called()
            fixture.reader.api.place_sltp_order.assert_not_called()
            states = [json.loads(line)["state"] for line in
                      (instance / "logs/live-m15.jsonl").read_text(
                          encoding="utf-8").splitlines()]
            self.assertEqual(states, ["FAULT_FINAM_SNAPSHOT_HTTP_499"] * 3)

    def test_499_on_cancel_or_post_remains_fail_closed_without_replay(self):
        for phase in ("cancel", "post"):
            with self.subTest(phase=phase):
                fixture = self.fixture()
                at1000 = datetime(2026, 12, 3, 7, 0, 15, tzinfo=timezone.utc)
                boundary = self._trigger_boundary(at1000)
                _, plan = self.prepare(fixture, boundary, at1000, self.quote(at1000))
                before = replace(fixture.snapshot, observed_at=at1000)
                cancelled_order = replace(fixture.old, active=False, status="CANCELLED")
                after_cancel = replace(before, orders=(fixture.entry_order, cancelled_order))
                successor = BrokerOrderView(
                    "new-obv-9802", "WATCHING", True, "SLTP", "GLDRUBF@RTSX",
                    plan.new_wire["client_order_id"], plan.new_wire["comment"],
                    plan.new_wire["side"], plan.new_wire.copy())
                after_new = replace(
                    before, orders=(fixture.entry_order, cancelled_order, successor))
                fixture.reader.snapshot = Mock(side_effect=(before, after_cancel, after_new))
                fixture.reader.api.cancel_order = Mock()
                fixture.reader.api.place_sltp_order = Mock()
                if phase == "cancel":
                    fixture.reader.api.cancel_order.side_effect = FinamError("HTTP_499:cancel")
                else:
                    fixture.reader.api.place_sltp_order.side_effect = FinamError("HTTP_499:post")
                with TemporaryDirectory(prefix="pg10-4-write499-") as tmp:
                    instance = self.initialize_outer(fixture, Path(tmp) / "V20Lab")
                    with self.assertRaises(FinamError):
                        stage_r070_protect3_cancel_first_once(
                            journal=fixture.journal, reader=fixture.reader,
                            entry_key=fixture.key, plan=plan,
                            broker_api=fixture.reader.api, observed_at=at1000,
                            authorized_live_sender=fixture.sender)
                    self.assertEqual(
                        fixture.data["execution_halt"], "PROTECT3_UNPROTECTED_OR_UNKNOWN")
                    with self.assertRaisesRegex(
                            Exception, "ALREADY_ATTEMPTED_NO_REPLAY"):
                        stage_r070_protect3_cancel_first_once(
                            journal=fixture.journal, reader=fixture.reader,
                            entry_key=fixture.key, plan=plan,
                            broker_api=fixture.reader.api, observed_at=at1000,
                            authorized_live_sender=fixture.sender)
                self.assertEqual(fixture.reader.api.cancel_order.call_count, 1)
                self.assertEqual(fixture.reader.api.place_sltp_order.call_count,
                                 0 if phase == "cancel" else 1)

    def _trigger_boundary(self, observed):
        import pandas as pd
        from V20_TradingSystem_M15.v20_runtime.finam_execution import V20M15Boundary
        return V20M15Boundary(
            "GLDRUBF", datetime(2026, 12, 3, 10, 0),
            pd.DataFrame([{
                "Datetime": datetime(2026, 12, 3, 9, 45),
                "Open": 9883.0, "High": 9908.5, "Low": 9871.3,
                "Close": 9877.5, "Volume": 16380}]),
            Decimal("9878.8"), observed)


if __name__ == "__main__":
    unittest.main()
