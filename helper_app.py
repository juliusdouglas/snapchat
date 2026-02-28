import json
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from main import SnapscoreTracker

INDEX_HTML = """<!doctype html>
<html lang=\"en\">
  <head>
    <meta charset=\"utf-8\" />
    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
    <title>Snapscore Helper</title>
    <style>
      body { font-family: Arial, sans-serif; max-width: 680px; margin: 2rem auto; padding: 0 1rem; }
      form { display: grid; gap: 0.75rem; }
      input { padding: 0.55rem; font-size: 1rem; }
      button { padding: 0.65rem; font-size: 1rem; cursor: pointer; }
      .msg { margin: 1rem 0; padding: 0.75rem; border-radius: 6px; }
      .ok { background: #e8f7ea; color: #1f6b2b; }
      .err { background: #fdeaea; color: #8a1f1f; }
      code { background: #f4f4f4; padding: 0.15rem 0.3rem; border-radius: 3px; }
    </style>
  </head>
  <body>
    <h1>Snapscore Helper App</h1>
    <p>Submit a username + score and this app writes to <code>logs/&lt;username&gt;_logs.csv</code>.</p>
    {message_block}
    <form method=\"post\" action=\"/submit\">
      <label>Username</label>
      <input name=\"username\" placeholder=\"alexxmcclain\" required />

      <label>Snapscore</label>
      <input name=\"snapscore\" type=\"number\" min=\"0\" placeholder=\"919702\" required />

      <label>Time (optional: YYYY-MM-DD HH:MM:SS)</label>
      <input name=\"time\" placeholder=\"2026-02-28 18:30:00\" />

      <button type=\"submit\">Log Score</button>
    </form>
  </body>
</html>
"""


def validate_payload(username: str, snapscore_raw: str, custom_time: str):
    if not username:
        return False, "Username is required.", None

    try:
        snapscore = int(snapscore_raw)
    except (TypeError, ValueError):
        return False, "Snapscore must be an integer.", None

    if snapscore < 0:
        return False, "Snapscore cannot be negative.", None

    if custom_time:
        try:
            datetime.strptime(custom_time, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False, "Time must be in YYYY-MM-DD HH:MM:SS format.", None

    return True, "", snapscore


def render_index(message: str = "", success: bool = True) -> bytes:
    if message:
        klass = "ok" if success else "err"
        message_block = f'<div class="msg {klass}">{message}</div>'
    else:
        message_block = ""

    return INDEX_HTML.format(message_block=message_block).encode("utf-8")


class HelperHandler(BaseHTTPRequestHandler):
    def _send_response(self, code: int, body: bytes, content_type: str):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self._send_response(200, render_index(), "text/html; charset=utf-8")
            return

        self._send_response(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self):
        path = urlparse(self.path).path
        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length)

        if path == "/submit":
            form = parse_qs(raw_body.decode("utf-8"))
            username = form.get("username", [""])[0].strip()
            snapscore_raw = form.get("snapscore", [""])[0].strip()
            custom_time = form.get("time", [""])[0].strip()

            valid, error_message, snapscore = validate_payload(username, snapscore_raw, custom_time)
            if not valid:
                self._send_response(400, render_index(error_message, success=False), "text/html; charset=utf-8")
                return

            tracker = SnapscoreTracker()
            if custom_time:
                tracker.add_row(username, snapscore, custom_date=custom_time)
            else:
                tracker.add_row(username, snapscore)

            message = f"Logged {snapscore:,} for {username}."
            self._send_response(200, render_index(message, success=True), "text/html; charset=utf-8")
            return

        if path == "/api/log-score":
            try:
                payload = json.loads(raw_body.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                error = json.dumps({"ok": False, "error": "Invalid JSON payload."}).encode("utf-8")
                self._send_response(400, error, "application/json")
                return

            username = str(payload.get("username", "")).strip()
            snapscore_raw = str(payload.get("snapscore", "")).strip()
            custom_time = str(payload.get("time", "")).strip()

            valid, error_message, snapscore = validate_payload(username, snapscore_raw, custom_time)
            if not valid:
                error = json.dumps({"ok": False, "error": error_message}).encode("utf-8")
                self._send_response(400, error, "application/json")
                return

            tracker = SnapscoreTracker()
            if custom_time:
                tracker.add_row(username, snapscore, custom_date=custom_time)
            else:
                tracker.add_row(username, snapscore)

            response = json.dumps(
                {
                    "ok": True,
                    "username": username,
                    "snapscore": snapscore,
                    "time": custom_time or None,
                }
            ).encode("utf-8")
            self._send_response(200, response, "application/json")
            return

        self._send_response(404, b"Not found", "text/plain; charset=utf-8")


def run(host: str = "0.0.0.0", port: int = 8000):
    server = HTTPServer((host, port), HelperHandler)
    print(f"Helper app running on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run()
