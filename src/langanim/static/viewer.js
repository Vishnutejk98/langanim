import { createStage } from "./langanim-stage.js";

const $ = (id) => document.getElementById(id);
const stageEl = $("stage");
const statusEl = $("v-status");
const statusText = $("v-status-text");
const subEl = $("v-sub");
const traceEl = $("v-trace");
const traceCount = $("v-trace-count");
const outputEl = $("v-output");
const outputKind = $("v-output-kind");
const inputEl = $("v-input");
const inputHelp = $("v-input-help");
const speedEl = $("v-speed");
const btnRun = $("btn-run");
const btnExplore = $("btn-explore");
const btnAuto = $("btn-auto");
const btnPause = $("btn-pause");
const btnStop = $("btn-stop");
const titleEl = $("v-title");

let traceEvents = 0;
let nodeNames = new Map();
let autoLoop = false;
let paused = false;
let running = false;
let mode = "idle";

const PAUSE_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M8 5v14"/><path d="M16 5v14"/></svg>`;
const PLAY_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 4l13 8-13 8V4z"/></svg>`;

const stage = createStage(stageEl, {
  onEvent: (event) => handleEvent(event),
  onControl: (event) => {
    if (typeof event.paused === "boolean") setPaused(event.paused);
    if (typeof event.speed === "number") speedEl.value = nearestSpeed(event.speed);
    if (typeof event.running === "boolean") {
      running = event.running;
      mode = event.mode || mode;
    }
    refreshStatus();
  },
});
window.langanimViewer = { stage };

/* ------------------------------------------------------------------- helpers */
function nearestSpeed(speed) {
  const options = Array.from(speedEl.options).map((o) => Number(o.value));
  return String(options.reduce((best, v) => (Math.abs(v - speed) < Math.abs(best - speed) ? v : best), 1));
}

function nameOf(id) {
  if (!id) return "—";
  return nodeNames.get(id) || id;
}

function setPaused(value) {
  paused = Boolean(value);
  btnPause.innerHTML = paused ? PLAY_ICON : PAUSE_ICON;
  btnPause.setAttribute("aria-label", paused ? "Resume" : "Pause");
  btnPause.title = paused ? "Resume" : "Pause";
  refreshStatus();
}

function refreshStatus() {
  let state = "idle";
  let label = "Connected";
  if (paused && running) {
    state = "paused";
    label = "Paused";
  } else if (running) {
    state = mode === "explore" ? "explore" : "live";
    label = mode === "explore" ? "Auto-exploring" : "Live run";
  } else if (stage.getState) {
    const chip = stage.root.dataset.chip;
    if (chip === "complete") {
      state = "complete";
      label = "Complete";
    } else if (chip === "error") {
      state = "error";
      label = "Error";
    }
  }
  statusEl.dataset.state = state;
  statusText.textContent = label;
  btnAuto.setAttribute("aria-pressed", String(autoLoop));
  btnPause.disabled = !running;
  btnStop.disabled = !running;
  btnRun.disabled = false;
}

function resetTrace() {
  traceEvents = 0;
  traceEl.innerHTML = "";
  traceCount.textContent = "0 events";
}

function addTrace(kind, tag, html) {
  const empty = traceEl.querySelector(".v-trace-empty");
  if (empty) empty.remove();
  const li = document.createElement("li");
  li.dataset.kind = kind;
  const t = document.createElement("span");
  t.className = "t-tag";
  t.textContent = tag;
  const body = document.createElement("span");
  body.className = "t-text";
  body.innerHTML = html;
  li.append(t, body);
  traceEl.appendChild(li);
  while (traceEl.children.length > 160) traceEl.firstElementChild.remove();
  traceEvents += 1;
  traceCount.textContent = `${traceEvents} event${traceEvents === 1 ? "" : "s"}`;
  traceEl.scrollTop = traceEl.scrollHeight;
}

function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function traceEvent(event) {
  switch (event.type) {
    case "run:start":
      resetTrace();
      addTrace("start", event.mode === "explore" ? "tour" : "start", esc(event.narration || "Run started."));
      break;
    case "node:enter":
      addTrace("enter", "enter", `Entered <b>${esc(nameOf(event.node))}</b>${event.activity ? ` — ${esc(event.activity)}` : ""}`);
      break;
    case "node:update":
      addTrace("update", "update", `<b>${esc(nameOf(event.node))}</b>: ${esc(event.activity || event.text || "")}`);
      break;
    case "node:exit":
      addTrace("exit", "exit", `Finished <b>${esc(nameOf(event.node))}</b>`);
      break;
    case "edge:traverse": {
      const label = event.label ? ` <code>${esc(event.label)}</code>` : "";
      addTrace("edge", "edge", `<b>${esc(nameOf(event.from))}</b> → <b>${esc(nameOf(event.to))}</b>${label}`);
      break;
    }
    case "tool:start":
      addTrace("tool", "tool", `<b>${esc(nameOf(event.node))}</b> calls <code>${esc(event.name || event.text || "tool")}</code>`);
      break;
    case "tool:end":
      addTrace("tool", "tool", `<code>${esc(event.name || "tool")}</code> returned to <b>${esc(nameOf(event.node))}</b>`);
      break;
    case "run:end": {
      const stats = event.stats || {};
      if (event.mode === "explore") {
        addTrace("end", "tour ✓", `Complete tour — <b>${stats.agents || 0}</b> agents, <b>${stats.edges || 0}</b> edges, <b>${stats.loops || 0}</b> loops`);
      } else {
        addTrace("end", "done", `Run complete — <b>${stats.agentSteps || 0}</b> agent steps, <b>${stats.handoffs || 0}</b> handoffs`);
      }
      outputKind.textContent = event.mode === "explore" ? "auto-explore summary" : "final graph state";
      outputEl.classList.remove("is-error");
      outputEl.textContent = JSON.stringify(event.output == null ? {} : event.output, null, 2);
      break;
    }
    case "run:error":
      addTrace("error", "error", esc(event.error || "Run failed"));
      outputKind.textContent = "error";
      outputEl.classList.add("is-error");
      outputEl.textContent = String(event.error || "Run failed");
      break;
    case "run:cancel":
      addTrace("cancel", "stop", esc(event.narration || "Run stopped."));
      break;
    default:
      break;
  }
}

function handleEvent(event) {
  if (event.type === "run:start") {
    running = true;
    mode = event.mode || "run";
  }
  if (event.type === "run:end" || event.type === "run:error" || event.type === "run:cancel") {
    running = false;
    mode = "idle";
  }
  traceEvent(event);
  refreshStatus();
}

/* --------------------------------------------------------------------- SSE */
let source = null;

function connect() {
  if (source) source.close();
  source = new EventSource("./events");
  source.onmessage = (msg) => {
    let data;
    try {
      data = JSON.parse(msg.data);
    } catch (err) {
      return;
    }
    if (data.type === "sync") {
      applySceneMeta(data.scene);
      stage.apply(data);
      resetTrace();
      const runtime = Array.isArray(data.runtime) ? data.runtime : [];
      for (const ev of runtime) traceEvent(ev);
      const state = data.state || {};
      paused = Boolean(state.paused);
      running = Boolean(state.running);
      mode = state.mode || "idle";
      if (typeof state.speed === "number") speedEl.value = nearestSpeed(state.speed);
      setPaused(paused);
      refreshStatus();
      return;
    }
    stage.apply(data);
  };
  source.onerror = () => {
    statusEl.dataset.state = "idle";
    statusText.textContent = "Reconnecting";
  };
}

function applySceneMeta(scene) {
  if (!scene) return;
  nodeNames = new Map((scene.nodes || []).map((n) => [n.id, n.name || n.id]));
  titleEl.textContent = scene.title || scene.graphName || "LangGraph";
  document.title = `${scene.title || scene.graphName || "LangGraph"} · LangAnim`;
  const stats = scene.stats || {};
  subEl.textContent = `${stats.agents || 0} agents · ${stats.edges || 0} edges · ${stats.conditional || 0} branches · ${stats.loops || 0} loops — mapped automatically`;
}

/* ----------------------------------------------------------------- actions */
async function post(path, body) {
  try {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    return await res.json();
  } catch (err) {
    return { ok: false, error: String(err) };
  }
}

function parseInput() {
  const raw = inputEl.value.trim();
  if (!raw) return { ok: true, value: null };
  try {
    return { ok: true, value: JSON.parse(raw) };
  } catch (err) {
    // Plain text is treated as a prompt for `{input: "..."}` shaped graphs.
    if (!/[{}\[\]]/.test(raw)) return { ok: true, value: { input: raw } };
    return { ok: false, error: err.message };
  }
}

btnRun.addEventListener("click", async () => {
  const parsed = parseInput();
  if (!parsed.ok) {
    inputEl.classList.add("is-invalid");
    inputHelp.classList.add("is-error");
    inputHelp.textContent = `That's not valid JSON: ${parsed.error}. Fix it, then run again.`;
    return;
  }
  inputEl.classList.remove("is-invalid");
  inputHelp.classList.remove("is-error");
  inputHelp.textContent = "Sent as the graph's initial state. Edit it, then press Run graph.";
  if (autoLoop) {
    autoLoop = false;
    btnAuto.setAttribute("aria-pressed", "false");
  }
  const result = await post("./run", { input: parsed.value });
  if (!result.ok && result.error) {
    outputKind.textContent = "error";
    outputEl.classList.add("is-error");
    outputEl.textContent = result.error;
  }
});

btnExplore.addEventListener("click", async () => {
  autoLoop = false;
  btnAuto.setAttribute("aria-pressed", "false");
  await post("./explore", { loop: false });
});

btnAuto.addEventListener("click", async () => {
  autoLoop = !autoLoop;
  btnAuto.setAttribute("aria-pressed", String(autoLoop));
  if (autoLoop) {
    await post("./explore", { loop: true });
  } else {
    await post("./control", { action: "stop" });
  }
});

btnPause.addEventListener("click", async () => {
  await post("./control", { action: "toggle" });
});

btnStop.addEventListener("click", async () => {
  autoLoop = false;
  btnAuto.setAttribute("aria-pressed", "false");
  await post("./control", { action: "stop" });
});

speedEl.addEventListener("change", async () => {
  await post("./control", { action: "speed", speed: Number(speedEl.value) });
});

/* -------------------------------------------------------------------- boot */
refreshStatus();
connect();
