#!/usr/bin/env python3
"""Serve PARALLAX on loopback, rebuilding when the data is stale.

Opening the page is the "on demand" action: if parallax-data.json is older than TTL
seconds, the estate is re-extracted and the page re-rendered before it is served, so what
you look at is never a day-old snapshot. `?refresh=1` forces a rebuild.

    .venv/bin/python scripts/serve.py --port 8735
"""
import argparse
import os
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'parallax-data.json'
TTL = int(os.environ.get('PARALLAX_TTL', '300'))
# A forced rebuild spends a process; floor it so ?refresh=1 in a loop cannot pin the machine.
MIN_FORCE_GAP = float(os.environ.get('PARALLAX_FORCE_GAP', '5'))
BUILD_TIMEOUT = float(os.environ.get('PARALLAX_BUILD_TIMEOUT', '300'))
_last_build = 0.0
_build_lock = threading.Lock()

# Requests are accepted for these host names only: a page in the user's browser can reach
# 127.0.0.1 through DNS rebinding, and the data file holds their memory text. Set
# PARALLAX_ALLOWED_HOSTS when a tunnel or proxy presents a different Host header.
LOOPBACK_HOSTS = {'127.0.0.1', 'localhost', '::1'}
ALLOWED_HOSTS = {h.strip().lower()
                 for h in (os.environ.get('PARALLAX_ALLOWED_HOSTS') or '').split(',') if h.strip()}

# What this server is for: the page and the data behind it. Nothing else under ROOT is
# reachable, so a misconfigured reverse proxy cannot hand out .git or the test tree.
SERVED = {'/parallax.html', '/parallax-data.json'}


def route(path: str) -> str | None:
    """The path a request may read, or None for anything that is not the page."""
    clean = path.split('?', 1)[0]
    if clean in ('/', '/index.html', '/parallax'):
        return '/parallax.html'
    return clean if clean in SERVED else None


def host_ok(host_header: str) -> bool:
    """True for the loopback names and anything the operator declared."""
    try:
        host = (urlparse('//' + (host_header or '')).hostname or '').lower()
    except ValueError:
        return False
    return host in LOOPBACK_HOSTS or host in ALLOWED_HOSTS


def rebuild(force: bool = False) -> float:
    """Re-extract and re-render when stale. Returns the age of the data in seconds."""
    global _last_build
    age = time.time() - (DATA.stat().st_mtime if DATA.exists() else 0)
    if force and time.time() - _last_build < MIN_FORCE_GAP:
        force = False
    if not (force or age > TTL):
        return age
    if not _build_lock.acquire(blocking=False):
        return age          # another request is already building; serve what exists
    try:
        py = sys.executable
        for script in ('extract.py', 'render.py'):
            try:
                res = subprocess.run([py, str(ROOT / 'scripts' / script)],
                                     capture_output=True, text=True, timeout=BUILD_TIMEOUT)
            except subprocess.TimeoutExpired:
                print(f'parallax: {script} timed out after {BUILD_TIMEOUT:g}s', flush=True)
                break
            if res.returncode != 0:
                print(f'parallax: {script} failed\n{res.stderr}', flush=True)
                break
        else:
            age = 0.0       # both steps succeeded; only then is the data fresh
    finally:
        _last_build = time.time()
        _build_lock.release()
    return age


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def do_GET(self):
        if not host_ok(self.headers.get('Host', '')):
            self.send_error(403)
            return
        parsed = urlparse(self.path)
        target = route(parsed.path)
        if target is None:
            self.send_error(404)
            return
        if parsed.path in ('/', '/index.html', '/parallax'):
            rebuild(force='refresh=1' in parsed.query)
            self.path = target + (f'?{parsed.query}' if parsed.query else '')
        return super().do_GET()

    def list_directory(self, path):
        """No directory listings: this is a page server, not a file browser."""
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, fmt, *args):
        print('parallax:', fmt % args, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8735)
    ap.add_argument('--bind', default='127.0.0.1')
    args = ap.parse_args()
    rebuild()
    srv = ThreadingHTTPServer((args.bind, args.port), Handler)
    print(f'parallax: serving {ROOT} on http://{args.bind}:{args.port}/', flush=True)
    srv.serve_forever()


if __name__ == '__main__':
    main()
