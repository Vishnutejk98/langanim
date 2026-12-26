<div align="center">

# LangAnim

**Watch your LangGraph think.**

<p>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" />
  <img src="https://img.shields.io/badge/LangGraph-compatible-purple" alt="LangGraph Compatible" />
  <img src="https://img.shields.io/badge/API%20keys-none%20required-brightgreen" alt="No API keys required" />
  <img src="https://img.shields.io/badge/Node.js-not%20required-orange" alt="No Node.js required" />
</p>

<p>
  LangAnim is a Python SDK that turns any LangGraph into a cast of animated agent characters. Wrap a graph in one call and LangAnim auto-discovers its topology, assigns every node a persona, routes the layout, traces real runs through the full lifecycle — nodes, tools, edges, branches, joins, loop-backs, handoffs, start, finish and final result — and can auto-explore the complete workflow, every node and every edge, with zero configuration.
</p>

<p>
  <img src="https://github.com/Vishnutejk98/langanim/blob/main/docs/assets/langanim-demo.gif.gif?raw=true" alt="LangAnim Demo" width="800" />
</p>

</div>

- **All of the logic is Python.** Graph mapping, personas, layout, the harness, pacing, the SSE event bus and the auto-explore choreography live in `langanim`. The browser file (`langanim-stage.js`) only paints the scenes and events Python computed.
- **No API keys, no Node, no frontend build.** The demo workflows are deterministic LangGraphs, and the viewer is plain static JS/CSS shipped with the package.
- **Real runs stay real.** `stage.invoke(...)` returns exactly what your graph returns, `stage.stream(...)` yields the raw LangGraph chunks. The animation is paced alongside execution, never instead of it.
```[cite: 1]
