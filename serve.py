from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def translate_path(self, path: str) -> str:
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean in {"/", "/index.html"}:
            return str(WEB / "index.html")
        if clean in {"/results.json", "/results/latest.json"}:
            latest = ROOT / "results" / "latest.json"
            if latest.exists():
                return str(latest)
            return str(WEB / "results.json")
        if clean.startswith("/web/"):
            return str(WEB / clean.removeprefix("/web/"))
        if clean in {"/styles.css", "/app.js", "/i18n_zh.js"}:
            return str(WEB / clean.lstrip("/"))
        return str(ROOT / clean.lstrip("/"))

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        print(f"{self.address_string()} - {fmt % args}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    if not (WEB / "index.html").exists():
        raise SystemExit("web/index.html missing")
    if not (WEB / "results.json").exists() and not (ROOT / "results" / "latest.json").exists():
        print("warning: no results yet; dashboard will show the empty state")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"serving http://{args.host}:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
