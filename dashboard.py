"""Export an offline report, or run a local-only live viewer with AWS credentials."""

import json, pathlib, sys, re, secrets
from http.server import HTTPServer, BaseHTTPRequestHandler


def render(live=""):
    rows = [json.loads(f.read_text()) for f in sorted(pathlib.Path(".").glob("result-*.json"))]
    if "--sample" in sys.argv:
        rows = json.loads(pathlib.Path("samples/runs.json").read_text())
    data = json.dumps(rows).replace("<", "\\u003c")
    return (
        pathlib.Path("web/index.html")
        .read_text()
        .replace("/*DATA*/[]", data)
        .replace("LIVE_KEY", live)
    )


if __name__ == "__main__" and "--serve" not in sys.argv:
    pathlib.Path("insightflow.html").write_text(render())
    print("Open locally:", pathlib.Path("insightflow.html").resolve())
elif __name__ == "__main__":
    import lab

    cfg = lab.config()
    token = secrets.token_hex(24)
    jobs = set()

    class Viewer(BaseHTTPRequestHandler):
        def reply(self, data, kind="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data.encode())

        def do_GET(self):
            if self.headers.get("Host") != "127.0.0.1:8777":
                return self.send_error(403)
            if self.path == "/":
                return self.reply(render(token), "text/html")
            if self.headers.get("X-Lab") == token and self.path[1:] in jobs:
                return self.reply(json.dumps(lab.result(cfg, self.path[1:])))
            self.send_error(404)

        def do_POST(self):
            if (
                self.headers.get("X-Lab") != token
                or self.headers.get("Origin") != "http://127.0.0.1:8777"
            ):
                return self.send_error(403)
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 50000:
                return self.send_error(400)
            req = json.loads(self.rfile.read(length))
            if req["mode"] not in lab.MODES or not 1 <= len(req["text"].encode()) <= 12000:
                return self.send_error(400)
            info = lab.submit(cfg, req["mode"], req["text"])
            jobs.add(info["job"])
            self.reply(json.dumps(info))

    print("Open http://127.0.0.1:8777  |  Ctrl+C to stop")
    HTTPServer(("127.0.0.1", 8777), Viewer).serve_forever()
