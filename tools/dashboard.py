#!/usr/bin/env python3
"""Progress dashboard for the downloads started by tools/start_downloads.sh.

Reads the _download_status.json that every download_dataset.py process publishes in its
dataset directory and renders one HTML page (progress, speed, ETA, last log lines).

  --static-out PATH   rewrite PATH every --interval seconds, so the page can be read as a
                      plain file; the notebook's JupyterLab serves ~/work through its
                      /files/ route. The page reloads itself with <meta refresh>.
  --listen HOST:PORT  also serve the same page live at http://HOST:PORT/ (plus
                      /status.json and /log/<dataset>) for use over an SSH port forward.

At least one of the two is required.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HEAD = """<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="__REFRESH__">
<title>hello-llm 数据下载看板</title>
<style>
  body { font: 14px/1.5 -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; margin: 24px; color: #1f2328; }
  h1 { font-size: 20px; margin: 0 0 4px; }
  .sub { color: #656d76; margin-bottom: 18px; }
  table { border-collapse: collapse; width: 100%; }
  th, td { border: 1px solid #d0d7de; padding: 6px 10px; text-align: left; vertical-align: top; }
  th { background: #f6f8fa; font-weight: 600; }
  tr.run td:first-child { border-left: 4px solid #0969da; }
  tr.ok td:first-child { border-left: 4px solid #1a7f37; }
  tr.bad td:first-child { border-left: 4px solid #cf222e; }
  tr.stale td:first-child { border-left: 4px solid #9a6700; }
  tfoot td { font-weight: 600; background: #f6f8fa; }
  .dim { color: #656d76; font-size: 12px; }
  .bar { height: 6px; background: #eff2f5; border-radius: 3px; margin-top: 4px; min-width: 160px; }
  .bar div { height: 100%; background: #0969da; border-radius: 3px; }
  tr.ok .bar div { background: #1a7f37; } tr.bad .bar div { background: #cf222e; }
  pre { background: #f6f8fa; border: 1px solid #d0d7de; padding: 8px 10px; font: 12px/1.45 ui-monospace, Consolas, monospace;
        white-space: pre-wrap; word-break: break-all; margin: 4px 0 16px; }
  h2 { font-size: 15px; margin: 22px 0 6px; }
</style></head><body>
<h1>hello-llm 数据下载看板</h1>
<div class="sub">更新于 __NOW__（每 __REFRESH__ 秒自动刷新）</div>
"""

TAIL = "</body></html>\n"


def load_statuses(data_root):
    rows = []
    for p in sorted(Path(data_root, "raw").glob("*/_download_status.json")):
        try:
            rows.append(json.loads(p.read_text()))
        except (OSError, ValueError):
            pass
    return rows


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def age(ts):
    """Seconds since an ISO timestamp; None if it cannot be parsed."""
    try:
        return (dt.datetime.now().astimezone() - dt.datetime.fromisoformat(ts)).total_seconds()
    except (TypeError, ValueError):
        return None


def gb(b):
    return "%.1f" % (b / 1e9)


def hms(sec):
    if sec is None:
        return "-"
    sec = int(sec)
    return "%dh%02dm" % (sec // 3600, sec % 3600 // 60) if sec >= 3600 else "%dm%02ds" % (sec // 60, sec % 60)


def classify(s):
    """CSS class and human-readable state for one dataset."""
    if s["state"] == "finished_ok":
        return "ok", "完成，全部文件校验通过"
    if s["state"] == "finished_with_errors":
        return "bad", "结束，但有 %d 个文件失败" % s["files_failed"]
    a = age(s.get("updated"))
    if a is not None and a < 90 and alive(s.get("pid")):
        return "run", "下载中"
    return "stale", "未在运行（状态已 %s 秒未更新；重跑 tools/start_downloads.sh 可续传）" % ("?" if a is None else int(a))


def tail(path, n=8):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 16384))
            lines = f.read().decode("utf-8", "replace").strip().splitlines()
        return lines[-n:]
    except OSError:
        return ["(没有日志)"]


def render(data_root, refresh):
    rows = load_statuses(data_root)
    tot = dict(ok=0, total=0, bytes=0, speed=0.0)
    trs, logs = [], []
    for s in rows:
        done_b = s["bytes_complete"] + s["bytes_partial"]
        pct = 100.0 * done_b / s["bytes_total"] if s["bytes_total"] else 0.0
        tot["ok"] += s["files_ok"]
        tot["total"] += s["files_total"]
        tot["bytes"] += done_b
        tot["speed"] += s["speed_bps"]
        cls, label = classify(s)
        trs.append(
            "<tr class='%s'><td>%s</td><td>%s</td><td>%s</td>"
            "<td>%d / %d 已校验<br><span class='dim'>进行中 %d，失败 %d</span></td>"
            "<td>%s / %s GB<div class='bar'><div style='width:%.2f%%'></div></div></td>"
            "<td>%.1f MB/s</td><td>%s</td><td>%s</td></tr>"
            % (cls, html.escape(s["name"]), s["source"], html.escape(s["repo"]),
               s["files_ok"], s["files_total"], s["files_in_progress"], s["files_failed"],
               gb(done_b), gb(s["bytes_total"]), pct, s["speed_bps"] / 1e6, hms(s.get("eta_sec")), label)
        )
        log = tail(Path(data_root, "logs", s["name"] + ".log"))
        logs.append("<h2>%s</h2><pre>%s</pre>" % (html.escape(s["name"]), html.escape("\n".join(log))))
    total_bytes = sum(s["bytes_total"] for s in rows)
    body = (
        "<table><thead><tr><th>数据集</th><th>来源</th><th>仓库</th><th>文件（已校验 / 总数）</th>"
        "<th>已下载 / 总大小</th><th>速度</th><th>预计剩余</th><th>状态</th></tr></thead><tbody>"
        + "".join(trs)
        + "</tbody><tfoot><tr><td colspan='3'>合计 %d 个数据集</td><td>%d / %d</td><td>%s / %s GB</td>"
          "<td>%.1f MB/s</td><td></td><td></td></tr></tfoot></table>"
        % (len(rows), tot["ok"], tot["total"], gb(tot["bytes"]), gb(total_bytes), tot["speed"] / 1e6)
    )
    note = ("<h2>最近日志</h2>" + "".join(logs)) if logs else "<p>还没有任何下载状态文件。</p>"
    now = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
    return HEAD.replace("__REFRESH__", str(refresh)).replace("__NOW__", now) + body + note + TAIL


class Handler(BaseHTTPRequestHandler):
    data_root = "."
    refresh = 10

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            body, ctype = render(self.data_root, self.refresh).encode(), "text/html; charset=utf-8"
        elif path == "/status.json":
            body = json.dumps(load_statuses(self.data_root), ensure_ascii=False, indent=1).encode()
            ctype = "application/json"
        elif path.startswith("/log/"):
            name = os.path.basename(path[5:])
            body = ("\n".join(tail(os.path.join(self.data_root, "logs", name + ".log"), 200)) + "\n").encode()
            ctype = "text/plain; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # keep the log quiet
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-root", default="/opt/dpcvol/models/hello-llm-data")
    ap.add_argument("--interval", type=int, default=10, help="seconds between page refreshes")
    ap.add_argument("--static-out", default=None, help="HTML file to keep rewriting")
    ap.add_argument("--listen", default=None, help="HOST:PORT to serve the page on")
    args = ap.parse_args()
    if not args.static_out and not args.listen:
        ap.error("need --static-out and/or --listen")

    if args.listen:
        host, port = args.listen.rsplit(":", 1)
        Handler.data_root, Handler.refresh = args.data_root, args.interval
        server = ThreadingHTTPServer((host, int(port)), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    while True:
        if args.static_out:
            page = render(args.data_root, args.interval)
            tmp = args.static_out + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(page)
            os.replace(tmp, args.static_out)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
