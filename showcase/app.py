"""LangAnim sample website: Starlette app built on top of the SDK.

Run it with::

    python -m showcase            # or: langanim demo / python -m langanim demo

Routes
------
``/``                               the marketing site + interactive playground
``/static/*``                       site assets (styles.css, app.js)
``/sdk/*``                          the SDK's own stage renderer + fonts
``/api/bootstrap``                  hero scene + workflows metadata/scenes
``/api/stages/{id}/events``         SSE stream of paced animation events
``/api/stages/{id}/runtime``        GET — current scene + runtime snapshot (type ``sync``)
``/api/stages/{id}/scene``          GET — the auto-mapped scene for one stage
``/api/stages/{id}/run``            POST — run a real LangGraph workflow
``/api/stages/{id}/explore``        POST — start a complete auto-explore tour
``/api/stages/{id}/control``        POST — pause / resume / speed / stop / replay
"""

from __future__ import annotations

import os
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from langanim.server import _read_json, apply_control, parse_run_input, sse_response
from langanim.stage import LangAnimStage

from .workflows import Workflow, build_research_crew, build_workflows

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, "static")
CACHE_HEADERS = {"Cache-Control": "no-cache"}


def _sdk_static_dir() -> str:
    import langanim

    return os.path.join(os.path.dirname(os.path.abspath(langanim.__file__)), "static")


class ShowcaseState:
    """Holds the hero stage and one stage per playground workflow."""

    def __init__(self) -> None:
        self.workflows: list[Workflow] = build_workflows()
        self.stages: dict[str, LangAnimStage] = {}

        hero_workflow = build_research_crew()
        self.hero = LangAnimStage(
            hero_workflow.graph,
            name="hero",
            title="Research Crew",
            graph_name="research-crew",
            auto_explore={"loop": True, "delay": 2.7},
            speed=1.0,
        )
        self.stages["hero"] = self.hero

        for workflow in self.workflows:
            stage = LangAnimStage(
                workflow.graph,
                name=workflow.id,
                title=workflow.title,
                graph_name=workflow.id,
                overrides=workflow.overrides,
                speed=1.0,
            )
            self.stages[workflow.id] = stage

    def bootstrap(self) -> dict[str, Any]:
        workflows = []
        for workflow in self.workflows:
            stage = self.stages[workflow.id]
            item = workflow.meta()
            item["score"] = {
                "agents": stage.scene["stats"]["agents"],
                "edges": stage.scene["stats"]["edges"],
                "conditional": stage.scene["stats"]["conditional"],
                "loops": stage.scene["stats"]["loops"],
            }
            item["scene"] = stage.scene
            item["defaultInput"] = workflow.default_input()
            workflows.append(item)
        return {
            "hero": {
                "id": "hero",
                "title": "Research Crew",
                "scene": self.hero.scene,
                "stats": self.hero.scene["stats"],
            },
            "workflows": workflows,
            "version": "0.1.0",
        }


def create_app() -> Starlette:
    state = ShowcaseState()

    async def index(request: Request) -> Response:
        return FileResponse(os.path.join(STATIC_DIR, "index.html"), media_type="text/html; charset=utf-8", headers=CACHE_HEADERS)

    async def bootstrap(request: Request) -> Response:
        return JSONResponse(state.bootstrap(), headers=CACHE_HEADERS)

    def _stage(request: Request) -> LangAnimStage | None:
        return state.stages.get(request.path_params.get("stage_id", ""))

    async def events(request: Request) -> Response:
        stage = _stage(request)
        if stage is None:
            return JSONResponse({"ok": False, "error": "Unknown stage"}, status_code=404)
        return sse_response(stage, request)

    async def runtime(request: Request) -> Response:
        stage = _stage(request)
        if stage is None:
            return JSONResponse({"ok": False, "error": "Unknown stage"}, status_code=404)
        return JSONResponse(stage.snapshot(), headers=CACHE_HEADERS)

    async def scene(request: Request) -> Response:
        stage = _stage(request)
        if stage is None:
            return JSONResponse({"ok": False, "error": "Unknown stage"}, status_code=404)
        return JSONResponse(stage.scene, headers=CACHE_HEADERS)

    async def run(request: Request) -> Response:
        stage = _stage(request)
        if stage is None:
            return JSONResponse({"ok": False, "error": "Unknown stage"}, status_code=404)
        body = await _read_json(request)
        graph_input = parse_run_input(body)
        # Showcase stages take their declared input keys; be forgiving about generic
        # clients that send a bare {"input": "..."} payload (or the {"prompt"} shorthand,
        # which parse_run_input already wraps as {"input": ...}).
        workflow = next((w for w in state.workflows if w.id == request.path_params["stage_id"]), None)
        if workflow is not None:
            if isinstance(graph_input, str):
                graph_input = {workflow.input_key: graph_input}
            elif isinstance(graph_input, dict) and workflow.input_key not in graph_input and isinstance(graph_input.get("input"), str):
                graph_input = {workflow.input_key: graph_input["input"]}
        try:
            run_id = stage.start_invoke(graph_input)
        except Exception as exc:  # pragma: no cover - defensive
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
        return JSONResponse({"ok": True, "runId": run_id}, status_code=202)

    async def explore(request: Request) -> Response:
        stage = _stage(request)
        if stage is None:
            return JSONResponse({"ok": False, "error": "Unknown stage"}, status_code=404)
        body = await _read_json(request)
        loop = bool(body.get("loop", False))
        delay = body.get("delay")
        run_id = stage.start_explore(loop=loop, delay=float(delay) if isinstance(delay, (int, float)) else None)
        return JSONResponse({"ok": True, "runId": run_id, "loop": loop}, status_code=202)

    async def control(request: Request) -> Response:
        stage = _stage(request)
        if stage is None:
            return JSONResponse({"ok": False, "error": "Unknown stage"}, status_code=404)
        body = await _read_json(request)
        ok, error = apply_control(stage, body)
        if not ok:
            return JSONResponse({"ok": False, "error": error}, status_code=400)
        return JSONResponse({"ok": True, "paused": stage.paused, "speed": stage.speed, "running": stage.running})

    async def health(request: Request) -> Response:
        return JSONResponse({"ok": True})

    routes = [
        Route("/", index, methods=["GET"]),
        Route("/api/bootstrap", bootstrap, methods=["GET"]),
        Route("/api/health", health, methods=["GET"]),
        Route("/api/stages/{stage_id}/events", events, methods=["GET"]),
        Route("/api/stages/{stage_id}/runtime", runtime, methods=["GET"]),
        Route("/api/stages/{stage_id}/scene", scene, methods=["GET"]),
        Route("/api/stages/{stage_id}/run", run, methods=["POST"]),
        Route("/api/stages/{stage_id}/explore", explore, methods=["POST"]),
        Route("/api/stages/{stage_id}/control", control, methods=["POST"]),
        Mount("/sdk", StaticFiles(directory=_sdk_static_dir()), name="sdk"),
        Mount("/static", StaticFiles(directory=STATIC_DIR), name="site"),
    ]
    app = Starlette(routes=routes)
    app.state.showcase = state
    return app


_SINGLETON: Starlette | None = None


def get_app() -> Starlette:
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = create_app()
    return _SINGLETON


def __getattr__(name: str) -> Any:
    # Lets ASGI servers use ``showcase.app:app`` without building at import time.
    if name == "app":
        return get_app()
    raise AttributeError(name)


__all__ = ["ShowcaseState", "app", "create_app", "get_app"]
