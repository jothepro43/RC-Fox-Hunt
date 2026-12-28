"""Hunt state: which packets count, and which stop they belong to. No radio or web code here."""
import json, os, threading, time

def direct_reading(p, fox):
    """RSSI in dBm if this packet came straight from the fox, else None. Same rule as stops.js."""
    if not fox or p.get("fromId") != fox or p.get("viaMqtt"): return None
    start, limit, rssi = p.get("hopStart"), p.get("hopLimit"), p.get("rxRssi")
    if p.get("portnum") == "RANGE_TEST_APP": start, limit = start or 0, limit or 0  # the library omits zeros
    if not isinstance(start, int) or not 0 <= start <= 7 or limit != start: return None
    if start == 0 and p.get("portnum") != "RANGE_TEST_APP": return None
    return rssi if isinstance(rssi, int) and -160 <= rssi < 0 else None

class Hunt:
    TARGET, TIMEOUT = 3, 30       # readings per stop, seconds to wait for them
    QUIET, MAX_DRAIN = 2, 15      # seconds; see ready()

    def __init__(self, folder, fox, clock=time.time):
        self.folder, self.fox, self.clock = folder, fox, clock
        self.lock = threading.RLock()
        self.connected_at = self.last_any = self.active = self.last_fox = None
        self.settled = False
        os.makedirs(folder, exist_ok=True)
        self.settings, self.course = os.path.join(folder, "settings.json"), {"east_m": 30, "north_m": 20}
        if os.path.exists(self.settings):
            with open(self.settings) as f: self.course = json.load(f)["course"]
        rounds = sorted(f for f in os.listdir(folder) if f.startswith("round-") and f.endswith(".json"))
        if rounds:                # carry on after a restart or power cut
            self.path = os.path.join(folder, rounds[-1])
            with open(self.path) as f: self.stops = json.load(f)["stops"]
        else: self.new_round()

    def new_round(self):
        with self.lock:
            if self.active: raise ValueError("Finish the current stop first.")
            stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(self.clock())); n = 0
            while os.path.exists(path := os.path.join(self.folder, f"round-{stamp}-{n:02d}.json")): n += 1
            self.path, self.stops = path, []
            self.save()

    def export(self): return {"version": 1, "mode": "field", "stops": self.stops}

    def save(self): self.write(self.path, self.export())

    @staticmethod
    def write(path, data):        # write then swap, so a power cut can't leave half a file
        with open(path + ".tmp", "w") as f: json.dump(data, f, indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(path + ".tmp", path)

    def set_course(self, east, north):
        """Size of the area the model searches, measured from the southwest corner."""
        with self.lock:
            for v in (east, north):
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not 5 <= v <= 5000: raise ValueError("Each side must be 5 to 5,000 meters.")
            self.course = {"east_m": east, "north_m": north}
            self.write(self.settings, {"course": self.course})

    def connection(self, up):
        with self.lock:
            self.connected_at, self.last_any, self.settled = (self.clock() if up else None), None, False
            if not up: self.finish()

    def ready(self):
        """The radio replays packets it saved while unplugged. Wait for that burst to end."""
        if self.connected_at is None: return False
        now = self.clock()
        if now - max(self.connected_at, self.last_any or 0) >= self.QUIET or now - self.connected_at >= self.MAX_DRAIN:
            self.settled = True   # stays ready until the radio disconnects
        return self.settled

    def packet(self, p):
        with self.lock:
            now, live = self.clock(), self.ready()
            self.tick()
            dbm = direct_reading(p, self.fox); used = False
            if dbm is not None and live:
                self.last_fox = {"dbm": dbm, "snr": p.get("rxSnr"), "at": now}
                a = self.active
                if a and p.get("id") not in a["ids"]:
                    a["ids"].append(p.get("id")); a["direct_dbm"].append(dbm); used = True
            self.last_any = now
            # Other people's packets are logged as signal data only, never their contents.
            row = {"t": round(now, 3), "stop": len(self.stops) + 1 if self.active else None, "used": used,
                   "replay": not live, "round": os.path.basename(self.path),
                   **{k: p.get(k) for k in ("fromId", "id", "portnum", "hopStart", "hopLimit", "rxRssi", "rxSnr", "rxTime", "viaMqtt")}}
            if p.get("fromId") == self.fox: row["text"] = p.get("text")
            with open(os.path.join(self.folder, "packets.jsonl"), "a") as f:
                f.write(json.dumps(row) + "\n"); f.flush(); os.fsync(f.fileno())
            if self.active and len(self.active["direct_dbm"]) >= self.TARGET: self.finish()

    def start(self, east, north):
        with self.lock:
            self.tick()
            for v in (east, north):
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 5000: raise ValueError("Positions must be 0 to 5,000 meters.")
            if self.active: raise ValueError("Already listening at a stop.")
            if not self.ready(): raise ValueError("The radio isn't ready yet.")
            if len(self.stops) >= 500: raise ValueError("Start a new round after 500 stops.")
            self.active = {"east_m": east, "north_m": north, "direct_dbm": [], "ids": [], "at": self.clock()}

    def finish(self):
        with self.lock:
            a, self.active = self.active, None
            if a:
                self.stops.append({"car": 1, "east_m": a["east_m"], "north_m": a["north_m"], "direct_dbm": a["direct_dbm"]})
                self.save()

    def cancel(self):
        with self.lock: self.active = None

    def undo(self):
        with self.lock:
            if self.active: raise ValueError("Finish the current stop first.")
            if self.stops: self.stops.pop(); self.save()

    def tick(self):
        with self.lock:
            if self.active and self.clock() - self.active["at"] >= self.TIMEOUT: self.finish()

    def state(self):
        with self.lock:
            self.tick(); now, a = self.clock(), self.active
            return {"radio": "off" if self.connected_at is None else "ready" if self.ready() else "settling",
                    "fox": self.last_fox and {**self.last_fox, "age": round(now - self.last_fox["at"], 1)},
                    "active": a and {"east_m": a["east_m"], "north_m": a["north_m"], "direct_dbm": a["direct_dbm"], "left": max(0, round(self.TIMEOUT - (now - a["at"])))},
                    "target": self.TARGET, "course": self.course, "round": os.path.basename(self.path), "stops": self.stops}
