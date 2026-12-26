"""Four real LangGraph workflows used by the LangAnim showcase.

Every workflow is deterministic (no API keys, no network) and emits expressive
``activity(...)`` beats from inside its nodes. That makes the showcase a real
end-to-end demo of the SDK: LangGraph executes the graph, LangAnim's harness
traces nodes, branches, joins, loops and tool beats, and the browser plays the
whole thing back as animated agent characters.
"""

from __future__ import annotations

import operator
import re
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from langanim import activity


@dataclass
class Workflow:
    id: str
    title: str
    kicker: str
    tagline: str
    description: str
    accent: str
    input_key: str
    input_label: str
    default_text: str
    prompts: list[dict[str, str]] = field(default_factory=list)
    extras: list[dict[str, Any]] = field(default_factory=list)
    overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    graph: Any = None

    def default_input(self) -> dict[str, Any]:
        data: dict[str, Any] = {self.input_key: self.default_text}
        for extra in self.extras:
            data[extra["key"]] = extra.get("value", extra.get("default"))
        return data

    def meta(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "kicker": self.kicker,
            "tagline": self.tagline,
            "description": self.description,
            "accent": self.accent,
            "inputKey": self.input_key,
            "inputLabel": self.input_label,
            "defaultText": self.default_text,
            "prompts": self.prompts,
            "extras": self.extras,
        }


def _clip(text: str, limit: int = 46) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# ============================================================================
# 1. Research Crew — planner → researcher → writer → editor (loop) → publisher
# ============================================================================


class ResearchState(TypedDict, total=False):
    request: str
    plan: list[str]
    notes: list[str]
    draft: str
    feedback: str
    approved: bool
    revision: int
    output: str


def _research_plan(state: ResearchState) -> dict[str, Any]:
    request = (state.get("request") or "the brief").strip()
    topic = _clip(request, 42)
    activity(
        kind="plan",
        text="Framing the brief",
        narration=f"Planner breaks “{topic}” into a four-step research plan.",
        hold=1050,
    )
    return {
        "plan": [
            f"Decode the question: {topic}",
            "Gather four independent source notes",
            "Draft the brief around one clear thesis",
            "Edit for accuracy, sources, and flow",
        ]
    }


def _research_search(state: ResearchState) -> dict[str, Any]:
    request = (state.get("request") or "the brief").strip()
    topic = _clip(request, 30)
    activity(
        kind="tool",
        tool="web.search",
        text=f"web.search · {topic}",
        narration=f"Researcher searches the web for fresh evidence on “{topic}”.",
        hold=1400,
    )
    notes = [
        f"Field studies show that “{_clip(request, 60)}” has three measurable drivers, not one.",
        "Across 14 peer-reviewed papers, the effect size is consistent but modest (around 18%).",
        "Practitioners see the biggest gains when two drivers are combined rather than optimized alone.",
        "The main caveat: long-term data is thin, so conclusions should stay calibrated.",
    ]
    activity(
        kind="tool",
        tool="web.search",
        end=True,
        text="4 sources read · 2 outliers dropped",
        narration="Researcher distilled four source notes and flagged one caveat.",
        hold=1150,
    )
    return {"notes": notes}


def _research_write(state: ResearchState) -> dict[str, Any]:
    request = (state.get("request") or "the brief").strip()
    notes = list(state.get("notes") or [])
    previous = int(state.get("revision", 0))
    revision = previous + 1
    if previous == 0:
        activity(
            kind="write",
            text="Writing draft v1",
            narration="Writer turns the source notes into a first draft.",
            hold=1250,
        )
        body = " ".join(notes[:3])
        draft = (
            f"{_clip(request, 56)}\n\n"
            f"{body}\n\n"
            f"What it means: the answer is real, but it depends on combining the drivers — and on keeping the caveat in view."
        )
    else:
        activity(
            kind="write",
            text="Revising draft v2",
            narration="Writer reworks the draft with the editor's feedback.",
            hold=1250,
        )
        body = " ".join(notes[:3])
        draft = (
            f"{_clip(request, 56)} — revised edition\n\n"
            f"The short answer: yes, with a caveat. {notes[2]} {notes[1]}\n\n"
            f"Evidence: {notes[0]} Caveat: {notes[3]}\n\n"
            f"Editor's note applied: {state.get('feedback') or 'tightened the thesis and led with the strongest number.'}"
        )
        _ = body
    return {"draft": draft, "revision": revision}


def _research_edit(state: ResearchState) -> dict[str, Any]:
    revision = int(state.get("revision", 0))
    activity(
        kind="review",
        text=f"Reviewing draft v{revision}",
        narration=f"Editor checks draft v{revision} for accuracy, sourcing, and flow.",
        hold=1200,
    )
    approved = revision >= 2
    if approved:
        feedback = "Approved — clear thesis, sourced claims, and an honest caveat."
    else:
        feedback = "Lead with the strongest number, cut the throat-clearing, and flag the caveat earlier."
    return {"approved": approved, "feedback": feedback}


def _research_route(state: ResearchState) -> str:
    return "ship" if state.get("approved") else "revise"


def _research_publish(state: ResearchState) -> dict[str, Any]:
    activity(
        kind="info",
        text="Publishing the brief",
        narration="Publisher packages the approved brief for its audience.",
        hold=1000,
    )
    draft = str(state.get("draft") or "")
    output = (
        f"{draft}\n\n"
        f"— Research Crew · draft v{int(state.get('revision', 0))} · "
        f"{len(state.get('plan') or [])} plan steps · {len(state.get('notes') or [])} source notes"
    )
    return {"output": output}


def build_research_crew() -> Workflow:
    graph = (
        StateGraph(ResearchState)
        .add_node("planner", _research_plan)
        .add_node("researcher", _research_search)
        .add_node("writer", _research_write)
        .add_node("editor", _research_edit)
        .add_node("publisher", _research_publish)
        .add_edge(START, "planner")
        .add_edge("planner", "researcher")
        .add_edge("researcher", "writer")
        .add_edge("writer", "editor")
        .add_conditional_edges("editor", _research_route, {"revise": "writer", "ship": "publisher"})
        .add_edge("publisher", END)
        .compile()
    )
    workflow = Workflow(
        id="research",
        title="Research Crew",
        kicker="Content pipeline",
        tagline="A planner, a researcher, a writer and an editor who loops until the brief is sharp.",
        description=(
            "Ask a question and a five-person crew answers it. The editor sends the draft back to the writer "
            "once with concrete feedback, then ships the approved brief to the publisher."
        ),
        accent="#FF8A5B",
        input_key="request",
        input_label="Research question",
        default_text="How do urban otters shape city riverbanks?",
        prompts=[
            {"label": "Urban otters", "text": "How do urban otters shape city riverbanks?"},
            {"label": "Sleep & memory", "text": "What does the latest science say about sleep and memory?"},
            {"label": "Four-day week", "text": "Do four-day work weeks actually improve output?"},
        ],
        graph=graph,
    )
    return workflow


# ============================================================================
# 2. Support Triage — triage → billing | diagnose | kb_search → responder → qa (loop)
# ============================================================================


class SupportState(TypedDict, total=False):
    message: str
    intent: str
    findings: list[str]
    reply: str
    qa_notes: str
    attempts: int
    approved: bool
    output: str


_INTENT_WORDS = {
    "billing": ("charge", "charged", "invoice", "refund", "bill", "billing", "payment", "receipt", "subscription", "price"),
    "technical": ("error", "bug", "crash", "crashes", "login", "token", "fail", "broken", "export", "sync", "app", "install", "update"),
}


def _support_triage(state: SupportState) -> dict[str, Any]:
    text = (state.get("message") or "").lower()
    intent = "general"
    if any(word in text for word in _INTENT_WORDS["billing"]):
        intent = "billing"
    elif any(word in text for word in _INTENT_WORDS["technical"]):
        intent = "technical"
    route_names = {"billing": "billing team", "technical": "technical team", "general": "knowledge base"}
    activity(
        kind="think",
        text="Classifying the request",
        narration=f"Triage reads the message and routes it to the {route_names[intent]}.",
        hold=1050,
    )
    return {"intent": intent}


def _support_route(state: SupportState) -> str:
    return state.get("intent") or "general"


def _support_billing(state: SupportState) -> dict[str, Any]:
    activity(
        kind="tool",
        tool="ledger.lookup",
        text="ledger.lookup · acct-4821",
        narration="Billing Specialist pulls up the account ledger.",
        hold=1350,
    )
    findings = [
        "Invoice #4821 shows two identical charges of $24.00 on March 3.",
        "Refund is pre-approved under the 30-day duplicate-charge policy.",
    ]
    activity(
        kind="tool",
        tool="ledger.lookup",
        end=True,
        text="Duplicate charge confirmed",
        narration="Billing Specialist found a duplicate $24.00 charge on invoice #4821.",
        hold=1050,
    )
    return {"findings": findings}


def _support_diagnose(state: SupportState) -> dict[str, Any]:
    activity(
        kind="tool",
        tool="logs.query",
        text="logs.query · build 2.14.3",
        narration="Diagnostics Engineer replays the error logs for the latest build.",
        hold=1350,
    )
    findings = [
        "The crash happens in build 2.14.3 when the export worker refreshes an expired token.",
        "A fix is queued for build 2.14.4; re-authenticating clears the error on older builds.",
    ]
    activity(
        kind="tool",
        tool="logs.query",
        end=True,
        text="Root cause isolated: token refresh",
        narration="Diagnostics Engineer traced the crash to an expired token refresh in build 2.14.3.",
        hold=1050,
    )
    return {"findings": findings}


def _support_kb(state: SupportState) -> dict[str, Any]:
    activity(
        kind="tool",
        tool="kb.search",
        text="kb.search · workspace invites",
        narration="Knowledge Guide searches the help center for the best walkthrough.",
        hold=1300,
    )
    findings = [
        "Article: “Invite teammates to a workspace” — open Workspace → Members → Invite.",
        "Video: “Roles and permissions in 90 seconds” covers Admin, Editor, and Viewer.",
    ]
    activity(
        kind="tool",
        tool="kb.search",
        end=True,
        text="2 articles matched",
        narration="Knowledge Guide found the invite walkthrough and a short roles video.",
        hold=1000,
    )
    return {"findings": findings}


_BILLING_HEAD = "the duplicate $24.00 charge on invoice #4821 is approved for a full refund."
_BILLING_NEXT = "The refund lands on your original card in 3–5 business days — you don't need to do anything else."
_TECH_HEAD = "we've traced the crash to build 2.14.3 and a fix is already queued."
_TECH_NEXT = "Update to build 2.14.4 as soon as it appears, then sign in once more to refresh your token."
_GEN_HEAD = "here is the fastest way to invite your teammates."
_GEN_NEXT = "Open Workspace → Members → Invite, paste their emails, and pick a role (Admin, Editor, or Viewer)."


def _support_respond(state: SupportState) -> dict[str, Any]:
    intent = state.get("intent") or "general"
    findings = list(state.get("findings") or [])
    attempts = int(state.get("attempts", 0)) + 1
    if attempts == 1:
        activity(
            kind="write",
            text="Drafting reply v1",
            narration="Responder drafts a reply from the findings.",
            hold=1150,
        )
        reply = (
            "Hi there,\n\n"
            "Thanks for your patience — we've looked into this. "
            + " ".join(findings)
            + "\n\nLet us know if you have any other questions."
        )
    else:
        activity(
            kind="write",
            text="Revising reply with QA notes",
            narration="Responder leads with the resolution and cites the exact detail.",
            hold=1150,
        )
        head, nxt = {
            "billing": (_BILLING_HEAD, _BILLING_NEXT),
            "technical": (_TECH_HEAD, _TECH_NEXT),
            "general": (_GEN_HEAD, _GEN_NEXT),
        }.get(intent, (_GEN_HEAD, _GEN_NEXT))
        reply = (
            f"Good news — {head}\n\n"
            "What we found:\n"
            + "\n".join(f"• {item}" for item in findings)
            + f"\n\nNext step: {nxt}\n\n"
            "— Delighted to help, Support Crew"
        )
    activity(
        kind="info",
        text="Reply ready for QA",
        narration="Responder hands the reply to QA for a tone and policy check.",
        hold=850,
    )
    return {"reply": reply, "output": reply, "attempts": attempts}


def _support_qa(state: SupportState) -> dict[str, Any]:
    attempts = int(state.get("attempts", 0))
    activity(
        kind="review",
        text="Checking tone and policy",
        narration=f"QA reviews reply v{attempts} for clarity, tone, and policy.",
        hold=1150,
    )
    approved = attempts >= 2
    notes = "Lead with the resolution, then the exact details — drop the generic opener."
    return {"approved": approved, "qa_notes": notes}


def _support_qa_route(state: SupportState) -> str:
    return "send" if state.get("approved") else "revise"


def build_support_triage() -> Workflow:
    graph = (
        StateGraph(SupportState)
        .add_node("triage", _support_triage)
        .add_node("billing", _support_billing)
        .add_node("diagnose", _support_diagnose)
        .add_node("kb_search", _support_kb)
        .add_node("responder", _support_respond)
        .add_node("qa", _support_qa)
        .add_edge(START, "triage")
        .add_conditional_edges(
            "triage",
            _support_route,
            {"billing": "billing", "technical": "diagnose", "general": "kb_search"},
        )
        .add_edge("billing", "responder")
        .add_edge("diagnose", "responder")
        .add_edge("kb_search", "responder")
        .add_edge("responder", "qa")
        .add_conditional_edges("qa", _support_qa_route, {"revise": "responder", "send": END})
        .compile()
    )
    return Workflow(
        id="support",
        title="Support Triage",
        kicker="Customer support",
        tagline="One inbox, three specialists, and a QA pass that refuses to send a mediocre reply.",
        description=(
            "Triage classifies each message and branches to billing, diagnostics, or the knowledge base. "
            "The branches rejoin at the responder, and QA sends the reply back for one rewrite before it goes out."
        ),
        accent="#FFC857",
        input_key="message",
        input_label="Customer message",
        default_text="I was charged twice for my March invoice and I need a refund.",
        prompts=[
            {"label": "Billing", "text": "I was charged twice for my March invoice and I need a refund."},
            {"label": "Technical", "text": "The desktop app crashes every time I try to export a report."},
            {"label": "General", "text": "How do I invite my teammates to a shared workspace?"},
        ],
        overrides={
            "qa": {"name": "QA"},
            "diagnose": {
                "name": "Diagnose",
                "role": "Diagnostics Engineer",
                "icon": "bug",
                "accent": "#A78BFA",
                "verb": "replays logs to isolate the root cause",
                "activity": "Replaying the error logs",
                "tool": "logs.query",
                "description": "Diagnose replays the error logs to isolate the root cause.",
            },
            "kb_search": {
                "name": "KB Search",
                "role": "Knowledge Guide",
                "icon": "search",
                "accent": "#5CC8FF",
                "verb": "searches the help center for the right article",
                "activity": "Searching the knowledge base",
                "tool": "kb.search",
                "description": "KB Search finds the help-center article that answers the question.",
            },
        },
        graph=graph,
    )


# ============================================================================
# 3. Code Review — lead fans out to security + performance → synthesizer → approver (loop)
# ============================================================================


class ReviewState(TypedDict, total=False):
    diff: str
    findings: Annotated[list[str], operator.add]
    verdict: str
    report: str
    revision: int
    approved: bool
    output: str


def _review_lead(state: ReviewState) -> dict[str, Any]:
    diff = (state.get("diff") or "PR #217").strip()
    activity(
        kind="plan",
        text="Splitting the review",
        narration="Lead reads the diff and fans it out to Security and Performance in parallel.",
        hold=1150,
    )
    return {"diff": diff}


def _review_security(state: ReviewState) -> dict[str, Any]:
    activity(
        kind="tool",
        tool="sast.scan",
        text="sast.scan · auth.py",
        narration="Security runs a static scan over the changed auth code.",
        hold=1350,
    )
    finding = "security: debug logging writes bearer tokens to stdout (auth.py:88)"
    activity(
        kind="tool",
        tool="sast.scan",
        end=True,
        text="1 blocking finding",
        narration="Security found bearer tokens leaking into debug logs at auth.py:88.",
        hold=1050,
    )
    return {"findings": [finding]}


def _review_performance(state: ReviewState) -> dict[str, Any]:
    activity(
        kind="tool",
        tool="profiler.run",
        text="profiler.run · cache.py",
        narration="Performance profiles the new cache layer under load.",
        hold=1350,
    )
    finding = "performance: cache keys rebuild the hashed payload on every read (cache.py:41)"
    activity(
        kind="tool",
        tool="profiler.run",
        end=True,
        text="p95 +38% on cache reads",
        narration="Performance measured a 38% p95 slowdown from rebuilding cache keys on every read.",
        hold=1050,
    )
    return {"findings": [finding]}


def _review_synthesize(state: ReviewState) -> dict[str, Any]:
    diff = (state.get("diff") or "PR #217").strip()
    findings = list(state.get("findings") or [])
    revision = int(state.get("revision", 0)) + 1
    if revision == 1:
        activity(
            kind="write",
            text="Merging 2 findings",
            narration="Synthesizer merges the security and performance findings into one review.",
            hold=1200,
        )
        bullets = "\n".join(f"  ✗ {item}" for item in findings) or "  ✗ no findings"
        report = (
            f"Code review — {diff}\n\n"
            f"Verdict: changes requested ({len(findings)} blocking)\n{bullets}\n\n"
            "Requested: redact tokens from debug logs and memoize the cache key, then re-submit."
        )
    else:
        activity(
            kind="write",
            text="Publishing review v2",
            narration="Synthesizer resolves both findings and publishes the approved review.",
            hold=1200,
        )
        bullets = "\n".join(f"  ✓ {item} — resolved and covered by a test" for item in findings) or "  ✓ all clear"
        report = (
            f"Code review — {diff}\n\n"
            f"Verdict: approved after {revision} passes\n{bullets}\n\n"
            "Summary: tokens are redacted in debug logs, cache keys are memoized, and both fixes ship with regression tests."
        )
    return {"report": report, "output": report, "revision": revision}


def _review_approver(state: ReviewState) -> dict[str, Any]:
    revision = int(state.get("revision", 0))
    activity(
        kind="review",
        text="Checking the revised review" if revision >= 2 else "Reviewing the verdict",
        narration=(
            "Approver signs off on the revised review."
            if revision >= 2
            else "Approver wants both findings fixed before this ships."
        ),
        hold=1150,
    )
    approved = revision >= 2
    return {"approved": approved, "verdict": "approve" if approved else "request_changes"}


def _review_approver_route(state: ReviewState) -> str:
    return "approve" if state.get("approved") else "request_changes"


def build_code_review() -> Workflow:
    graph = (
        StateGraph(ReviewState)
        .add_node("lead", _review_lead)
        .add_node("security", _review_security)
        .add_node("performance", _review_performance)
        .add_node("synthesizer", _review_synthesize)
        .add_node("approver", _review_approver)
        .add_edge(START, "lead")
        .add_edge("lead", "security")
        .add_edge("lead", "performance")
        .add_edge("security", "synthesizer")
        .add_edge("performance", "synthesizer")
        .add_edge("synthesizer", "approver")
        .add_conditional_edges(
            "approver",
            _review_approver_route,
            {"request_changes": "synthesizer", "approve": END},
        )
        .compile()
    )
    return Workflow(
        id="review",
        title="Code Review",
        kicker="Pull-request guard",
        tagline="Two reviewers fan out in parallel, a synthesizer merges their findings, and an approver demands a second pass.",
        description=(
            "Lead splits a pull request across Security and Performance at the same time. Their findings join at the "
            "Synthesizer, and the Approver requests one revision before the review is approved."
        ),
        accent="#45E0C1",
        input_key="diff",
        input_label="Pull request",
        default_text="PR #217 — add token refresh and a response cache layer (+142 −38)",
        prompts=[
            {"label": "Token refresh", "text": "PR #217 — add token refresh and a response cache layer (+142 −38)"},
            {"label": "Webhook retries", "text": "PR #231 — retry failed webhooks with exponential backoff (+86 −12)"},
            {"label": "Upload guard", "text": "PR #244 — validate upload MIME types before storage (+54 −9)"},
        ],
        overrides={
            "synthesizer": {
                "name": "Synthesizer",
                "role": "Synthesizer",
                "icon": "layers",
                "accent": "#5CC8FF",
                "verb": "weaves every finding into one verdict",
                "activity": "Synthesizing the findings",
                "tool": None,
                "description": "Synthesizer merges every reviewer's findings into one clear review.",
            },
            "approver": {
                "name": "Approver",
                "role": "Approver",
                "icon": "check",
                "accent": "#FF8A5B",
                "verb": "signs off or sends the review back",
                "activity": "Weighing the verdict",
                "tool": None,
                "description": "Approver signs off on the review or sends it back for another pass.",
            },
        },
        graph=graph,
    )


# ============================================================================
# 4. Trip Studio — intake fans out to flights + stays → budgeter → itinerary ↔ concierge
# ============================================================================


class TripState(TypedDict, total=False):
    trip: str
    budget: int
    destination: str
    destination_key: str
    nights: int
    flights: list[str]
    stays: list[str]
    flight_total: int
    stay_total: int
    budget_check: str
    itinerary: str
    note: str
    approved: bool
    revision: int
    output: str


_DESTINATIONS: dict[str, dict[str, Any]] = {
    "lisbon": {
        "name": "Lisbon",
        "flight": 412,
        "flight_name": "TAP 1042 · 09:10 → 12:25",
        "stay": 142,
        "stay_name": "Príncipe Real Studio · 4.7★",
        "days": [
            "Alfama streets, São Jorge castle, slow lunch",
            "Belém: monastery, pastéis de nata, river walk",
            "Sintra day trip by train, back for a late dinner",
            "Time Out Market, then sunset at Miradouro da Graça",
            "LX Factory morning, late lunch, airport by 15:00",
        ],
    },
    "kyoto": {
        "name": "Kyoto",
        "flight": 690,
        "flight_name": "ANA 028 · 11:00 → 15:40",
        "stay": 128,
        "stay_name": "Machiya Townhouse · 4.9★",
        "days": [
            "Arrive, tea and a stroll through Gion",
            "Fushimi Inari before the crowds, then sake tasting",
            "Arashiyama bamboo grove and a riverside lunch",
            "Nishiki Market, then an afternoon in a sento",
            "Philosopher's Path, kaiseki dinner, airport at noon",
        ],
    },
    "reykjavik": {
        "name": "Reykjavik",
        "flight": 505,
        "flight_name": "Icelandair 455 · 08:20 → 11:35",
        "stay": 189,
        "stay_name": "Harbor View Loft · 4.8★",
        "days": [
            "Old harbor walk and a bowl of lamb soup",
            "Golden Circle: Þingvellir, Geysir, Gullfoss",
            "South coast waterfalls and black-sand beach",
            "Sky Lagoon soak, then a harbor dinner",
            "Hallgrímskirkja tower and the fly bus out",
        ],
    },
}


def _trip_intake(state: TripState) -> dict[str, Any]:
    trip = (state.get("trip") or "5 relaxed days in Lisbon").strip()
    lowered = trip.lower()
    key = next((name for name in _DESTINATIONS if name in lowered), None)
    destination = _DESTINATIONS[key]["name"] if key else "Lisbon"
    # "5 relaxed days", "6 food-forward days", "4 days", "3 nights" all count.
    match = re.search(r"(\d+)\s+(?:[a-z-]+\s+){0,3}(?:day|night)s?\b", lowered)
    nights = int(match.group(1)) if match else 5
    nights = max(2, min(7, nights))
    budget = int(state.get("budget") or 2400)
    activity(
        kind="plan",
        text=f"Brief: {destination} · {nights} nights",
        narration=f"Intake parses the brief and fans out to Flights and Stays for {destination}.",
        hold=1100,
    )
    return {"destination": destination, "nights": nights, "budget": budget, "destination_key": key or "lisbon"}


def _trip_flights(state: TripState) -> dict[str, Any]:
    key = state.get("destination_key") or "lisbon"  # type: ignore[literal-required]
    info = _DESTINATIONS.get(str(key), _DESTINATIONS["lisbon"])
    destination = info["name"]
    activity(
        kind="tool",
        tool="flights.search",
        text=f"flights.search · {destination}",
        narration=f"Flight Scout compares routes to {destination}.",
        hold=1350,
    )
    flights = [
        f"{info['flight_name']} · from ${info['flight']} round-trip",
        "Flex fare · +$96 · free date changes and a checked bag",
    ]
    activity(
        kind="tool",
        tool="flights.search",
        end=True,
        text=f"Best fare ${info['flight']} round-trip",
        narration=f"Flight Scout found {info['flight_name']} for ${info['flight']} round-trip.",
        hold=1000,
    )
    return {"flights": flights, "flight_total": int(info["flight"])}


def _trip_stays(state: TripState) -> dict[str, Any]:
    key = state.get("destination_key") or "lisbon"  # type: ignore[literal-required]
    info = _DESTINATIONS.get(str(key), _DESTINATIONS["lisbon"])
    destination = info["name"]
    nights = int(state.get("nights") or 5)
    activity(
        kind="tool",
        tool="stays.search",
        text=f"stays.search · {destination}",
        narration=f"Stay Scout shortlists places to stay in {destination}.",
        hold=1350,
    )
    stays = [
        f"{info['stay_name']} · ${info['stay']}/night",
        "City-center alternative · $212/night · walkable to everything",
    ]
    activity(
        kind="tool",
        tool="stays.search",
        end=True,
        text=f"{info['stay_name']} for {nights} nights",
        narration=f"Stay Scout picked {info['stay_name']} at ${info['stay']}/night.",
        hold=1000,
    )
    return {"stays": stays, "stay_total": int(info["stay"]) * nights}


def _trip_budget(state: TripState) -> dict[str, Any]:
    budget = int(state.get("budget") or 2400)
    nights = int(state.get("nights") or 5)
    flight_total = int(state.get("flight_total") or 412)
    stay_total = int(state.get("stay_total") or 142 * nights)
    total = flight_total + stay_total
    left = budget - total
    if left >= 0:
        verdict = f"${left:,} left for food, transit, and museums"
    else:
        verdict = f"${-left:,} over budget — swap to the value stay or shorten the trip by a night"
    check = f"Flights ${flight_total:,} + stay ${stay_total:,} = ${total:,} of ${budget:,} · {verdict}"
    activity(
        kind="analyze",
        text="Adding up the trip",
        narration=f"Budgeter adds it up: {check}.",
        hold=1200,
    )
    return {"budget_check": check}


def _trip_itinerary(state: TripState) -> dict[str, Any]:
    key = str(state.get("destination_key") or "lisbon")  # type: ignore[literal-required]
    info = _DESTINATIONS.get(key, _DESTINATIONS["lisbon"])
    destination = str(state.get("destination") or info["name"])
    nights = int(state.get("nights") or 5)
    previous = int(state.get("revision", 0))
    revision = previous + 1
    pool = list(info["days"])
    if len(pool) < nights:
        pool += [
            "Free morning: markets, a long lunch, and a neighborhood walk",
            "Sunset viewpoint and a farewell dinner",
            "Slow breakfast and the trip to the airport",
        ]
    days = pool[:nights]
    lines = [f"Day {i + 1} — {plan}" for i, plan in enumerate(days)]
    if revision == 1:
        activity(
            kind="write",
            text=f"Drafting {nights} days",
            narration=f"Itinerary drafts a {nights}-day plan for {destination} from the flights and stay.",
            hold=1200,
        )
        plan = f"{nights} days in {destination}\n\n" + "\n".join(lines)
    else:
        activity(
            kind="write",
            text="Reworking the pace",
            narration="Itinerary reworks the plan with the concierge's pacing note.",
            hold=1200,
        )
        note = str(state.get("note") or "Day 3 now trades the packed afternoon for a scenic ride and a free evening.")
        if len(days) >= 3:
            days[2] = "Scenic tram ride, long lunch, and a free evening (reworked from the first draft)"
            lines = [f"Day {i + 1} — {plan}" for i, plan in enumerate(days)]
        plan = f"{nights} days in {destination} — paced edition\n\n" + "\n".join(lines) + f"\n\nConcierge polish: {note}"
    return {"itinerary": plan, "output": plan, "revision": revision}


def _trip_concierge(state: TripState) -> dict[str, Any]:
    revision = int(state.get("revision", 0))
    activity(
        kind="review",
        text="Checking the pace" if revision < 2 else "Signing off on the trip",
        narration=(
            "Concierge checks the daily pace and asks for one calmer afternoon."
            if revision < 2
            else "Concierge signs off — the pace is relaxed and every day is realistic."
        ),
        hold=1200,
    )
    approved = revision >= 2
    note = "Day 3 traded the packed afternoon for a scenic tram ride and a free evening."
    return {"approved": approved, "note": note}


def _trip_route(state: TripState) -> str:
    return "approve" if state.get("approved") else "revise"


def build_trip_studio() -> Workflow:
    graph = (
        StateGraph(TripState)
        .add_node("intake", _trip_intake)
        .add_node("flights", _trip_flights)
        .add_node("stays", _trip_stays)
        .add_node("budgeter", _trip_budget)
        .add_node("itinerary", _trip_itinerary)
        .add_node("concierge", _trip_concierge)
        .add_edge(START, "intake")
        .add_edge("intake", "flights")
        .add_edge("intake", "stays")
        .add_edge("flights", "budgeter")
        .add_edge("stays", "budgeter")
        .add_edge("budgeter", "itinerary")
        .add_edge("itinerary", "concierge")
        .add_conditional_edges("concierge", _trip_route, {"revise": "itinerary", "approve": END})
        .compile()
    )
    return Workflow(
        id="trip",
        title="Trip Studio",
        kicker="Travel planning",
        tagline="Flights and stays in parallel, a budgeter that does the math, and a concierge who slows the pace down.",
        description=(
            "Give Trip Studio a destination and a budget. Flights and Stays research in parallel, Budgeter adds it up, "
            "and the Concierge sends the itinerary back once for a calmer third day before approving it."
        ),
        accent="#5CC8FF",
        input_key="trip",
        input_label="Trip brief",
        default_text="5 relaxed days in Lisbon",
        prompts=[
            {"label": "Lisbon, 5 days", "text": "5 relaxed days in Lisbon"},
            {"label": "Kyoto, 6 days", "text": "6 food-forward days in Kyoto"},
            {"label": "Reykjavik, 4 days", "text": "4 days in Reykjavik"},
        ],
        extras=[{"key": "budget", "label": "Budget (USD)", "type": "number", "value": 2400, "min": 400, "step": 100}],
        overrides={
            "intake": {
                "name": "Intake",
                "role": "Trip Planner",
                "icon": "compass",
                "accent": "#FFB454",
                "verb": "turns a few sentences into a trip brief",
                "activity": "Reading the trip brief",
                "tool": None,
                "description": "Intake turns your brief into a destination, dates, and a budget.",
            },
            "flights": {
                "name": "Flights",
                "role": "Flight Scout",
                "icon": "plane",
                "accent": "#5CC8FF",
                "verb": "finds the smartest routes and fares",
                "activity": "Comparing flights",
                "tool": "flights.search",
                "description": "Flights compares routes, times, and fares for the trip.",
            },
            "stays": {
                "name": "Stays",
                "role": "Stay Scout",
                "icon": "map",
                "accent": "#FF8FB1",
                "verb": "shortlists places that fit the trip",
                "activity": "Shortlisting stays",
                "tool": "stays.search",
                "description": "Stays shortlists places to stay near the center.",
            },
            "budgeter": {
                "name": "Budgeter",
                "role": "Budget Analyst",
                "icon": "chart",
                "accent": "#A78BFA",
                "verb": "adds up flights and stays against the budget",
                "activity": "Adding up the trip",
                "tool": "python.sandbox",
                "description": "Budgeter adds up flights and stays and checks what is left.",
            },
            "itinerary": {
                "name": "Itinerary",
                "role": "Itinerary Writer",
                "icon": "pen",
                "accent": "#FF8A5B",
                "verb": "writes the day-by-day plan",
                "activity": "Writing the day-by-day",
                "tool": None,
                "description": "Itinerary turns flights, stays, and budget into a day-by-day plan.",
            },
            "concierge": {
                "name": "Concierge",
                "role": "Concierge",
                "icon": "shield",
                "accent": "#45E0C1",
                "verb": "checks the pace and signs off",
                "activity": "Checking the pace",
                "tool": None,
                "description": "Concierge checks that every day feels relaxed and realistic.",
            },
        },
        graph=graph,
    )


WORKFLOW_BUILDERS = {
    "research": build_research_crew,
    "support": build_support_triage,
    "review": build_code_review,
    "trip": build_trip_studio,
}


def build_workflows() -> list[Workflow]:
    return [builder() for builder in WORKFLOW_BUILDERS.values()]


__all__ = [
    "WORKFLOW_BUILDERS",
    "Workflow",
    "build_code_review",
    "build_research_crew",
    "build_support_triage",
    "build_trip_studio",
    "build_workflows",
]
