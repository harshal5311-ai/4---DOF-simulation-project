"""Simple localhost UI: live webcam QR scanner + scan log.

Run:   python web_scanner.py
Open:  http://localhost:5000
"""
import argparse
import json
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import cv2
import numpy as np

import db
from scanner import decode_frame, draw_box, parse_payload

lock = threading.Lock()
latest_jpeg = None
running = True
camera_error = None


def placeholder(text):
    img = np.full((360, 480, 3), 30, np.uint8)
    cv2.putText(img, text, (20, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    return cv2.imencode(".jpg", img)[1].tobytes()


def camera_loop(index, cooldown):
    """Read webcam, detect QR codes, log scans, keep latest JPEG for streaming."""
    global latest_jpeg, camera_error
    backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
    cap = cv2.VideoCapture(index, backend)
    if not cap.isOpened():
        cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        camera_error = f"Could not open camera {index}. Try --camera 1"
        print("[ERROR]", camera_error)
        with lock:
            latest_jpeg = placeholder("Camera not available")
        return

    detector = cv2.QRCodeDetector()
    last_logged = {}
    print(f"[INFO] Camera {index} opened")

    while running:
        ok, frame = cap.read()
        if not ok:
            time.sleep(0.05)
            continue

        for text, pts in decode_frame(frame, detector):
            data = parse_payload(text)
            oid = str(data.get("id", text))
            draw_box(frame, pts, data.get("name") or oid)
            now = time.time()
            if now - last_logged.get(oid, 0) > cooldown:
                last_logged[oid] = now
                count = db.log_scan(data, text)
                print(f"[SCAN] {oid} (scan #{count})")

        jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
        with lock:
            latest_jpeg = jpg
        time.sleep(0.02)

    cap.release()


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QR Scan Log</title>
<style>
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f4f5f7;color:#1f2933}
  header{background:#fff;border-bottom:1px solid #e1e4e8;padding:14px 24px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
  h1{font-size:18px;margin:0}
  .stats{font-size:14px;color:#52606d}
  .stats b{color:#1f2933}
  main{display:grid;grid-template-columns:minmax(300px,480px) 1fr;gap:20px;padding:20px 24px;align-items:start}
  @media(max-width:900px){main{grid-template-columns:1fr}}
  .card{background:#fff;border:1px solid #e1e4e8;border-radius:10px;overflow:hidden}
  .card h2{font-size:14px;margin:0;padding:12px 16px;border-bottom:1px solid #e1e4e8;display:flex;justify-content:space-between;align-items:center}
  .cam img{display:block;width:100%;background:#000}
  #last{padding:12px 16px;font-size:14px;border-top:1px solid #e1e4e8;color:#52606d}
  .btns{padding:12px 16px;border-top:1px solid #e1e4e8;display:flex;gap:8px;flex-wrap:wrap}
  .btn{font-size:13px;padding:7px 12px;border:1px solid #cbd2d9;border-radius:6px;background:#fff;color:#1f2933;text-decoration:none;cursor:pointer}
  .btn:hover{background:#f0f2f5}
  .log{max-height:calc(100vh - 150px);overflow:auto}
  table{width:100%;border-collapse:collapse;font-size:14px}
  th{position:sticky;top:0;background:#fafbfc;text-align:left;padding:10px 12px;border-bottom:1px solid #e1e4e8;font-weight:600;color:#52606d}
  td{padding:9px 12px;border-bottom:1px solid #f0f2f5;white-space:nowrap}
  tr.new td{background:#e6f6ec;animation:fade 3s forwards}
  @keyframes fade{to{background:transparent}}
  .empty{padding:40px;text-align:center;color:#7b8794}
  .id{font-family:ui-monospace,Consolas,monospace;font-size:13px}
</style></head>
<body>
<header>
  <h1>QR Scan Log</h1>
  <div class="stats">Total scans: <b id="ts">0</b> &middot; Unique objects: <b id="to">0</b></div>
</header>
<main>
  <div class="card cam">
    <h2>Live camera</h2>
    <img src="/video_feed" alt="Webcam">
    <div id="last">Show a QR code to the camera…</div>
    <div class="btns">
      <a class="btn" href="/export/scans" download="scans.csv">Download scan log (CSV)</a>
      <a class="btn" href="/export/objects" download="objects.csv">Download objects (CSV)</a>
    </div>
  </div>
  <div class="card">
    <h2>Scanned logs <span class="stats" id="upd"></span></h2>
    <div class="log"><table>
      <thead><tr><th>#</th><th>Time</th><th>Object ID</th><th>Name</th><th>Category</th><th>Location</th></tr></thead>
      <tbody id="rows"></tbody>
    </table><div class="empty" id="empty">No scans yet. Hold a QR code up to the camera.</div></div>
  </div>
</main>
<script>
  const esc = s => String(s ?? "-").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  let lastId = null;
  async function refresh(){
    try{
      const d = await (await fetch("/api/scans")).json();
      document.getElementById("ts").textContent = d.total_scans;
      document.getElementById("to").textContent = d.total_objects;
      document.getElementById("empty").style.display = d.scans.length ? "none" : "block";
      const prev = lastId;
      document.getElementById("rows").innerHTML = d.scans.map(s =>
        `<tr class="${prev !== null && s.id > prev ? "new" : ""}">
          <td>${s.id}</td><td>${esc(s.scanned_at.replace("T"," "))}</td>
          <td class="id">${esc(s.object_id)}</td><td>${esc(s.name)}</td>
          <td>${esc(s.category)}</td><td>${esc(s.location)}</td></tr>`).join("");
      if(d.scans.length){
        lastId = d.scans[0].id;
        const s = d.scans[0];
        document.getElementById("last").innerHTML = "Last scan: <b>" + esc(s.name || s.object_id) + "</b> at " + esc(s.scanned_at.split("T")[1]);
      }
      document.getElementById("upd").textContent = "updated " + new Date().toLocaleTimeString();
    }catch(e){}
  }
  refresh(); setInterval(refresh, 1500);
</script>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype, extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                self._send(PAGE, "text/html; charset=utf-8")
            elif path == "/api/scans":
                self._send(json.dumps({
                    "total_scans": db.total_scans(),
                    "total_objects": db.total_objects(),
                    "scans": db.recent_scans(200),
                }), "application/json")
            elif path in ("/export/scans", "/export/objects"):
                table = path.rsplit("/", 1)[1]
                self._send(db.table_as_csv(table), "text/csv; charset=utf-8",
                           {"Content-Disposition": f'attachment; filename="{table}.csv"'})
            elif path == "/video_feed":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                while running:
                    with lock:
                        jpg = latest_jpeg
                    if jpg:
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                    time.sleep(0.04)
            else:
                self.send_error(404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass


def main():
    global running
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0, help="webcam index")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--cooldown", type=float, default=3.0,
                    help="seconds before the same object is logged again")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    db.init_db()
    threading.Thread(target=camera_loop, args=(args.camera, args.cooldown), daemon=True).start()

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    url = f"http://localhost:{args.port}"
    print(f"\n QR Scan Log running at {url}   (Ctrl+C to stop)\n")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        running = False
        server.server_close()


if __name__ == "__main__":
    main()
