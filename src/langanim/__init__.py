"""LangAnim — turn any LangGraph into a stage of animated agents.

Quick start::

    from langanim import langanim, activity

    stage = langanim(graph, auto_explore=True)
    stage.show()
"""

from .events import DEFAULT_TIMING, sanitize_output
from .explore import build_explore_beats
from .graph import inspect_graph
from .harness import activity
from .layout import RoutedEdge, layout_topology
from .personas import Persona, build_persona, titleize
from .scene import build_scene
from .stage import LangAnimStage, RunCancelled, create_stage, langanim

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "LangAnimStage",
    "Persona",
    "RoutedEdge",
    "RunCancelled",
    "DEFAULT_TIMING",
    "activity",
    "build_explore_beats",
    "build_persona",
    "build_scene",
    "create_stage",
    "inspect_graph",
    "langanim",
    "layout_topology",
    "sanitize_output",
    "titleize",
]
