"""Automatic personas: every graph node becomes a character with a job, colour and voice."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from .icons import ICON_NAMES, get_icon

START_ACCENT = "#FFC857"
END_ACCENT = "#45E0C1"
FALLBACK_COLORS = ["#FF8A5B", "#5CC8FF", "#A78BFA", "#45E0C1", "#FFD166", "#FF7A93"]
FALLBACK_ICONS = ["sparkles", "bot", "chat", "compass"]


@dataclass(frozen=True)
class PersonaRule:
    pattern: re.Pattern[str]
    role: str
    icon: str
    accent: str
    verb: str
    activity: str
    tool: str | None = None


# Order matters: the first matching rule wins.
PERSONA_RULES: list[PersonaRule] = [
    PersonaRule(
        re.compile(r"\b(plan|planner|orchestrat\w*|coordinator|supervisor|router|rout\w*|triage|intake|classif\w*|dispatch\w*|lead|strateg\w*)\b"),
        "Strategist",
        "compass",
        "#FFB454",
        "breaks the goal into a clear plan",
        "Planning the approach",
    ),
    PersonaRule(
        re.compile(r"\b(bill\w*|invoice\w*|refund\w*|payment\w*|charge\w*|ledger\w*|account\w*)\b"),
        "Billing Specialist",
        "receipt",
        "#FFD166",
        "checks the ledgers and payment records",
        "Pulling up the account",
        "ledger.lookup",
    ),
    PersonaRule(
        re.compile(r"\b(research\w*|search\w*|retriev\w*|browse\w*|web|scout\w*|gather\w*|collect\w*|lookup|kb)\b"),
        "Researcher",
        "search",
        "#5CC8FF",
        "gathers sources and fresh evidence",
        "Searching far and wide",
        "web.search",
    ),
    PersonaRule(
        re.compile(r"\b(analy\w*|analyst|insight\w*|sql|data\w*|reason\w*|synthesi[sz]\w*|evaluat\w*|scor\w*|budget\w*|performance|perf|diagnos\w*|debug\w*)\b"),
        "Analyst",
        "chart",
        "#A78BFA",
        "turns raw findings into sharp insight",
        "Finding the signal",
        "python.sandbox",
    ),
    PersonaRule(
        re.compile(r"\b(code\w*|coder|engineer\w*|dev|developer|build\w*|program\w*|implement\w*|backend|frontend)\b"),
        "Engineer",
        "code",
        "#7DD3FC",
        "crafts and checks the implementation",
        "Building the solution",
        "code.runner",
    ),
    PersonaRule(
        re.compile(r"\b(security|audit\w*|vulnerab\w*|pen\w*test\w*)\b"),
        "Guardian",
        "shield",
        "#4ED8C0",
        "audits the work for risks and weak spots",
        "Checking for vulnerabilities",
        "security.scan",
    ),
    PersonaRule(
        re.compile(r"\b(test\w*|qa|inspect\w*|lint\w*|verif\w*)\b"),
        "Reviewer",
        "shield",
        "#45E0C1",
        "checks quality, accuracy, and tone",
        "Reviewing with fresh eyes",
        "fact.check",
    ),
    PersonaRule(
        re.compile(r"\b(review\w*|editor\w*|edit\w*|critic\w*|valid\w*|check\w*|fact\w*|approv\w*|guard\w*|moderat\w*|concierge)\b"),
        "Reviewer",
        "shield",
        "#45E0C1",
        "reviews quality, accuracy, and tone",
        "Reviewing with fresh eyes",
        "fact.check",
    ),
    PersonaRule(
        re.compile(r"\b(writ\w*|draft\w*|author\w*|compos\w*|respond\w*|responder|answer\w*|generat\w*|summar\w*|copy\w*|report\w*|content|itinerar\w*|storytell\w*)\b"),
        "Writer",
        "pen",
        "#FF8A5B",
        "shapes the findings into a polished draft",
        "Writing the first draft",
    ),
    PersonaRule(
        re.compile(r"\b(send\w*|notif\w*|deliver\w*|publish\w*|email\w*|post\w*|reply|messeng\w*|escalat\w*)\b"),
        "Messenger",
        "send",
        "#FFD166",
        "delivers the finished work",
        "Sending it where it needs to go",
    ),
    PersonaRule(
        re.compile(r"\b(memory|store|recall|database|state|index\w*|librar\w*)\b"),
        "Librarian",
        "database",
        "#8FB8FF",
        "pulls the right context from memory",
        "Checking stored context",
        "memory.recall",
    ),
    PersonaRule(
        re.compile(r"\b(tool\w*|function\w*|action\w*|exec\w*|operator)\b"),
        "Operator",
        "wrench",
        "#FF9F6B",
        "runs the tools the job needs",
        "Running the right tool",
        "tool.run",
    ),
]


@dataclass
class Persona:
    id: str
    name: str
    role: str
    icon: str
    accent: str
    verb: str
    activity: str
    description: str
    tool: str | None = None
    kind: str = "agent"
    layer: int = 0
    order: int = 0
    x: float = 0.0
    y: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "icon": self.icon,
            "accent": self.accent,
            "verb": self.verb,
            "activity": self.activity,
            "description": self.description,
            "tool": self.tool,
            "kind": self.kind,
            "layer": self.layer,
            "x": self.x,
            "y": self.y,
        }


_OVERRIDE_KEYS = ("name", "role", "icon", "accent", "verb", "activity", "description", "tool")


def titleize(node_id: str) -> str:
    """Turn ``fact_checker`` / ``factChecker`` / ``KB_search`` into a friendly name."""
    raw = node_id.strip("_")
    if not raw:
        return "Agent"
    raw = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", raw)
    parts = [p for p in re.split(r"[\s_\-.]+", raw) if p]
    out: list[str] = []
    for part in parts:
        if len(part) > 1 and part.isupper():
            out.append(part)
        else:
            out.append(part[:1].upper() + part[1:])
    return " ".join(out) or "Agent"


def _match_rule(text: str) -> PersonaRule | None:
    for rule in PERSONA_RULES:
        if rule.pattern.search(text):
            return rule
    return None


def build_persona(
    node_id: str,
    *,
    kind: str = "agent",
    index: int = 0,
    overrides: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> Persona:
    """Create a persona for a node, with explicit metadata/overrides winning."""
    if kind == "start":
        return Persona(
            id=node_id,
            name="Start",
            role="Launch pad",
            icon="play",
            accent=START_ACCENT,
            verb="kicks off the run",
            activity="Starting the run",
            description="Where every run begins.",
            kind="start",
        )
    if kind == "end":
        return Persona(
            id=node_id,
            name="Finish",
            role="Finish line",
            icon="flag",
            accent=END_ACCENT,
            verb="wraps up the run",
            activity="Wrapping up",
            description="Where the finished work lands.",
            kind="end",
        )

    searchable = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", node_id)
    searchable = re.sub(r"[_\-.\s]+", " ", searchable).strip().lower()
    rule = _match_rule(searchable)
    if rule:
        role, icon, accent, verb, activity, tool = (
            rule.role,
            rule.icon,
            rule.accent,
            rule.verb,
            rule.activity,
            rule.tool,
        )
    else:
        role = "Specialist"
        icon = FALLBACK_ICONS[index % len(FALLBACK_ICONS)]
        accent = FALLBACK_COLORS[index % len(FALLBACK_COLORS)]
        verb = "moves the mission forward"
        activity = "Working on its part"
        tool = None

    name = titleize(node_id)
    description = f"{name} {verb}."

    merged: dict[str, Any] = {}
    if metadata:
        # LangGraph node metadata may carry presentation hints.
        for key in _OVERRIDE_KEYS:
            if metadata.get(key):
                merged[key] = metadata[key]
        if metadata.get("color") and "accent" not in merged:
            merged["accent"] = metadata["color"]
        if metadata.get("display_name") and "name" not in merged:
            merged["name"] = metadata["display_name"]
    if overrides:
        for key in _OVERRIDE_KEYS:
            value = overrides.get(key)
            # ``tool=None`` is a meaningful override: it removes the tool badge.
            if value is not None or (key == "tool" and key in overrides):
                merged[key] = value

    if "name" in merged:
        name = str(merged["name"])
    if "role" in merged:
        role = str(merged["role"])
    if "icon" in merged:
        icon = get_icon(str(merged["icon"]))
    if "accent" in merged:
        accent = str(merged["accent"])
    if "verb" in merged:
        verb = str(merged["verb"])
    if "activity" in merged:
        activity = str(merged["activity"])
    if "tool" in merged:
        value = merged["tool"]
        tool = None if value in (None, "", False) else str(value)
    if "description" in merged:
        description = str(merged["description"])
    else:
        description = f"{name} {verb}."

    return Persona(
        id=node_id,
        name=name,
        role=role,
        icon=get_icon(icon),
        accent=accent,
        verb=verb,
        activity=activity,
        description=description,
        tool=tool,
        kind="agent",
    )


def apply_overrides_to_icon(name: str) -> str:
    """Helper used by tests / callers that validate an icon name."""
    return name if name in ICON_NAMES else "sparkles"
