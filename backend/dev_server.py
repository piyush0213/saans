"""Local dev server: runs the same Lambda handlers behind plain HTTP on :8787.
Vite proxies /api and /agent here. Usage: python backend/dev_server.py"""
import json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from handlers import api  # noqa: E402


class H(BaseHTTPRequestHandler):
    def _run(self, method):
        u = urlsplit(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        ev = {"rawPath": u.path, "queryStringParameters": dict(parse_qsl(u.query)),
              "requestContext": {"http": {"method": method}},
              "body": self.rfile.read(n).decode() if n else None}
        if u.path.startswith("/agent"):
            from handlers import agent
            r = agent.handler(ev, None)
        else:
            r = api.handler(ev, None)
        body = r["body"].encode()
        self.send_response(r["statusCode"])
        for k, v in (r.get("headers") or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._run("GET")

    def do_POST(self):
        self._run("POST")


if __name__ == "__main__":
    print("Saans dev API on http://localhost:8787")
    ThreadingHTTPServer(("127.0.0.1", 8787), H).serve_forever()
