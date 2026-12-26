"""``python -m showcase`` — launch the sample website."""

from __future__ import annotations

import argparse

from langanim.server import serve_app

from .app import create_app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="showcase", description="LangAnim sample website")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args(argv)
    app = create_app()
    print(f"LangAnim showcase → http://{args.host}:{args.port}/  (Ctrl+C to stop)")
    serve_app(app, host=args.host, port=args.port, open_browser=not args.no_open)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
