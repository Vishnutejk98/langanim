"""Research Crew — a complete, runnable LangAnim example.

Five agents answer a research question: a planner breaks it down, a researcher
searches (with tool beats), a writer drafts, an editor sends the draft back once
for a concrete revision, and a publisher ships the approved brief.

Everything is deterministic and offline — no API keys, no network.

Headless (prints the final brief):
    python examples/research_crew.py

In the browser, looping the full auto-explore tour:
    python -m langanim serve examples.research_crew:graph --auto-explore
"""

from __future__ import annotations

import operator
import re
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from langanim import activity, langanim


class ResearchState(TypedDict, total=False):
    request: str
    plan: list[str]
    sources: Annotated[list[str], operator.add]
    draft: str
    notes: str
    revision: int
    approved: bool
    output: str


# --------------------------------------------------------------------------
# Agents
# --------------------------------------------------------------------------


def planner(state: ResearchState) -> dict[str, Any]:
    question = (state.get("request") or "How do urban otters shape city riverbanks?").strip()
    activity(
        kind="plan",
        text="Breaking the question into steps",
        narration="Planner breaks the goal into a clear plan.",
    )
    return {
        "request": question,
        "plan": [
            "Frame the question and the decision it informs",
            "Gather evidence from primary and practitioner sources",
            "Draft a clear, caveated answer",
            "Edit for accuracy, structure and tone",
            "Publish the approved brief",
        ],
        "revision": 0,
    }


def researcher(state: ResearchState) -> dict[str, Any]:
    question = state.get("request", "")
    topic = _topic(question)
    activity(
        kind="tool",
        tool="web.search",
        text=f"web.search · {topic}",
        narration=f"Researcher queries web.search for “{topic}”.",
    )
    sources = [
        f"Field survey: {topic} in practice (n=42 sites)",
        "Peer-reviewed review: measured effects and caveats",
        "Practitioner interviews: what works first, what backfires",
        "Policy brief: who benefits and who is displaced",
    ]
    activity(
        kind="tool",
        tool="web.search",
        end=True,
        text=f"{len(sources)} sources ranked by relevance",
        hold=1000,
        narration=f"web.search returned {len(sources)} strong sources for Researcher.",
    )
    return {"sources": sources}


def writer(state: ResearchState) -> dict[str, Any]:
    revision = int(state.get("revision", 0)) + 1
    topic = _topic(state.get("request", ""))
    notes = (state.get("notes") or "").strip()
    activity(
        kind="write",
        text=f"Writing draft v{revision}" + (" with the editor's feedback" if notes else ""),
        narration="Writer shapes the findings into a polished draft.",
    )
    lines = [
        f"{_title(topic)} — draft v{revision}",
        "",
        "The short answer: results are strongest when two or three complementary measures are combined,",
        "and weakest when any single measure is optimized in isolation.",
        "",
        "What the evidence says:",
        "  1. Framing matters more than volume — a clear question focuses effort.",
        "  2. The first pass should be concrete and checkable, with numbers and sources attached.",
        "  3. Feedback works best when it names the single weakest paragraph.",
    ]
    if notes:
        lines += ["", f"Revision note from the editor: {notes}"]
    return {"draft": "\n".join(lines), "revision": revision}


def editor(state: ResearchState) -> dict[str, Any]:
    revision = int(state.get("revision", 0))
    activity(
        kind="review",
        text=f"Checking draft v{revision} for accuracy, sourcing, and flow",
        narration="Editor reviews quality, accuracy, and tone.",
    )
    if revision >= 2:
        return {"approved": True, "notes": "Ship it — the revision reads sharp."}
    return {
        "approved": False,
        "notes": "Open with the strongest number and cut one bullet before the publisher sees it.",
    }


def route(state: ResearchState) -> str:
    return "ship" if state.get("approved") else "revise"


def publisher(state: ResearchState) -> dict[str, Any]:
    activity(
        kind="done",
        text="Packaging the approved brief for publishing",
        narration="Publisher delivers the finished work.",
    )
    draft = str(state.get("draft") or "").strip()
    body = draft.split("\n", 2)[-1].strip() if draft else ""
    output = (
        f"{state.get('request', '').strip()} — revised edition\n\n"
        f"{body}\n\n"
        "— Published by Research Crew · LangAnim example"
    )
    return {"output": output}


# --------------------------------------------------------------------------
# Graph
# --------------------------------------------------------------------------


def build_graph():
    return (
        StateGraph(ResearchState)
        .add_node("planner", planner)
        .add_node("researcher", researcher)
        .add_node("writer", writer)
        .add_node("editor", editor)
        .add_node("publisher", publisher)
        .add_edge(START, "planner")
        .add_edge("planner", "researcher")
        .add_edge("researcher", "writer")
        .add_edge("writer", "editor")
        .add_conditional_edges("editor", route, {"revise": "writer", "ship": "publisher"})
        .add_edge("publisher", END)
        .compile()
    )


graph = build_graph()


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

_STOPWORDS = {
    "a", "an", "the", "do", "does", "did", "is", "are", "was", "were", "be", "how", "what", "why",
    "when", "where", "which", "who", "whom", "can", "could", "should", "would", "will", "to", "of",
    "in", "on", "for", "and", "or", "with", "about", "say", "says", "actually", "latest", "my", "our",
}


def _topic(question: str) -> str:
    words = re.findall(r"[A-Za-z0-9'-]+", question.lower())
    kept = [w for w in words if w not in _STOPWORDS]
    return " ".join(kept[:6]) or "the question"


def _title(text: str) -> str:
    return " ".join(part.capitalize() if len(part) > 2 else part for part in text.split()) or "Brief"


if __name__ == "__main__":
    import sys

    # One line: auto-map the graph, assign personas, attach the harness.
    # Extra flags:  --serve  open the built-in viewer  |  --auto-explore  start with a looping tour
    stage = langanim(graph, title="Research Crew", auto_explore="--auto-explore" in sys.argv)
    if "--serve" in sys.argv:
        stage.show()
    else:
        result = stage.invoke({"request": "How do urban otters shape city riverbanks?"})
        print(result.get("output", ""))
