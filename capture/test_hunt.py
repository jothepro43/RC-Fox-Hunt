# Run: python3 -m unittest discover capture
import json, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from hunt import Hunt, direct_reading

class Tests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        self.now, self.n = 1000.0, 0; self.h = Hunt(self.dir.name, "!f0", lambda: self.now)
    def fox(self, dbm, **kw):
        self.n += 1
        self.h.packet({"fromId": "!f0", "id": self.n, "portnum": "RANGE_TEST_APP", "hopStart": 0, "hopLimit": 0, "rxRssi": dbm, "text": "seq", **kw})
    def up(self): self.h.connection(True); self.now += 3

    def test_shared_cases(self):
        with open(os.path.join(HERE, "packet-cases.json")) as f:
            for c in json.load(f): self.assertEqual(direct_reading(c["packet"], "!f0"), c["dbm"], c["name"])
    def test_stop_takes_three_and_saves(self):
        self.up(); self.fox(-50); self.h.start(0, 10)
        for d in (-60, -61, -62, -63): self.now += 3; self.fox(d)
        self.assertEqual(self.h.stops, [{"car": 1, "east_m": 0, "north_m": 10, "direct_dbm": [-60, -61, -62]}])
        self.assertEqual(Hunt(self.dir.name, "!f0").stops, self.h.stops)  # survives a restart
    def test_replayed_burst_is_never_used(self):
        self.h.connection(True)
        for _ in range(30): self.now += .1; self.fox(-20)
        with self.assertRaises(ValueError): self.h.start(0, 0)
        self.assertIsNone(self.h.last_fox)
        self.now += 2.5; self.h.start(0, 0); self.fox(-80)
        self.assertEqual(self.h.active["direct_dbm"], [-80])
    def test_busy_channel_still_becomes_ready(self):
        self.h.connection(True)
        for _ in range(16): self.now += 1; self.fox(-50)
        self.assertTrue(self.h.ready())
    def test_duplicate_and_relayed_are_skipped(self):
        self.up(); self.h.start(0, 0); self.fox(-60); self.n -= 1; self.fox(-60); self.fox(-30, hopStart=3, hopLimit=2)
        self.assertEqual(self.h.active["direct_dbm"], [-60])
    def test_timeout_records_a_silent_stop(self):
        self.up(); self.h.start(5, 5); self.now += 31; self.fox(-60)
        self.assertEqual(self.h.stops[0]["direct_dbm"], [])
    def test_unplugging_keeps_what_arrived(self):
        self.up(); self.h.start(5, 5); self.fox(-60); self.h.connection(False)
        self.assertEqual(self.h.stops[0]["direct_dbm"], [-60]); self.assertEqual(self.h.state()["radio"], "off")
    def test_new_round_keeps_the_old_file(self):
        self.up(); self.h.start(1, 1); self.h.finish(); old = self.h.path; self.h.new_round()
        self.assertNotEqual(old, self.h.path); self.assertTrue(os.path.exists(old)); self.assertEqual(self.h.stops, [])
    def test_area_is_saved_and_checked(self):
        self.h.set_course(60, 45.5)
        again = Hunt(self.dir.name, "!f0"); self.assertEqual(again.state()["course"], {"east_m": 60, "north_m": 45.5})
        self.assertEqual(again.path, self.h.path); self.assertNotIn("course", again.export())  # shared format unchanged
        for bad in (None, 4, 5001, "60", float("nan")):
            with self.assertRaises(ValueError): self.h.set_course(bad, 20)
    def test_bad_positions(self):
        self.up()
        for bad in (None, "3", -1, 5001, True, float("nan")):
            with self.assertRaises(ValueError): self.h.start(bad, 0)
    def test_strangers_contents_are_not_logged(self):
        self.up(); self.h.packet({"fromId": "!aa", "id": 9, "portnum": "TEXT_MESSAGE_APP", "text": "private words", "rxRssi": -90})
        with open(os.path.join(self.dir.name, "packets.jsonl")) as f: self.assertNotIn("private words", f.read())

if __name__ == "__main__": unittest.main()
