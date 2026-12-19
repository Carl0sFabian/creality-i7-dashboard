#!/usr/bin/env python3
"""Panel local para Creality SparkX i7 (Klipper/Moonraker). Solo libreria estandar.
Uso:  python server.py          -> datos reales (edita config.json con las IP)
      python server.py --demo   -> datos simulados para ver el panel
"""
import json, sys, time, threading, urllib.request, urllib.parse, random, math, os, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

BASE = os.path.dirname(os.path.abspath(__file__))
DEMO = "--demo" in sys.argv
CFG = json.load(open(os.path.join(BASE, "config.json"), encoding="utf-8"))
STATE, RAW, LOCK = {}, {}, threading.Lock()

BASE_OBJS = ["print_stats", "display_status", "virtual_sdcard", "extruder", "heater_bed",
             "fan", "gcode_move", "motion_report", "idle_timeout", "webhooks"]
EXTRA_RE = re.compile(r"box|cfs|filament|material|chamber|temperature_sensor|heater_generic|temperature_fan|mcu", re.I)


def get(p, path, timeout=3):
    url = f"http://{p['ip']}:{p.get('moonraker_port', 7125)}{path}"
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())["result"]


def q(names):
    return "/printer/objects/query?" + "&".join(urllib.parse.quote(n) for n in names)


def normalize(p, st, extras, hist, totals, cam, hist_series):
    ps, ds, vs = st.get("print_stats", {}), st.get("display_status", {}), st.get("virtual_sdcard", {})
    ex, bed = st.get("extruder", {}), st.get("heater_bed", {})
    mr, gm, fan = st.get("motion_report", {}), st.get("gcode_move", {}), st.get("fan", {})
    state = ps.get("state", "standby")
    prog = vs.get("progress", ds.get("progress", 0)) or 0
    dur = ps.get("print_duration", 0) or 0
    eta = (dur / prog - dur) if (state == "printing" and prog > 0.01) else None
    chamber = None
    for name, d in extras.items():
        if "chamber" in name.lower() and isinstance(d, dict) and "temperature" in d:
            chamber = {"c": d.get("temperature"), "t": d.get("target")}
            break
    info = ps.get("info") or {}
    pos = gm.get("gcode_position") or [0, 0, 0, 0]
    return {
        "id": p["id"], "name": p["name"], "ip": p["ip"], "online": True, "error": None,
        "state": state, "message": ps.get("message", ""),
        "filename": ps.get("filename", ""), "progress": prog,
        "print_duration": dur, "total_duration": ps.get("total_duration", 0), "eta": eta,
        "layer": info.get("current_layer"), "total_layer": info.get("total_layer"),
        "nozzle": {"c": ex.get("temperature"), "t": ex.get("target")},
        "bed": {"c": bed.get("temperature"), "t": bed.get("target")},
        "chamber": chamber,
        "speed": mr.get("live_velocity"), "flow": mr.get("live_extruder_velocity"),
        "speed_factor": gm.get("speed_factor"), "extrude_factor": gm.get("extrude_factor"),
        "fan": fan.get("speed"), "z": pos[2] if len(pos) > 2 else None,
        "filament_mm": ps.get("filament_used", 0),
        "extras": extras, "history": hist, "totals": totals, "camera": cam,
        "fluidd": f"http://{p['ip']}:{p.get('fluidd_port', 4408)}",
        "series": list(hist_series), "ts": time.time(),
    }


def poll_real(p):
    series, objs, last_list, hist, totals, last_h, cam = [], None, 0, [], {}, 0, p.get("camera_url") or None
    while True:
        try:
            now = time.time()
            if objs is None or now - last_list > 60:
                allobjs = get(p, "/printer/objects/list")["objects"]
                objs = [o for o in allobjs if o in BASE_OBJS or EXTRA_RE.search(o)]
                with LOCK:
                    RAW[p["id"]] = {"objects": allobjs}
                last_list = now
            data = get(p, q(objs))["status"]
            extras = {k: v for k, v in data.items() if k not in BASE_OBJS}
            if now - last_h > 30:
                try:
                    hist = get(p, "/server/history/list?limit=8&order=desc")["jobs"]
                    totals = get(p, "/server/history/totals")["job_totals"]
                except Exception:
                    pass
                if not cam:
                    try:
                        w = get(p, "/server/webcams/list")["webcams"]
                        if w:
                            u = w[0].get("stream_url", "")
                            cam = u if u.startswith("http") else f"http://{p['ip']}:{p.get('fluidd_port', 4408)}{u}"
                    except Exception:
                        pass
                last_h = now
            e, b = data.get("extruder", {}), data.get("heater_bed", {})
            ch = next((d.get("temperature") for n, d in extras.items() if "chamber" in n.lower() and isinstance(d, dict)), None)
            series.append([e.get("temperature"), b.get("temperature"), ch]); series[:] = series[-150:]
            s = normalize(p, data, extras, hist, totals, cam, series)
            with LOCK:
                STATE[p["id"]] = s
                RAW.setdefault(p["id"], {})["last"] = data
        except Exception as ex:
            with LOCK:
                old = STATE.get(p["id"], {})
                STATE[p["id"]] = {**old, "id": p["id"], "name": p["name"], "ip": p["ip"], "online": False,
                                  "state": "offline", "error": str(ex)[:160], "ts": time.time(),
                                  "fluidd": f"http://{p['ip']}:{p.get('fluidd_port', 4408)}"}
        time.sleep(CFG.get("poll_seconds", 2))


# ---------------- modo demo ----------------
def poll_demo(p, idx):
    random.seed(idx * 7)
    series, t0 = [], time.time()
    files = ["Soporte_auriculares_PLA.gcode", "Engranaje_planetario_0.2mm.gcode"]
    hist = [
        {"filename": "Llavero_logo_4col.gcode", "status": "completed", "print_duration": 2410, "filament_used": 5120, "end_time": time.time() - 3600},
        {"filename": "Caja_Arduino_tapa.gcode", "status": "completed", "print_duration": 9800, "filament_used": 21500, "end_time": time.time() - 30000},
        {"filename": "Pieza_prueba.gcode", "status": "cancelled", "print_duration": 640, "filament_used": 1100, "end_time": time.time() - 90000},
        {"filename": "Maceta_vase_mode.gcode", "status": "completed", "print_duration": 15200, "filament_used": 33800, "end_time": time.time() - 150000},
    ]
    totals = {"total_jobs": 87 - idx * 12, "total_time": 640000 - idx * 90000, "total_print_time": 600000 - idx * 85000,
              "total_filament_used": 1.9e6 - idx * 3e5, "longest_job": 52000}
    slots = [
        {"slot": "A", "type": "PLA", "name": "Blanco", "color": "#f2f2f2", "remain": 82},
        {"slot": "B", "type": "PLA", "name": "Negro", "color": "#1c1c1c", "remain": 64},
        {"slot": "C", "type": "PETG", "name": "Rojo", "color": "#d93a3a", "remain": 31},
        {"slot": "D", "type": "PLA", "name": "Azul", "color": "#2f6fe0", "remain": 9 if idx == 0 else 95},
    ]
    while True:
        t = time.time() - t0
        printing = (idx == 0) or (int(t // 40) % 2 == 0)
        prog = ((t * 0.004 + idx * 0.37) % 1) if printing else 1.0
        nz = (215 + random.uniform(-1, 1)) if printing else max(28, 215 - (t % 40) * 6)
        bd = (60 + random.uniform(-.4, .4)) if printing else 32
        ch = 34 + prog * 6 if printing else 29
        series.append([nz, bd, ch]); series[:] = series[-150:]
        dur = prog * 11000
        st = {"print_stats": {"state": "printing" if printing else "standby", "filename": files[idx] if printing else "",
                              "print_duration": dur, "total_duration": dur + 300, "filament_used": prog * 18500,
                              "info": {"current_layer": int(prog * 240), "total_layer": 240}},
              "virtual_sdcard": {"progress": prog if printing else 0},
              "extruder": {"temperature": nz, "target": 215 if printing else 0},
              "heater_bed": {"temperature": bd, "target": 60 if printing else 0},
              "fan": {"speed": 0.7 if printing else 0},
              "gcode_move": {"gcode_position": [100, 100, prog * 48, 0], "speed_factor": 1.0, "extrude_factor": 1.0},
              "motion_report": {"live_velocity": random.uniform(120, 190) if printing else 0, "live_extruder_velocity": random.uniform(4, 9) if printing else 0}}
        extras = {"heater_generic chamber_heater": {"temperature": ch, "target": 0},
                  "cfs": {"temperature": 31.5, "humidity": 24 + idx * 3, "slots": slots}}
        s = normalize(p, st, extras, hist, totals, None, series)
        with LOCK:
            STATE[p["id"]] = s
        time.sleep(CFG.get("poll_seconds", 2))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*"); self.send_header("Access-Control-Allow-Private-Network", "true"); self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*"); self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*"); self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", "0"); self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ("/", "/index.html"):
            self.send(200, open(os.path.join(BASE, "index.html"), "rb").read(), "text/html")
        elif u.path == "/three.min.js":
            self.send(200, open(os.path.join(BASE, "three.min.js"), "rb").read(), "application/javascript")
        elif u.path == "/api/status":
            with LOCK:
                self.send(200, json.dumps({"demo": DEMO, "printers": [STATE.get(p["id"], {"id": p["id"], "name": p["name"], "online": False, "state": "offline", "error": "Conectando..."}) for p in CFG["printers"]]}))
        elif u.path == "/api/raw":
            with LOCK:
                self.send(200, json.dumps(RAW, indent=2))
        else:
            self.send(404, '{"error":"not found"}')


if __name__ == "__main__":
    for i, p in enumerate(CFG["printers"]):
        threading.Thread(target=(poll_demo if DEMO else poll_real), args=(p, i) if DEMO else (p,), daemon=True).start()
    port = CFG.get("port", 8080)
    print(f"Panel listo: http://localhost:{port}   ({'DEMO' if DEMO else 'datos reales'})")
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
