"""Log RSSI from the search car's radio (Radio 2) at parked stops.

Live:    python logger.py --port COM10 --fox '!a1b2c3d4'
Replay:  python logger.py --replay sample-raw.jsonl

Every packet's radio details go straight to a raw .jsonl log, including rejected
packets and the reason. The team JSON is rewritten after every change, so a crash
or a lost link never costs more than the packet in flight.
"""
import argparse
import json
import math
import os
import re
import sys
import threading
import time
from pathlib import Path

TARGET = 3  # readings to aim for at each stop
# Message contents and positions are deliberately left out of the raw log.
RAW_FIELDS = ("id", "from", "fromId", "hopStart", "hopLimit", "rxRssi", "rxSnr", "viaMqtt", "relayNode")


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def sender(packet):
    if packet.get("fromId"):
        return packet["fromId"]
    # The library has no fromId for a node it has not met yet.
    return f"!{packet['from']:08x}" if is_int(packet.get("from")) else None


def direct_reading(packet, fox_id):
    """Return (rssi, None) or (None, reason). Same rules as directReading in stops.js."""
    if sender(packet) != fox_id:
        return None, "not the fox"
    if packet.get("viaMqtt") or packet.get("viaMQTT"):
        return None, "came through the internet"
    start, limit = packet.get("hopStart"), packet.get("hopLimit")
    if not is_int(start) or not 1 <= start <= 7:
        return None, "no usable hop information"
    if limit != start:
        return None, "relayed, or hop information missing"
    rssi = packet.get("rxRssi")
    if not is_int(rssi) or not -160 <= rssi < 0:
        return None, "no usable RSSI"
    return rssi, None


class Round:
    """One hunt round. Live logging and replay both go through here."""

    def __init__(self, fox_id, mode="field", car=1):
        if not re.fullmatch(r"![0-9a-f]{8}", fox_id or ""):
            raise ValueError("Fox ID must look like !a1b2c3d4.")
        if mode not in ("field", "practice"):
            raise ValueError("Mode must be field or practice.")
        if car not in (1, 2, 3):
            raise ValueError("Use car 1, 2 or 3.")
        self.fox_id, self.mode, self.car = fox_id, mode, car
        self.stops, self.open, self.seen = [], False, set()

    def start_stop(self, east, north):
        if not all(math.isfinite(v) and 0 <= v <= 5000 for v in (east, north)):
            raise ValueError("Offsets must be between 0 and 5000 meters.")
        if len(self.stops) >= 500:
            raise ValueError("500 stops maximum. Start a new round.")
        east, north = (int(v) if v == int(v) else v for v in (east, north))
        self.stops.append({"car": self.car, "east_m": east, "north_m": north, "direct_dbm": []})
        self.open = True

    def end_stop(self):
        self.open = False

    def drop_stop(self):
        if not self.stops:
            raise ValueError("No stop to drop.")
        self.stops.pop()
        self.open = False

    def add(self, packet):
        """Offer a packet to the open stop. Return (rssi, None) or (None, reason)."""
        rssi, reason = direct_reading(packet, self.fox_id)
        if reason:
            return None, reason
        if not is_int(packet.get("id")) or packet["id"] == 0:
            return None, "no packet ID"
        if packet["id"] in self.seen:
            return None, "duplicate packet ID"
        # Also counts packets heard while driving, so a late copy cannot land in a stop.
        self.seen.add(packet["id"])
        if not self.open:
            return None, "no stop open (car moving)"
        readings = self.stops[-1]["direct_dbm"]
        if len(readings) >= 100:
            return None, "stop already has 100 readings"
        readings.append(rssi)
        return rssi, None

    def team_json(self):
        return {"version": 1, "mode": self.mode, "stops": self.stops}


def save_json(round_, path):
    """Write the shared team format, replacing the old file in one step."""
    temp = path.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(round_.team_json(), f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def replay(lines):
    """Rebuild a round from a raw log, applying the packet rules again."""
    round_, results = None, []
    lines = [line for line in lines if line.strip()]
    for number, line in enumerate(lines, 1):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if number == len(lines):  # power was cut in the middle of the last write
                break
            raise ValueError(f"Raw log line {number} is damaged.")
        kind = event["event"]
        if kind == "round":
            round_ = Round(event["fox"], event["mode"], event["car"])
        elif round_ is None:
            raise ValueError("Raw log does not begin with a round line.")
        elif kind == "stop":
            round_.start_stop(event["east_m"], event["north_m"])
        elif kind == "end":
            round_.end_stop()
        elif kind == "drop":
            round_.drop_stop()
        elif kind == "packet":
            results.append((event["packet"], *round_.add(event["packet"])))
    if round_ is None:
        raise ValueError("Raw log is empty.")
    return round_, results


class Session:
    """A live round: updates the Round and both files together."""

    def __init__(self, round_, folder):
        folder.mkdir(parents=True, exist_ok=True)
        name = f"fox-{round_.mode}-{time.strftime('%Y%m%d-%H%M%S')}"
        self.round, self.lock = round_, threading.Lock()
        self.json_path = folder / f"{name}.json"
        self.raw = open(folder / f"{name}-raw.jsonl", "x", encoding="utf-8")
        self.write("round", fox=round_.fox_id, mode=round_.mode, car=round_.car)

    def write(self, event, **data):
        self.raw.write(json.dumps({"event": event, "time": round(time.time(), 3), **data}) + "\n")
        self.raw.flush()
        os.fsync(self.raw.fileno())

    def packet(self, packet):
        with self.lock:
            if self.raw.closed:
                return
            kept = {k: packet[k] for k in RAW_FIELDS if k in packet}
            rssi, reason = self.round.add(kept)
            stop = len(self.round.stops) if self.round.open else None
            self.write("packet", stop=stop, rejected=reason, packet=kept)
            if reason:
                if reason != "not the fox":
                    print(f"  skipped: {reason}")
                return
            save_json(self.round, self.json_path)
            count = len(self.round.stops[-1]["direct_dbm"])
            print(f"  {rssi} dBm  ({count} of {TARGET})" + ("  ready to move on" if count == TARGET else ""))

    def command(self, text):
        """Run one typed command. Return False to quit."""
        words = text.split()
        with self.lock:
            if words[:1] == ["stop"] and len(words) == 3:
                east, north = float(words[1]), float(words[2])
                if self.round.open:
                    raise ValueError("Type done before starting another stop.")
                self.round.start_stop(east, north)
                self.write("stop", east_m=east, north_m=north)
                print(f"Stop {len(self.round.stops)} open. Stay parked.")
            elif words == ["done"]:
                if not self.round.open:
                    raise ValueError("No stop is open.")
                self.round.end_stop()
                self.write("end")
                print(f"Stop {len(self.round.stops)} saved: {self.round.stops[-1]['direct_dbm']}")
            elif words == ["drop"]:
                self.round.drop_stop()
                self.write("drop")
                print("Last stop removed.")
            elif words == ["quit"]:
                return False
            elif words:
                raise ValueError("Commands: stop EAST NORTH, done, drop, quit")
            if words:
                save_json(self.round, self.json_path)
        return True

    def close(self):
        with self.lock:
            self.raw.close()
            if self.round.stops:
                save_json(self.round, self.json_path)
                print(f"Team JSON: {self.json_path}")
            print(f"Raw log:   {self.raw.name}")


def run_live(args):
    from meshtastic.serial_interface import SerialInterface
    from pubsub import pub

    session = Session(Round(args.fox.lower(), args.mode, args.car), Path(args.out))

    def on_packet(packet, interface):
        session.packet(packet)

    def on_lost(interface):
        print("\n*** RADIO DISCONNECTED. Type quit, reconnect it and start again. ***")

    radio = None
    try:
        print("Connecting to the radio...")
        radio = SerialInterface(devPath=args.port)
        own_id = (radio.getMyUser() or {}).get("id")
        if own_id == session.round.fox_id:
            raise ValueError("This radio IS the fox. Connect the search car's radio instead.")
        pub.subscribe(on_packet, "meshtastic.receive")
        pub.subscribe(on_lost, "meshtastic.connection.lost")
        print(f"Listening on {own_id}. Commands: stop EAST NORTH, done, drop, quit")
        while True:
            try:
                if not session.command(input("> ")):
                    break
            except ValueError as error:
                print(error)
            except (EOFError, KeyboardInterrupt):
                break
    finally:
        session.close()
        if radio:
            pub.unsubAll()
            radio.close()


def run_replay(args):
    with open(args.replay, encoding="utf-8") as f:
        round_, results = replay(f)
    for packet, rssi, reason in results:
        print(f"packet {packet.get('id')}: " + (f"skipped, {reason}" if reason else f"{rssi} dBm"))
    target = Path(args.replay).with_suffix(".json")
    save_json(round_, target)
    print(f"Team JSON: {target}")


def main():
    parser = argparse.ArgumentParser(description="Log fox signal strength at parked stops.")
    parser.add_argument("--replay", metavar="RAW_LOG", help="rebuild the team JSON from a raw log; needs no radio")
    parser.add_argument("--fox", help="the fox's node ID, such as !a1b2c3d4")
    parser.add_argument("--port", help="Radio 2's serial port, such as COM10 or /dev/ttyACM0")
    parser.add_argument("--mode", choices=("field", "practice"), default="field")
    parser.add_argument("--car", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--out", default=str(Path(__file__).parent / "logs"))
    args = parser.parse_args()
    if not args.replay and not (args.fox and args.port):
        parser.error("live logging needs --fox and --port")
    try:
        (run_replay if args.replay else run_live)(args)
    except Exception as error:  # a plain message is more use in a field than a traceback
        sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
