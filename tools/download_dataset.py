#!/usr/bin/env python3
"""Resumable, parallel dataset downloader with integrity verification.

Downloads a subset of a Hugging Face dataset to local disk and checks every file
against the sha256 published in the dataset's file manifest. Two byte sources:

  hf  Hugging Face itself, or a mirror: $HF_ENDPOINT (default https://hf-mirror.com).
      The manifest comes from the same endpoint's tree API (LFS sha256).
  ms  ModelScope's copy of the same repo id (fast inside the campus network).
      The manifest comes from ModelScope's tree API, which publishes the same
      sha256. When the HF API is reachable the two manifests are cross-checked and
      the run aborts if any selected file differs.

Files keep their repository paths. A file only gets its final name once its size
matches; its sha256 is checked afterwards and the file is re-downloaded on mismatch.
Verification only starts once the downloads are done: hashing competes with the
downloads for the pod's CPU quota.
Progress is published to _download_status.json in the destination directory for
tools/dashboard.py. Re-running the script resumes unfinished files.

Intended to be run detached (see tools/start_downloads.sh).
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import datetime as dt
import json
import logging
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse

import requests

LOG = logging.getLogger("download")

MS_API = "https://www.modelscope.cn/api/v1/datasets"

# File states. OK and FAILED are terminal.
PENDING, DOWNLOADING, VERIFYING, OK, FAILED = "pending", "downloading", "verifying", "ok", "failed"


class Item:
    """One dataset file: repository path, size in bytes, published sha256 (None if not published)."""

    def __init__(self, path: str, size: int, sha256: str | None):
        self.path = path
        self.size = int(size)
        self.sha256 = sha256 or None
        self.state = PENDING
        self.error = ""


def http_get(url, params=None, tries=5, timeout=(15, 60)):
    """GET with retries; returns the Response so pagination headers stay available."""
    last = ""
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = str(e)[:200]
        time.sleep(min(60, 5 * (i + 1)))
    raise RuntimeError(f"GET failed after {tries} tries: {url} ({last})")


def hf_manifest(repo, dirs, endpoint):
    """(revision, {path: Item}) from the HF tree API; LFS files carry their sha256."""
    rev = http_get(f"{endpoint}/api/datasets/{repo}").json().get("sha")
    items = {}
    for d in dirs:
        cursor = None
        while True:
            params = {"recursive": "true", "limit": "1000"}
            if cursor:
                params["cursor"] = cursor
            r = http_get(f"{endpoint}/api/datasets/{repo}/tree/main/{d.rstrip('/')}", params)
            for it in r.json():
                if it.get("type") != "file":
                    continue
                lfs = it.get("lfs") or {}   # LFS files: size and sha256 (published under "oid")
                items[it["path"]] = Item(it["path"], lfs.get("size") or it.get("size") or 0, lfs.get("oid"))
            m = re.search(r"[?&]cursor=([^&>]+)", r.headers.get("Link", ""))
            cursor = urllib.parse.unquote(m.group(1)) if m else None
            if not cursor:
                break
    return rev, items


def ms_manifest(repo, dirs):
    """('master', {path: Item}) from the ModelScope tree API (pages of 1000 entries)."""
    items = {}
    for d in dirs:
        page = 1
        while True:
            r = http_get(
                f"{MS_API}/{repo}/repo/tree",
                params={"Revision": "master", "Root": d.rstrip("/"), "Recursive": "true",
                        "PageSize": 1000, "PageNumber": page},
            )
            entries = (r.json().get("Data") or {}).get("Files") or []
            for it in entries:
                if it.get("Type") == "blob":
                    items[it["Path"]] = Item(it["Path"], it.get("Size") or 0, it.get("Sha256"))
            if len(entries) < 1000:
                break
            page += 1
    return "master", items


def select(items, includes, sample, seed):
    """Keep files under the include directories; optionally take a seeded random sample of them."""
    chosen = sorted(p for p in items if any(p.startswith(i.rstrip("/") + "/") for i in includes))
    if sample:
        chosen = sorted(random.Random(seed).sample(chosen, min(sample, len(chosen))))
    return {p: items[p] for p in chosen}


def crosscheck(items, other):
    """Differences between two manifests of the same files: list of strings, empty when identical."""
    diffs = []
    for p, it in sorted(items.items()):
        o = other.get(p)
        if o is None:
            diffs.append(f"{p}: missing on HF")
        elif (o.size, o.sha256) != (it.size, it.sha256):
            diffs.append(f"{p}: size/sha256 differ")
    return diffs


def file_url(source, repo, path, endpoint):
    if source == "hf":
        return f"{endpoint}/datasets/{repo}/resolve/main/{urllib.parse.quote(path)}"
    return f"{MS_API}/{repo}/repo?Revision=master&FilePath={urllib.parse.quote(path, safe='/')}"


def fsize(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def curl(url, part):
    """One curl attempt that resumes `part` if it exists. Returns (returncode, stderr tail)."""
    cmd = [
        "curl", "-sS", "-f", "-L",
        "--connect-timeout", "30",
        "--speed-time", "60", "--speed-limit", "16384",  # give up if slower than 16 KB/s for 60 s
        "--retry", "3", "--retry-delay", "5",
        "-C", "-", "-o", part, url,
    ]
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return p.returncode, (p.stderr or "").strip()[-300:]


def sha256_of(path):
    # nice 19: hashing must never slow the downloads. The pod has a 22-core CPU quota shared
    # by all download connections, and re-verification after a restart is a large backlog.
    p = subprocess.run(["nice", "-n", "19", "sha256sum", path], capture_output=True, text=True)
    return p.stdout.split()[0] if p.returncode == 0 and p.stdout else None


def now_iso():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


class Downloader:
    def __init__(self, args, items, meta):
        self.args = args
        self.items = items
        self.meta = meta
        self.dest = args.dest
        self.status_path = os.path.join(args.dest, "_download_status.json")
        self.started = time.time()
        self.speed = 0.0            # bytes/s, exponentially smoothed
        self.finished = False       # set once the scheduler is done
        self._lock = threading.Lock()
        self._prev_bytes, self._prev_t = None, None

    def local(self, it):
        return os.path.join(self.dest, it.path)

    # ---- worker bodies (run in the pools) ----
    def download(self, it):
        """Bring one file to its final name. Returns True once its size matches."""
        final, part = self.local(it), self.local(it) + ".part"
        os.makedirs(os.path.dirname(final), exist_ok=True)
        url = file_url(self.args.source, self.args.repo, it.path, self.args.endpoint)
        for attempt in range(1, self.args.max_attempts + 1):
            if fsize(final) == it.size:
                return True
            if os.path.exists(final):
                os.remove(final)
            if fsize(part) > it.size:
                os.remove(part)       # corrupt partial file
            rc, err = curl(url, part)
            if fsize(part) == it.size:
                os.replace(part, final)
                return True
            if rc == 33:              # server refused to resume: start over next attempt
                os.remove(part)
            it.error = f"curl {rc}: {err}" if err else f"curl {rc}"
            LOG.warning("%s: attempt %d/%d failed: %s", it.path, attempt, self.args.max_attempts, it.error)
            if attempt < self.args.max_attempts:
                time.sleep(min(180, 15 * attempt))
        return False

    def verify(self, it):
        """Check the sha256 of a downloaded file; a mismatch deletes the file. True when acceptable."""
        if not it.sha256:
            return True
        digest = sha256_of(self.local(it))
        if digest == it.sha256:
            return True
        it.error = f"sha256 mismatch: got {digest}, expected {it.sha256}"
        LOG.error("%s: %s", it.path, it.error)
        os.remove(self.local(it))
        return False

    # ---- status for the dashboard ----
    def tick(self):
        """Recompute progress and rewrite _download_status.json atomically. Returns the dict."""
        with self._lock:
            complete, partial = 0, 0
            for it in self.items.values():
                final = self.local(it)
                if fsize(final) == it.size:
                    complete += it.size
                else:
                    partial += fsize(final + ".part")
            cur, t = complete + partial, time.time()
            if self._prev_t is not None and t > self._prev_t:
                inst = (cur - self._prev_bytes) / (t - self._prev_t)
                self.speed = inst if self.speed <= 0 else 0.7 * self.speed + 0.3 * inst
            self._prev_bytes, self._prev_t = cur, t
            total = sum(it.size for it in self.items.values())
            counts = collections.Counter(it.state for it in self.items.values())
            bad = [it for it in self.items.values() if it.state == FAILED]
            st = {
                "name": self.args.name,
                "source": self.args.source,
                "repo": self.args.repo,
                "revision": self.meta.get("revision"),
                "pid": os.getpid(),
                "started": dt.datetime.fromtimestamp(self.started).astimezone().isoformat(timespec="seconds"),
                "updated": now_iso(),
                "state": "running" if not self.finished else ("finished_with_errors" if bad else "finished_ok"),
                "files_total": len(self.items),
                "files_ok": counts[OK],
                "files_failed": counts[FAILED],
                "files_in_progress": counts[DOWNLOADING] + counts[VERIFYING],
                "bytes_total": total,
                "bytes_complete": complete,
                "bytes_partial": partial,
                "speed_bps": round(self.speed),
                "eta_sec": round((total - complete) / self.speed) if self.speed > 0 else None,
                "workers": self.args.workers,
                "failed_files": [{"path": it.path, "error": it.error} for it in bad[:10]],
            }
            write_json(self.status_path, st)
            return st

    def monitor(self):
        while not self.finished:
            time.sleep(2)
            try:
                self.tick()
            except Exception as e:  # status must never kill the download
                LOG.warning("status tick failed: %s", e)

    # ---- scheduler ----
    def run(self):
        pending = collections.deque(sorted(self.items.values(), key=lambda x: x.path))
        to_verify = collections.deque()
        verify_tries = collections.Counter()
        done = set()
        dl_pool = cf.ThreadPoolExecutor(self.args.workers)
        vf_pool = cf.ThreadPoolExecutor(self.args.verify_workers)
        dl_busy, vf_busy = {}, {}
        threading.Thread(target=self.monitor, daemon=True).start()

        def finish(it, ok):
            it.state = OK if ok else FAILED
            done.add(it.path)
            if not ok:
                LOG.error("giving up on %s: %s", it.path, it.error)

        while len(done) < len(self.items):
            while pending and len(dl_busy) < self.args.workers:
                it = pending.popleft()
                it.state = DOWNLOADING
                dl_busy[dl_pool.submit(self.download, it)] = it
            # Hashing reads the files back from shared storage, and that work is charged to
            # the pod's CPU quota (22 cores for every download connection too): even a few
            # hashers cut the download speed noticeably. So nothing is verified until this
            # job's own downloads are done, then the whole pool runs.
            vf_limit = 0 if pending or dl_busy else self.args.verify_workers
            while to_verify and len(vf_busy) < vf_limit:
                it = to_verify.popleft()
                it.state = VERIFYING
                vf_busy[vf_pool.submit(self.verify, it)] = it
            if not dl_busy and not vf_busy:
                break
            ready, _ = cf.wait(list(dl_busy) + list(vf_busy), timeout=2, return_when=cf.FIRST_COMPLETED)
            for fut in ready:
                was_download = fut in dl_busy
                it = dl_busy.pop(fut) if was_download else vf_busy.pop(fut)
                err = ""
                try:
                    ok = fut.result()
                except Exception as e:  # defensive: fail this file instead of losing the scheduler
                    ok, err = False, f"{type(e).__name__}: {e}"[:300]
                if err:
                    it.error = err
                if was_download:
                    if ok:
                        to_verify.append(it)
                    else:
                        finish(it, False)
                elif ok:
                    finish(it, True)
                else:
                    verify_tries[it.path] += 1
                    if verify_tries[it.path] < self.args.max_verify:
                        it.state = PENDING
                        pending.append(it)
                    else:
                        finish(it, False)
        self.finished = True
        dl_pool.shutdown(wait=False)
        vf_pool.shutdown(wait=False)
        return self.tick()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=["hf", "ms"], required=True)
    ap.add_argument("--repo", required=True, help="dataset repo id, e.g. HuggingFaceFW/fineweb-2")
    ap.add_argument("--include", action="append", required=True, help="directory inside the repo (repeatable)")
    ap.add_argument("--dest", required=True, help="local directory that will mirror the repo paths")
    ap.add_argument("--name", default=None, help="label used in status files (default: basename of --dest)")
    ap.add_argument("--workers", type=int, default=8, help="parallel downloads (= concurrent connections)")
    ap.add_argument("--verify-workers", type=int, default=8, help="parallel sha256 checks, run after the downloads are done")
    ap.add_argument("--sample", type=int, default=0, help="take a random sample of N files instead of everything")
    ap.add_argument("--seed", type=int, default=0, help="seed for --sample; recorded in the manifest")
    ap.add_argument("--endpoint", default=os.environ.get("HF_ENDPOINT", "https://hf-mirror.com"),
                    help="HF endpoint for source=hf and for cross-checks")
    ap.add_argument("--no-crosscheck", action="store_true", help="source=ms: do not compare with the HF manifest")
    ap.add_argument("--max-attempts", type=int, default=40, help="download attempts per file before giving up")
    ap.add_argument("--max-verify", type=int, default=3, help="sha256 retries per file before giving up")
    args = ap.parse_args()
    args.name = args.name or os.path.basename(os.path.normpath(args.dest))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    os.makedirs(args.dest, exist_ok=True)

    # 1. File manifest (cached so restarts do not depend on the API being reachable).
    manifest_path = os.path.join(args.dest, "_manifest.json")
    if os.path.exists(manifest_path):
        meta = json.load(open(manifest_path))
        items = {f["path"]: Item(f["path"], f["size"], f["sha256"]) for f in meta["files"]}
        LOG.info("loaded cached manifest: %d files", len(items))
    else:
        if args.source == "hf":
            rev, all_items = hf_manifest(args.repo, args.include, args.endpoint)
        else:
            rev, all_items = ms_manifest(args.repo, args.include)
        items = select(all_items, args.include, args.sample, args.seed)
        if not items:
            sys.exit(f"no files matched include={args.include}")
        meta = {"source": args.source, "repo": args.repo, "revision": rev, "include": args.include,
                "sample": args.sample or None, "seed": args.seed or None, "endpoint": args.endpoint,
                "crosscheck": None, "hf_revision": None, "created": now_iso(),
                "files": [{"path": it.path, "size": it.size, "sha256": it.sha256} for it in items.values()]}
        if args.source == "ms" and not args.no_crosscheck:
            try:  # the HF original is the reference; ModelScope must carry identical bytes
                hf_rev, hf_items = hf_manifest(args.repo, args.include, args.endpoint)
                diffs = crosscheck(items, hf_items)
                meta["crosscheck"] = "identical" if not diffs else "different"
                meta["hf_revision"] = hf_rev
                if diffs:
                    write_json(manifest_path + ".CROSSCHECK-FAILED", {"diffs": diffs})
                    sys.exit("ModelScope copy differs from HF, not downloading:\n  " + "\n  ".join(diffs[:20]))
                LOG.info("cross-check against HF %s: %d files identical", str(hf_rev)[:10], len(items))
            except RuntimeError as e:
                meta["crosscheck"] = "unavailable"
                LOG.warning("HF cross-check unavailable (%s); continuing with the ModelScope manifest", str(e)[:120])
        write_json(manifest_path, meta)

    total = sum(it.size for it in items.values())
    free = shutil.disk_usage(args.dest).free
    if free and free < total * 1.02:
        sys.exit(f"not enough space: need {total / 1e9:.1f} GB, have {free / 1e9:.1f} GB")
    LOG.info("%s: %d files, %.1f GB, source=%s, revision=%s, workers=%d",
             args.name, len(items), total / 1e9, args.source, meta.get("revision"), args.workers)

    # 2. Download + verify.
    st = Downloader(args, items, meta).run()

    # 3. Final records.
    with open(os.path.join(args.dest, "MANIFEST.tsv"), "w") as f:
        f.write("status\tbytes\tsha256\tpath\n")
        for it in sorted(items.values(), key=lambda x: x.path):
            f.write(f"{it.state}\t{it.size}\t{it.sha256 or '-'}\t{it.path}\n")
    summary = {k: v for k, v in meta.items() if k != "files"}
    summary.update({"finished": now_iso(), "files_total": st["files_total"], "files_ok": st["files_ok"],
                    "files_failed": st["files_failed"], "bytes_total": st["bytes_total"],
                    "state": st["state"]})
    write_json(os.path.join(args.dest, "_download_summary.json"), summary)
    LOG.info("finished: %s  ok=%d failed=%d", st["state"], st["files_ok"], st["files_failed"])
    sys.exit(0 if st["state"] == "finished_ok" else 1)


if __name__ == "__main__":
    main()
