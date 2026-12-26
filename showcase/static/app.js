/* ==========================================================================
   LangAnim showcase front-end.
   Thin paint layer: all topology, personas, layout, pacing and tracing happen
   in Python. This module wires the SDK renderer to the showcase's SSE routes.
   ========================================================================== */

import { createStage } from "/sdk/langanim-stage.js";

/* ------------------------------------------------------------------ helpers */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const WORKFLOW_FILES = {
  research: "research_crew.py",
  support: "support_triage.py",
  review: "code_review.py",
  trip: "trip_studio.py",
};

const FORM_TITLES = {
  research: "Brief the crew",
  support: "Triage a ticket",
  review: "Guard the pull request",
  trip: "Plan the trip",
};

const OUTPUT_PLACEHOLDER =
  "Run a workflow and its final state — the exact value returned by the graph — appears here.";

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function joinUrl(...parts) {
  return parts.map((p) => String(p).replace(/^\/+|\/+$/g, "")).join("/");
}

async function postJSON(url, body = {}) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    throw new Error((data && data.error) || `Request failed (${response.status})`);
  }
  return data || {};
}

function hexToRgb(hex) {
  let h = String(hex || "#ff8a5b").trim();
  if (!/^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(h)) return [255, 138, 91];
  if (h.length === 4) h = "#" + h[1] + h[1] + h[2] + h[2] + h[3] + h[3];
  return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
}

function mixHex(hex, target, amount) {
  const [r, g, b] = hexToRgb(hex);
  const [tr, tg, tb] = target;
  const mix = (a, t) => Math.round(a + (t - a) * amount);
  return `rgb(${mix(r, tr)}, ${mix(g, tg)}, ${mix(b, tb)})`;
}
const lighten = (hex, amount) => mixHex(hex, [255, 255, 255], amount);
const darken = (hex, amount) => mixHex(hex, [0, 0, 0], amount);

/* ------------------------------------------------------------------- toast */
let toastTimer = null;
function toast(message) {
  const node = $("#toast");
  if (!node) return;
  node.textContent = message;
  node.classList.add("is-on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove("is-on"), 2200);
}

/* -------------------------------------------------------------------- copy */
async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    /* fall through to the legacy path */
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  } catch {
    return false;
  }
}

function flashCopied(button) {
  if (!button) return;
  button.classList.add("is-copied");
  const textNode = button.querySelector(".copy-btn span, .install-copy, .mini-install em, .cta-install em");
  const original = textNode ? textNode.textContent : null;
  if (textNode) textNode.textContent = "Copied";
  setTimeout(() => {
    button.classList.remove("is-copied");
    if (textNode && original != null) textNode.textContent = original;
  }, 1600);
}

function setupCopyButtons() {
  document.addEventListener("click", async (event) => {
    const trigger = event.target.closest("[data-copy]");
    if (!trigger) return;
    const text = trigger.getAttribute("data-copy") || "";
    const ok = await copyText(text);
    if (ok) {
      flashCopied(trigger);
      toast(`Copied  ${text}`);
    } else {
      toast(`Copy failed — select this text: ${text}`);
    }
  });
}

/* ------------------------------------------------------------------ reveal */
function setupReveal() {
  document.documentElement.classList.add("js");
  const items = $$(".reveal");
  if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    items.forEach((node) => node.classList.add("is-visible"));
    return;
  }
  $$(".hero .reveal").forEach((node, index) => node.style.setProperty("--reveal-delay", `${index * 70}ms`));
  $$(".bento .reveal").forEach((node, index) => node.style.setProperty("--reveal-delay", `${(index % 2) * 90}ms`));
  $$(".pg-grid .reveal, .pg-output-panel.reveal").forEach((node, index) => node.style.setProperty("--reveal-delay", `${index * 80}ms`));
  $$(".ref-grid .reveal").forEach((node, index) => node.style.setProperty("--reveal-delay", `${(index % 2) * 90}ms`));

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      }
    },
    { threshold: 0.1, rootMargin: "0px 0px -6% 0px" }
  );
  items.forEach((node) => observer.observe(node));
}

function revealEverything() {
  $$(".reveal").forEach((node) => node.classList.add("is-visible"));
}

function setupNav() {
  const nav = $(".nav");
  if (!nav) return;
  const update = () => nav.classList.toggle("is-stuck", window.scrollY > 10);
  update();
  window.addEventListener("scroll", update, { passive: true });
}

/* -------------------------------------------------------------------- cast */
const CAST_ICONS = {
  compass: ["M12 2a10 10 0 1 0 0 20a10 10 0 1 0 0-20", "m16.24 7.76-2.12 6.36-6.36 2.12 2.12-6.36 6.36-2.12z"],
  search: ["M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14", "m20 20-4.2-4.2"],
  pen: ["M12 20h9", "M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z"],
  shield: ["M12 22s8-3.5 8-10V5l-8-3-8 3v7c0 6.5 8 10 8 10z", "m9 12 2 2 4-4"],
  send: ["m22 2-7 20-4-9-9-4 20-7z", "M22 2 11 13"],
  sparkles: ["m12 3 1.9 5.8 5.8 1.9-5.8 1.9L12 18.4l-1.9-5.8-5.8-1.9 5.8-1.9L12 3z"],
};

function castCardHtml(node, index) {
  const accent = node.accent || "#FF8A5B";
  const paths = CAST_ICONS[node.icon] || CAST_ICONS.sparkles;
  const icon = paths.map((d) => `<path d="${d}"/>`).join("");
  const gradId = `cast-grad-${index}`;
  return `
    <div class="cast-card" style="--accent:${escapeHtml(accent)}">
      <div class="cast-avatar" aria-hidden="true">
        <svg viewBox="0 0 80 80" fill="none">
          <defs>
            <radialGradient id="${gradId}" cx="34%" cy="24%" r="86%">
              <stop offset="0%" stop-color="${lighten(accent, 0.46)}"/>
              <stop offset="48%" stop-color="${accent}"/>
              <stop offset="100%" stop-color="${darken(accent, 0.28)}"/>
            </radialGradient>
          </defs>
          <ellipse cx="40" cy="68.5" rx="21" ry="4.2" fill="rgba(0,0,0,.55)"/>
          <path d="M40 13.5V8" stroke="${lighten(accent, 0.25)}" stroke-width="2.2" stroke-linecap="round"/>
          <circle cx="40" cy="6.4" r="3.1" fill="${lighten(accent, 0.4)}"/>
          <path d="M21 37c-6 1.5-9.4 5-10.6 10" stroke="${darken(accent, 0.05)}" stroke-width="4.8" stroke-linecap="round"/>
          <path d="M59 37c6 1.5 9.4 5 10.6 10" stroke="${darken(accent, 0.05)}" stroke-width="4.8" stroke-linecap="round"/>
          <circle cx="40" cy="36" r="23" fill="url(#${gradId})"/>
          <ellipse cx="31.5" cy="24" rx="8.4" ry="4.8" fill="rgba(255,255,255,.28)" transform="rotate(-26 31.5 24)"/>
          <rect x="26" y="27.5" width="28" height="16.5" rx="8.25" fill="#0a0e19"/>
          <circle cx="34.4" cy="35.8" r="2.7" fill="#ffffff"/>
          <circle cx="45.6" cy="35.8" r="2.7" fill="#ffffff"/>
          <circle cx="33.6" cy="34.9" r="0.9" fill="${accent}"/>
          <circle cx="44.8" cy="34.9" r="0.9" fill="${accent}"/>
          <path d="M36.4 40.3q3.6 2.7 7.2 0" stroke="${lighten(accent, 0.2)}" stroke-width="1.5" stroke-linecap="round"/>
          <circle cx="59" cy="53.5" r="9.6" fill="#0b1220" stroke="${accent}" stroke-width="1.4"/>
          <g transform="translate(52.7 47.2) scale(0.525)" fill="none" stroke="${lighten(accent, 0.25)}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${icon}</g>
        </svg>
      </div>
      <span class="cast-name">${escapeHtml(node.name)}</span>
      <span class="cast-role">${escapeHtml(node.role || "Agent")}</span>
      <span class="cast-verb">${escapeHtml(node.description || node.verb || "")}</span>
      ${node.tool ? `<span class="cast-tool">${escapeHtml(node.tool)}</span>` : ""}
    </div>`;
}

function renderCast(scene) {
  const grid = $("#cast-grid");
  const count = $("#cast-count");
  if (!grid || !scene) return;
  const agents = (scene.nodes || []).filter((n) => n.kind === "agent");
  if (count) count.textContent = `${agents.length} agents`;
  grid.innerHTML = agents.map((node, index) => castCardHtml(node, index)).join("");
}

/* --------------------------------------------------------------- code tabs */
const CODE_SAMPLES = {
  quickstart: {
    file: "quickstart.py",
    note: "That is the whole setup. Swap in any compiled LangGraph — or an uncompiled StateGraph builder — and LangAnim maps it.",
    code: `<span class="tk-k">from</span> typing <span class="tk-k">import</span> TypedDict
<span class="tk-k">from</span> langgraph.graph <span class="tk-k">import</span> StateGraph, START, END
<span class="tk-k">from</span> langanim <span class="tk-k">import</span> langanim, activity


<span class="tk-k">class</span> <span class="tk-f">Brief</span>(TypedDict, total=<span class="tk-k">False</span>):
    request: str
    plan: list[str]
    draft: str
    revision: int
    approved: bool
    output: str


<span class="tk-k">def</span> <span class="tk-f">planner</span>(state: Brief):
    activity(kind=<span class="tk-s">"plan"</span>, text=<span class="tk-s">"Framing the brief"</span>)
    <span class="tk-k">return</span> {<span class="tk-s">"plan"</span>: [<span class="tk-s">"gather"</span>, <span class="tk-s">"draft"</span>, <span class="tk-s">"edit"</span>]}


<span class="tk-k">def</span> <span class="tk-f">researcher</span>(state: Brief):
    activity(kind=<span class="tk-s">"tool"</span>, tool=<span class="tk-s">"web.search"</span>, text=<span class="tk-s">"Searching the web"</span>)
    <span class="tk-k">return</span> {<span class="tk-s">"draft"</span>: <span class="tk-s">"first draft"</span>}


<span class="tk-k">def</span> <span class="tk-f">writer</span>(state: Brief):
    activity(kind=<span class="tk-s">"write"</span>, text=<span class="tk-s">"Writing the brief"</span>)
    revision = state.get(<span class="tk-s">"revision"</span>, <span class="tk-s">0</span>) + <span class="tk-s">1</span>
    <span class="tk-k">return</span> {<span class="tk-s">"revision"</span>: revision, <span class="tk-s">"draft"</span>: <span class="tk-s">f"draft v{revision}"</span>}


<span class="tk-k">def</span> <span class="tk-f">editor</span>(state: Brief):
    activity(kind=<span class="tk-s">"review"</span>, text=<span class="tk-s">"Checking the draft"</span>)
    <span class="tk-k">return</span> {<span class="tk-s">"approved"</span>: state.get(<span class="tk-s">"revision"</span>, <span class="tk-s">0</span>) &gt;= <span class="tk-s">2</span>}


<span class="tk-k">def</span> <span class="tk-f">route</span>(state: Brief) -&gt; str:
    <span class="tk-k">return</span> <span class="tk-s">"ship"</span> <span class="tk-k">if</span> state.get(<span class="tk-s">"approved"</span>) <span class="tk-k">else</span> <span class="tk-s">"revise"</span>


graph = (
    StateGraph(Brief)
    .add_node(<span class="tk-s">"planner"</span>, planner)
    .add_node(<span class="tk-s">"researcher"</span>, researcher)
    .add_node(<span class="tk-s">"writer"</span>, writer)
    .add_node(<span class="tk-s">"editor"</span>, editor)
    .add_edge(START, <span class="tk-s">"planner"</span>)
    .add_edge(<span class="tk-s">"planner"</span>, <span class="tk-s">"researcher"</span>)
    .add_edge(<span class="tk-s">"researcher"</span>, <span class="tk-s">"writer"</span>)
    .add_edge(<span class="tk-s">"writer"</span>, <span class="tk-s">"editor"</span>)
    .add_conditional_edges(<span class="tk-s">"editor"</span>, route, {<span class="tk-s">"revise"</span>: <span class="tk-s">"writer"</span>, <span class="tk-s">"ship"</span>: END})
    .compile()
)

<span class="tk-c"># One line: auto-map, assign personas, trace real runs, tour everything.</span>
stage = langanim(graph, auto_explore=<span class="tk-k">True</span>)
stage.show()</code>`,
  },
  app: {
    file: "app.py",
    note: "The built-in viewer, SSE bridge and control routes mount under your path. FastAPI works the same way because it is ASGI.",
    code: `<span class="tk-k">from</span> starlette.applications <span class="tk-k">import</span> Starlette
<span class="tk-k">from</span> langanim <span class="tk-k">import</span> langanim

<span class="tk-k">from</span> research_crew <span class="tk-k">import</span> graph

app = Starlette()

<span class="tk-c"># Mounts the viewer, SSE stream and control API at /langanim</span>
stage = langanim(
    graph,
    title=<span class="tk-s">"Research Crew"</span>,
    auto_explore=<span class="tk-k">True</span>,
    speed=<span class="tk-s">1.0</span>,
    app=app,
    path=<span class="tk-s">"/langanim"</span>,
)

<span class="tk-c"># Or attach it later to any Starlette / FastAPI app:</span>
stage.attach(app, <span class="tk-s">"/agents/research"</span>)


<span class="tk-c"># Run it:</span>
<span class="tk-c">#   pip install "langanim[demo]" uvicorn</span>
<span class="tk-c">#   uvicorn app:app --reload  →  http://127.0.0.1:8000/langanim</span>

<span class="tk-c"># Prefer no web UI at all? Run it in Python and inspect the trace:</span>
result = stage.invoke({<span class="tk-s">"request"</span>: <span class="tk-s">"How do urban otters shape city riverbanks?"</span>})
<span class="tk-k">print</span>(result[<span class="tk-s">"output"</span>])</code>`,
  },
  beats: {
    file: "beats.py",
    note: "activity() auto-detects which node is running from LangGraph's config, so parallel fan-out attributes every beat correctly.",
    code: `<span class="tk-k">from</span> langanim <span class="tk-k">import</span> activity

<span class="tk-k">def</span> <span class="tk-f">billing</span>(state: Ticket):
    <span class="tk-c"># Tool beat: start (wrench badge + orbit appears on the agent)</span>
    activity(
        kind=<span class="tk-s">"tool"</span>,
        tool=<span class="tk-s">"ledger.lookup"</span>,
        text=<span class="tk-s">"ledger.lookup · acct-4821"</span>,
        narration=<span class="tk-s">"Billing pulls up the account ledger."</span>,
    )
    findings = lookup_ledger(state[<span class="tk-s">"message"</span>])

    <span class="tk-c"># Tool beat: end (shows the result in the thought bubble)</span>
    activity(
        kind=<span class="tk-s">"tool"</span>,
        tool=<span class="tk-s">"ledger.lookup"</span>,
        end=<span class="tk-k">True</span>,
        text=<span class="tk-s">"Duplicate charge confirmed"</span>,
        hold=<span class="tk-s">1100</span>,  <span class="tk-c"># ms to linger on this beat</span>
    )
    <span class="tk-k">return</span> {<span class="tk-s">"findings"</span>: findings}


<span class="tk-k">def</span> <span class="tk-f">qa</span>(state: Ticket):
    <span class="tk-c"># Kind aliases: think / plan / tool / info / write / review / done</span>
    activity(
        kind=<span class="tk-s">"review"</span>,
        text=<span class="tk-s">"Checking tone and policy"</span>,
        narration=<span class="tk-s">"QA reviews the reply before it goes out."</span>,
    )
    <span class="tk-k">return</span> {<span class="tk-s">"approved"</span>: state.get(<span class="tk-s">"attempts"</span>, <span class="tk-s">0</span>) &gt;= <span class="tk-s">2</span>}


<span class="tk-c"># No activity() calls? The harness still traces node enter / exit,</span>
<span class="tk-c"># edge traversals, branches, loop-backs, tool callbacks and finish lines.</span></code>`,
  },
  cli: {
    file: "terminal",
    note: "The CLI reads module:graph, auto-discovers the topology and serves the built-in viewer. No Node, no frontend build.",
    code: `<span class="tk-c"># Install once</span>
$ pip install langanim

<span class="tk-c"># Tour any compiled graph in the built-in viewer</span>
$ langanim serve my_agent.graph:graph --auto-explore --speed 1.2

<span class="tk-c"># Tune the tour: no loop, 3.5s rest between cycles</span>
$ langanim serve my_agent.graph:graph --auto-explore --no-loop --loop-delay 3.5

<span class="tk-c"># Inspect what LangAnim discovered — nodes, personas, layout</span>
$ langanim inspect my_agent.graph:graph --json

<span class="tk-c"># Launch the LangAnim sample website + this playground</span>
$ langanim demo
<span class="tk-c"># or: python -m showcase</span>

<span class="tk-c"># Serve on another host/port and keep the browser closed</span>
$ langanim serve app:graph --host 0.0.0.0 --port 8080 --no-open

<span class="tk-c"># Programmatic equivalent</span>
$ python -c <span class="tk-s">"from langanim import langanim; langanim(graph, auto_explore=True).show()"</span></code>`,
  },
};

function setupCodeTabs() {
  const tabs = $$("#code-tabs .code-tab");
  const view = $("#code-view");
  const file = $("#code-file");
  const note = $("#code-note");
  const copy = $("#code-copy");
  if (!tabs.length || !view) return;

  const select = (key) => {
    const sample = CODE_SAMPLES[key] || CODE_SAMPLES.quickstart;
    tabs.forEach((tab) => {
      const active = tab.dataset.code === key;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });
    view.innerHTML = sample.code;
    if (file) file.textContent = sample.file;
    if (note) note.textContent = sample.note;
    if (copy) copy.dataset.copyCurrent = key;
    view.parentElement.scrollTop = 0;
  };

  tabs.forEach((tab) => tab.addEventListener("click", () => select(tab.dataset.code)));
  if (copy) {
    copy.addEventListener("click", async () => {
      const key = copy.dataset.copyCurrent || tabs.find((tab) => tab.classList.contains("is-active"))?.dataset.code || "quickstart";
      const sample = CODE_SAMPLES[key] || CODE_SAMPLES.quickstart;
      const temp = document.createElement("div");
      temp.innerHTML = sample.code;
      const text = temp.textContent || "";
      const ok = await copyText(text);
      if (ok) {
        flashCopied(copy);
        toast("Copied code sample");
      } else {
        toast("Copy failed — select the code and press Ctrl+C");
      }
    });
  }
  select("quickstart");
}

/* -------------------------------------------------------------------- hero */
const heroState = {
  stage: null,
  es: null,
  lastSeq: 0,
  paused: false,
  mode: "explore",
  metaText: "",
  scene: null,
};

function heroStatsText(scene) {
  const stats = (scene && scene.stats) || {};
  const agents = stats.agents || 0;
  const edges = stats.edges || 0;
  const branches = stats.conditional || 0;
  const loops = stats.loops || 0;
  return `${agents} agents · ${edges} edges · ${branches} branches · ${loops} loop-back${loops === 1 ? "" : "s"}`;
}

function updateHeroPauseButton() {
  const button = $("#hero-pause");
  if (!button) return;
  button.classList.toggle("is-paused", heroState.paused);
  button.setAttribute("aria-label", heroState.paused ? "Resume auto-explore" : "Pause auto-explore");
  button.title = heroState.paused ? "Resume auto-explore" : "Pause auto-explore";
  button.innerHTML = heroState.paused
    ? `<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 4.5l12 7.5-12 7.5z"/></svg>`
    : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M8 5v14"/><path d="M16 5v14"/></svg>`;
}

function setHeroMode(text) {
  const mode = $("#hero-mode");
  if (mode && text) mode.textContent = text;
}

function setHeroMeta(text) {
  const meta = $("#hero-meta");
  if (meta && text) meta.textContent = text;
}

function heroModeFromState(state) {
  if (!state) return "auto-exploring";
  if (state.paused) return "paused";
  if (state.running) return state.mode === "run" ? "live run" : "auto-exploring";
  if (state.mode === "run") return "live run";
  return "auto-exploring";
}

function applyHeroControl(event) {
  if (typeof event.paused === "boolean") heroState.paused = event.paused;
  if (event.running) heroState.mode = event.mode || "explore";
  updateHeroPauseButton();
  if (heroState.paused) setHeroMode("paused");
  else if (event.running) setHeroMode(event.mode === "run" ? "live run" : "auto-exploring");
  else setHeroMode(heroModeFromState({ ...event, mode: "explore" }));
}

function handleHeroMessage(data) {
  if (!data || !heroState.stage) return;
  if (data.type === "sync") {
    heroState.stage.apply(data);
    const runtime = Array.isArray(data.runtime) ? data.runtime : [];
    let maxSeq = 0;
    for (const item of runtime) if (item && Number.isFinite(item.seq)) maxSeq = Math.max(maxSeq, item.seq);
    heroState.lastSeq = maxSeq;
    const state = data.state || {};
    heroState.paused = Boolean(state.paused);
    updateHeroPauseButton();
    heroState.mode = state.mode || "explore";
    if (heroState.paused) setHeroMode("paused");
    else if (state.running) setHeroMode(state.mode === "run" ? "live run" : "auto-exploring");
    else {
      const last = runtime[runtime.length - 1];
      setHeroMode(last && last.type === "run:end" ? "tour complete" : "auto-exploring");
    }
    setHeroMeta(heroState.metaText);
    return;
  }
  if (data.type === "control") {
    heroState.stage.apply(data);
    applyHeroControl(data);
    return;
  }
  if (data.type === "scene") {
    heroState.stage.apply(data);
    if (data.scene) {
      heroState.scene = data.scene;
      heroState.metaText = heroStatsText(data.scene);
      setHeroMeta(heroState.metaText);
    }
    return;
  }
  if (Number.isFinite(data.seq)) {
    if (data.seq <= heroState.lastSeq) return;
    heroState.lastSeq = data.seq;
  }
  heroState.stage.apply(data);
  switch (data.type) {
    case "run:start":
      heroState.paused = false;
      updateHeroPauseButton();
      setHeroMode(data.mode === "run" ? "live run" : "auto-exploring");
      break;
    case "run:end":
      setHeroMode(data.mode === "explore" ? "tour complete" : "run complete");
      break;
    case "run:cancel":
      setHeroMode("tour stopped");
      break;
    case "run:error":
      setHeroMode("run failed");
      break;
    default:
      break;
  }
}

function initHero(hero) {
  const el = $("#hero-stage");
  if (!el || !hero) return;
  heroState.scene = hero.scene;
  heroState.metaText = heroStatsText(hero.scene);
  setHeroMeta(heroState.metaText);
  heroState.stage = createStage(el, {});
  heroState.stage.loadScene(hero.scene);

  const pauseBtn = $("#hero-pause");
  if (pauseBtn) {
    updateHeroPauseButton();
    pauseBtn.addEventListener("click", async () => {
      const action = heroState.paused ? "resume" : "pause";
      try {
        await postJSON("/api/stages/hero/control", { action });
      } catch (err) {
        toast(err.message || "Could not reach the stage");
      }
    });
  }
  const replayBtn = $("#hero-replay");
  if (replayBtn) {
    replayBtn.addEventListener("click", async () => {
      try {
        await postJSON("/api/stages/hero/explore", { loop: true, delay: 2.7 });
        toast("Replaying the complete tour");
      } catch (err) {
        toast(err.message || "Could not reach the stage");
      }
    });
  }

  const es = new EventSource("/api/stages/hero/events");
  heroState.es = es;
  es.onopen = () => setHeroMeta(heroState.metaText);
  es.onmessage = (message) => {
    let data;
    try {
      data = JSON.parse(message.data);
    } catch {
      return;
    }
    handleHeroMessage(data);
  };
  es.onerror = () => setHeroMeta("reconnecting to Python stream…");
}

/* ================================================================ PLAYGROUND */
const AUTO_NOTE =
  "Auto-explore is on — each crew performs every node, branch, join and loop-back, then hands off to the next workflow.";
const TRACE_SKIP = new Set(["node:exit", "caption", "control", "scene", "sync"]);

const pg = {
  workflows: [],
  byId: new Map(),
  tabEls: new Map(),
  gen: 0,
  stage: null,
  es: null,
  workflow: null,
  scene: null,
  nodeMap: new Map(),
  edgeMap: new Map(),
  synced: false,
  auto: false,
  autoKicked: false,
  autoTimer: null,
  explorePending: false,
  running: false,
  paused: false,
  mode: "idle",
  speed: 1,
  finishedCleanly: true,
  runStartTs: null,
  tourMode: false,
  lastSeq: 0,
  traceCount: 0,
  outputText: "",
  noteDefault: "",
  rebuilding: false,
  els: {},
};

function fmtElapsed(ms) {
  const seconds = Math.max(0, ms / 1000);
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}m ${String(s).padStart(2, "0")}s`;
}

function setOutput(text, tag, { placeholder = false } = {}) {
  const out = pg.els.output;
  if (!out) return;
  out.textContent = text;
  out.classList.toggle("is-placeholder", Boolean(placeholder));
  pg.outputText = placeholder ? "" : text;
  if (pg.els.outputKind) pg.els.outputKind.textContent = tag || "";
}

function setOutputPlaceholder(text, tag) {
  setOutput(text, tag || "waiting for a run", { placeholder: true });
}

function resetTrace() {
  const trace = pg.els.trace;
  if (trace) trace.innerHTML = "";
  pg.traceCount = 0;
  pg.runStartTs = null;
  updateTraceCount();
}

function showTraceEmpty(text) {
  const trace = pg.els.trace;
  if (!trace) return;
  const existing = trace.querySelector(".trace-empty");
  if (existing) existing.remove();
  trace.appendChild(el("li", "trace-empty", text));
}

function updateTraceCount() {
  if (!pg.els.traceCount) return;
  pg.els.traceCount.textContent = `${pg.traceCount} event${pg.traceCount === 1 ? "" : "s"}`;
}

function nodeName(id) {
  const node = pg.nodeMap.get(id);
  if (node) return node.name || node.id || String(id);
  if (id === "__start__" || id === "__start") return "Start";
  if (id === "__end__" || id === "__end") return "Finish";
  return String(id || "node");
}

function appendParts(container, parts) {
  for (const part of parts) {
    if (!part) continue;
    if (part.arrow) {
      container.appendChild(el("i", null, " → "));
    } else if (part.b) {
      container.appendChild(el("b", null, part.b));
    } else if (part.code) {
      container.appendChild(el("code", null, part.code));
    } else if (part.text) {
      container.appendChild(document.createTextNode(part.text));
    }
  }
}

function describeTrace(event) {
  const type = event.type;
  switch (type) {
    case "run:start":
      if (event.mode === "explore") {
        return {
          kind: "explore",
          badge: "explore",
          parts: [{ text: event.narration || "Auto-explore tour started — visiting every agent, branch, join and loop-back." }],
        };
      }
      return { kind: "enter", badge: "start", parts: [{ text: event.narration || "Run started." }] };

    case "node:enter": {
      const name = nodeName(event.node);
      const parts = [];
      if (event.narration) {
        const narration = String(event.narration);
        if (narration.toLowerCase().includes(String(name).toLowerCase())) {
          parts.push({ text: narration });
        } else {
          parts.push({ b: name }, { text: `: ${narration}` });
        }
      } else {
        parts.push({ b: name }, { text: event.activity ? ` — ${event.activity}` : " entered" });
      }
      return { kind: "enter", badge: "enter", parts };
    }

    case "node:update": {
      const name = nodeName(event.node);
      const text = event.narration || event.activity || event.text || "Thinking.";
      return { kind: "update", badge: "think", parts: [{ text }] };
    }

    case "tool:start": {
      const name = nodeName(event.node);
      const tool = event.name || "tool";
      const text = String(event.text || "");
      if (text && text !== tool) {
        if (text.startsWith(tool)) {
          return { kind: "tool", badge: "tool", parts: [{ b: name }, { text: " · " }, { code: text }] };
        }
        return { kind: "tool", badge: "tool", parts: [{ b: name }, { text: " calls " }, { code: tool }, { text: ` — ${text}` }] };
      }
      return { kind: "tool", badge: "tool", parts: [{ b: name }, { text: " calls " }, { code: tool }] };
    }

    case "tool:end": {
      const name = nodeName(event.node);
      const tool = event.name || "tool";
      const text = event.text || `${tool} returned`;
      return { kind: "tool", badge: "tool", parts: [{ b: name }, { text: ` ← ${text}` }] };
    }

    case "edge:traverse": {
      const from = nodeName(event.from);
      const to = nodeName(event.to);
      const edge = pg.edgeMap.get(event.edgeId);
      const isBack = Boolean(edge && edge.isBack);
      const parts = [{ b: from }, { arrow: true }, { b: to }];
      if (event.label) parts.push({ text: " " }, { code: event.label });
      if (isBack) parts.push({ text: " · loop-back" });
      return { kind: isBack ? "loop" : "edge", badge: isBack ? "loop" : "edge", parts };
    }

    case "run:end": {
      let text = event.narration;
      if (!text) {
        if (event.mode === "explore") {
          text = "Tour complete — every agent, branch and loop-back was performed.";
        } else {
          const stats = event.stats || {};
          text = `Run complete — ${stats.agentSteps ?? "?"} agent steps · ${stats.handoffs ?? "?"} handoffs.`;
        }
      }
      return { kind: "end", badge: "done", parts: [{ text }] };
    }

    case "run:error":
      return { kind: "error", badge: "error", parts: [{ text: event.error || event.narration || "Run failed." }] };

    case "run:cancel":
      return { kind: "exit", badge: "stop", parts: [{ text: event.narration || "Run stopped." }] };

    default:
      return { kind: "update", badge: "event", parts: [{ text: event.narration || event.type || "event" }] };
  }
}

function showTraceDetail(event, info) {
  const title = document.getElementById('pg-trace-detail-title');
  const body = document.getElementById('pg-trace-detail-body');
  if (!title || !body) return;
  const node = event.node ? nodeName(event.node) : (event.from || event.to ? `${nodeName(event.from||'')} ? ${nodeName(event.to||'')}` : 'Workflow');
  const statusMap = { 'run:start':'RUNNING', 'node:enter':'WORKING', 'node:update':'WORKING', 'node:exit': event.status==='error'?'ERROR':'DONE', 'edge:traverse':'HANDOFF', 'tool:start':'USING TOOL', 'tool:end':'WORKING', 'run:end':'COMPLETE', 'run:error':'ERROR', 'run:cancel':'STOPPED' };
  const status = statusMap[event.type] || 'INFO';
  const action = event.narration || (info && info.parts ? info.parts.map(p=>p.text).join('') : event.type);
  title.textContent = `${node}`;
  body.textContent = `Action: ${action}\nStatus: ${status}${event.label ? `\nBranch: ${event.label}` : ''}${event.name ? `\nTool: ${event.name}` : ''}${event.error ? `\nError: ${event.error}` : ''}`;
}

function appendTrace(event, { forceScroll = false } = {}) {
  if (!event || TRACE_SKIP.has(event.type)) return;
  const trace = pg.els.trace;
  if (!trace) return;
  const ts = Number.isFinite(event.ts) ? event.ts : Date.now();
  if (pg.runStartTs == null) pg.runStartTs = ts;
  const elapsed = ts - pg.runStartTs;
  const info = describeTrace(event);
  const row = el("li", `trace-item kind-${info.kind}${pg.tourMode && info.kind !== "explore" ? " is-explore" : ""}`);
  row.tabIndex = 0;
  row.appendChild(el("span", "ti-time", fmtElapsed(elapsed)));
  row.appendChild(el("span", "ti-kind", info.badge));
  const text = el("span", "ti-text");
  appendParts(text, info.parts);
  row.appendChild(text);
  row.addEventListener('click', () => {
    trace.querySelectorAll('.trace-item.is-selected').forEach(n=>n.classList.remove('is-selected'));
    row.classList.add('is-selected');
    showTraceDetail(event, info);
  });
  row.addEventListener('keydown', (e)=>{ if(e.key==='Enter'||e.key===' '){ e.preventDefault(); row.click(); } });

  const nearBottom = trace.scrollHeight - trace.scrollTop - trace.clientHeight < 72;
  const placeholder = trace.querySelector(".trace-empty");
  if (placeholder) placeholder.remove();
  trace.appendChild(row);
  pg.traceCount += 1;
  while (trace.children.length > 600) trace.removeChild(trace.firstElementChild);
  updateTraceCount();
  // Auto-show latest meaningful step
  if (['node:enter','edge:traverse','tool:start','tool:end','run:end','run:error','run:cancel'].includes(event.type)) {
    trace.querySelectorAll('.trace-item.is-selected').forEach(n=>n.classList.remove('is-selected'));
    row.classList.add('is-selected');
    showTraceDetail(event, info);
  }
  if (forceScroll || pg.rebuilding || nearBottom) {
    requestAnimationFrame(() => {
      trace.scrollTop = trace.scrollHeight;
    });
  }
}

function exploreSummaryText(stats) {
  const s = stats || {};
  const agents = s.agents ?? 0;
  const edges = s.edges ?? 0;
  const conditional = s.conditional ?? 0;
  const loops = s.loops ?? 0;
  return [
    "Auto-explore tour complete ✓",
    "",
    `Agents performed      ${agents} / ${agents}`,
    `Edges traversed       ${edges} / ${edges}`,
    `Conditional branches  ${conditional}`,
    `Loop-backs replayed   ${loops}`,
    "",
    "Every node, conditional branch, parallel fan-out, join, loop-back and finish line in the graph was performed — no mock-up, all paced by Python and streamed over SSE.",
  ].join("\n");
}

function setRunEndOutput(event) {
  if (event.mode === "explore") {
    setOutput(exploreSummaryText(event.stats), "tour complete · 100% coverage");
    return;
  }
  const stats = event.stats || {};
  const out = event.output;
  let text;
  if (out && typeof out === "object" && !Array.isArray(out)) {
    if (typeof out.output === "string" && out.output.trim()) text = out.output.trim();
    else text = JSON.stringify(out, null, 2);
  } else if (typeof out === "string") {
    text = out;
  } else {
    text = JSON.stringify(out ?? null, null, 2);
  }
  const footer =
    `— run:end · ${stats.agentSteps ?? "?"} agent steps · ${stats.handoffs ?? "?"} handoffs · ` +
    `${stats.agents ?? "?"} agents · ${stats.edges ?? "?"} edges`;
  setOutput(`${text}\n\n${footer}`, `run complete · ${stats.agentSteps ?? "?"} steps · ${stats.handoffs ?? "?"} handoffs`);
}

function setRunErrorOutput(event) {
  const message = event.error || event.narration || "The workflow raised an error.";
  setOutput(
    `Run failed${event.node ? ` in ${nodeName(event.node)}` : ""}.\n\n${message}\n\nThe error was traced by the harness and reported over SSE.`,
    "run error"
  );
}

function updateControlsUi() {
  const pause = pg.els.pause;
  const stop = pg.els.stop;
  if (pause) {
    pause.disabled = !pg.running;
    pause.setAttribute("aria-pressed", pg.paused ? "true" : "false");
    pause.innerHTML = pg.paused
      ? `<svg class="ic" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 4.5l12 7.5-12 7.5z"/></svg><span>Resume</span>`
      : `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M8 5v14"/><path d="M16 5v14"/></svg><span>Pause</span>`;
  }
  if (stop) stop.disabled = !pg.running;
}

function applyControlUi(payload) {
  if (!payload || typeof payload !== "object") return;
  if (typeof payload.paused === "boolean") pg.paused = payload.paused;
  if (typeof payload.running === "boolean") pg.running = payload.running;
  if (payload.mode) pg.mode = payload.mode;
  if (Number.isFinite(Number(payload.speed))) {
    const speed = Number(payload.speed);
    pg.speed = speed;
    ensureSpeedOption(speed);
    if (pg.els.speed) pg.els.speed.value = String(speed);
    if (pg.stage) pg.stage.setSpeed(speed);
  }
  updateControlsUi();
}

function applyUiEvent(event, { replay = false } = {}) {
  switch (event.type) {
    case "run:start": {
      if (!replay) {
        clearAutoTimer();
        pg.explorePending = false;
      }
      resetTrace();
      pg.runStartTs = Number.isFinite(event.ts) ? event.ts : Date.now();
      pg.tourMode = event.mode === "explore";
      pg.running = true;
      pg.finishedCleanly = false;
      pg.paused = false;
      pg.mode = event.mode || "run";
      if (event.mode === "explore") {
        setOutputPlaceholder(
          "Auto-explore is performing the complete workflow — every agent, branch, join, loop-back and finish line.\n\nThis tour is planned and paced in Python, then streamed to the stage over SSE.",
          "exploring…"
        );
      } else {
        setOutputPlaceholder(
          "Running the workflow in Python — the harness is tracing every node, tool call, branch and loop-back.\n\nThe final state returned by the graph will appear here.",
          "running…"
        );
      }
      appendTrace(event, { forceScroll: true });
      updateControlsUi();
      break;
    }

    case "run:end": {
      pg.running = false;
      pg.finishedCleanly = true;
      pg.mode = "idle";
      setRunEndOutput(event);
      appendTrace(event);
      updateControlsUi();
      if (!replay && pg.auto && event.mode === "explore") scheduleAutoAdvance();
      break;
    }

    case "run:error": {
      pg.running = false;
      pg.finishedCleanly = true;
      pg.mode = "idle";
      setRunErrorOutput(event);
      appendTrace(event);
      updateControlsUi();
      if (!replay && pg.auto) setAuto(false, { stop: false });
      break;
    }

    case "run:cancel": {
      pg.running = false;
      pg.finishedCleanly = true;
      pg.mode = "idle";
      appendTrace(event);
      if (!pg.outputText) {
        setOutputPlaceholder("Run stopped — press Run workflow to execute the graph, or turn on Auto-explore to tour every branch.", "stopped");
      } else if (pg.els.outputKind) {
        pg.els.outputKind.textContent = "stopped";
      }
      updateControlsUi();
      break;
    }

    default: {
      if (!TRACE_SKIP.has(event.type)) appendTrace(event);
      break;
    }
  }
}

function rebuildFromRuntime(runtime) {
  pg.rebuilding = true;
  resetTrace();
  pg.tourMode = false;
  setOutputPlaceholder(OUTPUT_PLACEHOLDER, "waiting for a run");
  for (const item of runtime) {
    if (item && item.type !== "control") applyUiEvent(item, { replay: true });
  }
  if (pg.traceCount === 0) {
    showTraceEmpty(
      "No run yet. Press Run workflow to execute the graph in Python — every node, tool call, branch, fan-out, loop-back and finish line streams in here."
    );
  }
  pg.rebuilding = false;
  const trace = pg.els.trace;
  if (trace) trace.scrollTop = trace.scrollHeight;
}

function ensureSpeedOption(value) {
  const select = pg.els.speed;
  if (!select) return;
  const key = String(value);
  if (!Array.from(select.options).some((option) => option.value === key)) {
    const option = document.createElement("option");
    option.value = key;
    option.textContent = `${value}×`;
    select.appendChild(option);
  }
}

function clearAutoTimer() {
  if (pg.autoTimer) {
    clearTimeout(pg.autoTimer);
    pg.autoTimer = null;
  }
}

function postToStage(stageId, suffix, body) {
  return postJSON(`/api/stages/${stageId}/${suffix}`, body);
}

function postControlCurrent(action, extra = {}) {
  if (!pg.workflow) return Promise.resolve({});
  return postToStage(pg.workflow.id, "control", { action, ...extra });
}

function startExplore() {
  if (!pg.workflow) return;
  const gen = pg.gen;
  const stageId = pg.workflow.id;
  pg.autoKicked = true;
  resetTrace();
  showTraceEmpty("Starting the complete auto-explore tour…");
  setOutputPlaceholder(
    "Auto-explore is performing the complete workflow — every agent, branch, join, loop-back and finish line.\n\nThis tour is planned and paced in Python, then streamed to the stage over SSE.",
    "exploring…"
  );
  updateControlsUi();
  pg.explorePending = true;
  postToStage(stageId, "explore", { loop: false })
    .catch((err) => {
      if (gen !== pg.gen) return;
      toast(err.message || "Could not start the tour");
      if (pg.auto) setAuto(false, { stop: false });
      setOutputPlaceholder(`Could not start auto-explore.\n\n${err.message || err}`, "request failed");
    })
    .finally(() => {
      if (gen === pg.gen) pg.explorePending = false;
    });
}

function maybeKickAuto() {
  if (!pg.auto || !pg.synced || pg.autoKicked) return;
  pg.autoKicked = true;
  if (pg.running && pg.mode === "explore") return;
  startExplore();
}

function scheduleAutoAdvance() {
  clearAutoTimer();
  pg.autoTimer = setTimeout(() => {
    pg.autoTimer = null;
    if (!pg.auto || !pg.workflow || !pg.workflows.length || pg.running) return;
    const index = pg.workflows.findIndex((w) => w.id === pg.workflow.id);
    const next = pg.workflows[(index + 1) % pg.workflows.length];
    selectWorkflow(next.id, { fromAuto: true });
  }, 1900);
}

function setAuto(enabled, { stop = false } = {}) {
  const next = Boolean(enabled);
  if (!next) {
    pg.auto = false;
    pg.autoKicked = false;
    clearAutoTimer();
    if (pg.els.autoBox) pg.els.autoBox.checked = false;
    if (pg.els.note) pg.els.note.textContent = pg.noteDefault;
    if (stop) {
      postControlCurrent("stop")
        .then((res) => applyControlUi(res))
        .catch(() => {});
    }
    return;
  }
  pg.auto = true;
  if (pg.els.autoBox) pg.els.autoBox.checked = true;
  if (pg.els.note) pg.els.note.textContent = AUTO_NOTE;
  pg.autoKicked = false;
  maybeKickAuto();
}

function startRun() {
  if (!pg.workflow) return;
  const wf = pg.workflow;
  const gen = pg.gen;
  if (pg.auto) setAuto(false, { stop: false });
  const input = {};
  input[wf.inputKey] = (pg.els.input.value || "").trim() || wf.defaultText;
  for (const extra of wf.extras || []) {
    const field = pg.els.extras.querySelector(`[data-extra="${extra.key}"]`);
    let value = field ? Number(field.value) : Number(extra.value ?? extra.default);
    if (!Number.isFinite(value)) value = Number(extra.value ?? extra.default ?? 0);
    input[extra.key] = value;
  }
  resetTrace();
  showTraceEmpty("Sending the brief to LangGraph…");
  setOutputPlaceholder(
    "Sending the brief to LangGraph…\n\nThe harness will trace every node, tool call, branch, fan-out, join and loop-back as the graph actually runs.",
    "starting run…"
  );
  updateControlsUi();
  postToStage(wf.id, "run", { input }).catch((err) => {
    if (gen !== pg.gen) return;
    toast(err.message || "Could not start the run");
    setOutputPlaceholder(`Could not start the workflow.\n\n${err.message || err}`, "request failed");
  });
}

function startExploreOnce() {
  if (!pg.workflow) return;
  if (pg.auto) setAuto(false, { stop: false });
  startExplore();
}

function manualSelectWorkflow(id) {
  const same = pg.workflow && pg.workflow.id === id;
  if (pg.auto) {
    const wasRunning = pg.running;
    setAuto(false, { stop: false });
    if (same) {
      if (wasRunning) {
        postControlCurrent("stop")
          .then((res) => applyControlUi(res))
          .catch(() => {});
      }
      return;
    }
  } else if (same) {
    return;
  }
  selectWorkflow(id, { fromAuto: false });
}

function handleSync(data, gen) {
  if (gen !== pg.gen || !pg.stage) return;
  pg.stage.apply(data);
  pg.synced = true;
  const runtime = Array.isArray(data.runtime) ? data.runtime : [];
  let maxSeq = 0;
  for (const item of runtime) if (item && Number.isFinite(item.seq)) maxSeq = Math.max(maxSeq, item.seq);
  pg.lastSeq = maxSeq;
  const state = data.state || {};
  pg.paused = Boolean(state.paused);
  pg.running = Boolean(state.running);
  pg.mode = state.mode || "idle";
  pg.finishedCleanly = !pg.running;

  rebuildFromRuntime(runtime);

  // The sync state is authoritative about whether the run is still active.
  pg.running = Boolean(state.running);
  pg.mode = state.mode || "idle";
  updateControlsUi();

  const finish = () => {
    if (gen !== pg.gen) return;
    if (pg.auto && !pg.autoKicked) {
      maybeKickAuto();
      return;
    }
    // Reconnected in auto mode while idle: either let the just-finished tour
    // advance to the next workflow, or restart a tour if the server was reset.
    if (pg.auto && pg.autoKicked && !state.running && !pg.autoTimer) {
      if (pg.explorePending) return;
      const last = runtime[runtime.length - 1];
      if (last && last.type === "run:end" && last.mode === "explore") {
        scheduleAutoAdvance();
      } else {
        pg.autoKicked = false;
        maybeKickAuto();
      }
    }
  };

  const serverSpeed = Number(state.speed);
  if (Number.isFinite(serverSpeed) && Math.abs(serverSpeed - pg.speed) > 0.001) {
    postControlCurrent("speed", { speed: pg.speed })
      .then((res) => {
        if (gen !== pg.gen) return;
        applyControlUi(res);
        pg.stage?.setSpeed(pg.speed);
        finish();
      })
      .catch(() => finish());
  } else {
    if (Number.isFinite(serverSpeed)) {
      pg.speed = serverSpeed;
      ensureSpeedOption(serverSpeed);
      if (pg.els.speed) pg.els.speed.value = String(serverSpeed);
    }
    finish();
  }
}

function handleStageMessage(data, gen) {
  if (gen !== pg.gen || !data || typeof data !== "object") return;
  if (data.type === "sync") {
    void handleSync(data, gen);
    return;
  }
  if (data.type === "control") {
    pg.stage?.apply(data);
    applyControlUi(data);
    return;
  }
  if (data.type === "scene") {
    pg.stage?.apply(data);
    if (data.scene) {
      pg.scene = data.scene;
      pg.nodeMap = new Map((data.scene.nodes || []).map((n) => [n.id, n]));
      pg.edgeMap = new Map((data.scene.edges || []).map((e) => [e.id, e]));
    }
    return;
  }
  if (Number.isFinite(data.seq)) {
    if (data.seq <= pg.lastSeq) return;
    pg.lastSeq = data.seq;
  }
  pg.stage?.apply(data);
  if (data.type === "caption") return;
  applyUiEvent(data, { replay: false });
}

function closeStageConnection() {
  if (pg.es) {
    pg.es.onmessage = null;
    pg.es.onerror = null;
    pg.es.onopen = null;
    pg.es.close();
    pg.es = null;
  }
  if (pg.stage) {
    try {
      pg.stage.destroy();
    } catch {
      /* already gone */
    }
    pg.stage = null;
  }
}

function renderTabs() {
  const tabs = pg.els.tabs;
  tabs.innerHTML = "";
  pg.tabEls = new Map();
  pg.workflows.forEach((wf, index) => {
    const button = el("button", "tab");
    button.type = "button";
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", "false");
    button.dataset.id = wf.id;
    button.style.setProperty("--tab-accent", wf.accent || "#FF8A5B");
    button.appendChild(el("span", "tab-dot", String(index + 1).padStart(2, "0")));
    const body = el("span", "tab-body");
    body.appendChild(el("span", "tab-kicker", wf.kicker));
    body.appendChild(el("span", "tab-title", wf.title));
    button.appendChild(body);
    const score = wf.score || {};
    button.appendChild(el("span", "tab-score", `${score.agents ?? "?"} agents · ${score.loops ?? 0} loop${score.loops === 1 ? "" : "s"}`));
    button.addEventListener("click", () => manualSelectWorkflow(wf.id));
    tabs.appendChild(button);
    pg.tabEls.set(wf.id, button);
  });
  tabs.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    const current = pg.workflow ? pg.workflow.id : null;
    const index = Math.max(0, pg.workflows.findIndex((w) => w.id === current));
    const nextIndex = (index + (event.key === "ArrowRight" ? 1 : -1) + pg.workflows.length) % pg.workflows.length;
    const next = pg.workflows[nextIndex];
    const target = pg.tabEls.get(next.id);
    if (target) target.focus();
    manualSelectWorkflow(next.id);
    event.preventDefault();
  });
}

function renderForm(wf) {
  if (pg.els.file) pg.els.file.textContent = WORKFLOW_FILES[wf.id] || `${wf.id}.py`;
  if (pg.els.formTitle) pg.els.formTitle.textContent = FORM_TITLES[wf.id] || "Brief the crew";
  if (pg.els.kicker) pg.els.kicker.textContent = wf.kicker || "LangGraph workflow";
  if (pg.els.desc) pg.els.desc.textContent = wf.description || wf.tagline || "";
  const score = wf.score || {};
  if (pg.els.tagline) {
    pg.els.tagline.textContent = `${score.agents ?? "?"} agents · ${score.edges ?? "?"} edges · ${score.loops ?? 0} loop${score.loops === 1 ? "" : "s"}`;
  }
  if (pg.els.meta) {
    pg.els.meta.textContent = `${score.agents ?? "?"} agents · ${score.edges ?? "?"} edges · ${score.branches ?? score.conditional ?? 0} branches · ${score.loops ?? 0} loop-back`;
  }

  const chips = pg.els.chips;
  chips.innerHTML = "";
  const prompts = wf.prompts || [];
  prompts.forEach((prompt, index) => {
    const chip = el("button", "chip-btn", prompt.label || `Example ${index + 1}`);
    chip.type = "button";
    chip.title = prompt.text;
    chip.addEventListener("click", () => {
      pg.els.input.value = prompt.text;
      chips.querySelectorAll(".chip-btn").forEach((c) => c.classList.remove("is-active"));
      chip.classList.add("is-active");
      pg.els.input.focus();
    });
    if (index === 0) chip.classList.add("is-active");
    chips.appendChild(chip);
  });
  chips.style.display = prompts.length ? "" : "none";

  if (pg.els.inputLabel) pg.els.inputLabel.textContent = wf.inputLabel || "Input";
  const input = pg.els.input;
  input.value = wf.defaultText || "";
  input.placeholder = wf.defaultText || "Describe what you want the crew to do…";
  input.rows = wf.extras && wf.extras.length ? 2 : 3;
  input.oninput = () => {
    const match = prompts.find((p) => p.text === input.value);
    chips.querySelectorAll(".chip-btn").forEach((chip, index) => {
      chip.classList.toggle("is-active", Boolean(match) && prompts[index] === match);
    });
  };
  input.onkeydown = (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      event.preventDefault();
      startRun();
    }
  };

  const extras = pg.els.extras;
  extras.innerHTML = "";
  for (const extra of wf.extras || []) {
    const wrap = el("div", "extra-field");
    const label = el("label", null, extra.label || extra.key);
    label.htmlFor = `pg-extra-${wf.id}-${extra.key}`;
    const field = document.createElement("input");
    field.type = extra.type || "number";
    field.id = label.htmlFor;
    field.dataset.extra = extra.key;
    if (extra.min != null) field.min = String(extra.min);
    if (extra.step != null) field.step = String(extra.step);
    if (extra.max != null) field.max = String(extra.max);
    field.value = String(extra.value ?? extra.default ?? "");
    wrap.appendChild(label);
    wrap.appendChild(field);
    extras.appendChild(wrap);
  }
}

function selectWorkflow(id, { fromAuto = false } = {}) {
  const wf = pg.byId.get(id) || pg.workflows[0];
  if (!wf) return;
  const previous = pg.workflow;
  const previousId = previous ? previous.id : null;

  clearAutoTimer();
  if (previousId && previousId !== wf.id && !pg.finishedCleanly && !fromAuto) {
    postToStage(previousId, "control", { action: "stop" }).catch(() => {});
  }
  closeStageConnection();

  pg.workflow = wf;
  pg.scene = wf.scene;
  pg.nodeMap = new Map((wf.scene.nodes || []).map((n) => [n.id, n]));
  pg.edgeMap = new Map((wf.scene.edges || []).map((e) => [e.id, e]));
  pg.synced = false;
  pg.autoKicked = false;
  pg.running = false;
  pg.paused = false;
  pg.mode = "idle";
  pg.finishedCleanly = true;
  pg.lastSeq = 0;
  pg.runStartTs = null;
  pg.tourMode = false;
  if (fromAuto) pg.auto = true;

  pg.tabEls.forEach((button, wfId) => {
    const active = wfId === wf.id;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", active ? "true" : "false");
    button.tabIndex = active ? 0 : -1;
  });

  renderForm(wf);
  if (pg.els.autoBox) pg.els.autoBox.checked = Boolean(pg.auto);
  if (pg.els.note) pg.els.note.textContent = pg.auto ? AUTO_NOTE : pg.noteDefault;

  resetTrace();
  showTraceEmpty(
    "Press Run workflow to execute the graph in Python. Every node, tool call, branch, fan-out, loop-back and finish line streams in here."
  );
  setOutputPlaceholder(OUTPUT_PLACEHOLDER, "waiting for a run");
  updateControlsUi();

  const stage = createStage(pg.els.stage, {});
  pg.stage = stage;
  stage.loadScene(wf.scene);
  stage.setSpeed(pg.speed);

  const gen = ++pg.gen;
  const es = new EventSource(`/api/stages/${wf.id}/events`);
  pg.es = es;
  es.onmessage = (message) => {
    let data;
    try {
      data = JSON.parse(message.data);
    } catch {
      return;
    }
    handleStageMessage(data, gen);
  };
  es.onerror = () => {
    if (gen !== pg.gen) return;
    if (pg.els.meta) pg.els.meta.textContent = "reconnecting to stage stream…";
  };
  es.onopen = () => {
    if (gen !== pg.gen || !pg.workflow) return;
    const score = pg.workflow.score || {};
    if (pg.els.meta) {
      pg.els.meta.textContent = `${score.agents ?? "?"} agents · ${score.edges ?? "?"} edges · ${score.branches ?? score.conditional ?? 0} branches · ${score.loops ?? 0} loop-back`;
    }
  };
}

function bindPlaygroundControls() {
  const { run, explore, autoBox, pause, stop, speed, outputCopy } = pg.els;

  run.addEventListener("click", startRun);
  explore.addEventListener("click", startExploreOnce);

  autoBox.addEventListener("change", () => {
    if (autoBox.checked) {
      setAuto(true);
      toast("Auto-explore on — touring every workflow in turn");
    } else {
      setAuto(false, { stop: true });
    }
  });

  pause.addEventListener("click", async () => {
    if (!pg.running) return;
    try {
      const res = await postControlCurrent(pg.paused ? "resume" : "pause");
      applyControlUi(res);
    } catch (err) {
      toast(err.message || "Could not pause the stage");
    }
  });

  stop.addEventListener("click", async () => {
    const wasAuto = pg.auto;
    if (wasAuto) setAuto(false, { stop: false });
    if (!pg.running) {
      toast(wasAuto ? "Auto-explore stopped" : "Nothing is running right now");
      return;
    }
    try {
      const res = await postControlCurrent("stop");
      applyControlUi(res);
    } catch (err) {
      toast(err.message || "Could not stop the run");
    }
  });

  speed.addEventListener("change", async () => {
    const value = Number(speed.value) || 1;
    pg.speed = value;
    pg.stage?.setSpeed(value);
    try {
      const res = await postControlCurrent("speed", { speed: value });
      applyControlUi(res);
      pg.stage?.setSpeed(value);
    } catch (err) {
      toast(err.message || "Could not change speed");
    }
  });

  outputCopy.addEventListener("click", async () => {
    if (!pg.outputText) {
      toast("Nothing to copy yet — run a workflow first");
      return;
    }
    const ok = await copyText(pg.outputText);
    if (ok) {
      flashCopied(outputCopy);
      toast("Copied final output");
    } else {
      toast("Copy failed — select the output and press Ctrl+C");
    }
  });

  $$("[data-goto-workflow]").forEach((link) => {
    link.addEventListener("click", () => {
      const id = link.getAttribute("data-goto-workflow");
      if (id) manualSelectWorkflow(id);
    });
  });
}

function initPlayground(boot) {
  pg.els = {
    tabs: $("#pg-tabs"),
    stage: $("#pg-stage"),
    file: $("#pg-file"),
    formTitle: $("#pg-form-title"),
    kicker: $("#pg-kicker"),
    meta: $("#pg-meta"),
    tagline: $("#pg-tagline"),
    desc: $("#pg-desc"),
    chips: $("#pg-chips"),
    input: $("#pg-input"),
    inputLabel: $("#pg-input-label"),
    extras: $("#pg-extras"),
    run: $("#pg-run"),
    explore: $("#pg-explore"),
    autoBox: $("#pg-auto"),
    pause: $("#pg-pause"),
    stop: $("#pg-stop"),
    speed: $("#pg-speed"),
    note: $("#pg-note"),
    trace: $("#pg-trace"),
    traceCount: $("#pg-trace-count"),
    output: $("#pg-output"),
    outputKind: $("#pg-output-kind"),
    outputCopy: $("#pg-output-copy"),
  };
  pg.workflows = boot.workflows || [];
  pg.byId = new Map(pg.workflows.map((w) => [w.id, w]));
  pg.noteDefault =
    "Each run streams real harness events — node enters and exits, edge traversals, tool beats, branches and loop-backs.";
  if (pg.els.note) pg.els.note.textContent = pg.noteDefault;
  if (pg.els.traceCount) pg.els.traceCount.textContent = "0 events";
  setOutputPlaceholder(OUTPUT_PLACEHOLDER, "waiting for a run");
  renderTabs();
  bindPlaygroundControls();

  const requested = new URLSearchParams(window.location.search).get("workflow");
  const initial = pg.byId.has(requested) ? requested : pg.workflows[0]?.id;
  if (initial) selectWorkflow(initial, { fromAuto: false });
}

/* ---------------------------------------------------------------------- init */
async function init() {
  try {
    setupNav();
    setupCopyButtons();
    setupCodeTabs();
    setupReveal();

    const response = await fetch("/api/bootstrap", { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error(`Bootstrap failed (${response.status})`);
    const boot = await response.json();

    renderCast(boot.hero && boot.hero.scene);
    initHero(boot.hero);
    initPlayground(boot);
  } catch (err) {
    revealEverything();
    const trace = $("#pg-trace");
    if (trace) {
      trace.innerHTML = "";
      const item = el("li", "trace-empty");
      item.textContent = `Could not load the showcase backend. Start it with "python -m showcase" or "langanim demo", then reload. (${err.message || err})`;
      trace.appendChild(item);
    }
    toast("Showcase backend unavailable");
    console.error("[LangAnim showcase]", err);
  }
}

init();
