"""
手書き文字データセット作成用サーバ (port 8086)

- GET  /         : index.html を返す
- GET  /counts   : 各ラベルの現在件数を JSON で返す
- POST /save     : {label: int, pixels: [0/1, ...]} を CSV に追記

CSV 形式: label,p0,p1,...,p143  (9*16=144 ピクセル, 0=背景 / 1=インク)
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX_PATH = os.path.join(HERE, "index.html")
EDIT_PATH = os.path.join(HERE, "edit.html")
PREDICT_PATH = os.path.join(HERE, "predict.html")
CSV_PATH = os.path.join(HERE, "dataset.csv")

GRID_W = 9
GRID_H = 16
PIXELS = GRID_W * GRID_H  # 144

PORT = 8086
HOST = "0.0.0.0"

_lock = threading.Lock()


def read_rows() -> list[tuple[int, list[int]]]:
    """Return [(label, pixels[144]), ...] from the CSV. Invalid rows are skipped."""
    rows: list[tuple[int, list[int]]] = []
    if not os.path.exists(CSV_PATH):
        return rows
    with open(CSV_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) != PIXELS + 1:
                continue
            try:
                label = int(parts[0])
                bits = [1 if int(p) else 0 for p in parts[1:]]
            except ValueError:
                continue
            if 0 <= label <= 9:
                rows.append((label, bits))
    return rows


def count_labels() -> list[int]:
    counts = [0] * 10
    for label, _ in read_rows():
        counts[label] += 1
    return counts


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[{self.address_string()}] {fmt % args}")

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, path: str) -> None:
        try:
            with open(path, "rb") as f:
                body = f.read()
        except FileNotFoundError:
            self.send_error(404, os.path.basename(path) + " not found")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send_html(INDEX_PATH)
            return

        if self.path in ("/edit", "/edit.html"):
            self._send_html(EDIT_PATH)
            return

        if self.path in ("/predict", "/predict.html"):
            self._send_html(PREDICT_PATH)
            return

        if self.path == "/counts":
            self._send_json(200, {"counts": count_labels()})
            return

        if self.path == "/data":
            with _lock:
                rows = read_rows()
            items = [{"i": i, "label": lbl, "pixels": bits} for i, (lbl, bits) in enumerate(rows)]
            self._send_json(200, {"items": items})
            return

        self.send_error(404, "Not Found")

    def do_POST(self):
        if self.path not in ("/save", "/delete"):
            self.send_error(404, "Not Found")
            return

        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 1024 * 1024:
            self._send_json(400, {"error": "bad content length"})
            return

        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "invalid json"})
            return

        if self.path == "/delete":
            indices = data.get("indices")
            if not isinstance(indices, list) or not all(isinstance(i, int) and i >= 0 for i in indices):
                self._send_json(400, {"error": "indices must be a list of non-negative ints"})
                return
            drop = set(indices)
            with _lock:
                rows = read_rows()
                kept = [r for i, r in enumerate(rows) if i not in drop]
                deleted = len(rows) - len(kept)
                tmp_path = CSV_PATH + ".tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    for label, bits in kept:
                        f.write(f"{label}," + ",".join(str(b) for b in bits) + "\n")
                os.replace(tmp_path, CSV_PATH)
                counts = count_labels()
            self._send_json(200, {"ok": True, "deleted": deleted, "counts": counts})
            return

        # /save
        label = data.get("label")
        pixels = data.get("pixels")
        if not isinstance(label, int) or not (0 <= label <= 9):
            self._send_json(400, {"error": "invalid label"})
            return
        if not isinstance(pixels, list) or len(pixels) != PIXELS:
            self._send_json(400, {"error": f"pixels must be a list of {PIXELS} values"})
            return
        bits = []
        for p in pixels:
            if p not in (0, 1, True, False):
                self._send_json(400, {"error": "pixels must be 0/1"})
                return
            bits.append(1 if p else 0)

        row = f"{label}," + ",".join(str(b) for b in bits) + "\n"
        with _lock:
            with open(CSV_PATH, "a", encoding="utf-8") as f:
                f.write(row)
            counts = count_labels()

        self._send_json(200, {"ok": True, "counts": counts})


def main() -> None:
    print(f"Serving on http://{HOST}:{PORT}")
    print(f"CSV: {CSV_PATH}")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
