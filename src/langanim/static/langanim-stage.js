
const SVG_NS = "http://www.w3.org/2000/svg";
const ICONS = { play:["M7 4l13 8-13 8V4z"], flag:["M4 22V4","M4 5c3-2 6 1 9 0s5-1 7 0v10c-2-1-4 1-7 0s-6-2-9 0"], sparkles:["m12 3 1.9 5.8 5.8 1.9-5.8 1.9L12 18.4l-1.9-5.8-5.8-1.9 5.8-1.9L12 3z"] };
const CHIP_LABELS = { idle:"Idle", run:"Live run", explore:"Auto-explore", complete:"Complete", error:"Error", stopped:"Stopped", paused:"Paused" };
let INSTANCE = 0;
function esc(v){ return String(v==null?"":v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;"); }
function clamp(v,lo,hi){ return Math.max(lo, Math.min(hi,v)); }
function parseHex(hex){ let h=String(hex||"").trim(); if(!/^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(h)) return null; if(h.length===4) h="#"+h[1]+h[1]+h[2]+h[2]+h[3]+h[3]; return [parseInt(h.slice(1,3),16),parseInt(h.slice(3,5),16),parseInt(h.slice(5,7),16)]; }
function mix(a,b,t){ const A=parseHex(a),B=parseHex(b); if(!A||!B) return a||"#7c8cff"; const c=A.map((v,i)=>Math.round(v+(B[i]-v)*t)); return "#"+c.map(v=>v.toString(16).padStart(2,"0")).join(""); }
function lighten(hex,t){ return mix(hex,"#ffffff",t); }
function truncate(text,max){ const chars=Array.from(String(text||"")); return chars.length<=max?chars.join(""):chars.slice(0,Math.max(1,max-1)).join("")+"."; }

export function createStage(el, options = {}) {
  if (!el) throw new Error("createStage: a container element is required");
  const uid = `la${++INSTANCE}`;
  const root = document.createElement("div");
  root.className = "la-root";
  root.dataset.chip = "idle";
  root.innerHTML = `
    <div class="la-canvas">
      <div class="la-viewport">
        <svg class="la-svg" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="AI office workspace"></svg>
      </div>
      <div class="la-hint">Drag to pan ? Scroll to zoom ? Click an agent/room for status</div>
      <div class="la-detail" aria-live="polite">
        <div class="la-detail-kicker">Agent / Task details</div>
        <div class="la-detail-title">Click an agent or room</div>
        <div class="la-detail-body">Action and status will appear here.</div>
      </div>
    </div>
    <div class="la-caption" role="status" aria-live="polite">
      <span class="la-eq" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="la-caption-text"></span>
      <span class="la-chip">Idle</span>
    </div>`;
  el.appendChild(root);

  const canvas = root.querySelector(".la-canvas");
  const viewport = root.querySelector(".la-viewport");
  const svg = root.querySelector(".la-svg");
  const captionEl = root.querySelector(".la-caption-text");
  const chipEl = root.querySelector(".la-chip");
  const detailTitle = root.querySelector(".la-detail-title");
  const detailBody = root.querySelector(".la-detail-body");

  function showDetail(title, body){
    if(detailTitle) detailTitle.textContent = title || "Details";
    if(detailBody) detailBody.textContent = body || "";
  }

  const stage = {
    el, root, svg, scene:null, _uid:uid,
    _nodesById:new Map(), _edgesById:new Map(), _nodeEls:new Map(), _edgeEls:new Map(),
    _timers:new Set(), _captionTimer:null, _captionFull:"", _sceneKey:"",
    _baseChip:"idle", _paused:false, _speed:1, _running:false, _mode:"idle",
    _raf:null, _lastFrame:0, _cam:{x:20,y:20,scale:1}, _pan:null,
    _lastAction:null, _selected:null, _onSelect:null, _runToken:0,
    _onEvent: typeof options.onEvent === "function" ? options.onEvent : null,
    _onControl: typeof options.onControl === "function" ? options.onControl : null,
  };

  stage.showDetail = showDetail;

  const emit = (name,payload) => { const fn=name==="event"?stage._onEvent:stage._onControl; if(!fn) return; try{ fn(payload);}catch(e){console.error(e);} };
  stage._after = (ms, fn) => {
    const h = {remaining:Math.max(0,Number(ms)||0), last:performance.now(), timer:null, done:false, cancel:null};
    h.cancel = ()=>{ h.done=true; if(h.timer) clearTimeout(h.timer); stage._timers.delete(h); };
    const tick = ()=>{ if(h.done) return; const now=performance.now(); if(!stage._paused) h.remaining -= now-h.last; h.last=now; if(h.remaining<=0){ h.done=true; stage._timers.delete(h); try{fn();}catch(e){console.error(e);} } else { h.timer=setTimeout(tick, clamp(h.remaining,16,70)); } };
    stage._timers.add(h); if(h.remaining<=0){ h.done=true; stage._timers.delete(h); try{fn();}catch(e){console.error(e);} return h; } h.timer=setTimeout(tick, clamp(h.remaining,16,60)); return h;
  };
  stage._clearTimers = () => { for(const h of Array.from(stage._timers)) h.cancel(); stage._timers.clear(); if(stage._captionTimer){clearInterval(stage._captionTimer); stage._captionTimer=null;} };
  stage._refreshChip = () => { const base=stage._baseChip; const showPaused=stage._paused && (base==="run"||base==="explore"); const key=showPaused?"paused":base; root.dataset.chip=key; chipEl.textContent=CHIP_LABELS[key]||"Idle"; };
  stage._setBaseChip = (kind)=>{ stage._baseChip=kind; stage._refreshChip(); };
  stage._setCaption = (text, instant=false) => {
    const value = String(text==null?"":text);
    if(value===stage._captionFull && captionEl.textContent===value) return;
    stage._captionFull=value; if(stage._captionTimer){clearInterval(stage._captionTimer); stage._captionTimer=null;}
    if(instant || stage._paused){ captionEl.textContent=value; return; }
    let i=0; captionEl.textContent=""; stage._captionTimer=setInterval(()=>{ if(stage._paused) return; i=Math.min(value.length, i+2); captionEl.textContent=value.slice(0,i); if(i>=value.length){clearInterval(stage._captionTimer); stage._captionTimer=null;} }, 12);
  };

  // camera
  function applyCam(){ viewport.style.transform = `translate(${stage._cam.x}px, ${stage._cam.y}px) scale(${stage._cam.scale})`; }
  function fitCam() {
    const cw = canvas.clientWidth || 800, ch = canvas.clientHeight || 400;
    const sw = Number(svg.getAttribute("width")) || 1200, sh = Number(svg.getAttribute("height")) || 700;
    const scale = clamp(Math.min((cw-40)/sw, (ch-40)/sh), 0.35, 1.25);
    stage._cam.scale = scale;
    stage._cam.x = Math.max(10, (cw - sw*scale)/2);
    stage._cam.y = Math.max(10, (ch - sh*scale)/2);
    applyCam();
  }
  canvas.addEventListener("wheel", (e)=>{ e.preventDefault(); const rect=canvas.getBoundingClientRect(); const mx=e.clientX-rect.left, my=e.clientY-rect.top; const old=stage._cam.scale; const next=clamp(old * (e.deltaY < 0 ? 1.08 : 0.92), 0.25, 2.2); stage._cam.x = mx - (mx - stage._cam.x) * (next/old); stage._cam.y = my - (my - stage._cam.y) * (next/old); stage._cam.scale = next; applyCam(); }, {passive:false});
  canvas.addEventListener("pointerdown", (e)=>{ if(e.button!==0) return; stage._pan={x:e.clientX,y:e.clientY,cx:stage._cam.x,cy:stage._cam.y,id:e.pointerId}; canvas.classList.add("is-panning"); canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointermove", (e)=>{ if(!stage._pan || stage._pan.id!==e.pointerId) return; stage._cam.x = stage._pan.cx + (e.clientX-stage._pan.x); stage._cam.y = stage._pan.cy + (e.clientY-stage._pan.y); applyCam(); });
  const endPan = (e)=>{ if(stage._pan && stage._pan.id===e.pointerId){ stage._pan=null; canvas.classList.remove("is-panning"); } };
  canvas.addEventListener("pointerup", endPan); canvas.addEventListener("pointercancel", endPan);

  // ---- layout -> office rooms
  function officePos(node, scene) {
    // use Python-provided spacious x/y but scale to room centers with office spacing
    return { x: Number(node.x)||0, y: Number(node.y)||0 };
  }
  function roomRect(p, kind){
    const w = kind === "agent" ? 220 : 170;
    const h = kind === "agent" ? 170 : 130;
    return { x:p.x - w/2, y:p.y - h/2, w, h, cx:p.x, cy:p.y };
  }

  function buildRoom(node, pos, scene) {
    const p = officePos(node, scene);
    const r = roomRect(p, node.kind);
    const accent = node.accent || (node.kind==="end" ? "#45E0C1" : node.kind==="start" ? "#9B8CFF" : "#7C8CFF");
    const name = esc(node.name || node.id);
    const role = esc(String(node.role || node.kind || "Agent").toUpperCase());
    const isAgent = node.kind === "agent";
    const isEnd = node.kind === "end";
    const deskX = r.cx - 55, deskY = r.cy + 8;
    return `
      <g class="la-room" data-room="${esc(node.id)}" style="--la-accent:${accent}">
        <rect class="la-room-floor" x="${r.x}" y="${r.y}" width="${r.w}" height="${r.h}" rx="16"/>
        <rect class="la-room-glass" x="${r.x+8}" y="${r.y+8}" width="${r.w-16}" height="${r.h-16}" rx="12"/>
        <rect class="la-door" x="${r.cx-18}" y="${r.y+r.h-6}" width="36" height="10" rx="3"/>
        <text class="la-room-sub" x="${r.cx}" y="${r.y+20}">${esc(String(node.kind==="start"?"LAUNCH ROOM":node.kind==="end"?"DELIVERY ROOM":"OFFICE"))}</text>
        <text class="la-room-label" x="${r.cx}" y="${r.y+36}">${name}</text>
        ${isAgent ? `<text class="la-room-role" x="${r.cx}" y="${r.y+50}">${role}</text>` : ""}
        ${isAgent ? `
          <rect class="la-rug" x="${r.cx-42}" y="${r.cy-18}" width="84" height="54" rx="10"/>
          <rect class="la-desk-top" x="${deskX}" y="${deskY}" width="110" height="26" rx="6"/>
          <rect class="la-desk-leg" x="${deskX+6}" y="${deskY+22}" width="6" height="20" rx="2"/>
          <rect class="la-desk-leg" x="${deskX+98}" y="${deskY+22}" width="6" height="20" rx="2"/>
          <rect class="la-monitor" x="${r.cx-18}" y="${deskY-28}" width="36" height="24" rx="4"/>
          <rect class="la-monitor-glow" x="${r.cx-14}" y="${deskY-24}" width="28" height="16" rx="3"/>
          <rect class="la-chair" x="${r.cx-16}" y="${deskY+44}" width="32" height="14" rx="5"/>
          <rect class="la-chair" x="${r.cx-12}" y="${deskY+34}" width="24" height="14" rx="4"/>
          <g transform="translate(${r.x+r.w-34} ${r.cy+30})">
            <rect class="la-plant-pot" x="-7" y="0" width="14" height="12" rx="3"/>
            <circle class="la-plant-leaf" cx="0" cy="-4" r="8"/>
            <circle class="la-plant-leaf" cx="-6" cy="0" r="6"/>
            <circle class="la-plant-leaf" cx="6" cy="0" r="6"/>
          </g>
        ` : `
          <rect class="la-rug" x="${r.cx-36}" y="${r.cy-10}" width="72" height="44" rx="10"/>
          <circle cx="${r.cx}" cy="${r.cy+18}" r="18" fill="rgba(255,255,255,.03)" stroke="${accent}" stroke-opacity=".35"/>
          <path d="${isEnd ? `M ${r.cx-8} ${r.cy+18} l5 5 10 -10` : `M ${r.cx-7} ${r.cy+10} l14 8 -14 8 z`}" fill="none" stroke="${accent}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
        `}
      </g>`;
  }

  function buildAgent(node, scene){
    if(node.kind!=="agent") return "";
    const p = officePos(node, scene);
    const accent = node.accent || "#7C8CFF";
    const name = esc(node.name || node.id);
    const role = esc(String(node.role||"Agent").toUpperCase());
    return `
      <g class="la-agent" data-agent="${esc(node.id)}" style="--la-accent:${accent}">
        <ellipse class="la-agent-shadow" data-shadow cx="${p.x}" cy="${p.y+58}" rx="18" ry="5"/>
        <g data-body transform="translate(${p.x} ${p.y+24})">
          <line x1="-6" y1="16" x2="-9" y2="30" stroke="rgba(246,241,231,.75)" stroke-width="3" stroke-linecap="round"/>
          <line x1="6" y1="16" x2="9" y2="30" stroke="rgba(246,241,231,.75)" stroke-width="3" stroke-linecap="round"/>
          <ellipse cx="-10" cy="31" rx="6" ry="2.8" fill="#161d2d" stroke="${accent}" stroke-width="1"/>
          <ellipse cx="10" cy="31" rx="6" ry="2.8" fill="#161d2d" stroke="${accent}" stroke-width="1"/>
          <line x1="-14" y1="-2" x2="-24" y2="12" stroke="${lighten(accent,.2)}" stroke-width="4" stroke-linecap="round"/>
          <line x1="14" y1="-2" x2="24" y2="12" stroke="${lighten(accent,.2)}" stroke-width="4" stroke-linecap="round"/>
          <circle cx="0" cy="-6" r="16" fill="${accent}"/>
          <path d="M -10 -12 a 16 16 0 0 1 10 -6 a 20 20 0 0 0 -8 10 z" fill="#fff" opacity=".25"/>
          <rect x="-10" y="-12" width="20" height="10" rx="5" fill="#0a0e19"/>
          <circle cx="-4" cy="-7" r="1.8" fill="#fff"/><circle cx="4" cy="-7" r="1.8" fill="#fff"/>
          <line x1="0" y1="-22" x2="0" y2="-30" stroke="rgba(255,255,255,.65)" stroke-width="1.8" stroke-linecap="round"/>
          <circle cx="0" cy="-32" r="2.8" fill="${lighten(accent,.2)}"/>
          <g data-carry style="display:none" transform="translate(20,-4)">
            <rect class="la-doc" x="0" y="0" width="16" height="20" rx="3" fill="#f6f1e7" stroke="#ffc857"/>
            <path d="M4 5h8M4 9h8M4 13h5" stroke="#8a93aa" stroke-width="1"/>
          </g>
        </g>
        <g data-label transform="translate(${p.x} ${p.y+76})">
          <g class="la-agent-status" data-status transform="translate(0 0)">
            <rect x="-30" y="-10" width="60" height="18" rx="9"/>
            <text y="2" data-status-text>IDLE</text>
          </g>
        </g>
        <g data-bubble transform="translate(${p.x} ${p.y-34})" style="display:none">
          <rect class="la-bubble-bg" x="-74" y="-14" width="148" height="28" rx="14"/>
          <path d="M -5 14 L 0 22 L 5 14 Z" fill="rgba(10,14,24,.95)" stroke="var(--la-accent)" stroke-opacity=".7"/>
          <text class="la-bubble-text" data-bubble-text x="-62" y="4">...</text>
        </g>
      </g>`;
  }

  function nodeCenter(id){ const n=stage._nodesById.get(id); return n ? officePos(n, stage.scene) : null; }
  function setStatus(id, text){ const e=stage._nodeEls.get(id); if(!e) return; const v=String(text||"IDLE").toUpperCase(); e.status=v; if(e.statusText) e.statusText.textContent=v; if(stage._selected===id) selectNode(id); }
  function setBubble(id, text, actionText=null){ const e=stage._nodeEls.get(id); if(!e||!e.bubble) return; const t=String(text||"").trim(); if(!t){ e.bubble.style.display="none"; return;} e.bubble.style.display="block"; e.bubbleText.textContent = truncate(t, 28); if(actionText) e.lastAction = actionText; else if(!e.lastAction || e.lastAction==="No activity yet.") e.lastAction = t; if(stage._selected===id) selectNode(id); }
  function hideBubble(id){ const e=stage._nodeEls.get(id); if(e&&e.bubble) e.bubble.style.display="none"; }
  function setCarry(id, on){ const e=stage._nodeEls.get(id); if(e&&e.carry) e.carry.style.display = on?"block":"none"; }
  function setRoomActive(id, on){ const r = svg.querySelector(`[data-room="${CSS.escape(id)}"]`); if(!r) return; r.classList.toggle("is-active", !!on); }
  function clearActiveRooms(){ svg.querySelectorAll('.la-room.is-active').forEach(r=>r.classList.remove('is-active')); }

  function moveAgentTo(id, x, y, bob=0){
    const e=stage._nodeEls.get(id); if(!e) return;
    e.body.setAttribute("transform", `translate(${x.toFixed(1)} ${(y+24).toFixed(1)})`);
    e.shadow.setAttribute("cx", x.toFixed(1)); e.shadow.setAttribute("cy", (y+58).toFixed(1));
    if(e.label) e.label.setAttribute("transform", `translate(${x.toFixed(1)} ${(y+76).toFixed(1)})`);
    if(e.bubble) e.bubble.setAttribute("transform", `translate(${x.toFixed(1)} ${(y-34).toFixed(1)})`);
    e.pos = {x,y};
  }

  function easeInOut(t){ return t < 0.5 ? 2*t*t : 1 - Math.pow(-2*t+2,2)/2; }
  function animateMove(id, from, to, ms, {carry=false, bubble=null, status="MOVING", holdCarry=false}={}){
    return new Promise((resolve)=>{
      const e=stage._nodeEls.get(id); if(!e||!from||!to){ resolve(); return; }
      const token = stage._runToken;
      setCarry(id, carry); setStatus(id,status); if(bubble) setBubble(id,bubble);
      try { e.group.parentNode.appendChild(e.group); } catch {}
      const start=performance.now(); const dur=Math.max(180, ms/(Math.max(0.25,stage._speed)||1));
      const step=(now)=>{
        if(token !== stage._runToken){ resolve(); return; }
        if(stage._paused){ requestAnimationFrame(step); return; }
        const t = clamp((now-start)/dur,0,1);
        const p = easeInOut(t);
        const x = from.x + (to.x-from.x)*p;
        const y = from.y + (to.y-from.y)*p;
        moveAgentTo(id,x,y,0);
        if(t<1) requestAnimationFrame(step); else { if(!holdCarry) setCarry(id,false); moveAgentTo(id,to.x,to.y,0); resolve(); }
      };
      requestAnimationFrame(step);
    });
  }

  stage._applyScene = (scene) => {
    stage.scene = scene;
    stage._sceneKey = JSON.stringify(scene);
    stage._nodesById = new Map((scene.nodes||[]).map(n=>[n.id,n]));
    stage._edgesById = new Map((scene.edges||[]).map(e=>[e.id,e]));
    stage._nodeEls.clear(); stage._edgeEls.clear();

    const width = Math.max(900, Number(scene.width)||1200);
    const height = Math.max(560, Number(scene.height)||700);
    svg.setAttribute("width", width); svg.setAttribute("height", height); svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

    // corridors/paths (subtle) based on edges
    const corridors = (scene.edges||[]).map(edge=>{
      const a = nodeCenter(edge.source), b=nodeCenter(edge.target); if(!a||!b) return "";
      const fromRoom = stage._nodesById.get(edge.source) || {};
      const toRoom = stage._nodesById.get(edge.target) || {};
      const fromH = (fromRoom.kind==="agent"?170:130)/2;
      const toH = (toRoom.kind==="agent"?170:130)/2;
      const start = {x:a.x, y:a.y + fromH - 8};
      const end = {x:b.x, y:b.y - toH + 10};
      const sameX = Math.abs(a.x-b.x) < 8;
      const sameY = Math.abs(a.y-b.y) < 8;
      let d;
      if (sameX) {
        const y2 = end.y - 8;
        d = `M ${start.x} ${start.y} L ${end.x} ${y2.toFixed(1)}`;
      } else if (sameY) {
        // same row: route below rooms to avoid crossing through them
        const loopY = Math.max(a.y + fromH, b.y + toH) + 18;
        d = `M ${start.x} ${start.y} L ${start.x} ${loopY.toFixed(1)} L ${end.x} ${loopY.toFixed(1)} L ${end.x} ${(end.y + 8).toFixed(1)}`;
      } else {
        const midY = (start.y + (end.y - 8)) / 2;
        d = `M ${start.x} ${start.y} L ${start.x} ${midY.toFixed(1)} L ${end.x} ${midY.toFixed(1)} L ${end.x} ${(end.y - 2).toFixed(1)}`;
      }
      return `<path class="la-path" data-path="${esc(edge.id)}" d="${d}" marker-end="url(#la-arrow-${stage._uid})"/>`;
    }).join("");

    const rooms = (scene.nodes||[]).map(n=>buildRoom(n, officePos(n,scene), scene)).join("");
    const agents = (scene.nodes||[]).map(n=>buildAgent(n,scene)).join("");
    svg.innerHTML = `
      <defs>
        <marker id="la-arrow-${stage._uid}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto" markerUnits="strokeWidth">
          <path d="M 0 0 L 8 4 L 0 8 z" fill="rgba(140,170,255,.45)"></path>
        </marker>
        <marker id="la-arrow-active-${stage._uid}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto" markerUnits="strokeWidth">
          <path d="M 0 0 L 8 4 L 0 8 z" fill="#ffd98a"></path>
        </marker>
      </defs>
      <g class="la-office"><g class="la-corridors">${corridors}</g><g class="la-rooms">${rooms}</g><g class="la-agents">${agents}</g><g class="la-fx"></g></g>`;

    svg.querySelectorAll("[data-agent]").forEach(g=>{
      const id=g.getAttribute("data-agent");
      stage._nodeEls.set(id, {
        group:g,
        body:g.querySelector("[data-body]"),
        shadow:g.querySelector("[data-shadow]"),
        label:g.querySelector("[data-label]"),
        bubble:g.querySelector("[data-bubble]"),
        bubbleText:g.querySelector("[data-bubble-text]"),
        statusText:g.querySelector("[data-status-text]"),
        carry:g.querySelector("[data-carry]"),
        pos: nodeCenter(id) || {x:0,y:0},
        home: nodeCenter(id) || {x:0,y:0},
      });
      setStatus(id,"IDLE");
    });
    // include start/end as pseudo entries for active room highlighting
    svg.querySelectorAll("[data-room]").forEach(r=>{
      const id=r.getAttribute("data-room");
      if(!stage._nodeEls.has(id)) stage._nodeEls.set(id, {roomOnly:true, group:r, pos:nodeCenter(id), home:nodeCenter(id), status:"IDLE", lastAction:"No activity yet."});
      r.addEventListener("click", (ev)=>{ ev.stopPropagation(); selectNode(id); });
    });
    svg.querySelectorAll("[data-agent]").forEach(a=>{
      const id=a.getAttribute("data-agent");
      a.addEventListener("click", (ev)=>{ ev.stopPropagation(); selectNode(id); });
    });
    fitCam();
  };

  function selectNode(id){
    const n = stage._nodesById.get(id);
    const e = stage._nodeEls.get(id);
    if(!n) return;
    const status = (e && e.status) || (e && e.statusText && e.statusText.textContent) || "IDLE";
    const action = (e && e.lastAction) || stage._lastAction && (stage._lastAction.to===id || stage._lastAction.from===id) ? (e && e.lastAction) || stage._lastAction.text : "No action recorded yet.";
    stage._selected = id;
    showDetail(n.name || id, `Role: ${n.role || n.kind || "agent"}\nStatus: ${String(status).toUpperCase()}\nLast action: ${action}`);
    emit("event", {type:"select", node:id, name:n.name||id, role:n.role||"", status:String(status).toUpperCase(), action});
  }

  stage.loadScene = (scene) => { if(!scene||!Array.isArray(scene.nodes)) return stage; stage.reset(); stage._applyScene(scene); return stage; };

  stage.reset = () => {
    stage._runToken = (stage._runToken||0) + 1;
    stage._clearTimers();
    clearActiveRooms();
    for(const [id,e] of stage._nodeEls){ if(e.roomOnly) continue; setCarry(id,false); hideBubble(id); setStatus(id,"IDLE"); if(e.home) moveAgentTo(id,e.home.x,e.home.y,0); e.lastAction = "No activity yet."; }
    svg.querySelectorAll(".la-path.la-path-active").forEach(n=>{ n.classList.remove("la-path-active"); n.setAttribute("marker-end", `url(#la-arrow-${stage._uid})`); });
    svg.querySelectorAll(".la-task-dot,.la-handoff-badge").forEach(n=>n.remove());
    stage._running=false; stage._mode="idle";
    showDetail("Click an agent or room", "Action and status will appear here.");
    return stage;
  };

  // simple queue so async moves play in order (per stage)
  stage._queue = Promise.resolve();
  function enqueue(fn){
    const token = stage._runToken;
    stage._queue = stage._queue.then(async ()=>{ if(token !== stage._runToken) return; await fn(); }).catch((err)=>{ console.error(err); });
    return stage._queue;
  }

  stage.apply = (event, opts={}) => {
    if(!event||typeof event!=="object") return stage;
    const type = String(event.type||"");
    const replay = !!opts.replay;
    const silent = !!opts.silent;

    if(type==="sync"){ stage.sync(event); return stage; }
    if(type==="scene"){ if(event.scene) stage.loadScene(event.scene); return stage; }
    if(type==="control"){ stage.setSpeed(event.speed); stage._running=!!event.running; stage._mode=event.mode||"idle"; stage.setPaused(!!event.paused); emit("control", event); return stage; }

    const run = async () => {
      switch(type){
        case "run:start":
          stage.reset();
          stage._running=true; stage._mode=event.mode||"run"; stage._setBaseChip(stage._mode==="explore"?"explore":"run");
          stage._setCaption(event.narration||"Run started.", replay);
          break;
        case "node:enter": {
          const id=event.node; if(!id) break;
          setRoomActive(id,true);
          setStatus(id,"WORKING");
          const msg = event.activity || "Working on task";
          setBubble(id, msg);
          const e=stage._nodeEls.get(id); if(e) e.lastAction = event.narration || msg;
          stage._lastAction = {type:"enter", node:id, text:event.narration || msg, ts:Date.now()};
          stage._setCaption(event.narration||`${id} is working.`, replay);
          if(e && e.home && !replay){ await animateMove(id, {x:e.home.x, y:e.home.y+10}, e.home, 260, {status:"WORKING"}); setStatus(id,"WORKING"); }
          if(stage._selected===id) selectNode(id);
          break;
        }
        case "node:update": {
          const msg = event.activity || event.text || "Working...";
          const e=stage._nodeEls.get(event.node); if(e) e.lastAction = event.narration || msg;
          setStatus(event.node, event.kind==="tool"?"USING TOOL":"WORKING");
          setBubble(event.node, msg);
          if(event.narration) stage._setCaption(event.narration, replay);
          if(stage._selected===event.node) selectNode(event.node);
          break;
        }
        case "node:exit": {
          const id = event.node;
          setStatus(id, event.status==="error"?"ERROR":"DONE");
          const msg = event.status==="error" ? (event.error || "Issue found") : "Completed work in room";
          setBubble(id, msg);
          const e = stage._nodeEls.get(id); if(e) e.lastAction = msg;
          setRoomActive(id,false);
          if(!replay) await new Promise(r=>setTimeout(r, 120));
          hideBubble(id);
          break;
        }
        case "edge:traverse": {
          const edge = stage._edgesById.get(event.edgeId);
          const from = event.from, to = event.to;
          if(!from || !to) break;
          const fromName = (stage._nodesById.get(from)||{}).name || from;
          const toName = (stage._nodesById.get(to)||{}).name || to;
          const label = event.label ? ` (${event.label})` : "";
          const narration = event.narration || `Handoff: ${fromName} ? ${toName}${label}`;
          stage._setCaption(narration, replay);
          stage._lastAction = { type:"handoff", from, to, fromName, toName, label:event.label||"", text:narration, ts:Date.now() };
          const fromE = stage._nodeEls.get(from); const toE = stage._nodeEls.get(to);
          const fromP = fromE?.home || nodeCenter(from); const toP = toE?.home || nodeCenter(to);
          const fx = svg.querySelector(".la-fx");
          // highlight existing path
          const p = svg.querySelector(`[data-path="${CSS.escape(event.edgeId||"")}"]`);
          if(p){
            p.classList.add("la-path-active");
            p.setAttribute("marker-end", `url(#la-arrow-active-${stage._uid})`);
            setTimeout(()=>{ p.classList.remove("la-path-active"); p.setAttribute("marker-end", `url(#la-arrow-${stage._uid})`); }, Math.max(1400, 2400/Math.max(.25,stage._speed)));
          }
          // handoff badge
          if(fx && fromP && toP){
            const badge = document.createElementNS(SVG_NS,"g");
            badge.setAttribute("class","la-handoff-badge");
            const mx=(fromP.x+toP.x)/2, my=(fromP.y+toP.y)/2 + 28;
            badge.innerHTML = `<g transform="translate(${mx.toFixed(1)} ${my.toFixed(1)})"><rect x="-62" y="-14" width="124" height="28" rx="14" fill="rgba(10,14,24,.94)" stroke="rgba(255,200,87,.65)" stroke-width="1.2"/><text x="0" y="4" text-anchor="middle" fill="#ffd98a" style="font:700 8px 'JetBrains Mono',monospace;letter-spacing:.06em">HANDOFF${event.label?": "+esc(String(event.label).toUpperCase().slice(0,12)):""}</text></g>`;
            fx.appendChild(badge); setTimeout(()=>badge.remove(), Math.max(1400, 2400/Math.max(.25,stage._speed)));
          }
          if(fromP && toP && !replay){
            const pause = (ms)=> new Promise(r=>setTimeout(r, ms/Math.max(.25,stage._speed)));
            if(fromE && !fromE.roomOnly){
              setRoomActive(from,true); setRoomActive(to,true);
              const fromEl = stage._nodeEls.get(from); if(fromEl) fromEl.lastAction = `Delivering task to ${toName}${label}`;
              setStatus(from, "DELIVERING");
              setBubble(from, `Bringing task to ${toName}`);
              // smooth walk to meeting point near target room
              const meetFrom = {x: toP.x - 54, y: toP.y + 18};
              const meetTo = {x: toP.x + 10, y: toP.y + 18};
              await animateMove(from, fromP, {x:fromP.x, y:fromP.y+56}, 260, {carry:true, holdCarry:true, status:"DELIVERING"});
              await animateMove(from, {x:fromP.x, y:fromP.y+56}, {x:meetFrom.x, y:fromP.y+56}, Math.max(420, Math.abs(meetFrom.x-fromP.x)*1.1), {carry:true, holdCarry:true, status:"DELIVERING"});
              await animateMove(from, {x:meetFrom.x, y:fromP.y+56}, meetFrom, 260, {carry:true, holdCarry:true, status:"DELIVERING"});

              // receiver steps forward for handshake
              if(toE && !toE.roomOnly){
                const toEl=stage._nodeEls.get(to); if(toEl) toEl.lastAction = `Preparing to receive from ${fromName}${label}`;
                setStatus(to, "RECEIVING");
                setBubble(to, `Ready to receive`);
                await animateMove(to, toP, meetTo, 260, {carry:false, status:"RECEIVING"});
              }

              // handshake moment
              setStatus(from, "HANDOFF");
              setBubble(from, `Handshake with ${toName}`);
              if(toE && !toE.roomOnly){ setStatus(to, "HANDOFF"); setBubble(to, `Handshake with ${fromName}`); }
              // handshake visual
              if(fx){
                const hs = document.createElementNS(SVG_NS,"g");
                hs.setAttribute("class","la-handoff-badge");
                const hx = (meetFrom.x + meetTo.x)/2 + 10;
                const hy = meetFrom.y - 8;
                hs.innerHTML = `<g transform="translate(${hx.toFixed(1)} ${hy.toFixed(1)})">
                  <circle cx="0" cy="0" r="16" fill="rgba(18,24,38,.96)" stroke="rgba(255,200,87,.75)"/>
                  <path d="M-7 2 L-2 -2 L2 1 L7 -3" fill="none" stroke="#ffd98a" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
                  <path d="M-7 -2 L-2 2 L2 -1 L7 3" fill="none" stroke="#8fe3c8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
                </g>`;
                fx.appendChild(hs);
                // subtle handshake motion
                const t0 = performance.now(); const dur = 600/Math.max(.25,stage._speed);
                const token = stage._runToken;
                await new Promise((resolve)=>{
                  const step=(now)=>{
                    if(token !== stage._runToken){ hs.remove(); resolve(); return; }
                    if(stage._paused){ requestAnimationFrame(step); return; }
                    const pr = clamp((now-t0)/dur,0,1);
                    const dx = Math.sin(pr*Math.PI*4)*0.8;
                    hs.setAttribute("transform", `translate(${dx.toFixed(2)} 0)`);
                    if(pr<1) requestAnimationFrame(step); else { hs.remove(); resolve(); }
                  };
                  requestAnimationFrame(step);
                });
              } else {
                await pause(500);
              }

              // transfer (handshake complete)
              setCarry(from,false);
              if(toE && !toE.roomOnly) setCarry(to,true);
              const fromEl2 = stage._nodeEls.get(from); if(fromEl2) fromEl2.lastAction = `Handed off task to ${toName}${label}`;
              setStatus(from, "HANDOFF DONE");
              setBubble(from, `Handed off to ${toName}`);
              if(toE && !toE.roomOnly){
                const toEl=stage._nodeEls.get(to); if(toEl) toEl.lastAction = `Received task from ${fromName}${label}`;
                setStatus(to, "RECEIVED");
                setBubble(to, `Received from ${fromName}`);
                setRoomActive(to,true);
              }
              await pause(520);
              if(toE && !toE.roomOnly) setCarry(to,false);
              hideBubble(from);

              // return both smoothly to home
              if(toE && !toE.roomOnly){
                await animateMove(to, meetTo, toP, 260, {carry:false, status:"READY"});
                setStatus(to, "READY");
                hideBubble(to);
              }
              await animateMove(from, meetFrom, {x:fromP.x, y:fromP.y+56}, Math.max(360, Math.abs(meetFrom.x-fromP.x)*0.9), {carry:false, status:"RETURNING"});
              await animateMove(from, {x:fromP.x, y:fromP.y+56}, fromP, 260, {carry:false, status:"IDLE"});
              setStatus(from,"IDLE"); setRoomActive(from,false);
            } else {
              // task dot for start/end/system handoff
              const dot=document.createElementNS(SVG_NS,"circle"); dot.setAttribute("class","la-task-dot"); dot.setAttribute("r","7"); fx.appendChild(dot);
              const labelG=document.createElementNS(SVG_NS,"g");
              labelG.innerHTML=`<rect x="-28" y="-24" width="56" height="18" rx="9" fill="rgba(10,14,24,.92)" stroke="rgba(255,200,87,.55)"/><text x="0" y="-12" text-anchor="middle" fill="#ffd98a" style="font:700 7px 'JetBrains Mono',monospace">TASK</text>`;
              fx.appendChild(labelG);
              const start=performance.now(); const dur=1000/Math.max(.25,stage._speed);
              const token = stage._runToken;
              await new Promise((resolve)=>{ const step=(now)=>{ if(token!==stage._runToken){ dot.remove(); labelG.remove(); resolve(); return; } if(stage._paused){requestAnimationFrame(step);return;} const pr=easeInOut(clamp((now-start)/dur,0,1)); const x=fromP.x+(toP.x-fromP.x)*pr; const y=fromP.y+60+(toP.y-fromP.y)*pr; dot.setAttribute("cx",x); dot.setAttribute("cy",y); labelG.setAttribute("transform",`translate(${x} ${y})`); if(pr<1) requestAnimationFrame(step); else {dot.remove(); labelG.remove(); resolve();}}; requestAnimationFrame(step); });
              if(toE && !toE.roomOnly){ const toEl=stage._nodeEls.get(to); if(toEl) toEl.lastAction = `Received task from ${fromName}${label}`; setStatus(to, "RECEIVED"); setBubble(to, `Received from ${fromName}`); }
            }
            setRoomActive(to,true);
            if(stage._onSelect) stage._onSelect(stage._lastAction);
          }
          break;
        }
        case "tool:start": {
          const msg = `Using tool: ${event.name || "tool"}`;
          setStatus(event.node,"USING TOOL"); setBubble(event.node, event.name || "Tool");
          const e=stage._nodeEls.get(event.node); if(e) e.lastAction = event.narration || msg;
          stage._lastAction = {type:"tool_start", node:event.node, text:event.narration || msg, ts:Date.now()};
          if(event.narration) stage._setCaption(event.narration,replay);
          if(stage._selected===event.node) selectNode(event.node);
          break;
        }
        case "tool:end": {
          const msg = event.text || `Tool finished: ${event.name || "tool"}`;
          setStatus(event.node,"WORKING"); setBubble(event.node, event.text || "Tool result");
          const e=stage._nodeEls.get(event.node); if(e) e.lastAction = event.narration || msg;
          stage._lastAction = {type:"tool_end", node:event.node, text:event.narration || msg, ts:Date.now()};
          if(event.narration) stage._setCaption(event.narration,replay);
          if(stage._selected===event.node) selectNode(event.node);
          break;
        }
        case "caption":
          if(event.text) stage._setCaption(event.text, replay);
          break;
        case "run:end":
          clearActiveRooms();
          for(const [id,e] of stage._nodeEls){ if(e.roomOnly) continue; setCarry(id,false); hideBubble(id); setStatus(id,"IDLE"); }
          stage._running=false; stage._mode="idle"; stage._setBaseChip("complete"); stage._setCaption(event.narration||"Run complete.", replay);
          break;
        case "run:error":
          if(event.node){ setStatus(event.node,"ERROR"); setBubble(event.node, event.error||"Error"); setRoomActive(event.node,true); }
          stage._running=false; stage._mode="idle"; stage._setBaseChip("error"); stage._setCaption(event.narration||event.error||"Run failed.", replay);
          break;
        case "run:cancel":
          clearActiveRooms(); for(const [id,e] of stage._nodeEls){ if(e.roomOnly) continue; setCarry(id,false); hideBubble(id); setStatus(id,"IDLE"); if(e.home) moveAgentTo(id,e.home.x,e.home.y,0); }
          stage._running=false; stage._mode="idle"; stage._setBaseChip("stopped"); stage._setCaption(event.narration||"Run stopped.", replay);
          break;
        default: break;
      }
    };

    if(replay){ // apply replay synchronously-ish (no long movement)
      // for replay we skip animations but update state
      const fast = event;
      if(type==="node:enter"){ setRoomActive(fast.node,true); setStatus(fast.node,"WORKING"); setBubble(fast.node, fast.activity||"Working"); }
      else if(type==="node:update"){ setStatus(fast.node, fast.kind==="tool"?"USING TOOL":"WORKING"); setBubble(fast.node, fast.activity||fast.text||"Working"); }
      else if(type==="node:exit"){ setStatus(fast.node, fast.status==="error"?"ERROR":"DONE"); hideBubble(fast.node); setRoomActive(fast.node,false); }
      else if(type==="edge:traverse"){ /* no-op visual */ }
      else if(type==="tool:start"){ setStatus(fast.node,"USING TOOL"); setBubble(fast.node, fast.name||"Tool"); }
      else if(type==="tool:end"){ setStatus(fast.node,"WORKING"); setBubble(fast.node, fast.text||"Tool done"); }
      else if(type==="run:start"){ stage.reset(); stage._running=true; stage._mode=fast.mode||"run"; stage._setBaseChip(stage._mode==="explore"?"explore":"run"); stage._setCaption(fast.narration||"Run started.", true); }
      else if(type==="run:end"){ clearActiveRooms(); for(const [id,e] of stage._nodeEls){ if(e.roomOnly) continue; hideBubble(id); setCarry(id,false); setStatus(id,"IDLE"); } stage._running=false; stage._mode="idle"; stage._setBaseChip("complete"); stage._setCaption(fast.narration||"Run complete.", true); }
      else if(type==="run:error"){ if(fast.node){ setStatus(fast.node,"ERROR"); setRoomActive(fast.node,true);} stage._running=false; stage._mode="idle"; stage._setBaseChip("error"); stage._setCaption(fast.narration||"Run failed.", true); }
      else if(type==="run:cancel"){ clearActiveRooms(); stage._running=false; stage._mode="idle"; stage._setBaseChip("stopped"); stage._setCaption(fast.narration||"Run stopped.", true); }
      emit("event", event);
      return stage;
    }

    enqueue(run);
    if(!silent) emit("event", event);
    return stage;
  };

  stage.sync = (payload) => {
    if(!payload||typeof payload!=="object") return stage;
    if(payload.scene){ const key=JSON.stringify(payload.scene); if(key!==stage._sceneKey) stage.loadScene(payload.scene); }
    stage.reset();
    stage._setCaption(`Ready - ${(stage.scene&&stage.scene.title)||"your graph"} is mapped. Hit Run or Auto-explore.`, true);
    const runtime = Array.isArray(payload.runtime)?payload.runtime:[];
    for(const ev of runtime){ if(ev && ev.type!=="control") stage.apply(ev, {replay:true, silent:true}); }
    const state = payload.state||{}; if(typeof state.speed==="number") stage._speed=state.speed;
    stage._running=!!state.running; stage._mode=state.mode||"idle"; stage.setPaused(!!state.paused);
    return stage;
  };

  stage.setPaused = (paused)=>{ stage._paused=!!paused; root.classList.toggle("la-paused", stage._paused); stage._refreshChip(); return stage; };
  stage.setSpeed = (speed)=>{ const v=Number(speed); if(Number.isFinite(v)&&v>0){ stage._speed=clamp(v,0.25,4);} return stage; };
  stage.getState = ()=>({ chip:root.dataset.chip, running:stage._running, mode:stage._mode, paused:stage._paused, speed:stage._speed, caption:stage._captionFull, active:[], visited:[], traversed:[] });
  stage.destroy = ()=>{ stage._clearTimers(); root.remove(); };

  stage.setSpeed(options.speed||1);
  return stage;
}
