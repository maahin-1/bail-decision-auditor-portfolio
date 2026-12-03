"""Serve the built dashboard (dashboard/dist) on 127.0.0.1 only. Read-only: GET and HEAD, nothing else.

Build first:  python scripts/build_dashboard_data.py  then  (cd dashboard && npm run build)
"""
import argparse
import functools
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from bail_auditor.dashboard.active import verify_active  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIST = ROOT / "dashboard" / "dist"


class ReadOnlyHandler(SimpleHTTPRequestHandler):
    def do_POST(self):
        self.send_error(405, "read-only")

    do_PUT = do_DELETE = do_PATCH = do_POST

    def end_headers(self):
        # Release folders never change (their names hold their content), so they may be cached for good; everything else,
        # including active.json (the one pointer that moves between builds), is fetched fresh.
        immutable = "/data/releases/" in self.path
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if immutable else "no-store")
        super().end_headers()


def make_server(dist, port: int = 8770) -> ThreadingHTTPServer:
    dist = Path(dist)
    if not (dist / "index.html").is_file() or not (dist / "data" / "active.json").is_file():
        raise FileNotFoundError(f"{dist} is not a built dashboard with an active data release")
    problems = verify_active(dist / "data")
    if problems:
        raise FileNotFoundError(f"the active data release in {dist} does not verify: " + "; ".join(problems[:3]))
    handler = functools.partial(ReadOnlyHandler, directory=str(dist))
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", default=str(DEFAULT_DIST))
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args(argv)
    try:
        server = make_server(args.dist, args.port)
    except FileNotFoundError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    print(f"Dashboard at http://127.0.0.1:{args.port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
