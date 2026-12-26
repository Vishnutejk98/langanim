"""Starlette integration for LangAnim stages: viewer page, SSE bridge and control API."""

from __future__ import annotations

import asyncio
import html
import json
import os
import threading
import time
import webbrowser
from typing import Any, AsyncIterator
from urllib.parse import quote

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .stage import LangAnimStage

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(payload: Any) -> str:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
    return f"data: {data}\n\n"


async def _read_json(request: Request) -> dict[str, Any]:
    try:
        body = await request.body()
        if not body:
            return {}
        data = json.loads(body.decode("utf-8"))
        return data if isinstance(data, dict) else {"value": data}
    except Exception:
        return {}


def _event_stream(stage: LangAnimStage, request: Request) -> StreamingResponse:
    async def generator() -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        sid, queue = stage.subscribe(loop)
        try:
            yield "retry: 1200\n\n"
            yield _sse(stage.snapshot())
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=12.0)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield _sse(payload)
        except asyncio.CancelledError:  # client navigated away
            raise
        finally:
            stage.unsubscribe(sid)

    return StreamingResponse(generator(), media_type="text/event-stream", headers=SSE_HEADERS)


def sse_response(stage: LangAnimStage, request: Request) -> StreamingResponse:
    """Public SSE bridge used by the built-in viewer and by showcase apps."""
    return _event_stream(stage, request)


def parse_run_input(body: dict[str, Any]) -> Any:
    """Interpret a POST body for a run: ``{"input": ...}``, ``{"prompt": "..."}`` or raw JSON."""
    if "input" in body:
        return body["input"]
    if "prompt" in body and isinstance(body["prompt"], str):
        return {"input": body["prompt"]}
    return body or None


def apply_control(stage: LangAnimStage, body: dict[str, Any]) -> tuple[bool, str | None]:
    """Apply a control payload (pause, resume, toggle, speed, stop, explore)."""
    action = str(body.get("action") or "").lower()
    if action == "pause":
        stage.pause()
    elif action == "resume":
        stage.resume()
    elif action == "toggle":
        stage.toggle_pause()
    elif action == "speed":
        stage.set_speed(body.get("speed", 1.0))
    elif action == "stop":
        stage.stop()
    elif action == "replay":
        stage.start_explore(loop=False)
    elif action == "explore":
        loop = bool(body.get("loop", False))
        delay = body.get("delay")
        stage.start_explore(loop=loop, delay=float(delay) if isinstance(delay, (int, float)) else None)
    else:
        return False, f"Unknown control action: {action or '(empty)'}"
    return True, None


def _viewer_html(stage: LangAnimStage, title: str | None = None) -> str:
    path = os.path.join(stage.static_dir, "viewer.html")
    with open(path, "r", encoding="utf-8") as handle:
        markup = handle.read()
    safe_title = html.escape(title or stage.title or "LangGraph")
    return markup.replace("__LANGANIM_TITLE__", safe_title)


def _routes(stage: LangAnimStage, *, title: str | None = None) -> list[Any]:
    static_dir = stage.static_dir

    async def viewer(request: Request) -> Response:
        return HTMLResponse(_viewer_html(stage, title))

    async def scene(request: Request) -> Response:
        return JSONResponse(stage.scene_json())

    async def events(request: Request) -> Response:
        return _event_stream(stage, request)

    async def run(request: Request) -> Response:
        if not stage._can_invoke():
            return JSONResponse({"ok": False, "error": "This stage is display-only. Use auto-explore or attach an executable graph."}, status_code=400)
        body = await _read_json(request)
        graph_input = parse_run_input(body)
        run_id = stage.start_invoke(graph_input)
        return JSONResponse({"ok": True, "runId": run_id, "state": stage.snapshot()["state"]}, status_code=202)

    async def explore(request: Request) -> Response:
        body = await _read_json(request)
        loop = bool(body.get("loop", False))
        delay = body.get("delay")
        run_id = stage.start_explore(loop=loop, delay=float(delay) if isinstance(delay, (int, float)) else None)
        return JSONResponse({"ok": True, "runId": run_id, "loop": loop}, status_code=202)

    async def control(request: Request) -> Response:
        body = await _read_json(request)
        ok, error = apply_control(stage, body)
        if not ok:
            return JSONResponse({"ok": False, "error": error}, status_code=400)
        return JSONResponse({"ok": True, "paused": stage.paused, "speed": stage.speed, "running": stage.running})

    async def runtime(request: Request) -> Response:
        return JSONResponse(stage.snapshot())

    return [
        Route("/", viewer, methods=["GET"]),
        Route("/events", events, methods=["GET"]),
        Route("/scene", scene, methods=["GET"]),
        Route("/runtime", runtime, methods=["GET"]),
        Route("/run", run, methods=["POST"]),
        Route("/explore", explore, methods=["POST"]),
        Route("/control", control, methods=["POST"]),
        Mount("/assets", StaticFiles(directory=static_dir), name="langanim-assets"),
    ]


def build_stage_app(stage: LangAnimStage, *, title: str | None = None) -> Starlette:
    """Build the mountable viewer + API sub-app for one stage."""
    return Starlette(routes=_routes(stage, title=title))


def _base_url(host: str, port: int) -> str:
    display_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    return f"http://{display_host}:{port}/"


def serve_app(
    app: Any,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    block: bool = True,
    path: str = "/",
) -> Any:
    """Serve a Starlette app with uvicorn. Returns the server (running when block=False)."""
    import uvicorn

    config = uvicorn.Config(app, host=host, port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    url = _base_url(host, port) + path.lstrip("/")

    def _open() -> None:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    if block:
        if open_browser:
            threading.Timer(0.9, _open).start()
        server.run()
        return server
    thread = threading.Thread(target=server.run, daemon=True, name="langanim-uvicorn")
    thread.start()
    deadline = time.time() + 8.0
    while not getattr(server, "started", False) and thread.is_alive() and time.time() < deadline:
        time.sleep(0.03)
    if open_browser:
        _open()
    return server


def serve_stage(
    stage: LangAnimStage,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    block: bool = True,
    title: str | None = None,
) -> Any:
    """Serve one stage in the built-in viewer."""
    app = Starlette(routes=[Mount("/", app=build_stage_app(stage, title=title))])
    return serve_app(app, host=host, port=port, open_browser=open_browser, block=block)
