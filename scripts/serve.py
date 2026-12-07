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
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'parallax-data.json'
TTL = int(os.environ.get('PARALLAX_TTL', '300'))
_last_build = 0.0


def rebuild(force: bool = False) -> float:
    """Re-extract and re-render when stale. Returns the age of the data in seconds."""
    global _last_build
    age = time.time() - (DATA.stat().st_mtime if DATA.exists() else 0)
    if force or age > TTL:
        py = sys.executable
        for script in ('extract.py', 'render.py'):
            res = subprocess.run([py, str(ROOT / 'scripts' / script)], capture_output=True, text=True)
            if res.returncode != 0:
                print(f'parallax: {script} failed\n{res.stderr}', flush=True)
                break
        _last_build = time.time()
        age = 0.0
    return age


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ('/', '/index.html', '/parallax'):
            self.path = '/parallax.html' + (f'?{parsed.query}' if parsed.query else '')
            rebuild(force='refresh=1' in parsed.query)
        return super().do_GET()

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
