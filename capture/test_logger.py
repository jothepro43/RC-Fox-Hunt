"""Run from anywhere: python capture/test_logger.py  (no radio or meshtastic library needed)"""
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

import logger

HERE = Path(__file__).parent
FOX = "!a1b2c3d4"
GOOD = {"id": 1, "from": 0xA1B2C3D4, "fromId": FOX, "hopStart": 3, "hopLimit": 3, "rxRssi": -80}
# How a Range Test ping arrives: the library leaves out both hop fields because they are 0.
PING = {"id": 2, "from": 0xA1B2C3D4, "fromId": FOX, "rxRssi": -70, "decoded": {"portnum": "RANGE_TEST_APP"}}
PINGS_OK = [PING, {**PING, "hopStart": 0, "hopLimit": 0}, {**PING, "hopStart": 3, "hopLimit": 3}]
PINGS_BAD = [{**PING, **change} for change in (
    {"hopStart": 3}, {"hopStart": 3, "hopLimit": 2}, {"hopLimit": 2}, {"fromId": "!0badcafe"}, {"viaMqtt": True},
    {"rxRssi": None}, {"decoded": {"portnum": "TEXT_MESSAGE_APP"}}, {"decoded": {}}, {"decoded": None},
)]
CASES = PINGS_OK + PINGS_BAD + [GOOD] + [{**GOOD, **change} for change in (
    {"fromId": "!0badcafe"}, {"viaMqtt": True}, {"viaMQTT": True}, {"hopLimit": 2}, {"hopStart": 0, "hopLimit": 0},
    {"hopStart": 8, "hopLimit": 8}, {"hopStart": None}, {"hopLimit": None}, {"hopStart": 7, "hopLimit": 7},
    {"rxRssi": 0}, {"rxRssi": -160}, {"rxRssi": -161}, {"rxRssi": None}, {"rxRssi": -80.5}, {"hopStart": True, "hopLimit": True},
)]


def node(script, data):
    """Run a script with stops.js and search.js loaded, as index.html does."""
    source = "".join((HERE.parent / f).read_text(encoding="utf-8") + "\n" for f in ("capture/stops.js", "model/search.js"))
    code = source + "const input=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(" + script + "))"
    done = subprocess.run(["node", "-e", code], input=json.dumps(data), capture_output=True, text=True, timeout=30)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


class LoggerTest(unittest.TestCase):
    def sample(self):
        return (HERE / "sample-raw.jsonl").read_text(encoding="utf-8").splitlines()

    def test_sample_gives_three_readings_and_an_empty_stop(self):
        round_, results = logger.replay(self.sample())
        self.assertEqual(round_.team_json(), {"version": 1, "mode": "practice", "stops": [
            {"car": 1, "east_m": 0, "north_m": 0, "direct_dbm": [-93, -90, -92]},
            {"car": 1, "east_m": 30, "north_m": 0, "direct_dbm": []}]})
        self.assertEqual(sum(reason is not None for _, _, reason in results), 6)

    def test_unknown_sender_falls_back_to_node_number(self):
        packet = {**GOOD, "fromId": None}
        self.assertEqual(logger.direct_reading(packet, FOX), (-80, None))

    def test_bad_offsets_and_ids_are_refused(self):
        for east in (-1, 5001, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                logger.Round(FOX).start_stop(east, 0)
        with self.assertRaises(ValueError):
            logger.Round("fox")

    def test_cut_off_last_line_is_ignored_but_other_damage_is_not(self):
        self.assertEqual(len(logger.replay(self.sample() + ['{"event": "pac'])[0].stops), 2)
        with self.assertRaises(ValueError):
            logger.replay(self.sample()[:3] + ["{"] + self.sample()[3:])

    def test_live_session_files_match_and_survive_without_closing(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            session = logger.Session(logger.Round(FOX), Path(folder))
            session.settle(0, 0)
            try:
                session.command("stop 9 9")
                session.command("drop")
                session.command("stop 15 10.5")
                session.packet({**GOOD, "decoded": {"text": "secret"}})
                session.packet(GOOD)
                with self.assertRaises(ValueError):
                    session.command("stop 1 1")
                # Read both files before close(), as after a power cut.
                saved = json.loads(session.json_path.read_text(encoding="utf-8"))
                raw = Path(session.raw.name).read_text(encoding="utf-8")
                self.assertEqual(saved["stops"], [{"car": 1, "east_m": 15, "north_m": 10.5, "direct_dbm": [-80]}])
                self.assertEqual(logger.replay(raw.splitlines())[0].team_json(), saved)
                self.assertNotIn("secret", raw)
            finally:
                session.close()

    def test_zero_hop_range_test_pings(self):
        for packet in PINGS_OK:
            self.assertEqual(logger.direct_reading(packet, FOX), (-70, None), packet)
        for packet in PINGS_BAD:
            self.assertIsNone(logger.direct_reading(packet, FOX)[0], packet)

    def test_range_test_ping_survives_replay(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            session = logger.Session(logger.Round(FOX), Path(folder))
            session.settle(0, 0)
            session.command("stop 0 0")
            session.packet(PING)
            session.close()
            raw = Path(session.raw.name).read_text(encoding="utf-8")
            self.assertEqual(session.round.stops[0]["direct_dbm"], [-70])
            self.assertEqual(logger.replay(raw.splitlines())[0].team_json(), session.round.team_json())

    def test_stored_packets_never_reach_a_stop(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as screen:
            session = logger.Session(logger.Round(FOX), Path(folder))
            with self.assertRaises(ValueError):
                session.command("stop 0 0")
            # A burst that is still arriving when the minimum wait is over.
            burst = threading.Thread(target=lambda: [
                (session.packet({**PING, "id": 100 + n}), time.sleep(0.05)) for n in range(10)])
            burst.start()
            session.settle(least=0.1, quiet=0.3, most=5)
            burst.join()
            session.command("stop 0 0")
            session.packet({**PING, "id": 105})  # a stored packet heard again
            session.packet({**PING, "id": 200, "rxRssi": -44})
            session.close()
            raw = Path(session.raw.name).read_text(encoding="utf-8")
            self.assertEqual(session.round.stops[0]["direct_dbm"], [-44])
            self.assertEqual(logger.replay(raw.splitlines())[0].team_json(), session.round.team_json())
            self.assertIn("Ignored 10 packets", screen.getvalue())

    def test_settle_gives_up_if_the_burst_never_ends(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            session = logger.Session(logger.Round(FOX), Path(folder))
            with self.assertRaises(ValueError):
                session.settle(least=0, quiet=9, most=0.2)
            session.close()

    def test_too_close_warning(self):
        near = {k: v for k, v in GOOD.items() if k != "rxRssi"}  # an RSSI of 0 arrives as a missing field
        relayed = {**near, "hopLimit": 2}
        for packets, warns_now, warns_at_end in (
            ([near], True, True), ([{**near, "rxRssi": 0}], True, True), ([near, {**GOOD, "id": 2}], True, False),
            ([GOOD], False, False), ([relayed], False, False), ([{**near, "fromId": "!0badcafe"}], False, False), ([], False, False),
        ):
            with self.subTest(packets=packets), tempfile.TemporaryDirectory() as folder:
                screen = io.StringIO()
                with contextlib.redirect_stdout(screen):
                    session = logger.Session(logger.Round(FOX), Path(folder))
                    session.settle(0, 0)
                    session.command("stop 5 5")
                    for packet in packets:
                        session.packet(packet)
                    session.command("done")
                    session.close()
                self.assertEqual("VERY CLOSE" in screen.getvalue(), warns_now)
                self.assertEqual("fox WAS heard" in screen.getvalue(), warns_at_end)
                # The shared format gains no extra fields.
                self.assertEqual(set(session.round.team_json()["stops"][0]), {"car", "east_m", "north_m", "direct_dbm"})

    @unittest.skipUnless(shutil.which("node"), "Node.js not installed")
    def test_same_decisions_as_stops_js(self):
        expected = node(f"input.map(p=>directReading(p,{json.dumps(FOX)}))", CASES)
        self.assertEqual([logger.direct_reading(p, FOX)[0] for p in CASES], expected)

    @unittest.skipUnless(shutil.which("node"), "Node.js not installed")
    def test_field_log_and_model_accept_the_output(self):
        data = logger.replay(self.sample())[0].team_json()
        self.assertEqual(node("parseLog(input)", data), data["stops"])
        self.assertEqual(node("estimate(parseLog(input))", data)[0]["best"]["signal"], -92)


if __name__ == "__main__":
    unittest.main()
