"""Command line interface: ``langanim demo``, ``langanim serve``, ``langanim inspect``."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from typing import Any


def _load_target(target: str) -> Any:
    """Import ``module:attribute`` (or ``module``, trying ``graph`` then ``app``)."""
    cwd = os.getcwd()
    if cwd not in sys.path:
        sys.path.insert(0, cwd)
    module_name, _, attr = target.partition(":")
    if not module_name:
        raise SystemExit(f"Invalid target {target!r}. Use module:attribute, e.g. my_app:graph")
    module = importlib.import_module(module_name)
    if attr:
        current: Any = module
        for part in attr.split("."):
            if not hasattr(current, part):
                raise SystemExit(f"Module {module_name!r} has no attribute {attr!r}.")
            current = getattr(current, part)
        return current
    for candidate in ("graph", "app", "workflow", "agent"):
        if hasattr(module, candidate):
            return getattr(module, candidate)
    raise SystemExit(
        f"Could not guess a graph in module {module_name!r}. Pass module:attribute explicitly."
    )


def _cmd_inspect(args: argparse.Namespace) -> int:
    from .scene import build_scene

    target = _load_target(args.target)
    scene, topo, _layout = build_scene(target)
    if args.json:
        print(json.dumps(scene, indent=2, ensure_ascii=False))
        return 0
    stats = scene.get("stats", {})
    print(f"\n{scene.get('title')}  ({scene.get('graphName')})")
    print(f"{stats.get('agents', 0)} agents · {stats.get('edges', 0)} edges · {stats.get('conditional', 0)} branches · {stats.get('loops', 0)} loops")
    print(f"canvas {scene.get('width')}×{scene.get('height')}\n")
    agents = [n for n in scene["nodes"] if n["kind"] == "agent"]
    width = max((len(n["name"]) for n in agents), default=4)
    print("AGENTS (auto-discovered personas)")
    for n in agents:
        print(f"  {n['name']:<{width}}  {n['role']:<18} {n['icon']:<9} {n['accent']}  {n['description']}")
    print("\nEDGES")
    for e in scene["edges"]:
        tags = []
        if e.get("conditional"):
            tags.append("conditional")
        if e.get("isBack"):
            tags.append("loop-back")
        label = f"[{e['label']}] " if e.get("label") else ""
        suffix = f"  ({', '.join(tags)})" if tags else ""
        print(f"  {label}{e['source']} → {e['target']}{suffix}")
    beats = scene.get("stats", {})
    print(f"\nAuto-explore covers {stats.get('agents', 0)} agents and all {stats.get('edges', 0)} edges.\n")
    _ = topo, beats
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    from .stage import langanim

    target = _load_target(args.target)
    auto_explore: bool | dict[str, Any]
    if args.auto_explore:
        auto_explore = {"loop": not args.no_loop, "delay": args.loop_delay}
    else:
        auto_explore = False
    stage = langanim(
        target,
        name=args.name,
        title=args.title,
        auto_explore=auto_explore,
        speed=args.speed,
    )
    print(f"LangAnim · {stage.title}: {stage.scene['stats']}")
    print(f"Serving on http://{args.host}:{args.port}/  (Ctrl+C to stop)")
    stage.show(host=args.host, port=args.port, open_browser=not args.no_open)
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    from .server import serve_app

    try:
        from showcase.app import create_app
    except Exception as exc:  # pragma: no cover - only when package is incomplete
        raise SystemExit(f"Could not import the LangAnim showcase ({exc}). Run from the project checkout.")
    app = create_app()
    print(f"LangAnim showcase → http://{args.host}:{args.port}/  (Ctrl+C to stop)")
    serve_app(app, host=args.host, port=args.port, open_browser=not args.no_open)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="langanim",
        description="Turn any LangGraph into a stage of animated agents.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="Launch the LangAnim sample website (4 live workflows)")
    demo.add_argument("--host", default="127.0.0.1")
    demo.add_argument("--port", type=int, default=8000)
    demo.add_argument("--no-open", action="store_true", help="Do not open a browser")
    demo.set_defaults(func=_cmd_demo)

    serve = sub.add_parser("serve", help="Serve one LangGraph in the built-in viewer")
    serve.add_argument("target", help="module:attribute pointing to a compiled graph or builder")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-open", action="store_true")
    serve.add_argument("--auto-explore", action="store_true", help="Start with a looping auto-explore tour")
    serve.add_argument("--no-loop", action="store_true", help="With --auto-explore: play once instead of looping")
    serve.add_argument("--loop-delay", type=float, default=2.4, help="Seconds to rest between tour cycles")
    serve.add_argument("--name", default=None, help="Machine name for the stage")
    serve.add_argument("--title", default=None, help="Human title shown in the viewer")
    serve.add_argument("--speed", type=float, default=1.0)
    serve.set_defaults(func=_cmd_serve)

    inspect = sub.add_parser("inspect", help="Print the auto-mapped personas and edges as a table")
    inspect.add_argument("target", help="module:attribute pointing to a graph")
    inspect.add_argument("--json", action="store_true", help="Print the full scene JSON instead")
    inspect.set_defaults(func=_cmd_inspect)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
