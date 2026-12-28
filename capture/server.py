"""Runs on the UNO Q: logs the USB radio and serves the phone page.
   python capture/server.py --fox '!xxxxxxxx' [--port 8080] [--data ~/fox-hunt/data]"""
import argparse, glob, json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from hunt import Hunt

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = {"/": ("phone.html", "text/html"), "/search.js": ("../model/search.js", "text/javascript")}

def normalize(p):
    # Read hop fields from the raw packet: the library's dict drops zeros, which hides 0/0.
    raw, d = p["raw"], p.get("decoded", {})
    return {"fromId": p.get("fromId") or f"!{getattr(raw, 'from'):08x}", "id": raw.id, "portnum": d.get("portnum"), "hopStart": raw.hop_start,
            "hopLimit": raw.hop_limit, "rxRssi": raw.rx_rssi, "rxSnr": raw.rx_snr, "rxTime": raw.rx_time,
            "viaMqtt": raw.via_mqtt, "text": d.get("text")}

def radio_loop(hunt):
    from pubsub import pub
    import meshtastic.serial_interface as serial
    lost = threading.Event()
    def on_packet(packet, interface):
        try: hunt.packet(normalize(packet))
        except Exception as e: print("packet error:", repr(e), flush=True)
    def on_lost(interface): lost.set()
    pub.subscribe(on_packet, "meshtastic.receive"); pub.subscribe(on_lost, "meshtastic.connection.lost")
    while True:
        iface = None
        try:
            ports = sorted(glob.glob("/dev/serial/by-id/*")) or sorted(glob.glob("/dev/ttyACM*"))
            if not ports: raise OSError("no USB radio found")
            lost.clear(); iface = serial.SerialInterface(ports[0])
            hunt.connection(True); print("radio connected:", ports[0], flush=True)
            while not lost.wait(1) and os.path.exists(ports[0]): pass
            print("radio lost", flush=True)
        except Exception as e: print("radio:", e, flush=True)
        hunt.connection(False)
        try: iface and iface.close()
        except Exception: pass
        time.sleep(3)

def handler(hunt):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def reply(self, code, body, kind="application/json", extra=()):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code); self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data))); self.send_header("Cache-Control", "no-store")
            for k, v in extra: self.send_header(k, v)
            self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            if self.path in FILES:
                name, kind = FILES[self.path]
                with open(os.path.join(HERE, name), "rb") as f: self.reply(200, f.read(), kind)
            elif self.path == "/api/state": self.reply(200, hunt.state())
            elif self.path == "/export.json":
                with hunt.lock: body, name = json.dumps(hunt.export(), indent=2).encode(), os.path.basename(hunt.path)
                self.reply(200, body, extra=[("Content-Disposition", f'attachment; filename="{name}"')])
            else: self.reply(404, {"error": "Not found"})
        def do_POST(self):
            # Requiring JSON stops other websites from posting here through your browser.
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json": return self.reply(415, {"error": "Send JSON."})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if size > 10000: raise ValueError("Too large.")
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict): raise ValueError("Send a JSON object.")
                act = {"/api/start": lambda: hunt.start(body.get("east_m"), body.get("north_m")), "/api/finish": hunt.finish,
                       "/api/course": lambda: hunt.set_course(body.get("east_m"), body.get("north_m")),
                       "/api/cancel": hunt.cancel, "/api/undo": hunt.undo, "/api/new": hunt.new_round}.get(self.path)
                if not act: return self.reply(404, {"error": "Not found"})
                act(); self.reply(200, hunt.state())
            except ValueError as e: self.reply(400, {"error": str(e)})
    return H

if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--fox", required=True); a.add_argument("--port", type=int, default=8080)
    a.add_argument("--data", default="~/fox-hunt/data"); a = a.parse_args()
    hunt = Hunt(os.path.expanduser(a.data), a.fox)
    threading.Thread(target=radio_loop, args=(hunt,), daemon=True).start()
    print("serving on port", a.port, flush=True)
    ThreadingHTTPServer(("0.0.0.0", a.port), handler(hunt)).serve_forever()
