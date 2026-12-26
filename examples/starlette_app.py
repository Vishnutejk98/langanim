"""Mount LangAnim inside your own Starlette app (FastAPI works the same way).

Run it from the repository root:

    pip install -e ".[demo]" uvicorn
    python examples/starlette_app.py
    # → open http://127.0.0.1:8000/langanim

or with uvicorn directly:

    uvicorn examples.starlette_app:app --reload
"""

from __future__ import annotations

try:  # imported as ``examples.starlette_app``
    from examples.research_crew import graph
except ImportError:  # run from inside the examples/ folder
    from research_crew import graph

from langanim import langanim
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route


async def home(request):
    return JSONResponse({"hello": "your app", "viewer": "/langanim"})


app = Starlette(routes=[Route("/", home)])

# Mounts the built-in viewer, SSE bridge, /run, /explore and /control under
# /langanim. Everything the browser shows is computed in Python.
stage = langanim(
    graph,
    title="Research Crew",
    auto_explore={"loop": True, "delay": 2.8},
    speed=1.0,
    app=app,
    path="/langanim",
)

# You can also attach a second stage later, anywhere you like:
#   stage.attach(app, "/agents/research")


if __name__ == "__main__":
    from langanim.server import serve_app

    # Serves the whole Starlette app with uvicorn and opens the viewer URL.
    serve_app(app, port=8000, path="/langanim")
