"""Local browser workspace for maimai-charting. No cloud, accounts or remote file paths."""
import argparse
import importlib.util
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import time
import webbrowser

from chart_review import BLOCKING, blocks_export, run
from project_lessons import match_rows, validate_lessons
from quick_lint import sections

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 160 * 1024 * 1024
STATIC = {"/": ("studio/index.html", "text/html"), "/app.js": ("studio/app.js", "text/javascript"),
          "/ui.css": ("studio/ui.css", "text/css"), "/bear.svg": ("studio/bear.svg", "image/svg+xml")}


def inspect_score(payload, geometry=None):
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("请先选取 maidata.txt，或在编辑区粘贴 simai。")
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > 500_000:
        raise ValueError("谱面过长，请拆分到单一难度后再检查。")
    slots, issues = sections(text)
    if issues:
        raise ValueError(str(issues))
    choices = [k for k, body in slots if body.strip()]
    if not choices:
        raise ValueError("没有可检查的难度，请确认 &inote_N= 后有音符。")
    chosen = payload.get("slot") or ("inote_5" if "inote_5" in choices else choices[0])
    if chosen not in choices:
        raise ValueError("找不到选择的难度，请重新选择。")
    diff = None if chosen == "chart" else int(chosen[6:])
    draft = bool(payload.get("draft"))
    try:
        report, plain = run(text, draft=draft, difficulty=diff, geometry=geometry, pseudo_each=not draft)
    except ValueError as exc:
        message = str(exc)
        loc = re.search(r"cell (\d+):", message)
        line = None
        if loc:
            body = dict(slots)[chosen]
            base = 0 if diff is None else re.search(r"(?m)^[ \t]*&"+chosen+r"=", text).end()
            cell = int(loc[1])
            body = re.sub(r"(?m)^[ \t]*\|\|[^\r\n]*", lambda m: " "*len(m[0]), body) if not draft else body
            cells = body.split(",")
            start = base + sum(len(c)+1 for c in cells[:cell-1])
            token = cells[cell-1]
            line = 1 + text.count("\n", 0, start+len(token)-len(token.lstrip()))
        issue = dict(error=message, line=line, slots=choices, selected=chosen)
        if message.startswith("missing standalone E"):
            body = dict(slots)[chosen]
            base = 0 if diff is None else re.search(r"(?m)^[ \t]*&"+chosen+r"=", text).end()
            commented = re.sub(r"(?m)^[ \t]*\|\|[^\r\n]*", lambda m: " "*len(m[0]), body)
            end = base + len(commented.rstrip())
            issue["append_at"] = end
        return issue
    rows = validate_lessons(payload.get("lessons", []))
    if len(json.dumps(rows, ensure_ascii=False).encode()) > 256000:
        raise ValueError("经验记录超过 256000 字节，请仅选取相关条目。")
    report["lessons"] = match_rows(report, rows)
    for row in report["lessons"]["matches"]:
        for hit in row["occurrences"]:
            hit["source"] = [report["source_cells"][n] for n in hit["cells"]]
    report["slots"], report["selected"] = choices, chosen
    for flag in report["flags"]:
        code = flag["code"]
        level = "risk"
        if code in BLOCKING:
            level = "block"
        elif code in ("launch_contact", "path_launch", "fan_manual") or (
                code == "repeat_or_overlap" and flag["gap_s"] > 0):
            level = "info"
        flag["level"] = level
    report["blocked"] = blocks_export(report)
    if draft and not report["blocked"]:
        report["plain"] = plain
    return report


def audio_plan(data):
    from audio_review import decode_local
    from audio_plan import analyze, MAX_SECONDS
    with tempfile.TemporaryDirectory(prefix="maimai-audio-") as tmp:
        path = Path(tmp)/"input"
        path.write_bytes(data)
        samples = decode_local(path, 0, MAX_SECONDS+1)
    return analyze(samples)


class StudioServer(HTTPServer):
    def __init__(self, port=0, geometry=None):
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = "http://127.0.0.1:" + str(self.server_port)
        self.key = secrets.token_urlsafe(24)
        self.geometry = geometry
        self.last = time.monotonic()
        self.finished = False
        self.timeout = 1


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def reply(self, value, status=200, mime="application/json"):
        if not isinstance(value, bytes):
            value = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; media-src blob:; "
                         "style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(value)))
        self.end_headers()
        self.wfile.write(value)

    def host_ok(self):
        return self.headers.get("Host") == self.server.origin[7:]

    def do_GET(self):
        if not self.host_ok():
            return self.reply({}, 403)
        if self.path not in STATIC:
            return self.reply({}, 404)
        name, mime = STATIC[self.path]
        data = (ROOT/name).read_bytes()
        if self.path == "/":
            data = data.replace(b"__STUDIO_KEY__", self.server.key.encode())
        self.reply(data, mime=mime)

    def do_POST(self):
        if (not self.host_ok() or self.headers.get("Origin") != self.server.origin
                or self.headers.get("X-Studio-Key") != self.server.key):
            return self.reply({}, 403)
        self.server.last = time.monotonic()
        try:
            n = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= n <= (LIMIT if self.path == "/audio" else 4_000_000):
                return self.reply(dict(error="文件过大，请缩小后重试。"), 413)
            raw = self.rfile.read(n)
            if len(raw) != n:
                return self.reply(dict(error="文件传输未完成，请重试。"), 400)
            if self.path == "/check":
                obj = json.loads(raw)
                if not isinstance(obj, dict):
                    raise ValueError("请传入谱面数据。")
                return self.reply(inspect_score(obj, self.server.geometry))
            if self.path == "/validate":
                rows = validate_lessons(json.loads(raw))
                if len(json.dumps(rows, ensure_ascii=False, indent=2).encode()) > 256000:
                    raise ValueError("复盘文件超过 256000 字节，请减少记录。")
                return self.reply(dict(ok=True))
            if self.path == "/audio":
                return self.reply(audio_plan(raw))
            if self.path == "/start":
                missing = [m for m in ("numpy", "scipy") if importlib.util.find_spec(m) is None]
                if not shutil.which("ffmpeg"):
                    missing.append("FFmpeg")
                return self.reply(dict(missing=missing, geometry=bool(self.server.geometry),
                    example=(ROOT/"assets/gesture-ab.draft.txt").read_text("utf8"),
                    lessons=json.loads((ROOT/"assets/lessons.example.json").read_text("utf8"))))
            if self.path == "/quit":
                self.server.finished = True
                return self.reply(dict(ok=True))
            return self.reply({}, 404)
        except (ValueError, ImportError, OSError, TypeError, KeyError, ArithmeticError, RecursionError) as exc:
            self.reply(dict(error=str(exc)[:450]), 400)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--geometry", type=Path, help="trusted local MaiMuriDX source")
    args = ap.parse_args()
    with StudioServer(geometry=args.geometry) as server:
        print("maimai-charting  v2.5.0   " + server.origin, flush=True)
        if not args.no_browser:
            webbrowser.open(server.origin)
        try:
            while not server.finished and time.monotonic() - server.last < 3600:
                server.handle_request()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
