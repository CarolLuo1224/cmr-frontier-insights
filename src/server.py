"""只读 HTTP API v1（对标参考站）：/api/v1/items、/api/v1/hot-topics、/api/v1/dailies/latest、/llms.txt。"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .store import Store

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def make_handler(data_dir: Path):
    db = data_dir / "cmr.sqlite3"

    class Handler(BaseHTTPRequestHandler):
        def _file(self, path: Path, mime: str):
            if not path.exists():
                self._send(404, {"title": "Not Found"})
                return
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send(self, code: int, obj):
            body = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=60")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            path, qs = parsed.path, parse_qs(parsed.query)
            if path == "/llms.txt":
                body = (
                    "# CMR Frontier Insights\n\n"
                    "> 化学·材料·稀土前沿动态：采集→收录→精选→成刊，开放只读接口。\n\n"
                    "- GET /api/v1/items?mode=selected|all&window=24h|7d&q=关键词\n"
                    "- GET /api/v1/hot-topics\n"
                    "- GET /api/v1/dailies/latest\n"
                    "- 日报 Markdown：data/daily-latest.md\n"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            static = {
                "/": (WEB / "index.html", "text/html; charset=utf-8"),
                "/index.html": (WEB / "index.html", "text/html; charset=utf-8"),
                "/style.css": (WEB / "style.css", "text/css; charset=utf-8"),
                "/app.js": (WEB / "app.js", "application/javascript; charset=utf-8"),
                "/bundle.js": (data_dir / "bundle.js", "application/javascript; charset=utf-8"),
                "/data/bundle.js": (WEB / "data" / "bundle.js", "application/javascript; charset=utf-8"),
                "/data/registry.js": (WEB / "data" / "registry.js", "application/javascript; charset=utf-8"),
                "/favicon.ico": (WEB / "favicon.ico", "image/x-icon"),
            }
            if path in static:
                f, mime = static[path]
                self._file(f, mime)
                return
            if path not in ("/api/v1/items", "/api/v1/hot-topics", "/api/v1/dailies/latest"):
                self._send(404, {"title": "Not Found"})
                return
            store = Store(db)
            try:
                hours = 24 if qs.get("window", ["7d"])[0] == "24h" else 168
                items = store.get_items(hours=hours)
                if path == "/api/v1/items":
                    mode = qs.get("mode", ["selected"])[0]
                    if mode == "selected":
                        items = [i for i in items if i.selected]
                    q = qs.get("q", [""])[0].lower()
                    if q:
                        items = [i for i in items if q in (i.title + i.summary).lower()]
                    try:
                        limit = max(1, min(100, int(qs.get("limit", ["50"])[0])))
                    except ValueError:
                        limit = 50
                    items = items[:limit]
                    self._send(200, {"schemaVersion": 1, "count": len(items),
                                     "items": [i.to_dict() for i in items]})
                elif path == "/api/v1/hot-topics":
                    from .heat.engine import build_leaderboards
                    self._send(200, {"schemaVersion": 1, **build_leaderboards(items)})
                else:
                    latest = data_dir / "daily-latest.md"
                    self._send(200, {"schemaVersion": 1,
                                     "report": latest.read_text(encoding="utf-8") if latest.exists() else ""})
            finally:
                store.close()

    return Handler


def serve(data_dir: str | Path, port: int = 8765) -> None:
    handler = make_handler(Path(data_dir))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"CMR API listening on http://127.0.0.1:{port}")
    httpd.serve_forever()
