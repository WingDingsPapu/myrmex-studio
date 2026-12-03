from __future__ import annotations

import ctypes
import hashlib
import json
import mimetypes
import os
import shutil
import sqlite3
import socket
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from myrmex.core.colony_catalog import (
    ANT_BLUEPRINTS,
    detect_project_signals,
    select_chambers_for_project,
)
from myrmex.core.memory import AgentMemory
from myrmex.core.updater import get_local_version_info
from myrmex.core.paths import get_active_profile, get_profile_db_path, get_runtime_dir
from myrmex.core.nocturnal_engine import NOCTURNAL_SWARM
from myrmex.core.router import MODEL_CATALOG, AgentRouter
from myrmex.core.rules_engine import is_noise_task, load_active_rules
from myrmex.core.secrets_vault import has_any_api_key
from myrmex.ui.desktop_api import (
    build_desktop_bootstrap,
    create_session,
    delete_session,
    get_cached_git_info,
    handle_desktop_chat,
    handle_desktop_settings,
    register_or_create_project,
    build_mobile_state,
    handle_nocturnal_api,
    rename_session,
    resolve_safe_artifact,
)
from myrmex.ui.mobile_ui import MOBILE_HTML
from myrmex.ui.desktop_ui import DESKTOP_HTML

PID_FILE = get_runtime_dir() / ("canary_web.pid" if os.environ.get("MYRMEX_CANARY") == "1" else "anthill_web.pid")
DEFAULT_PORT = int(os.environ.get("MYRMEX_PORT", "8787"))

HTML_PAGE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Myrmex Studio · Formicarium 2.5D & Forrajeo Inteligente</title>
<style>
  :root {
    --bg: #08090d;
    --panel: #111319;
    --panel-alt: #171a22;
    --border: #2c3240;
    --neon: #39ff14;
    --amber: #ff9f2e;
    --cyan: #38bdf8;
    --coral: #fb7185;
    --violet: #c084fc;
    --text: #f1f5f9;
    --muted: #94a3b8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'Cascadia Code', 'Consolas', 'Courier New', monospace;
    display: flex;
    flex-direction: column;
    height: 100vh;
    overflow: hidden;
  }
  header {
    background: var(--panel);
    border-bottom: 2px solid var(--border);
    padding: 7px 14px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .brand {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-weight: bold;
    color: var(--neon);
    font-size: 13px;
    letter-spacing: 0.4px;
  }
  .tabs {
    display: flex;
    align-items: center;
    gap: 4px;
    background: #090b10;
    padding: 3px;
    border-radius: 5px;
    border: 1px solid var(--border);
  }
  .tab-btn {
    background: transparent;
    color: var(--muted);
    border: 1px solid transparent;
    padding: 5px 11px;
    border-radius: 4px;
    cursor: pointer;
    font-family: inherit;
    font-size: 11px;
    font-weight: bold;
  }
  .tab-btn:hover { color: var(--text); }
  .tab-btn.active {
    background: #142618;
    color: var(--neon);
    border-color: var(--neon);
  }
  .badge {
    background: #161922;
    border: 1px solid var(--border);
    padding: 3px 8px;
    border-radius: 4px;
    font-size: 11px;
    color: var(--cyan);
    white-space: nowrap;
  }
  .badge.green { color: var(--neon); }
  .badge.amber { color: var(--amber); }
  .controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  button.ctrl {
    background: #1a1e28;
    color: var(--text);
    border: 1px solid var(--border);
    padding: 4px 9px;
    border-radius: 4px;
    cursor: pointer;
    font-family: inherit;
    font-size: 11px;
    white-space: nowrap;
  }
  button.ctrl:hover { border-color: var(--neon); color: var(--neon); }
  button.ctrl.active { background: var(--neon); color: #050a05; font-weight: bold; }
  button.ctrl.sim-on { background: #132e18; border-color: var(--neon); color: var(--neon); font-weight: bold; }

  .view-container {
    flex: 1;
    display: flex;
    overflow: hidden;
  }
  .hidden { display: none !important; }

  .canvas-wrap {
    flex: 1;
    position: relative;
    background: #07080c;
    overflow: hidden;
    user-select: none;
  }
  canvas#anthill {
    width: 100%;
    height: 100%;
    display: block;
    cursor: grab;
  }
  canvas#anthill.dragging { cursor: grabbing; }
  .cam-hud {
    position: absolute;
    left: 12px;
    bottom: 10px;
    background: rgba(12, 14, 20, 0.92);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 4px 9px;
    font-size: 11px;
    color: var(--muted);
    pointer-events: none;
  }
  aside {
    width: 348px;
    background: var(--panel);
    border-left: 2px solid var(--border);
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 9px;
    overflow-y: auto;
    font-size: 12px;
  }
  .card {
    background: #0c0e14;
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 9px;
  }
  .card h3 {
    color: var(--neon);
    font-size: 11px;
    margin-bottom: 6px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
  }
  .roster-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 4px;
  }
  .ant-chip {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 4px 6px;
    border-radius: 4px;
    background: #151822;
    cursor: pointer;
    border: 1px solid transparent;
    font-size: 11px;
  }
  .ant-chip:hover, .ant-chip.selected { border-color: var(--neon); background: #16241a; }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 2px;
    display: inline-block;
    margin-right: 5px;
  }
  .feed-item {
    padding: 4px 0;
    border-bottom: 1px dashed #252a38;
    color: var(--muted);
    line-height: 1.35;
    word-break: break-word;
    font-size: 11px;
  }
  .feed-item strong { color: var(--cyan); }

  .dex-shell {
    flex: 1;
    display: flex;
    flex-direction: column;
    background: #090b0f;
    padding: 12px;
    gap: 10px;
    overflow-y: auto;
  }
  .dex-top-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    background: #13161d;
    border: 2px solid #2b3340;
    border-left: 5px solid var(--neon);
    padding: 7px 12px;
    border-radius: 4px;
    gap: 8px;
  }
  .dex-dual-screen {
    flex: 1;
    display: grid;
    grid-template-columns: 245px 1fr 1.15fr;
    gap: 12px;
    min-height: 0;
  }
  .dex-roster-col {
    background: #101319;
    border: 2px solid #2a313d;
    border-radius: 6px;
    padding: 8px;
    display: flex;
    flex-direction: column;
    gap: 4px;
    overflow-y: auto;
  }
  .dex-entry-btn {
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: #161a22;
    border: 1px solid #282f3c;
    color: var(--text);
    padding: 6px 9px;
    border-radius: 3px;
    cursor: pointer;
    font-family: inherit;
    font-size: 11px;
  }
  .dex-entry-btn:hover { border-color: var(--neon); }
  .dex-entry-btn.selected {
    background: #132618;
    border-color: var(--neon);
    color: var(--neon);
    box-shadow: inset 0 0 10px rgba(57, 255, 20, 0.22);
  }
  .ds-screen-box {
    background: #13161d;
    border: 3px solid #353e4d;
    border-radius: 8px;
    padding: 10px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 8px;
    box-shadow: 0 0 0 2px #06070a, inset 0 0 18px rgba(0, 0, 0, 0.85);
  }
  .ds-screen-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 1px solid #2a3342;
    padding-bottom: 5px;
    font-size: 11px;
    color: var(--neon);
    font-weight: bold;
  }
  .ds-lcd-frame {
    background: #070a0d;
    border: 2px solid #26303d;
    border-radius: 4px;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 8px;
  }
  canvas#dex-canvas {
    width: 288px;
    height: 288px;
    image-rendering: pixelated;
    image-rendering: crisp-edges;
  }
  .type-pill {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 2px;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 0.6px;
    margin-right: 5px;
    border: 1px solid currentColor;
  }
  .habitat-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 4px;
    margin-top: 4px;
  }
  .hab-cell {
    background: #0d1016;
    border: 1px solid #242b38;
    padding: 4px 5px;
    font-size: 10px;
    color: var(--muted);
    border-radius: 3px;
    text-align: center;
  }
  .hab-cell.active-hab {
    background: #132a18;
    border-color: var(--neon);
    color: var(--neon);
    font-weight: bold;
  }
  .stat-row {
    display: grid;
    grid-template-columns: 42px 32px 1fr;
    align-items: center;
    gap: 8px;
    font-size: 11px;
    margin-bottom: 5px;
  }
  .stat-track {
    height: 8px;
    background: #090c10;
    border: 1px solid #293240;
    border-radius: 2px;
    overflow: hidden;
  }
  .stat-fill { height: 100%; }

  .tech-view {
    flex: 1;
    overflow-y: auto;
    padding: 14px;
    display: flex;
    flex-direction: column;
    gap: 11px;
    background: #090b10;
  }
  .live-monitor-banner {
    background: linear-gradient(90deg, #131722 0%, #101f24 100%);
    border: 1px solid var(--border);
    border-left: 4px solid var(--neon);
    border-radius: 6px;
    padding: 11px 14px;
    display: grid;
    grid-template-columns: 1.45fr 1.15fr auto;
    gap: 12px;
    align-items: center;
  }
  .live-monitor-banner.working {
    border-left-color: var(--amber);
    box-shadow: 0 0 18px rgba(255, 159, 46, 0.16);
  }
  .live-status-title {
    font-size: 12px;
    font-weight: bold;
    color: var(--neon);
    margin-bottom: 4px;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .live-monitor-banner.working .live-status-title { color: var(--amber); }
  .pulse-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: var(--neon);
    display: inline-block;
  }
  .live-monitor-banner.working .pulse-dot {
    background: var(--amber);
    animation: pulseAnim 1.4s infinite;
  }
  @keyframes pulseAnim {
    0% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.35; transform: scale(0.8); }
    100% { opacity: 1; transform: scale(1); }
  }
  .live-action-text { font-size: 12px; color: var(--text); line-height: 1.4; }
  .live-task-box {
    background: rgba(9, 11, 16, 0.85);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 7px 10px;
    font-size: 11px;
    line-height: 1.45;
  }
  .tech-quick-actions {
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .kpi-strip {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 8px;
  }
  .kpi-card {
    background: #12151e;
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 10px;
  }
  .kpi-label {
    font-size: 10px;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.4px;
  }
  .kpi-val {
    font-size: 15px;
    font-weight: bold;
    color: var(--cyan);
    margin-top: 2px;
  }
  .kpi-sub {
    font-size: 10px;
    color: var(--muted);
    margin-top: 2px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .pipeline-strip {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 8px;
  }
  .pipe-node {
    background: var(--panel-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 9px 10px;
  }
  .pipe-node.active-node {
    border-color: var(--neon);
    box-shadow: 0 0 14px rgba(57, 255, 20, 0.2);
  }
  .pipe-node.pass-node { border-color: var(--cyan); }
  .pipe-node.warn-node { border-color: var(--coral); }
  .pipe-title { font-size: 11px; font-weight: bold; color: var(--amber); margin-bottom: 3px; }
  .pipe-meta { font-size: 11px; color: var(--text); margin-bottom: 2px; }
  .pipe-sub { font-size: 10px; color: var(--muted); }
  .tech-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 11px;
  }
  .tech-panel {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 11px;
    display: flex;
    flex-direction: column;
    gap: 7px;
    min-height: 280px;
  }
  .tech-panel h3 {
    color: var(--neon);
    font-size: 11px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 5px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    text-transform: uppercase;
    letter-spacing: 0.4px;
  }
  .tech-filter {
    width: 100%;
    background: #0a0c12;
    border: 1px solid var(--border);
    border-radius: 4px;
    color: var(--text);
    padding: 4px 8px;
    font-family: inherit;
    font-size: 11px;
  }
  .tech-filter:focus { outline: none; border-color: var(--neon); }
  .lang-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .mini-pill {
    background: #171b26;
    border: 1px solid #2d3447;
    border-radius: 3px;
    padding: 2px 6px;
    font-size: 10px;
    color: var(--cyan);
  }
  .mini-pill.ok { border-color: #166534; color: var(--neon); background: #0f2116; }
  .mini-pill.miss { border-color: #3f2d34; color: #94a3b8; opacity: 0.7; }
  .kv-row {
    display: flex;
    justify-content: space-between;
    font-size: 11px;
    padding: 3px 0;
    border-bottom: 1px dotted #252a38;
    gap: 8px;
  }
  .kv-row span:first-child { color: var(--muted); }
  .kv-row span:last-child { color: var(--text); font-weight: bold; text-align: right; }
  .file-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    padding: 4px 6px;
    background: #161922;
    border-radius: 4px;
    margin-bottom: 4px;
  }
  .git-tag {
    display: inline-block;
    min-width: 22px;
    text-align: center;
    font-weight: bold;
    font-size: 10px;
    padding: 1px 4px;
    border-radius: 3px;
    margin-right: 6px;
    background: #1e293b;
    color: var(--amber);
  }
  .git-tag.add { color: var(--neon); background: #122918; }
  .git-tag.del { color: var(--coral); background: #2e131a; }
  .btn-xs {
    background: #231920;
    color: var(--coral);
    border: 1px solid #592c38;
    border-radius: 3px;
    padding: 1px 6px;
    cursor: pointer;
    font-family: inherit;
    font-size: 10px;
  }
  .btn-xs:hover { background: var(--coral); color: #090b10; font-weight: bold; }
  .rule-item {
    font-size: 11px;
    padding: 4px 6px;
    background: #141821;
    border-left: 3px solid var(--cyan);
    border-radius: 3px;
    margin-bottom: 4px;
    line-height: 1.35;
  }
  .rule-item.learned { border-left-color: var(--amber); }
  .rule-item.project { border-left-color: var(--neon); }
  .prompt-preview {
    background: #0a0c12;
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 6px 8px;
    font-size: 10px;
    color: var(--muted);
    white-space: pre-wrap;
    word-break: break-word;
    max-height: 92px;
    overflow-y: auto;
  }
  .wave-row {
    font-size: 11px;
    padding: 5px 6px;
    background: #151822;
    border-left: 3px solid var(--cyan);
    border-radius: 3px;
    margin-bottom: 5px;
  }
  .wave-row.pass { border-left-color: var(--neon); }
  .wave-row.fail { border-left-color: var(--coral); }
  footer {
    background: var(--panel);
    border-top: 1px solid var(--border);
    padding: 4px 14px;
    font-size: 11px;
    color: var(--muted);
    display: flex;
    justify-content: space-between;
  }
  @media (max-width: 1120px) {
    .dex-dual-screen { grid-template-columns: 1fr; }
    .live-monitor-banner { grid-template-columns: 1fr; }
    .pipeline-strip { grid-template-columns: repeat(2, 1fr); }
    .tech-grid { grid-template-columns: 1fr; }
  }
  @media (max-width: 900px) {
    body { height: 100dvh; }
    header { padding: 6px 10px; }
    #view-anthill { flex-direction: column; }
    aside { width: 100%; height: 34dvh; min-height: 170px; border-left: none; border-top: 2px solid var(--border); }
    footer { flex-wrap: wrap; gap: 6px; font-size: 10px; }
  }
  @media (max-width: 600px) {
    .badge { font-size: 10px; padding: 2px 6px; }
    .tab-btn { padding: 4px 7px; font-size: 10px; }
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <span>MYRMEX · FORMICARIUM 2.5D</span>
    <div class="tabs">
      <button class="tab-btn active" id="tab-anthill" onclick="switchTab('anthill')">Hormiguero 2.5D</button>
      <button class="tab-btn" id="tab-dex" onclick="switchTab('dex')">Myrmedex DS (96x96)</button>
      <button class="tab-btn" id="tab-tech" onclick="switchTab('tech')">Mapa Tecnico</button>
    </div>
    <span class="badge" id="ws-badge">proyecto: ...</span>
    <span class="badge" id="ch-badge">camaras: 0</span>
    <span class="badge green" id="tok-badge">~0 tok ahorrados</span>
    <span class="badge amber" id="stage-badge">FORRAJEO: IDLE</span>
  </div>
  <div class="controls" id="anthill-controls">
    <button class="ctrl" onclick="cycleSkyMode()" id="sky-btn">Cielo: Auto</button>
    <button class="ctrl" onclick="toggleDemo()" id="sim-btn">Demo Ciclo (0 tok)</button>
    <button class="ctrl" onclick="resetCamera()">Centrar (1x)</button>
  </div>
</header>

<main class="view-container" id="view-anthill">
  <div class="canvas-wrap" id="canvas-wrap">
    <canvas id="anthill"></canvas>
    <div class="cam-hud" id="cam-hud">Zoom: 1.00x · Arrastra con clic izq. para mover · Rueda para zoom</div>
  </div>
  <aside>
    <div class="card">
      <h3 id="roster-title">Hormigas en Colonia</h3>
      <div class="roster-grid" id="roster-list"></div>
    </div>
    <div class="card">
      <h3>Inspector de Casta / Camara</h3>
      <div id="inspector-body" style="color: var(--muted); line-height: 1.45; font-size: 11px;">
        Haz clic sobre cualquier hormiga o camara del hormiguero 2.5D.
      </div>
    </div>
    <div class="card" style="flex:1;">
      <h3>Actividad de la Colonia (0 tokens)</h3>
      <div id="event-feed"></div>
    </div>
  </aside>
</main>

<section class="dex-shell hidden" id="view-dex">
  <div class="dex-top-bar">
    <div style="display:flex; align-items:center; gap:10px;">
      <span style="color:var(--neon); font-weight:bold; font-size:13px;">FORMICARIUM MYRMEDEX · DS DUAL-SCREEN DATABASE</span>
      <span class="badge green" id="dex-header-num">#001 · REINA MYRMEX</span>
    </div>
    <div style="display:flex; gap:6px;">
      <button class="ctrl" onclick="triggerDexAction()">Animar Accion</button>
      <button class="ctrl" onclick="cycleDexBiome()">Bioma</button>
    </div>
  </div>
  <div class="dex-dual-screen">
    <div class="dex-roster-col" id="dex-list"></div>
    <div class="ds-screen-box">
      <div class="ds-screen-header">
        <span id="ds-left-title">PANTALLA SUPERIOR · SPECIMEN 96x96</span>
        <span>ORGANIC 1:1 DS</span>
      </div>
      <div class="ds-lcd-frame">
        <canvas id="dex-canvas" width="96" height="96"></canvas>
      </div>
      <div style="font-size:10px; color:var(--muted); text-align:center;">
        Anatomia insectoide organica con sombreado anime 1:1 y contorno negro de 1px
      </div>
    </div>
    <div class="ds-screen-box" id="dex-detail" style="justify-content:flex-start; overflow-y:auto;"></div>
  </div>
</section>

<section class="tech-view hidden" id="view-tech">
  <div class="live-monitor-banner" id="tech-live-banner">
    <div>
      <div class="live-status-title">
        <span class="pulse-dot"></span>
        <span id="tech-live-header">ESTADO EN VIVO · EN GUARDIA</span>
      </div>
      <div class="live-action-text" id="tech-live-action">Colonia en guardia lista para iniciar un forrajeo.</div>
    </div>
    <div class="live-task-box" id="tech-live-task">
      <div><strong>Tarea activa:</strong> Ninguna</div>
      <div><strong>Modelo seleccionado:</strong> gemini-neon</div>
      <div><strong>Criterio:</strong> Enrutamiento automatico</div>
    </div>
    <div class="tech-quick-actions">
      <button class="ctrl active" onclick="runVerifyNow()">Ejecutar /verify (0 tok)</button>
      <button class="ctrl" onclick="runDeltaNow()">Delta AST (0 tok)</button>
      <button class="ctrl" onclick="cleanNoiseTasks()">Limpiar Ruido Cola</button>
    </div>
  </div>

  <div class="kpi-strip" id="tech-kpis"></div>

  <div class="pipeline-strip" id="tech-pipeline"></div>

  <div class="tech-grid">
    <div class="tech-panel">
      <h3><span>1. Arquitectura AST & Lenguajes</span><span style="color:var(--neon);" id="tech-ast-count">0 archivos</span></h3>
      <div id="tech-meta"></div>
      <div class="lang-pills" id="tech-langs"></div>
      <input class="tech-filter" id="ast-filter" type="text" placeholder="Filtrar modulo o ruta AST..." oninput="if(latestState) renderTechDashboard(latestState)">
      <div id="tech-files" style="max-height:210px; overflow-y:auto;"></div>
    </div>

    <div class="tech-panel">
      <h3><span>2. Boveda Git & Cambios Reales</span><span style="color:var(--amber);" id="tech-git-branch">git</span></h3>
      <div id="tech-git-meta"></div>
      <div style="font-size:10px; color:var(--amber);">Archivos Modificados / Nuevos:</div>
      <div id="tech-git-files" style="max-height:155px; overflow-y:auto;"></div>
      <div style="font-size:10px; color:var(--amber);">Ultimos Commits:</div>
      <div id="tech-git-commits" style="max-height:95px; overflow-y:auto;"></div>
    </div>

    <div class="tech-panel">
      <h3><span>3. Enrutador, Modelos & Cola</span><span style="color:var(--cyan);" id="tech-active-model">auto</span></h3>
      <div id="tech-providers" style="max-height:150px; overflow-y:auto;"></div>
      <div style="display:flex; justify-content:space-between; align-items:center; margin-top:4px;">
        <span style="font-size:10px; color:var(--amber);">Cola de Tareas Activa:</span>
        <span style="font-size:10px; color:var(--muted);" id="tech-queue-count">0</span>
      </div>
      <div id="tech-tasks" style="max-height:140px; overflow-y:auto;"></div>
    </div>

    <div class="tech-panel">
      <h3><span>4. Skills, Toolchain Local & Cache</span><span style="color:var(--neon);" id="tech-env-ratio">0/0</span></h3>
      <div style="font-size:10px; color:var(--amber);">Binarios y Motores Locales (0 tokens):</div>
      <div class="lang-pills" id="tech-toolchain"></div>
      <div style="font-size:10px; color:var(--amber); margin-top:4px;">Artefactos en .agent_cache por Skill:</div>
      <div id="tech-cache-stats"></div>
      <div style="font-size:10px; color:var(--amber); margin-top:4px;">Uso de Herramientas Locales:</div>
      <div id="tech-tool-metrics" style="max-height:85px; overflow-y:auto;"></div>
    </div>

    <div class="tech-panel">
      <h3><span>5. Reglas, Reflexion & Prompt</span><span style="color:var(--cyan);" id="tech-rules-count">0 reglas</span></h3>
      <div id="tech-budget-meta"></div>
      <div style="font-size:10px; color:var(--amber);">Reglas Activas (Strict + Proyecto + Reflexion):</div>
      <div id="tech-rules-list" style="max-height:140px; overflow-y:auto;"></div>
      <div style="font-size:10px; color:var(--amber);">Extracto de runtime/active_prompt.txt:</div>
      <div class="prompt-preview" id="tech-prompt-preview">Sin prompt activo.</div>
    </div>

    <div class="tech-panel">
      <h3><span>6. Bitacora, Gate & Forrajeos</span><span style="color:var(--coral);" id="tech-gate-badge">0 hallazgos</span></h3>
      <div id="tech-findings"></div>
      <div style="font-size:10px; color:var(--amber);">Actividad Reciente del Motor:</div>
      <div id="tech-live-events" style="max-height:130px; overflow-y:auto;"></div>
      <div style="font-size:10px; color:var(--amber); margin-top:4px;">Historial de Forrajeos:</div>
      <div id="tech-waves" style="max-height:125px; overflow-y:auto;"></div>
    </div>
  </div>
</section>

<footer>
  <span>Myrmex Formicarium 2.5D · Cache Offscreen & Enrutador Inteligente · 0 Tokens</span>
  <span id="clock-footer">Sincronizando...</span>
</footer>

<script>
const TILE = 16;
const COLS = 48;
let ROWS = 28;
let DS_W = COLS * TILE;
let DS_H = ROWS * TILE;
const HORIZON_Y = 76;

const dsCanvas = document.createElement('canvas');
dsCanvas.width = DS_W;
dsCanvas.height = DS_H;
const ds = dsCanvas.getContext('2d');
ds.imageSmoothingEnabled = false;

const terrainCanvas = document.createElement('canvas');
terrainCanvas.width = DS_W;
terrainCanvas.height = DS_H;
const tCtx = terrainCanvas.getContext('2d');
tCtx.imageSmoothingEnabled = false;
let terrainDirty = true;
let lastBakedPhase = '';

const canvasWrap = document.getElementById('canvas-wrap');
const canvas = document.getElementById('anthill');
const ctx = canvas.getContext('2d');

const dexCanvas = document.getElementById('dex-canvas');
const dexCtx = dexCanvas.getContext('2d');
dexCtx.imageSmoothingEnabled = false;

const antSpriteCache = {};

let activeTab = 'anthill';
let selectedId = 'gemini-neon';
let dexSelectedId = 'queen';
let dexActionTimer = 0;
let dexBiomeIdx = 0;
let latestState = null;
let currentSignature = '';
let demoMode = false;
let demoStep = 0;
let skyOverride = 'auto';

function hexToRgba(hex, alpha = 255) {
  const h = hex.replace('#', '');
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return [r, g, b, alpha];
}

function shadeRgba(rgb, factor) {
  return [
    Math.max(0, Math.min(255, Math.round(rgb[0] * factor))),
    Math.max(0, Math.min(255, Math.round(rgb[1] * factor))),
    Math.max(0, Math.min(255, Math.round(rgb[2] * factor))),
    rgb[3]
  ];
}

class PixelBuffer {
  constructor(w, h) {
    this.w = w;
    this.h = h;
    this.img = new ImageData(w, h);
    this.data = this.img.data;
  }
  clear() {
    this.data.fill(0);
  }
  setPx(x, y, rgba) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    if (ix < 0 || ix >= this.w || iy < 0 || iy >= this.h) return;
    const idx = (iy * this.w + ix) * 4;
    if (rgba[3] >= 250 || this.data[idx + 3] === 0) {
      this.data[idx] = rgba[0];
      this.data[idx + 1] = rgba[1];
      this.data[idx + 2] = rgba[2];
      this.data[idx + 3] = rgba[3];
    } else {
      const a = rgba[3] / 255;
      this.data[idx] = Math.round(rgba[0] * a + this.data[idx] * (1 - a));
      this.data[idx + 1] = Math.round(rgba[1] * a + this.data[idx + 1] * (1 - a));
      this.data[idx + 2] = Math.round(rgba[2] * a + this.data[idx + 2] * (1 - a));
      this.data[idx + 3] = Math.min(255, this.data[idx + 3] + rgba[3]);
    }
  }
  fillDisc(cx, cy, r, rgba) {
    const ri = Math.ceil(r);
    const r2 = r * r;
    for (let dy = -ri; dy <= ri; dy++) {
      for (let dx = -ri; dx <= ri; dx++) {
        if (dx * dx + dy * dy <= r2) {
          this.setPx(cx + dx, cy + dy, rgba);
        }
      }
    }
  }
  fillRotEllipse(cx, cy, rx, ry, ang, base, shade, hi, rim, stripes = null, taperX = 0) {
    const cosA = Math.cos(-ang);
    const sinA = Math.sin(-ang);
    const maxR = Math.ceil(Math.max(rx, ry)) + 2;
    for (let dy = -maxR; dy <= maxR; dy++) {
      for (let dx = -maxR; dx <= maxR; dx++) {
        const lx = dx * cosA - dy * sinA;
        const ly = dx * sinA + dy * cosA;
        const u = lx / rx;
        const localRy = Math.max(1.2, ry * (1 + taperX * u));
        const v = ly / localRy;
        const d2 = u * u + v * v;
        if (d2 <= 1.0) {
          let col = base;
          if (v > 0.62) col = rim;
          else if (v > 0.28 || u < -0.55) col = shade;
          else if (v < -0.38 && u > -0.35 && u < 0.55) col = hi;

          if (stripes) {
            if (Math.abs(u + 0.12) < 0.13 || Math.abs(u - 0.34) < 0.11) {
              col = v > 0.3 ? shadeRgba(stripes, 0.72) : stripes;
            }
          }
          if (v < -0.52 && u > -0.15 && u < 0.32 && d2 < 0.65) {
            col = [255, 255, 255, 255];
          }
          this.setPx(cx + dx, cy + dy, col);
        }
      }
    }
  }
  drawCapsule(x0, y0, x1, y1, r0, r1, col, hiCol = null) {
    const steps = Math.max(4, Math.ceil(Math.hypot(x1 - x0, y1 - y0) * 1.6));
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const x = x0 + (x1 - x0) * t;
      const y = y0 + (y1 - y0) * t;
      const r = r0 + (r1 - r0) * t;
      this.fillDisc(x, y, r, col);
      if (hiCol && r >= 1.2) {
        this.setPx(x, y - 0.8, hiCol);
      }
    }
  }
  drawQuadBezier(x0, y0, cx, cy, x1, y1, r0, r1, col, hiCol = null) {
    const steps = 18;
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const it = 1 - t;
      const x = it * it * x0 + 2 * it * t * cx + t * t * x1;
      const y = it * it * y0 + 2 * it * t * cy + t * t * y1;
      const r = r0 + (r1 - r0) * t;
      this.fillDisc(x, y, r, col);
      if (hiCol && i % 3 === 0) this.setPx(x, y - 0.6, hiCol);
    }
  }
  applyOutline(outlineRgba) {
    const copy = new Uint8ClampedArray(this.data);
    const w = this.w;
    const h = this.h;
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        const idx = (y * w + x) * 4;
        if (copy[idx + 3] > 20) continue;
        const n = copy[((y - 1) * w + x) * 4 + 3] > 180;
        const s = copy[((y + 1) * w + x) * 4 + 3] > 180;
        const e = copy[(y * w + x + 1) * 4 + 3] > 180;
        const we = copy[(y * w + x - 1) * 4 + 3] > 180;
        if (n || s || e || we) {
          this.data[idx] = outlineRgba[0];
          this.data[idx + 1] = outlineRgba[1];
          this.data[idx + 2] = outlineRgba[2];
          this.data[idx + 3] = 255;
        }
      }
    }
  }
  flushTo(targetCtx) {
    targetCtx.putImageData(this.img, 0, 0);
  }
}

const sharedPB = new PixelBuffer(96, 96);

function renderOrganicAnt96(targetCtx, ant, tick, isBattle, actionBoost) {
  sharedPB.clear();
  const body = hexToRgba(ant.body);
  const shade = hexToRgba(ant.shade);
  const stripe = hexToRgba(ant.stripe);
  const eyeCol = hexToRgba(ant.eye);
  const accent = hexToRgba(ant.accent || ant.stripe);
  const hi = shadeRgba(body, 1.28);
  const rim = shadeRgba(shade, 0.62);
  const darkChitin = shadeRgba(shade, 0.45);
  const outline = [16, 12, 22, 255];

  const isSleep = !isBattle && ant.state === 'SLEEP';
  const moving = isBattle || (!isSleep && (ant.path.length > 0 || ['CULTIVATE', 'FORAGE', 'WALK', 'CELEBRATE', 'STORING', 'NURSE', 'ROYAL', 'GUARD', 'DISPOSAL', 'CHATTING', 'RESEARCH', 'OFFICE', 'MODEL3D', 'AUDIO', 'MEDIA', 'RE', 'SCIENCE', 'REFLECT'].includes(ant.state)));
  const speedMul = isSleep ? 0.25 : (actionBoost > 0 ? 2.1 : 1.15);
  const t = tick * 0.055 * speedMul;

  const bob = isSleep ? (2.8 + Math.sin(t) * 0.6) : (Math.sin(t) * (actionBoost > 0 ? 2.2 : 1.5));
  const gasterAng = isSleep ? -0.05 : (-0.26 + Math.sin(t - 0.7) * 0.11 + (actionBoost > 0 ? Math.sin(t * 2.4) * 0.14 : 0));
  const headAng = isSleep ? 0.22 : (0.08 + Math.sin(t + 0.6) * 0.09 - (actionBoost > 0 ? Math.abs(Math.sin(t * 2.2)) * 0.22 : 0));
  const legCycle = isSleep ? 0 : (moving ? Math.sin(t * 2.2) : Math.sin(t * 0.5) * 0.15);
  const antSway = isSleep ? -2.0 : (Math.sin(t * 1.6) * 4.8);

  const drawLeg = (hx, hy, kx, ky, fx, fy, isBack) => {
    const c1 = isBack ? darkChitin : shade;
    const c2 = isBack ? rim : body;
    sharedPB.drawCapsule(hx, hy, kx, ky, 1.8, 1.3, c1);
    sharedPB.drawCapsule(kx, ky, fx, fy, 1.2, 0.8, c2, isBack ? null : hi);
    sharedPB.fillDisc(fx + 1, fy, 1.0, darkChitin);
  };

  drawLeg(40, 56 + bob, 30, 62 + bob - legCycle * 2, 22 - legCycle * 3, 76, true);
  drawLeg(49, 57 + bob, 46, 65 + bob + legCycle * 2, 43 + legCycle * 3, 78, true);
  drawLeg(58, 55 + bob, 66, 62 + bob - legCycle * 2, 72 - legCycle * 3, 76, true);

  if (ant.variant === 'opus_wings' || ant.variant === 'queen_crown') {
    const flap = Math.sin(t * 2.6) * 0.18;
    const wingCol = ant.variant === 'queen_crown' ? [254, 240, 138, 170] : [253, 164, 175, 185];
    const wingHi = [255, 255, 255, 200];
    sharedPB.fillRotEllipse(34, 34 + bob, 16, 6, -0.35 + flap, wingCol, wingCol, wingHi, wingCol, null, -0.2);
  } else if (ant.variant === 'neon_fins') {
    const pulse = Math.sin(t * 2.0) * 2;
    sharedPB.drawQuadBezier(44, 46 + bob, 32, 30 + bob - pulse, 20, 26 + bob, 2.5, 1.0, accent, [56, 189, 248, 255]);
    sharedPB.drawQuadBezier(48, 45 + bob, 38, 34 + bob + pulse, 28, 32 + bob, 2.0, 0.8, [56, 189, 248, 255]);
  } else if (ant.variant === 'qwen_leafblade') {
    const lfAng = -0.32 + Math.sin(t) * 0.08;
    sharedPB.fillRotEllipse(37, 36 + bob, 15, 7, lfAng, [34, 197, 94, 255], [21, 128, 61, 255], [190, 242, 100, 255], [20, 83, 45, 255], null, -0.35);
    sharedPB.drawQuadBezier(24, 40 + bob, 37, 35 + bob, 49, 32 + bob, 0.8, 0.6, [190, 242, 100, 255]);
  } else if (ant.variant === 'groq_jets') {
    const jetPulse = Math.abs(Math.sin(t * 3.2)) * 3;
    sharedPB.drawQuadBezier(46, 46 + bob, 32, 34 + bob, 18 - jetPulse, 30 + bob, 2.4, 0.8, [251, 146, 60, 255], [254, 240, 138, 255]);
    sharedPB.drawQuadBezier(48, 50 + bob, 34, 42 + bob, 22 - jetPulse, 40 + bob, 1.8, 0.6, [239, 68, 68, 255]);
  } else if (ant.variant === 'deepseek_abyss') {
    const wave = Math.sin(t * 1.5) * 2;
    sharedPB.drawQuadBezier(45, 45 + bob, 34, 28 + bob + wave, 22, 24 + bob, 2.0, 0.9, [56, 189, 248, 255], [186, 230, 253, 255]);
    sharedPB.fillDisc(22, 24 + bob, 2.4, [147, 197, 253, 255]);
  } else if (ant.variant === 'mistral_solar') {
    sharedPB.drawCapsule(46, 44 + bob, 36, 30 + bob, 2.0, 0.8, [250, 204, 21, 255]);
    sharedPB.drawCapsule(48, 44 + bob, 44, 28 + bob, 2.0, 0.8, [245, 158, 11, 255]);
    sharedPB.drawCapsule(50, 44 + bob, 52, 30 + bob, 2.0, 0.8, [254, 240, 138, 255]);
  } else if (ant.variant === 'openrouter_prism') {
    const shift = Math.sin(t * 2.2) * 2;
    sharedPB.fillRotEllipse(42, 36 + bob + shift, 8, 4, -0.3, [20, 184, 166, 220], [17, 94, 89, 220], [244, 114, 182, 240], [192, 132, 252, 240]);
  } else if (ant.variant === 'cerebras_crystal') {
    sharedPB.drawCapsule(44, 45 + bob, 36, 31 + bob, 2.2, 0.7, [139, 92, 246, 255], [248, 250, 252, 255]);
    sharedPB.drawCapsule(49, 44 + bob, 47, 29 + bob, 2.4, 0.7, [196, 181, 253, 255], [255, 255, 255, 255]);
  } else if (ant.variant === 'scholar_scroll') {
    const bobS = Math.sin(t * 1.4) * 1.5;
    sharedPB.fillRotEllipse(37, 36 + bob + bobS, 11, 5, -0.25, [254, 243, 199, 255], [217, 119, 6, 255], [255, 255, 255, 255], [146, 64, 14, 255]);
    sharedPB.drawCapsule(28, 39 + bob + bobS, 45, 33 + bob + bobS, 0.9, 0.9, [139, 92, 246, 255]);
    sharedPB.fillDisc(47, 33 + bob + bobS, 2.0, [56, 189, 248, 255]);
  } else if (ant.variant === 'office_tablet') {
    const glow = Math.sin(t * 2.0) * 1.2;
    sharedPB.fillRotEllipse(39, 36 + bob + glow, 10, 6, -0.18, [16, 185, 129, 255], [6, 95, 70, 255], [167, 243, 208, 255], [6, 78, 59, 255]);
    sharedPB.drawCapsule(34, 36 + bob + glow, 44, 36 + bob + glow, 0.8, 0.8, [226, 232, 240, 255]);
    sharedPB.drawCapsule(36, 33 + bob + glow, 42, 33 + bob + glow, 0.8, 0.8, [254, 240, 138, 255]);
  } else if (ant.variant === 'sculptor_mesh') {
    const rot = Math.sin(t * 1.6) * 2;
    sharedPB.drawCapsule(32, 34 + bob, 44, 28 + bob + rot, 1.4, 1.4, [56, 189, 248, 255]);
    sharedPB.drawCapsule(44, 28 + bob + rot, 52, 38 + bob, 1.4, 1.4, [125, 211, 252, 255]);
    sharedPB.drawCapsule(32, 34 + bob, 52, 38 + bob, 1.2, 1.2, [251, 146, 60, 255]);
    sharedPB.fillDisc(44, 28 + bob + rot, 2.0, [254, 240, 138, 255]);
  } else if (ant.variant === 'foley_waves') {
    const wv = Math.sin(t * 2.8) * 3;
    sharedPB.drawQuadBezier(44, 44 + bob, 36, 30 + bob - wv, 24, 34 + bob, 1.8, 0.9, [57, 255, 20, 255], [187, 247, 208, 255]);
    sharedPB.drawQuadBezier(46, 46 + bob, 34, 38 + bob + wv, 22, 42 + bob, 1.4, 0.7, [56, 189, 248, 255]);
  } else if (ant.variant === 'forensic_lens') {
    const lx = 40 + Math.cos(t * 1.4) * 2;
    const ly = 32 + bob + Math.sin(t * 1.4) * 1.5;
    sharedPB.fillDisc(lx, ly, 6.2, [248, 250, 252, 255]);
    sharedPB.fillDisc(lx, ly, 4.4, [56, 189, 248, 230]);
    sharedPB.fillDisc(lx - 1.5, ly - 1.5, 1.5, [255, 255, 255, 255]);
  } else if (ant.variant === 're_hex') {
    const pulse = Math.sin(t * 2.4) * 2;
    sharedPB.drawCapsule(34, 34 + bob, 44, 28 + bob, 1.4, 1.4, [57, 255, 20, 255]);
    sharedPB.drawCapsule(44, 28 + bob, 50, 34 + bob, 1.4, 1.4, [22, 163, 74, 255]);
    sharedPB.drawCapsule(34, 34 + bob, 44, 40 + bob, 1.4, 1.4, [22, 163, 74, 255]);
    sharedPB.fillDisc(42, 34 + bob + pulse * 0.4, 2.2, [57, 255, 20, 255]);
  } else if (ant.variant === 'quantum_qubit') {
    const qx1 = 44 + Math.cos(t * 2.2) * 16;
    const qy1 = 36 + bob + Math.sin(t * 2.2) * 8;
    const qx2 = 44 + Math.cos(t * 2.2 + Math.PI) * 16;
    const qy2 = 36 + bob - Math.sin(t * 2.2 + Math.PI) * 8;
    sharedPB.fillDisc(qx1, qy1, 3.0, [56, 189, 248, 255]);
    sharedPB.setPx(qx1 - 1, qy1 - 1, [255, 255, 255, 255]);
    sharedPB.fillDisc(qx2, qy2, 2.8, [192, 132, 252, 255]);
    sharedPB.setPx(qx2 - 1, qy2 - 1, [255, 255, 255, 255]);
  } else if (ant.variant === 'reflexion_halo') {
    const hBob = Math.sin(t * 1.5) * 1.5;
    sharedPB.fillRotEllipse(60, 23 + bob + hBob, 10, 3.2, 0.05, [250, 204, 21, 235], [217, 119, 6, 235], [255, 255, 255, 255], [180, 83, 9, 235]);
    sharedPB.fillDisc(60, 23 + bob + hBob, 2.2, [56, 189, 248, 255]);
  } else if (ant.variant === 'flash_bolts') {
    sharedPB.drawCapsule(44, 45 + bob, 34, 34 + bob, 2.0, 1.2, stripe);
    sharedPB.drawCapsule(34, 34 + bob, 40, 34 + bob, 1.2, 1.2, stripe);
    sharedPB.drawCapsule(40, 34 + bob, 28, 24 + bob, 1.4, 0.7, [255, 255, 255, 255]);
  }

  const gx = 24 + Math.sin(gasterAng) * 3;
  const gy = 54 + bob - Math.cos(gasterAng) * 2;
  sharedPB.fillRotEllipse(gx, gy, 14.5, 10.2, gasterAng, body, shade, hi, rim, stripe, -0.22);

  sharedPB.fillRotEllipse(39, 54 + bob, 4.2, 3.2, -0.1, shade, rim, body, darkChitin);
  sharedPB.fillRotEllipse(49, 50 + bob, 9.5, 7.2, -0.14, body, shade, hi, rim, null, 0.12);
  if (ant.variant === 'carbon_armor') {
    sharedPB.fillRotEllipse(48, 46 + bob, 6.5, 3.2, -0.1, [30, 41, 59, 255], [15, 23, 42, 255], [100, 116, 139, 255], [15, 23, 42, 255]);
    sharedPB.fillDisc(46, 48 + bob, 1.5, [249, 115, 22, 255]);
    sharedPB.fillDisc(51, 47 + bob, 1.5, [253, 224, 71, 255]);
  }

  drawLeg(43, 56 + bob, 35, 65 + bob + legCycle * 2, 29 + legCycle * 3, 80, false);
  drawLeg(51, 57 + bob, 50, 67 + bob - legCycle * 2, 51 - legCycle * 3, 81, false);
  drawLeg(59, 54 + bob, 68, 64 + bob + legCycle * 2, 76 + legCycle * 3, 79, false);

  const hx = 63;
  const hy = 42 + bob * 1.1;
  sharedPB.fillRotEllipse(hx, hy, 9.6, 8.4, headAng, body, shade, hi, rim, null, 0.16);

  const jawSpread = (actionBoost > 0 || ant.state === 'CULTIVATE') ? Math.abs(Math.sin(t * 2.8)) * 3.5 : 0.6;
  const jawCol = ant.variant === 'carbon_armor' ? [249, 115, 22, 255] : [232, 220, 198, 255];
  const jawShade = [160, 142, 118, 255];
  sharedPB.drawQuadBezier(hx + 7, hy + 2, hx + 13, hy + 1 - jawSpread, hx + 17, hy + 5 - jawSpread, 1.8, 0.8, jawCol);
  sharedPB.drawQuadBezier(hx + 6, hy + 5, hx + 12, hy + 7 + jawSpread, hx + 16, hy + 6 + jawSpread, 1.6, 0.7, jawShade);

  if (ant.variant === 'codex_visor') {
    sharedPB.fillRotEllipse(hx + 4, hy - 1, 5.2, 3.0, 0.05, [56, 189, 248, 255], [2, 132, 199, 255], [224, 242, 254, 255], [3, 105, 161, 255]);
  } else {
    sharedPB.fillRotEllipse(hx + 3.5, hy - 1.2, 4.0, 4.4, 0.15, [15, 12, 20, 255], [10, 8, 14, 255], [15, 12, 20, 255], [10, 8, 14, 255]);
    if (ant.emotion === 'sleepy' && !isBattle) {
      sharedPB.drawCapsule(hx + 1, hy - 1, hx + 6, hy - 1, 0.8, 0.8, [148, 163, 184, 255]);
    } else if (ant.emotion === 'alert') {
      sharedPB.fillDisc(hx + 4, hy - 1, 2.5, [239, 68, 68, 255]);
      sharedPB.setPx(hx + 4, hy - 2, [254, 240, 138, 255]);
    } else if (ant.emotion === 'happy') {
      sharedPB.drawQuadBezier(hx + 1.5, hy, hx + 4, hy - 3.5, hx + 6.5, hy, 0.9, 0.9, eyeCol);
    } else {
      sharedPB.fillRotEllipse(hx + 4.0, hy - 1.0, 2.5, 3.1, 0.1, eyeCol, shadeRgba(eyeCol, 0.7), [255, 255, 255, 255], shadeRgba(eyeCol, 0.5));
      sharedPB.fillDisc(hx + 3.0, hy - 2.6, 1.0, [255, 255, 255, 255]);
    }
  }

  sharedPB.drawQuadBezier(hx - 1, hy - 7, hx - 5, hy - 18, hx - 12 + antSway * 0.5, hy - 21, 1.2, 0.7, darkChitin, accent);
  sharedPB.drawQuadBezier(hx + 4, hy - 7, hx + 11, hy - 19, hx + 20 + antSway * 0.6, hy - 18, 1.2, 0.7, darkChitin, accent);

  if (ant.variant === 'ast_lantern') {
    sharedPB.fillDisc(hx - 12 + antSway * 0.5, hy - 21, 2.4, [56, 189, 248, 255]);
    sharedPB.setPx(hx - 12 + antSway * 0.5, hy - 22, [255, 255, 255, 255]);
    sharedPB.fillDisc(hx + 20 + antSway * 0.6, hy - 18, 2.4, [56, 189, 248, 255]);
    sharedPB.setPx(hx + 20 + antSway * 0.6, hy - 19, [255, 255, 255, 255]);
  } else if (ant.variant === 'sonnet_crest') {
    sharedPB.drawQuadBezier(hx - 2, hy - 6, hx - 10, hy - 14, hx - 16, hy - 10, 2.2, 0.8, stripe, [255, 255, 255, 255]);
  } else if (ant.variant === 'queen_crown') {
    const gold = [250, 204, 21, 255];
    const goldHi = [254, 249, 195, 255];
    sharedPB.drawCapsule(hx - 5, hy - 9, hx + 6, hy - 9, 1.6, 1.6, gold, goldHi);
    sharedPB.drawCapsule(hx - 4, hy - 10, hx - 5, hy - 15, 1.2, 0.6, gold);
    sharedPB.drawCapsule(hx + 1, hy - 10, hx + 1, hy - 17, 1.4, 0.7, goldHi);
    sharedPB.drawCapsule(hx + 5, hy - 10, hx + 7, hy - 15, 1.2, 0.6, gold);
    sharedPB.fillDisc(hx + 1, hy - 11, 1.3, [56, 189, 248, 255]);
  } else if (ant.variant === 'opus_wings') {
    sharedPB.fillDisc(hx + 1, hy - 6, 2.0, [56, 189, 248, 255]);
    sharedPB.setPx(hx + 1, hy - 7, [255, 255, 255, 255]);
  } else if (ant.variant === 'gate_shield') {
    sharedPB.fillRotEllipse(hx + 8, hy + 1, 3.6, 8.8, 0.12, [250, 204, 21, 255], [180, 83, 9, 255], [254, 249, 195, 255], [120, 53, 15, 255]);
    sharedPB.fillDisc(hx + 8, hy + 1, 2.0, [239, 68, 68, 255]);
  }

  if (ant.variant === 'hydrogen_orbs') {
    const ox1 = 48 + Math.cos(t * 1.7) * 24;
    const oy1 = 36 + Math.sin(t * 1.7) * 7;
    const ox2 = 48 + Math.cos(t * 1.7 + Math.PI) * 22;
    const oy2 = 36 + Math.sin(t * 1.7 + Math.PI) * 6;
    sharedPB.fillDisc(ox1, oy1, 3.2, [125, 211, 252, 255]);
    sharedPB.setPx(ox1 - 1, oy1 - 1, [255, 255, 255, 255]);
    sharedPB.fillDisc(ox2, oy2, 2.6, [186, 230, 253, 255]);
    sharedPB.setPx(ox2 - 1, oy2 - 1, [255, 255, 255, 255]);
  }

  sharedPB.applyOutline(outline);
  sharedPB.flushTo(targetCtx);
}

function project25D(wx, wy, wz = 0) {
  const depthT = Math.max(0, Math.min(1.25, (wy - HORIZON_Y) / Math.max(120, DS_H - HORIZON_Y)));
  const persp = 0.84 + depthT * 0.24;
  const sx = (DS_W * 0.5) + (wx - DS_W * 0.5) * persp;
  const sy = HORIZON_Y + (wy - HORIZON_Y) * 0.85 - wz * persp;
  return { x: sx, y: sy, scale: persp };
}

function unproject25D(sx, sy) {
  const wy = HORIZON_Y + (sy - HORIZON_Y) / 0.85;
  const depthT = Math.max(0, Math.min(1.25, (wy - HORIZON_Y) / Math.max(120, DS_H - HORIZON_Y)));
  const persp = 0.84 + depthT * 0.24;
  const wx = (DS_W * 0.5) + (sx - DS_W * 0.5) / persp;
  return { x: wx, y: wy };
}

function quad25D(targetCtx, c1, r1, c2, r2, z, fillStyle) {
  const pTL = project25D(c1 * TILE, r1 * TILE, z);
  const pTR = project25D(c2 * TILE, r1 * TILE, z);
  const pBR = project25D(c2 * TILE, r2 * TILE, z);
  const pBL = project25D(c1 * TILE, r2 * TILE, z);
  targetCtx.fillStyle = fillStyle;
  targetCtx.beginPath();
  targetCtx.moveTo(Math.round(pTL.x), Math.round(pTL.y));
  targetCtx.lineTo(Math.round(pTR.x), Math.round(pTR.y));
  targetCtx.lineTo(Math.round(pBR.x), Math.round(pBR.y));
  targetCtx.lineTo(Math.round(pBL.x), Math.round(pBL.y));
  targetCtx.closePath();
  targetCtx.fill();
}

const cam = {
  scale: 1.5,
  x: 0,
  y: 0,
  initialized: false,
  dragging: false,
  moved: false,
  startX: 0,
  startY: 0,
  origX: 0,
  origY: 0
};

function resizeCanvasViewport() {
  const rect = canvasWrap.getBoundingClientRect();
  if (rect.width < 10 || rect.height < 10) return;
  canvas.width = Math.floor(rect.width);
  canvas.height = Math.floor(rect.height);
  if (!cam.initialized) {
    resetCamera();
    cam.initialized = true;
  }
}

function resetCamera() {
  const fitX = (canvas.width - 18) / DS_W;
  const fitY = (canvas.height - 18) / (DS_H * 0.88);
  cam.scale = Math.max(0.9, Math.min(2.2, Math.min(fitX, fitY)));
  cam.x = Math.round((canvas.width - DS_W * cam.scale) / 2);
  cam.y = Math.round((canvas.height - DS_H * 0.87 * cam.scale) / 2);
  updateCamHud();
}

function updateCamHud() {
  document.getElementById('cam-hud').textContent =
    `Zoom: ${cam.scale.toFixed(2)}x · Arrastra con clic izq. para mover · Rueda para zoom`;
}

window.addEventListener('resize', resizeCanvasViewport);

canvas.addEventListener('mousedown', (ev) => {
  if (ev.button !== 0) return;
  cam.dragging = true;
  cam.moved = false;
  cam.startX = ev.clientX;
  cam.startY = ev.clientY;
  cam.origX = cam.x;
  cam.origY = cam.y;
  canvas.classList.add('dragging');
});

window.addEventListener('mousemove', (ev) => {
  if (!cam.dragging) return;
  const dx = ev.clientX - cam.startX;
  const dy = ev.clientY - cam.startY;
  if (Math.hypot(dx, dy) > 4) cam.moved = true;
  cam.x = cam.origX + dx;
  cam.y = cam.origY + dy;
});

window.addEventListener('mouseup', () => {
  if (!cam.dragging) return;
  cam.dragging = false;
  canvas.classList.remove('dragging');
});

canvas.addEventListener('wheel', (ev) => {
  ev.preventDefault();
  const rect = canvas.getBoundingClientRect();
  const mx = ev.clientX - rect.left;
  const my = ev.clientY - rect.top;
  const worldX = (mx - cam.x) / cam.scale;
  const worldY = (my - cam.y) / cam.scale;
  const factor = ev.deltaY < 0 ? 1.15 : 0.87;
  cam.scale = Math.max(0.75, Math.min(4.8, cam.scale * factor));
  cam.x = mx - worldX * cam.scale;
  cam.y = my - worldY * cam.scale;
  updateCamHud();
}, { passive: false });

function switchTab(tab) {
  activeTab = tab;
  document.getElementById('tab-anthill').classList.toggle('active', tab === 'anthill');
  document.getElementById('tab-dex').classList.toggle('active', tab === 'dex');
  document.getElementById('tab-tech').classList.toggle('active', tab === 'tech');
  document.getElementById('view-anthill').classList.toggle('hidden', tab !== 'anthill');
  document.getElementById('view-dex').classList.toggle('hidden', tab !== 'dex');
  document.getElementById('view-tech').classList.toggle('hidden', tab !== 'tech');
  document.getElementById('anthill-controls').classList.toggle('hidden', tab !== 'anthill');
  if (tab === 'anthill') {
    setTimeout(resizeCanvasViewport, 20);
  } else if (tab === 'dex') {
    renderMyrmedexUI();
  } else if (latestState) {
    renderTechDashboard(latestState);
  }
}

function openInMyrmedex(antId) {
  dexSelectedId = antId;
  switchTab('dex');
}

function triggerDexAction() {
  dexActionTimer = 95;
}

function cycleDexBiome() {
  dexBiomeIdx = (dexBiomeIdx + 1) % 4;
}

function cycleSkyMode() {
  const order = ['auto', 'dawn', 'day', 'sunset', 'night'];
  skyOverride = order[(order.indexOf(skyOverride) + 1) % order.length];
  terrainDirty = true;
  updateSkyButtonLabel();
}

function getSolarHour() {
  if (skyOverride === 'dawn') return 6.4;
  if (skyOverride === 'day') return 12.5;
  if (skyOverride === 'sunset') return 17.8;
  if (skyOverride === 'night') return 23.2;
  const now = new Date();
  return now.getHours() + (now.getMinutes() / 60) + (now.getSeconds() / 3600);
}

function getEffectiveTimePhase() {
  const h = getSolarHour();
  if (h >= 5.5 && h < 8.0) return 'dawn';
  if (h >= 8.0 && h < 16.5) return 'day';
  if (h >= 16.5 && h < 19.0) return 'sunset';
  return 'night';
}

function updateSkyButtonLabel() {
  const btn = document.getElementById('sky-btn');
  const names = {
    auto: 'Cielo: Auto (' + getEffectiveTimePhase().toUpperCase() + ')',
    dawn: 'Cielo: Amanecer',
    day: 'Cielo: Dia',
    sunset: 'Cielo: Tarde',
    night: 'Cielo: Noche'
  };
  btn.textContent = names[skyOverride] || 'Cielo: Auto';
}
updateSkyButtonLabel();

function toggleDemo() {
  demoMode = !demoMode;
  const btn = document.getElementById('sim-btn');
  if (demoMode) {
    btn.classList.add('sim-on');
    btn.textContent = 'Demo Activa (0 tok)';
  } else {
    btn.classList.remove('sim-on');
    btn.textContent = 'Demo Ciclo (0 tok)';
  }
  if (latestState) {
    currentSignature = '';
    syncColonyBehavior(latestState);
  }
}

function lerp(a, b, t) {
  return a + (b - a) * Math.max(0, Math.min(1, t));
}

function lerpRgb(c1, c2, t) {
  const r = Math.round(lerp(c1[0], c2[0], t));
  const g = Math.round(lerp(c1[1], c2[1], t));
  const b = Math.round(lerp(c1[2], c2[2], t));
  return `rgb(${r}, ${g}, ${b})`;
}

function computeSkyPalette(hour) {
  const stops = [
    { h: 0.0, top: [7, 13, 30], mid: [12, 24, 46], bot: [16, 40, 62], star: 0.95, sunAlpha: 0.0, moonAlpha: 1.0 },
    { h: 5.2, top: [12, 20, 44], mid: [22, 32, 58], bot: [32, 46, 70], star: 0.85, sunAlpha: 0.0, moonAlpha: 0.85 },
    { h: 6.3, top: [64, 38, 118], mid: [168, 72, 92], bot: [234, 138, 48], star: 0.25, sunAlpha: 0.85, moonAlpha: 0.15 },
    { h: 8.0, top: [14, 128, 198], mid: [56, 178, 232], bot: [147, 224, 252], star: 0.0, sunAlpha: 1.0, moonAlpha: 0.0 },
    { h: 13.0, top: [2, 132, 199], mid: [56, 189, 248], bot: [186, 230, 253], star: 0.0, sunAlpha: 1.0, moonAlpha: 0.0 },
    { h: 16.5, top: [28, 126, 152], mid: [148, 168, 112], bot: [253, 224, 71], star: 0.0, sunAlpha: 1.0, moonAlpha: 0.0 },
    { h: 17.8, top: [88, 28, 115], mid: [186, 62, 56], bot: [244, 114, 22], star: 0.35, sunAlpha: 0.9, moonAlpha: 0.2 },
    { h: 19.2, top: [12, 22, 48], mid: [18, 34, 58], bot: [20, 48, 66], star: 0.8, sunAlpha: 0.0, moonAlpha: 0.85 },
    { h: 24.0, top: [7, 13, 30], mid: [12, 24, 46], bot: [16, 40, 62], star: 0.95, sunAlpha: 0.0, moonAlpha: 1.0 }
  ];
  for (let i = 0; i < stops.length - 1; i++) {
    const a = stops[i];
    const b = stops[i + 1];
    if (hour >= a.h && hour <= b.h) {
      const t = (hour - a.h) / Math.max(0.001, b.h - a.h);
      return {
        top: lerpRgb(a.top, b.top, t),
        mid: lerpRgb(a.mid, b.mid, t),
        bot: lerpRgb(a.bot, b.bot, t),
        star: lerp(a.star, b.star, t),
        sunAlpha: lerp(a.sunAlpha, b.sunAlpha, t),
        moonAlpha: lerp(a.moonAlpha, b.moonAlpha, t)
      };
    }
  }
  return { top: 'rgb(7,13,30)', mid: 'rgb(12,24,46)', bot: 'rgb(16,40,62)', star: 0.95, sunAlpha: 0, moonAlpha: 1 };
}

const ZONE_ANCHORS = {
  tier1_left: [7, 10],
  tier1_mid_left: [16, 10],
  tier1_mid_right: [31, 10],
  tier1_right: [41, 10],
  tier2_left: [7, 16],
  tier2_mid_left: [16, 16],
  tier2_mid_right: [31, 16],
  tier2_far_right: [41, 16],
  tier3_far_left: [7, 22],
  tier3_mid_left: [16, 22],
  tier3_mid_right: [31, 22],
  tier3_far_right: [41, 22],
  tier4_far_left: [7, 28],
  tier4_mid_left: [16, 28],
  tier4_mid_right: [31, 28],
  tier4_far_right: [41, 28],
  tier5_far_left: [7, 34],
  tier5_mid_left: [16, 34],
  tier5_mid_right: [31, 34],
  tier5_far_right: [41, 34]
};

let GRID = [];
let CHAMBERS = [];
let CRYSTAL_CLUSTERS = [];
let CEILING_ROOTS = [];
let SOIL_PEBBLES = [];
let SURFACE_PROPS = [];
let FIREFLIES = [];
let PHEROMONES = [];
let SPORES = [];
let CLOUDS = [
  { x: 70, y: 12, w: 42 },
  { x: 290, y: 18, w: 54 },
  { x: 540, y: 10, w: 46 }
];
let ALL_ANTS = [];
let ANTS = [];
let WORLD_SEED = 1024;
let MAIN_SHAFT_COL = 24;

function createRng(seed) {
  let s = seed >>> 0;
  return function() {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

function buildChamberSlots(ch) {
  const slots = [];
  const stepX = ch.rx >= 4.2 ? 2 : 2;
  const ys = ch.ry >= 2.0 ? [ch.cy - 1, ch.cy + 1] : [ch.cy];
  for (const r of ys) {
    for (let c = ch.c1 + 1; c <= ch.c2 - 1; c += stepX) {
      if (GRID[r] && GRID[r][c] === 3) {
        slots.push([c, r]);
      }
    }
  }
  if (slots.length === 0) {
    slots.push([ch.cx, ch.cy]);
  }
  const mid = [ch.cx, ch.cy];
  slots.sort((a, b) => Math.hypot(a[0] - mid[0], a[1] - mid[1]) - Math.hypot(b[0] - mid[0], b[1] - mid[1]));
  ch.slots = slots;
  ch.nextSlot = 0;
}

function claimUniqueSlot(ch) {
  if (!ch || !ch.slots || ch.slots.length === 0) return [MAIN_SHAFT_COL, 10];
  const idx = ch.nextSlot % ch.slots.length;
  ch.nextSlot++;
  return ch.slots[idx];
}

function generateProceduralAnthill(seed, chamberBlueprints, antBlueprints, readyProviders, activeModelId) {
  WORLD_SEED = seed;
  const rng = createRng(seed);

  let maxCy = 22;
  (chamberBlueprints || []).forEach(bp => {
    const anc = ZONE_ANCHORS[bp.zone] || [12, 16];
    if (anc[1] > maxCy) maxCy = anc[1];
  });
  const nextRows = Math.max(26, maxCy + 5);
  const rowsChanged = nextRows !== ROWS;
  ROWS = nextRows;
  DS_W = COLS * TILE;
  DS_H = ROWS * TILE;
  dsCanvas.width = DS_W;
  dsCanvas.height = DS_H;
  terrainCanvas.width = DS_W;
  terrainCanvas.height = DS_H;
  ds.imageSmoothingEnabled = false;
  tCtx.imageSmoothingEnabled = false;

  GRID = [];
  for (let r = 0; r < ROWS; r++) {
    const row = [];
    for (let c = 0; c < COLS; c++) {
      if (r < 4) row.push(0);
      else if (r === 4) row.push(2);
      else row.push(1);
    }
    GRID.push(row);
  }
  CHAMBERS = [];
  CRYSTAL_CLUSTERS = [];
  CEILING_ROOTS = [];
  SOIL_PEBBLES = [];
  SURFACE_PROPS = [];

  function carveTunnel(c1, r1, c2, r2) {
    let c = c1;
    let r = r1;
    while (c !== c2) {
      if (r >= 3 && r < ROWS - 1 && c >= 1 && c < COLS - 1) GRID[r][c] = 3;
      c += c < c2 ? 1 : -1;
    }
    while (r !== r2) {
      if (r >= 3 && r < ROWS - 1 && c >= 1 && c < COLS - 1) GRID[r][c] = 3;
      r += r < r2 ? 1 : -1;
    }
    if (r >= 3 && r < ROWS - 1 && c >= 1 && c < COLS - 1) GRID[r][c] = 3;
  }

  MAIN_SHAFT_COL = 23 + Math.floor(rng() * 2);

  for (let c = 2; c < COLS - 2; c++) GRID[3][c] = 3;
  carveTunnel(MAIN_SHAFT_COL, 3, MAIN_SHAFT_COL, maxCy);

  CHAMBERS.push({
    id: 'entrance',
    kind: 'entrance',
    name: 'Entrada del Hormiguero',
    desc: 'Monticulo principal en la superficie rodeado de pasto, rocas y guardia.',
    decor: 'surface_mound',
    theme: 'surface_mound',
    cx: MAIN_SHAFT_COL,
    cy: 3,
    rx: 4.5,
    ry: 1.8,
    c1: MAIN_SHAFT_COL - 4,
    r1: 1,
    c2: MAIN_SHAFT_COL + 4,
    r2: 4,
    slots: [[MAIN_SHAFT_COL - 2, 3], [MAIN_SHAFT_COL + 2, 3], [MAIN_SHAFT_COL - 3, 3], [MAIN_SHAFT_COL + 3, 3]],
    nextSlot: 0
  });

  (chamberBlueprints || []).forEach(bp => {
    const base = ZONE_ANCHORS[bp.zone] || [12, 16];
    let cx = base[0];
    const cy = base[1];
    let rx = bp.rx;
    let ry = bp.ry;
    if (bp.kind === 'rest') {
      rx = Math.max(rx, 5.2);
      ry = Math.max(ry, 2.2);
    }

    if (Math.abs(cx - MAIN_SHAFT_COL) < Math.ceil(rx) + 2) {
      cx = cx < MAIN_SHAFT_COL
        ? Math.max(5, MAIN_SHAFT_COL - Math.ceil(rx) - 2)
        : Math.min(COLS - 6, MAIN_SHAFT_COL + Math.ceil(rx) + 2);
    }

    for (let r = Math.floor(cy - ry); r <= Math.ceil(cy + ry); r++) {
      for (let c = Math.floor(cx - rx); c <= Math.ceil(cx + rx); c++) {
        const nx = (c - cx) / rx;
        const ny = (r - cy) / ry;
        if (nx * nx + ny * ny <= 1.05 && r >= 7 && r < ROWS - 1 && c >= 1 && c < COLS - 1) {
          GRID[r][c] = 3;
        }
      }
    }

    carveTunnel(cx, cy, MAIN_SHAFT_COL, cy);

    const ch = {
      id: bp.id,
      kind: bp.kind,
      name: bp.name,
      desc: bp.desc,
      decor: bp.decor,
      theme: bp.theme || 'amber_store',
      cx,
      cy,
      rx,
      ry,
      c1: Math.max(1, Math.floor(cx - rx)),
      r1: Math.max(7, Math.floor(cy - ry)),
      c2: Math.min(COLS - 2, Math.ceil(cx + rx)),
      r2: Math.min(ROWS - 2, Math.ceil(cy + ry)),
      slots: [],
      nextSlot: 0
    };
    buildChamberSlots(ch);
    CHAMBERS.push(ch);
  });

  for (let i = 0; i < 150; i++) {
    const pxX = Math.floor(rng() * DS_W);
    const pyY = Math.floor(HORIZON_Y + 14 + rng() * (DS_H - HORIZON_Y - 22));
    SOIL_PEBBLES.push({
      x: pxX,
      y: pyY,
      w: 2 + Math.floor(rng() * 4),
      h: 2 + Math.floor(rng() * 2),
      tone: rng()
    });
  }

  for (let c = 2; c < COLS - 2; c += 3) {
    if (Math.abs(c - MAIN_SHAFT_COL) <= 2) continue;
    CEILING_ROOTS.push({
      wx: c * TILE + 6,
      wy: 5 * TILE,
      len: 10 + Math.floor(rng() * 18),
      glow: null,
      branch: rng() > 0.45,
      drip: false
    });
  }

  CHAMBERS.forEach(ch => {
    if (ch.kind === 'entrance') return;
    for (let k = -2; k <= 2; k += 2) {
      const hasDrop = ch.kind === 'cistern' || ch.kind === 'fungus';
      CEILING_ROOTS.push({
        wx: (ch.cx + k) * TILE + 8,
        wy: ch.r1 * TILE,
        len: 7 + Math.abs(k) * 2,
        glow: ch.kind === 'cistern' ? '#38bdf8' : (ch.kind === 'fungus' ? '#4ade80' : null),
        branch: k === 0,
        drip: hasDrop
      });
    }
  });

  for (let i = 0; i < 9; i++) {
    const pc = 3 + i * 5;
    const pr = 12 + ((i * 7) % Math.max(6, ROWS - 16));
    if (GRID[pr] && GRID[pr][pc] === 1) {
      CRYSTAL_CLUSTERS.push({
        wx: pc * TILE + 8,
        wy: pr * TILE + 12,
        palette: i % 2 === 0 ? ['#0369a1', '#38bdf8', '#bae6fd'] : ['#6b21a8', '#c084fc', '#f3e8ff'],
        size: 8 + (i % 3) * 2
      });
    }
  }

  for (let c = 2; c < COLS - 2; c += 2) {
    if (Math.abs(c - MAIN_SHAFT_COL) <= 4) continue;
    const kind = c % 6 === 0 ? 'tree' : (c % 4 === 0 ? 'pebble' : 'grass_flower');
    SURFACE_PROPS.push({
      wx: c * TILE + 8,
      wy: 4 * TILE,
      kind,
      variant: c % 3
    });
  }

  PHEROMONES = [];
  SPORES = [];
  for (let i = 0; i < 26; i++) {
    SPORES.push({ x: (4 + rng() * 40) * TILE, y: (8 + rng() * 18) * TILE, ph: rng() * 6.28 });
  }
  FIREFLIES = [];
  for (let i = 0; i < 16; i++) {
    FIREFLIES.push({
      x: (2 + rng() * 44) * TILE,
      y: (1.2 + rng() * 2.5) * TILE,
      phase: rng() * 6.28
    });
  }

  initModelAntsFromBlueprints(antBlueprints || [], readyProviders || new Set(), activeModelId || 'gemini-neon');
  terrainDirty = true;
  if (rowsChanged && cam.initialized) {
    resetCamera();
  }
}

function getChamberExact(kind) {
  return CHAMBERS.find(c => c.kind === kind) || null;
}

function getChamberWithFallback(kind, index = 0) {
  const list = CHAMBERS.filter(c => c.kind === kind);
  if (list.length > 0) return list[index % list.length];
  const fallbacks = {
    granary: ['royal', 'entrance'],
    cistern: ['royal', 'rest'],
    nexus: ['rest', 'royal'],
    library: ['granary', 'royal'],
    office: ['granary', 'rest'],
    workshop3d: ['fungus', 'rest'],
    audio: ['webaudio', 'rest'],
    media: ['granary', 'rest'],
    re_vault: ['granary', 'rest'],
    quantum_lab: ['webaudio', 'royal'],
    reflexion: ['royal', 'rest'],
    nursery: ['royal', 'rest'],
    waste: ['entrance', 'rest'],
    webaudio: ['fungus', 'royal'],
    fungus: ['royal'],
    rest: ['royal']
  };
  for (const fb of (fallbacks[kind] || ['royal'])) {
    const fbList = CHAMBERS.filter(c => c.kind === fb);
    if (fbList.length > 0) return fbList[0];
  }
  return CHAMBERS[0];
}

function isWalkable(c, r) {
  if (c < 1 || c >= COLS - 1 || r < 3 || r >= ROWS - 1) return false;
  return GRID[r] && GRID[r][c] === 3;
}

function snapToWalkable(c, r, fallbackChamber) {
  const cc = Math.max(1, Math.min(COLS - 2, Math.round(c)));
  const rr = Math.max(3, Math.min(ROWS - 2, Math.round(r)));
  if (isWalkable(cc, rr)) return [cc, rr];
  if (fallbackChamber && fallbackChamber.slots && fallbackChamber.slots.length > 0) {
    return fallbackChamber.slots[0];
  }
  return [MAIN_SHAFT_COL, 10];
}

function initModelAntsFromBlueprints(blueprints, readyProviders, activeModelId) {
  const prevById = {};
  ANTS.forEach(a => { prevById[a.id] = a; });

  CHAMBERS.forEach(ch => { ch.nextSlot = 0; });

  ALL_ANTS = blueprints.map(bp => {
    if (!antSpriteCache[bp.id]) {
      const c = document.createElement('canvas');
      c.width = 96;
      c.height = 96;
      const g = c.getContext('2d');
      g.imageSmoothingEnabled = false;
      antSpriteCache[bp.id] = { canvas: c, ctx: g, lastTick: -99 };
    }
    return bp;
  });

  const excavatedKinds = new Set(CHAMBERS.map(c => c.kind));
  const coreAlwaysIds = new Set(['queen', 'gate-guard', activeModelId]);
  if (excavatedKinds.has('granary')) coreAlwaysIds.add('ast-scout');
  if (excavatedKinds.has('nursery')) coreAlwaysIds.add('ollama-qwen');

  const visibleBlueprints = blueprints.filter(bp => {
    if (demoMode) return true;
    if (coreAlwaysIds.has(bp.id)) return true;
    if (!bp.activatable) {
      return excavatedKinds.has(bp.homeKind);
    }
    const prov = bp.provider || '';
    if (prov && readyProviders.has(prov)) return true;
    if (bp.homeKind === 'cistern' && excavatedKinds.has('cistern')) return true;
    return false;
  });

  ANTS = visibleBlueprints.map((bp, idx) => {
    const homeCh = getChamberWithFallback(bp.homeKind, idx % 2);
    const workCh = getChamberWithFallback(bp.workKind, idx % 2);
    const homeSlot = claimUniqueSlot(homeCh);
    const workSlot = workCh.slots && workCh.slots.length > 0
      ? workCh.slots[idx % workCh.slots.length]
      : [workCh.cx, workCh.cy];

    const prev = prevById[bp.id];
    let startX = homeSlot[0] * TILE;
    let startY = homeSlot[1] * TILE;
    if (prev) {
      const pc = Math.round(prev.x / TILE);
      const pr = Math.round(prev.y / TILE);
      if (isWalkable(pc, pr)) {
        startX = prev.x;
        startY = prev.y;
      }
    }

    return {
      ...bp,
      home: homeSlot,
      work: workSlot,
      homeChId: homeCh.id,
      x: startX,
      y: startY,
      facing: 1,
      path: [],
      state: 'SLEEP',
      desiredState: 'SLEEP',
      emotion: 'sleepy',
      bubble: '',
      ambientBubble: '',
      ambientTimer: 260 + idx * 140,
      carry: null
    };
  });
}

function findPath(sc, sr, gc, gr) {
  if (sc === gc && sr === gr) return [];
  if (!isWalkable(sc, sr) || !isWalkable(gc, gr)) return [];
  const startKey = sc + ',' + sr;
  const goalKey = gc + ',' + gr;
  const open = [{ c: sc, r: sr, g: 0, f: Math.abs(gc - sc) + Math.abs(gr - sr) }];
  const came = {};
  const gScore = { [startKey]: 0 };
  const dirs = [[1,0],[-1,0],[0,1],[0,-1]];

  while (open.length > 0) {
    open.sort((a, b) => a.f - b.f);
    const cur = open.shift();
    const cKey = cur.c + ',' + cur.r;
    if (cKey === goalKey) {
      const path = [];
      let k = goalKey;
      while (k && k !== startKey) {
        const [pc, pr] = k.split(',').map(Number);
        path.unshift({ c: pc, r: pr });
        k = came[k];
      }
      return path;
    }
    for (const [dc, dr] of dirs) {
      const nc = cur.c + dc;
      const nr = cur.r + dr;
      if (!isWalkable(nc, nr)) continue;
      const nKey = nc + ',' + nr;
      const ng = cur.g + 1;
      if (gScore[nKey] === undefined || ng < gScore[nKey]) {
        gScore[nKey] = ng;
        came[nKey] = cKey;
        open.push({ c: nc, r: nr, g: ng, f: ng + Math.abs(gc - nc) + Math.abs(gr - nr) });
      }
    }
  }
  return [];
}

function sendAntTo(ant, c, r, nextState, emotion, bubble, carry, targetCh) {
  const safe = snapToWalkable(c, r, targetCh || getChamberWithFallback(ant.homeKind));
  const curC = Math.round(ant.x / TILE);
  const curR = Math.round(ant.y / TILE);
  if (!isWalkable(curC, curR)) {
    ant.x = safe[0] * TILE;
    ant.y = safe[1] * TILE;
    ant.path = [];
  } else if (curC !== safe[0] || curR !== safe[1]) {
    const p = findPath(curC, curR, safe[0], safe[1]);
    if (p.length > 0) {
      ant.path = p;
    } else {
      ant.x = safe[0] * TILE;
      ant.y = safe[1] * TILE;
      ant.path = [];
    }
  }
  ant.desiredState = nextState;
  ant.emotion = emotion;
  ant.bubble = bubble;
  ant.carry = carry;
}

const WORK_FX = [];

function assignWorkCircuit(ant, waypoints, stateName, emotion, bubble, carry) {
  const cleanWps = (waypoints || []).filter(Boolean);
  ant.workCircuit = cleanWps;
  ant.workCarry = carry;
  ant.workEmotion = emotion;
  ant.workBaseState = stateName;
  ant.bubble = bubble;
  if (ant.state === 'SLEEP' || ant.desiredState === 'SLEEP' || (!ant.path.length && (!ant.workWait || ant.workWait <= 0))) {
    ant.workIdx = ant.workIdx || 0;
    const wp = cleanWps[ant.workIdx % Math.max(1, cleanWps.length)];
    if (wp) {
      sendAntTo(ant, wp.c, wp.r, stateName, emotion, bubble, carry, wp.ch);
      ant.workWait = 90 + Math.floor(Math.random() * 60);
    }
  } else {
    ant.desiredState = stateName;
    ant.emotion = emotion;
    ant.carry = carry;
  }
}

function sendAntToSleep(ant, homeCh) {
  ant.workCircuit = [];
  ant.workWait = 0;
  ant.ambientBubble = '';
  sendAntTo(ant, ant.home[0], ant.home[1], 'SLEEP', 'sleepy', '', null, homeCh);
}

function syncColonyBehavior(data) {
  latestState = data;
  const activeBlueprints = demoMode ? (data.all_blueprints || data.active_blueprints) : data.active_blueprints;
  const readyProvs = new Set((data.roster || []).filter(r => r.state === 'ready').map(r => r.name));
  const activeModel = demoMode
    ? ['gemini-neon', 'gemini-flash', 'gemini-carbon', 'claude-sonnet', 'ollama-qwen'][demoStep % 5]
    : (data.active_model || 'gemini-neon');

  const sig = `${data.seed}_${demoMode ? 'DEMO' : 'REAL'}_${activeModel}_${Array.from(readyProvs).sort().join(',')}_${(activeBlueprints || []).map(b => b.id).join(',')}`;
  if (sig !== currentSignature) {
    currentSignature = sig;
    generateProceduralAnthill(data.seed, activeBlueprints, data.ant_blueprints, readyProvs, activeModel);
  }

  let stage = data.stage || 'IDLE';
  if (demoMode) {
    const cycle = ['AST', 'RESEARCH', 'OFFICE', 'MODEL3D', 'AUDIO', 'MEDIA', 'RE', 'SCIENCE', 'REFLECT', 'PLAN', 'PATCH', 'GATE', 'PASS'];
    stage = cycle[demoStep % cycle.length];
  }

  const isColonyActive = demoMode || (stage !== 'IDLE' && stage !== 'PASS');
  const elapsedTxt = data.stage_elapsed_sec > 0 ? ` (${data.stage_elapsed_sec}s)` : '';
  document.getElementById('ws-badge').textContent = 'proyecto: ' + data.workspace;
  document.getElementById('ch-badge').textContent = 'camaras: ' + CHAMBERS.length;
  document.getElementById('tok-badge').textContent = '~' + data.tokens_saved.toLocaleString() + ' tok ahorrados';
  document.getElementById('stage-badge').textContent = !isColonyActive
    ? 'DESCANSO (Zzz) | 0 TOK'
    : ((demoMode ? 'DEMO: ' : 'ACTIVO: ') + stage + elapsedTxt + ' | ' + activeModel.toUpperCase());

  const royal = getChamberWithFallback('royal');
  const granary = getChamberWithFallback('granary');
  const fungus = getChamberWithFallback('fungus');
  const nursery = getChamberWithFallback('nursery');
  const waste = getChamberWithFallback('waste');
  const ent = getChamberWithFallback('entrance');
  const library = getChamberWithFallback('library');
  const office = getChamberWithFallback('office');
  const workshop3d = getChamberWithFallback('workshop3d');
  const audioCh = getChamberWithFallback('audio');
  const mediaCh = getChamberWithFallback('media');
  const reCh = getChamberWithFallback('re_vault');
  const sciCh = getChamberWithFallback('quantum_lab');
  const refCh = getChamberWithFallback('reflexion');

  const taskTag = data.active_task ? data.active_task.title.slice(0, 20) : '';

  ANTS.forEach(ant => {
    const homeCh = getChamberWithFallback(ant.homeKind);

    if (!isColonyActive) {
      sendAntToSleep(ant, homeCh);
      return;
    }

    if (ant.id === 'queen') {
      const qMsg = stage === 'PLAN' ? 'Planificando fases' : (stage === 'CHAT' ? 'Respondiendo orden' : ('Dirigiendo ' + activeModel));
      assignWorkCircuit(
        ant,
        [
          { c: royal.cx - 1, r: royal.cy, ch: royal },
          { c: royal.cx + 1, r: royal.cy, ch: royal },
          { c: royal.cx, r: royal.cy + 1, ch: royal }
        ],
        'ROYAL', 'happy', qMsg, 'egg_cluster'
      );
      return;
    }

    if (ant.id === 'ast-scout') {
      assignWorkCircuit(
        ant,
        [
          { c: granary.cx, r: granary.cy, ch: granary },
          { c: ent.cx + 1, r: 3, ch: ent },
          { c: royal.cx - 1, r: royal.cy, ch: royal }
        ],
        'FORAGE', 'focused', stage === 'AST' ? 'Escaneando AST...' : 'Llevando mapa AST', 'leaf'
      );
      return;
    }

    const specialistMap = {
      'research-scholar': ['RESEARCH', library, 'Buscando papers...'],
      'office-analyst': ['OFFICE', office, 'Procesando Office...'],
      'sculptor-3d': ['MODEL3D', workshop3d, 'Horneando 3D/PBR...'],
      'audio-foley': ['AUDIO', audioCh, 'Sintetizando audio...'],
      'media-forensic': ['MEDIA', mediaCh, 'Analisis forense...'],
      're-hacker': ['RE', reCh, 'Auditando binario...'],
      'science-quantum': ['SCIENCE', sciCh, 'Simulando qubits...'],
      'reflexion-oracle': ['REFLECT', refCh, 'Consolidando reglas...']
    };
    if (specialistMap[ant.id]) {
      const [trig, chRef, msg] = specialistMap[ant.id];
      if (stage === trig) {
        assignWorkCircuit(
          ant,
          [
            { c: chRef.cx - 1, r: chRef.cy, ch: chRef },
            { c: chRef.cx + 1, r: chRef.cy, ch: chRef },
            { c: royal.cx, r: royal.cy, ch: royal }
          ],
          trig, 'focused', msg, 'seed'
        );
      } else {
        sendAntToSleep(ant, chRef);
      }
      return;
    }

    if (ant.id === 'gate-guard') {
      if (stage === 'GATE') {
        assignWorkCircuit(
          ant,
          [
            { c: waste.cx, r: waste.cy, ch: waste },
            { c: fungus.cx, r: fungus.cy, ch: fungus }
          ],
          'DISPOSAL', 'alert', 'Corrigiendo Gate!', 'bug'
        );
      } else {
        assignWorkCircuit(
          ant,
          [
            { c: ent.cx - 1, r: 3, ch: ent },
            { c: waste.cx, r: waste.cy, ch: waste },
            { c: royal.cx + 1, r: royal.cy, ch: royal }
          ],
          'GUARD', 'focused', 'Vigilancia Canary', 'shield'
        );
      }
      return;
    }

    if (ant.id === activeModel) {
      const lbl = taskTag ? ('Forjando: ' + taskTag) : ('Trabajando' + elapsedTxt);
      assignWorkCircuit(
        ant,
        [
          { c: fungus.cx - 1, r: fungus.cy, ch: fungus },
          { c: granary.cx, r: granary.cy, ch: granary },
          { c: fungus.cx + 1, r: fungus.cy, ch: fungus },
          { c: royal.cx, r: royal.cy, ch: royal }
        ],
        stage === 'GATE' ? 'DISPOSAL' : 'CULTIVATE',
        stage === 'GATE' ? 'alert' : 'focused',
        lbl,
        'fungus'
      );
      return;
    }

    if (ant.id === 'ollama-qwen' || ant.id === 'gemini-flash') {
      assignWorkCircuit(
        ant,
        [
          { c: granary.cx, r: granary.cy, ch: granary },
          { c: nursery.cx, r: nursery.cy, ch: nursery },
          { c: fungus.cx, r: fungus.cy, ch: fungus }
        ],
        'NURSE', 'happy', ant.id === 'ollama-qwen' ? 'Apoyo local 0 tok' : 'Transportando datos', 'seed'
      );
      return;
    }

    sendAntToSleep(ant, homeCh);
  });

  renderSidebar(data, activeModel);
  if (activeTab === 'dex') renderMyrmedexUI();
  if (activeTab === 'tech') renderTechDashboard(data);
}

const TYPE_COLORS = {
  REINA: '#facc15', AMBAR: '#f97316', PLASMA: '#e879f9', CIBER: '#38bdf8',
  RAYO: '#fde047', VELOZ: '#fb923c', ACERO: '#94a3b8', ROCA: '#d97706',
  HIELO: '#7dd3fc', ETER: '#e2e8f0', PSIQUICO: '#f43f5e', REAL: '#fbbf24',
  FUEGO: '#fb7185', ARTE: '#fda4af', PLANTA: '#4ade80', LOCAL: '#39ff14',
  ELECTRICO: '#60a5fa', CODIGO: '#38bdf8', FANTASMA: '#c084fc', DATOS: '#a78bfa',
  LUCHA: '#ef4444', ESCUDO: '#eab308', ABISAL: '#2563eb', RAZON: '#60a5fa',
  SOLAR: '#f59e0b', PRISMA: '#14b8a6', ROTA: '#f472b6', FOTON: '#a78bfa',
  CRISTAL: '#e2e8f0', SABIO: '#a78bfa', CIENCIA: '#38bdf8', OFIMATICA: '#10b981',
  MALLA: '#38bdf8', SONIDO: '#0ea5e9', ONDA: '#39ff14', OPTICA: '#ec4899',
  FORENSE: '#f472b6', BINARIO: '#16a34a', HEX: '#39ff14', CUANTICO: '#06b6d4',
  FISICA: '#c084fc', REFLEX: '#fbbf24', META: '#f8fafc'
};

function renderSidebar(data, activeModel) {
  document.getElementById('roster-title').textContent = `Hormigas en Colonia (${ANTS.length}/${ALL_ANTS.length})`;
  const listEl = document.getElementById('roster-list');
  listEl.innerHTML = '';
  ANTS.forEach(ant => {
    const div = document.createElement('div');
    const isLead = ant.id === activeModel;
    div.className = 'ant-chip' + (ant.id === selectedId ? ' selected' : '');
    div.onclick = () => { selectedId = ant.id; renderSidebar(data, activeModel); };
    const badge = isLead ? 'ACTIVA' : ant.state;
    div.innerHTML = `<span><span class="dot" style="background:${ant.body}"></span>#${ant.dexNum} ${ant.name}</span><span style="color:${isLead ? 'var(--neon)' : 'var(--cyan)'}">${badge}</span>`;
    listEl.appendChild(div);
  });

  const selAnt = ANTS.find(a => a.id === selectedId) || ALL_ANTS.find(a => a.id === selectedId);
  const selChamber = CHAMBERS.find(ch => ch.id === selectedId);
  const insp = document.getElementById('inspector-body');

  if (selAnt) {
    const canActivate = Boolean(selAnt.activatable);
    const btnActivate = canActivate
      ? `<button class="ctrl" onclick="activateModel('${selAnt.id}')">Activar Lider</button>`
      : '';
    insp.innerHTML = `
      <div style="color:${selAnt.body}; font-weight:bold; margin-bottom:3px;">#${selAnt.dexNum} ${selAnt.name} (${selAnt.species})</div>
      <div>Tipos: <span style="color:var(--neon)">${(selAnt.types || []).join(' / ')}</span></div>
      <div>Criterio Auto: <span style="color:var(--cyan)">${data.auto_route_reason || 'Balanceado'}</span></div>
      <div>Estado: <span style="color:var(--amber)">${selAnt.state || 'RESERVA'} · ${selAnt.bubble || selAnt.ambientBubble || 'En reposo'}</span></div>
      <div style="margin-top:6px; display:flex; gap:6px;">
        <button class="ctrl active" onclick="openInMyrmedex('${selAnt.id}')">Ver en Myrmedex 96x96</button>
        ${btnActivate}
      </div>
    `;
  } else if (selChamber) {
    insp.innerHTML = `
      <div style="color:var(--amber); font-weight:bold; margin-bottom:3px;">${selChamber.name}</div>
      <div>${selChamber.desc}</div>
      <div style="margin-top:4px;">Camaras activas del proyecto: <span style="color:var(--neon)">${CHAMBERS.length}</span> · Ranuras: ${(selChamber.slots || []).length}</div>
    `;
  }

  const feedEl = document.getElementById('event-feed');
  feedEl.innerHTML = (data.events || []).slice().reverse().map(ev =>
    `<div class="feed-item"><strong>[${ev.kind}]</strong> ${ev.message}</div>`
  ).join('');
}

function renderMyrmedexUI() {
  const listPanel = document.getElementById('dex-list');
  listPanel.innerHTML = `<div style="color:var(--neon); font-size:11px; font-weight:bold; margin-bottom:4px;">INDICE FORMICARIUM (${String(ALL_ANTS.length).padStart(3, '0')})</div>`;
  ALL_ANTS.forEach(ant => {
    const btn = document.createElement('button');
    btn.className = 'dex-entry-btn' + (ant.id === dexSelectedId ? ' selected' : '');
    btn.onclick = () => {
      dexSelectedId = ant.id;
      dexActionTimer = 45;
      renderMyrmedexUI();
    };
    btn.innerHTML = `
      <span><span class="dot" style="background:${ant.body}"></span><strong>#${ant.dexNum}</strong> ${ant.name}</span>
      <span style="font-size:10px; opacity:0.8;">96px</span>
    `;
    listPanel.appendChild(btn);
  });

  const ant = ALL_ANTS.find(a => a.id === dexSelectedId) || ALL_ANTS[0];
  if (!ant) return;

  document.getElementById('dex-header-num').textContent = `#${ant.dexNum} · ${ant.name.toUpperCase()}`;

  const canActivate = Boolean(ant.activatable);
  const isCurrentLead = latestState && latestState.active_model === ant.id;
  const actionBtn = canActivate
    ? `<button class="ctrl ${isCurrentLead ? 'sim-on' : 'active'}" onclick="activateModel('${ant.id}')">${isCurrentLead ? 'Modelo Lider Activo' : 'Asignar Modelo Lider'}</button>`
    : `<span class="badge green">Casta Autonoma 0-Tokens</span>`;

  const stats = ant.stats || { VEL: 80, PRE: 80, CTX: 80, EFI: 80, AUT: 80 };
  const statColors = { VEL: '#facc15', PRE: '#38bdf8', CTX: '#c084fc', EFI: '#39ff14', AUT: '#fb7185' };
  const statsHtml = Object.entries(stats).map(([k, val]) => `
    <div class="stat-row">
      <strong style="color:var(--muted);">${k}</strong>
      <span style="color:${statColors[k]}; font-weight:bold;">${val}</span>
      <div class="stat-track">
        <div class="stat-fill" style="width:${val}%; background:${statColors[k]};"></div>
      </div>
    </div>
  `).join('');

  const typePills = (ant.types || []).map(t => {
    const col = TYPE_COLORS[t] || '#39ff14';
    return `<span class="type-pill" style="color:${col}; background:rgba(15,18,26,0.9);">${t}</span>`;
  }).join('');

  const habitats = [
    { k: 'entrance', label: 'ENTRADA' }, { k: 'granary', label: 'GRANERO AST' },
    { k: 'cistern', label: 'CISTERNA' }, { k: 'nexus', label: 'NEXO API' },
    { k: 'fungus', label: 'HONGOS' }, { k: 'royal', label: 'CAMARA REAL' },
    { k: 'library', label: 'BIBLIOTECA' }, { k: 'office', label: 'OFIMATICA' },
    { k: 'nursery', label: 'SALA CRIA' }, { k: 'rest', label: 'DESCANSO' },
    { k: 'workshop3d', label: 'TALLER 3D' }, { k: 'audio', label: 'AUDIO' },
    { k: 'media', label: 'FORENSE' }, { k: 're_vault', label: 'BOVEDA RE' },
    { k: 'quantum_lab', label: 'CUANTICO' }, { k: 'reflexion', label: 'REFLEXION' }
  ];
  const habHtml = habitats.map(h => {
    const active = ant.homeKind === h.k || ant.workKind === h.k;
    return `<div class="hab-cell ${active ? 'active-hab' : ''}">${h.label}</div>`;
  }).join('');

  document.getElementById('dex-detail').innerHTML = `
    <div class="ds-screen-header">
      <span>PANTALLA INFERIOR · ANALISIS DE CASTA</span>
      <span>ID: ${ant.id.toUpperCase()}</span>
    </div>
    <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:8px;">
      <div>
        <div style="font-size:15px; font-weight:bold; color:${ant.body};">#${ant.dexNum} ${ant.name}</div>
        <div style="font-size:11px; color:var(--muted); margin-top:2px;">${ant.species} · Anatomia Organica 96x96 DS</div>
      </div>
      <div>${actionBtn}</div>
    </div>
    <div>${typePills}</div>
    <div style="background:#0a0d12; border:1px solid #27303f; border-radius:4px; padding:8px; font-size:11px; line-height:1.45;">
      ${ant.dexEntry}
    </div>
    <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
      <div style="background:#0d1017; border:1px solid #262e3d; border-radius:4px; padding:7px;">
        <div style="font-size:10px; color:var(--muted);">HABILIDAD PASIVA</div>
        <div style="font-size:11px; color:var(--neon); font-weight:bold; margin-top:2px;">${ant.ability}</div>
      </div>
      <div style="background:#0d1017; border:1px solid #262e3d; border-radius:4px; padding:7px;">
        <div style="font-size:10px; color:var(--muted);">MOVIMIENTO ESPECIAL</div>
        <div style="font-size:11px; color:var(--amber); font-weight:bold; margin-top:2px;">${ant.signatureMove}</div>
      </div>
    </div>
    <div>
      <div style="font-size:10px; color:var(--neon); font-weight:bold; margin-bottom:4px;">HABITAT EN EL HORMIGUERO</div>
      <div class="habitat-grid">${habHtml}</div>
    </div>
    <div>
      <div style="font-size:10px; color:var(--neon); font-weight:bold; margin-bottom:5px;">PARAMETROS DE RENDIMIENTO</div>
      ${statsHtml}
    </div>
  `;
}

function renderTechDashboard(data) {
  const stage = data.stage || 'IDLE';
  const activeModel = data.active_model || 'gemini-neon';
  const isBusy = data.daemon_alive || ['AST', 'WAVE', 'ROUTE', 'PATCH', 'CHAT', 'PLAN', 'GATE', 'RESEARCH', 'OFFICE', 'MODEL3D', 'AUDIO', 'MEDIA', 'RE', 'SCIENCE', 'REFLECT'].includes(stage);
  const banner = document.getElementById('tech-live-banner');
  banner.classList.toggle('working', isBusy);

  const elapsed = data.stage_elapsed_sec || 0;
  document.getElementById('tech-live-header').textContent = isBusy
    ? `FORRAJEO ACTIVO EN VIVO · FASE ${stage} (${elapsed}s)`
    : `EN GUARDIA · COLONIA SINCRONIZADA (0 TOKENS)`;
  document.getElementById('tech-live-action').textContent = data.live_action_summary || 'Colonia lista.';

  const tInfo = data.active_task;
  document.getElementById('tech-live-task').innerHTML = `
    <div><strong>Tarea activa:</strong> <span style="color:var(--amber)">${tInfo ? ('#' + tInfo.id + ' ' + tInfo.title) : 'Ninguna en curso'}</span></div>
    <div><strong>Modelo elegido:</strong> <span style="color:var(--cyan)">${activeModel}</span> (${data.routing_mode || 'auto'})</div>
    <div><strong>Criterio:</strong> <span style="color:var(--neon)">${data.auto_route_reason || 'Balanceado'}</span></div>
  `;

  const astSummary = data.ast_summary || { total_files: 0, total_symbols: 0, languages: [] };
  const gitInfo = data.git_info || { branch: 'sin-git', dirty: [], commits: [], diff_stat: '' };
  const budget = data.context_budget || { map_kb: 0, map_tokens: 0, prompt_tokens: 0, prompt_preview: '' };
  const envInfo = data.toolchain || [];
  const envReady = envInfo.filter(x => x.ok).length;
  const cacheStats = data.cache_stats || {};
  const totalArtifacts = Object.values(cacheStats).reduce((acc, v) => acc + (Number(v) || 0), 0);
  const waves = data.waves || [];
  const passWaves = waves.filter(w => w.status === 'PASS').length;
  const passRate = waves.length ? Math.round((passWaves / waves.length) * 100) : 100;
  const rules = data.active_rules || [];

  document.getElementById('tech-kpis').innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Ahorro Acumulado</div>
      <div class="kpi-val" style="color:var(--neon)">~${(data.tokens_saved || 0).toLocaleString()}</div>
      <div class="kpi-sub">Prompt actual: ~${(budget.prompt_tokens || 0).toLocaleString()} tok</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Mapa AST Local</div>
      <div class="kpi-val">${astSummary.total_files} arch</div>
      <div class="kpi-sub">${astSummary.total_symbols} simbolos · ${budget.map_kb} KB</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Boveda Git (${gitInfo.branch})</div>
      <div class="kpi-val" style="color:var(--amber)">${(gitInfo.dirty || []).length} mod</div>
      <div class="kpi-sub">${gitInfo.diff_stat || 'Arbol limpio'}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Salud Forrajeos</div>
      <div class="kpi-val" style="color:${passRate >= 70 ? 'var(--neon)' : 'var(--coral)'}">${passRate}% OK</div>
      <div class="kpi-sub">${waves.length} recientes · Daemon ${data.daemon_alive ? 'ON' : 'Idle'}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Reglas & Gate</div>
      <div class="kpi-val" style="color:${(data.findings || []).length ? 'var(--coral)' : 'var(--neon)'}">${rules.length} reglas</div>
      <div class="kpi-sub">${(data.findings || []).length} bloqueos activos</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Skills & Entorno</div>
      <div class="kpi-val">${envReady}/${envInfo.length} CLI</div>
      <div class="kpi-sub">${totalArtifacts} artefactos en .agent_cache</div>
    </div>
  `;

  const tools = data.tool_metrics || {};
  const astCount = (tools.AST_SCAN && tools.AST_SCAN.count) || 0;
  const patCount = (tools.PATCH_EDIT && tools.PATCH_EDIT.count) || 0;
  const gatCount = (tools.STRICT_GATE && tools.STRICT_GATE.count) || 0;
  const gitCount = (tools.GIT_SYNC && tools.GIT_SYNC.count) || 0;

  const nodes = [
    {
      title: '1. EXPLORACION AST',
      meta: `${astSummary.total_files} archivos (${astSummary.total_symbols} sim)`,
      sub: `0 tokens · ${astCount} escaneos`,
      cls: (stage === 'AST' || stage === 'WAVE') ? 'active-node' : 'pass-node'
    },
    {
      title: '2. REINA & FORRAJEO',
      meta: data.daemon_alive ? `Daemon PID ${data.daemon_pid}` : 'En guardia (Idle)',
      sub: `Modo: ${data.routing_mode || 'auto'}`,
      cls: (stage === 'PLAN' || stage === 'CHAT') ? 'active-node' : ''
    },
    {
      title: '3. AUTO-MODELO',
      meta: activeModel.toUpperCase(),
      sub: `${data.auto_route_reason || 'Balanceado'}`,
      cls: (stage === 'ROUTE' || stage === 'PATCH') ? 'active-node' : ''
    },
    {
      title: '4. FORJA DE PARCHE',
      meta: `${patCount} parches aplicados`,
      sub: 'SEARCH / REPLACE diff',
      cls: stage === 'PATCH' ? 'active-node' : ''
    },
    {
      title: '5. ADUANA GATE',
      meta: `${(data.findings || []).length} bloqueos activos`,
      sub: `${gatCount} auditorias (0 tok)`,
      cls: stage === 'GATE' ? 'warn-node' : ((data.findings || []).length === 0 ? 'pass-node' : 'warn-node')
    },
    {
      title: '6. BOVEDA GIT',
      meta: `${(gitInfo.dirty || []).length} cambios locales`,
      sub: `${gitCount} commits · rama ${gitInfo.branch}`,
      cls: stage === 'PASS' ? 'pass-node' : ''
    }
  ];

  document.getElementById('tech-pipeline').innerHTML = nodes.map(n => `
    <div class="pipe-node ${n.cls}">
      <div class="pipe-title">${n.title}</div>
      <div class="pipe-meta">${n.meta}</div>
      <div class="pipe-sub">${n.sub}</div>
    </div>
  `).join('');

  const astFiles = data.ast_files || [];
  const filterVal = (document.getElementById('ast-filter')?.value || '').trim().toLowerCase();
  const filteredAst = filterVal ? astFiles.filter(f => f.file.toLowerCase().includes(filterVal)) : astFiles;
  document.getElementById('tech-ast-count').textContent = `${astSummary.total_files} modulos · ${astSummary.total_symbols} sim`;
  document.getElementById('tech-meta').innerHTML = `
    <div class="kv-row"><span>Workspace</span><span>${data.workspace} (${data.stack})</span></div>
    <div class="kv-row"><span>Ruta</span><span>${data.path || ''}</span></div>
  `;
  document.getElementById('tech-langs').innerHTML = (astSummary.languages || []).map(l =>
    `<span class="mini-pill">${l.ext}: ${l.count}</span>`
  ).join('');

  const dirtySet = new Set((gitInfo.dirty || []).map(x => x.slice(3).trim()));
  document.getElementById('tech-files').innerHTML = filteredAst.length
    ? filteredAst.map(f => {
        const isMod = dirtySet.has(f.file);
        return `<div class="file-item"><span style="overflow:hidden;text-overflow:ellipsis;">${f.file}</span><span style="color:${isMod ? 'var(--amber)' : 'var(--cyan)'};white-space:nowrap;">${isMod ? '[MOD] ' : ''}${f.symbols} sim</span></div>`;
      }).join('')
    : '<div style="color:var(--muted); font-size:11px;">Sin modulos que coincidan con el filtro.</div>';

  document.getElementById('tech-git-branch').textContent = `${gitInfo.branch} · ${(gitInfo.dirty || []).length} cambios`;
  document.getElementById('tech-git-meta').innerHTML = `
    <div class="kv-row"><span>Rama activa</span><span style="color:var(--neon)">${gitInfo.branch}</span></div>
    <div class="kv-row"><span>Resumen diff</span><span>${gitInfo.diff_stat || 'Sin cambios sin commit'}</span></div>
  `;
  document.getElementById('tech-git-files').innerHTML = (gitInfo.dirty || []).length
    ? (gitInfo.dirty || []).map(line => {
        const st = line.slice(0, 2).trim() || 'M';
        const fp = line.slice(3).trim();
        const cls = st.includes('?') || st.includes('A') ? 'add' : (st.includes('D') ? 'del' : '');
        return `<div class="file-item"><span><span class="git-tag ${cls}">${st}</span>${fp}</span></div>`;
      }).join('')
    : '<div style="color:var(--neon); font-size:11px;">Working tree completamente limpio.</div>';
  document.getElementById('tech-git-commits').innerHTML = (gitInfo.commits || []).length
    ? (gitInfo.commits || []).map(c => `<div class="feed-item"><strong>${c.hash}</strong> ${c.msg} <span style="opacity:0.65">(${c.ago})</span></div>`).join('')
    : '<div style="color:var(--muted); font-size:11px;">Sin historial Git.</div>';

  document.getElementById('tech-active-model').textContent = activeModel;
  const roster = data.roster || [];
  document.getElementById('tech-providers').innerHTML = roster.map(r => {
    const col = r.state === 'ready' ? 'var(--neon)' : (r.state === 'cooldown' ? 'var(--amber)' : 'var(--muted)');
    return `<div class="kv-row"><span>${r.name.toUpperCase()} <em style="color:${col}">(${r.state})</em></span><span>OK:${r.success_count || 0} · Fail:${r.fail_count || 0}</span></div>`;
  }).join('');

  const tasks = data.tasks || [];
  document.getElementById('tech-queue-count').textContent = `${tasks.length} tareas`;
  document.getElementById('tech-tasks').innerHTML = tasks.length
    ? tasks.map(t => {
        const isNoise = Boolean(t.is_noise);
        const cancelBtn = t.status !== 'done'
          ? `<button class="btn-xs" onclick="cancelTask(${t.id})" title="Eliminar tarea">x</button>`
          : '';
        return `<div class="file-item"><span>#${t.id} ${t.title}${isNoise ? ' <em style="color:var(--coral)">[ruido]</em>' : ''}</span><span style="display:flex;align-items:center;gap:5px;"><span style="color:${t.status === 'done' ? 'var(--neon)' : 'var(--amber)'}">${t.status}</span>${cancelBtn}</span></div>`;
      }).join('')
    : '<div style="color:var(--muted); font-size:11px;">Sin tareas en cola.</div>';

  document.getElementById('tech-env-ratio').textContent = `${envReady}/${envInfo.length} listos`;
  document.getElementById('tech-toolchain').innerHTML = envInfo.map(t =>
    `<span class="mini-pill ${t.ok ? 'ok' : 'miss'}">${t.ok ? '●' : '○'} ${t.name}</span>`
  ).join('');
  document.getElementById('tech-cache-stats').innerHTML = Object.entries(cacheStats).map(([k, v]) =>
    `<div class="kv-row"><span>.agent_cache/${k}</span><span style="color:${v > 0 ? 'var(--neon)' : 'var(--muted)'}">${v} archivos</span></div>`
  ).join('');
  const metricRows = Object.entries(tools);
  document.getElementById('tech-tool-metrics').innerHTML = metricRows.length
    ? metricRows.map(([k, info]) => `<div class="kv-row"><span>${k}</span><span>${info.count || 0} usos</span></div>`).join('')
    : '<div style="color:var(--muted); font-size:11px;">Aun sin telemetria de herramientas.</div>';

  document.getElementById('tech-rules-count').textContent = `${rules.length} activas`;
  document.getElementById('tech-budget-meta').innerHTML = `
    <div class="kv-row"><span>CONTEXT_MAP.md</span><span>${budget.map_kb} KB (~${(budget.map_tokens || 0).toLocaleString()} tok)</span></div>
    <div class="kv-row"><span>active_prompt.txt</span><span>~${(budget.prompt_tokens || 0).toLocaleString()} tok</span></div>
  `;
  document.getElementById('tech-rules-list').innerHTML = rules.map(r =>
    `<div class="rule-item ${r.scope === 'reflexion' ? 'learned' : (r.scope === 'project' ? 'project' : '')}"><strong>[${r.id}]</strong> ${r.description}</div>`
  ).join('');
  document.getElementById('tech-prompt-preview').textContent = budget.prompt_preview || 'Sin prompt en runtime/active_prompt.txt.';

  const findings = data.findings || [];
  document.getElementById('tech-gate-badge').textContent = `${findings.length} hallazgos`;
  document.getElementById('tech-findings').innerHTML = findings.length
    ? findings.map(f => `<div class="wave-row fail"><strong>[${f.rule}]</strong> ${f.detail}</div>`).join('')
    : '<div style="color:var(--neon); font-size:11px; margin-bottom:4px;">Sin bloqueos abiertos en Strict Gate.</div>';

  const evList = data.events || [];
  document.getElementById('tech-live-events').innerHTML = evList.slice().reverse().slice(0, 8).map(e => `
    <div class="feed-item"><strong>[${e.kind}]</strong> ${e.message}</div>
  `).join('');

  document.getElementById('tech-waves').innerHTML = waves.length
    ? waves.map(w => `
        <div class="wave-row ${w.status === 'PASS' ? 'pass' : 'fail'}">
          <div><strong>Forrajeo #${w.id}</strong> · ${w.status} · ${w.agent_used} (${w.duration_sec}s)</div>
          <div style="color:var(--muted); margin-top:2px;">~${(w.tokens_saved || 0).toLocaleString()} tok ahorrados</div>
        </div>
      `).join('')
    : '<div style="color:var(--muted); font-size:11px;">Sin forrajeos ejecutados aun.</div>';
}

async function cancelTask(taskId) {
  await fetch('/api/task?action=delete&id=' + encodeURIComponent(taskId));
  pollState();
}

async function cleanNoiseTasks() {
  await fetch('/api/task?action=clean_noise');
  pollState();
}

async function runDeltaNow() {
  await fetch('/api/delta');
  pollState();
}

async function runVerifyNow() {
  await fetch('/api/verify');
  pollState();
}
async function activateModel(modelId) {
  await fetch('/api/model?set=' + encodeURIComponent(modelId));
  pollState();
}

function drawDexViewport(tick) {
  if (dexActionTimer > 0) dexActionTimer--;
  const ant = ALL_ANTS.find(a => a.id === dexSelectedId) || ALL_ANTS[0];
  if (!ant) return;

  const sp = antSpriteCache[ant.id];
  if (sp && (tick % 3 === 0 || dexActionTimer > 0)) {
    renderOrganicAnt96(sp.ctx, { ...ant, path: [], state: 'IDLE', emotion: 'focused' }, tick, true, dexActionTimer);
  }

  const biomes = [
    { top: '#111624', mid: '#1c2438', floor: '#28324d', grid: '#39ff14' },
    { top: '#092418', mid: '#0f3826', floor: '#184e36', grid: '#4ade80' },
    { top: '#2b160c', mid: '#452414', floor: '#5c311c', grid: '#f59e0b' },
    { top: '#181026', mid: '#26183b', floor: '#382254', grid: '#c084fc' }
  ];
  const bm = biomes[dexBiomeIdx % biomes.length];

  dexCtx.fillStyle = bm.top;
  dexCtx.fillRect(0, 0, 96, 48);
  dexCtx.fillStyle = bm.mid;
  dexCtx.fillRect(0, 48, 96, 20);
  dexCtx.fillStyle = bm.floor;
  dexCtx.fillRect(0, 68, 96, 28);

  dexCtx.fillStyle = bm.grid;
  for (let gx = 0; gx < 96; gx += 12) {
    dexCtx.fillRect(gx, 68, 1, 28);
  }
  dexCtx.fillRect(0, 76, 96, 1);
  dexCtx.fillRect(0, 86, 96, 1);

  if (sp) dexCtx.drawImage(sp.canvas, 0, 0);
}

function bakeStaticTerrainDS() {
  const hour = getSolarHour();
  const phase = getEffectiveTimePhase();
  const pal = computeSkyPalette(hour);
  lastBakedPhase = phase;

  tCtx.clearRect(0, 0, DS_W, DS_H);

  tCtx.fillStyle = pal.top;
  tCtx.fillRect(0, 0, DS_W, 28);
  tCtx.fillStyle = pal.mid;
  tCtx.fillRect(0, 28, DS_W, 24);
  tCtx.fillStyle = pal.bot;
  tCtx.fillRect(0, 52, DS_W, HORIZON_Y - 52);

  for (let x = 0; x < DS_W; x += 4) {
    tCtx.fillStyle = pal.mid;
    tCtx.fillRect(x, 26, 2, 2);
    tCtx.fillStyle = pal.bot;
    tCtx.fillRect(x + 2, 50, 2, 2);
  }

  const grassBase = phase === 'day' ? '#3f7d20' : (phase === 'sunset' ? '#634d1d' : (phase === 'dawn' ? '#2e5928' : '#13332a'));
  const grassGrid = phase === 'day' ? '#55a630' : (phase === 'sunset' ? '#7d6224' : (phase === 'dawn' ? '#3d7335' : '#1b473b'));
  const grassHi = phase === 'day' ? '#80ed99' : (phase === 'sunset' ? '#f59e0b' : (phase === 'dawn' ? '#a3e635' : '#2dd4bf'));

  tCtx.fillStyle = grassBase;
  tCtx.fillRect(0, HORIZON_Y - 12, DS_W, 18);
  for (let gx = 0; gx < DS_W; gx += 8) {
    tCtx.fillStyle = ((gx / 8) % 2 === 0) ? grassGrid : grassBase;
    tCtx.fillRect(gx, HORIZON_Y - 12, 8, 16);
    tCtx.fillStyle = grassHi;
    tCtx.fillRect(gx + 2, HORIZON_Y - 13, 2, 2);
  }

  tCtx.fillStyle = '#361f16';
  tCtx.fillRect(0, HORIZON_Y + 6, DS_W, 42);
  tCtx.fillStyle = '#2b1713';
  tCtx.fillRect(0, HORIZON_Y + 48, DS_W, 115);
  tCtx.fillStyle = '#221211';
  tCtx.fillRect(0, HORIZON_Y + 163, DS_W, 115);
  tCtx.fillStyle = '#180d0e';
  tCtx.fillRect(0, HORIZON_Y + 278, DS_W, Math.max(40, DS_H - HORIZON_Y - 278));

  for (let x = 0; x < DS_W; x += 6) {
    tCtx.fillStyle = '#2b1713';
    tCtx.fillRect(x, HORIZON_Y + 46, 3, 2);
    tCtx.fillStyle = '#221211';
    tCtx.fillRect(x + 3, HORIZON_Y + 161, 3, 2);
    tCtx.fillStyle = '#180d0e';
    tCtx.fillRect(x, HORIZON_Y + 276, 3, 2);
  }

  SOIL_PEBBLES.forEach(pb => {
    tCtx.fillStyle = pb.tone < 0.4 ? '#140a0a' : (pb.tone < 0.78 ? '#4a2b20' : '#633d2e');
    tCtx.fillRect(pb.x, pb.y, pb.w, pb.h);
  });

  for (let r = 4; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      if (GRID[r][c] !== 3) continue;

      if (r > 4 && GRID[r - 1][c] !== 3) {
        const wTL = project25D(c * TILE, r * TILE, 10);
        const wTR = project25D((c + 1) * TILE, r * TILE, 10);
        const wBR = project25D((c + 1) * TILE, r * TILE, 0);
        const wBL = project25D(c * TILE, r * TILE, 0);

        tCtx.fillStyle = '#4e281a';
        tCtx.beginPath();
        tCtx.moveTo(Math.round(wTL.x), Math.round(wTL.y));
        tCtx.lineTo(Math.round(wTR.x), Math.round(wTR.y));
        tCtx.lineTo(Math.round(wBR.x), Math.round(wBR.y));
        tCtx.lineTo(Math.round(wBL.x), Math.round(wBL.y));
        tCtx.closePath();
        tCtx.fill();

        tCtx.fillStyle = '#6e3a24';
        tCtx.beginPath();
        tCtx.moveTo(Math.round(wTL.x), Math.round(wTL.y) - 1);
        tCtx.lineTo(Math.round(wTR.x), Math.round(wTR.y) - 1);
        tCtx.lineTo(Math.round(wTR.x), Math.round(wTR.y) + 2);
        tCtx.lineTo(Math.round(wTL.x), Math.round(wTL.y) + 2);
        tCtx.closePath();
        tCtx.fill();
      }

      const floorCol = (c + r) % 2 === 0 ? '#8c4e2e' : '#85492a';
      quad25D(tCtx, c, r, c + 1, r + 1, 0, floorCol);

      if (r < ROWS - 1 && GRID[r + 1][c] !== 3) {
        quad25D(tCtx, c, r + 0.82, c + 1, r + 1.0, 0, '#592d1b');
        quad25D(tCtx, c, r + 0.94, c + 1, r + 1.04, 0, '#36190f');
      }
    }
  }

  CEILING_ROOTS.forEach(rt => {
    const rp = project25D(rt.wx, rt.wy, rt.wy <= 5 * TILE ? 0 : 9);
    const rx = Math.round(rp.x);
    const ry = Math.round(rp.y);
    tCtx.fillStyle = '#573624';
    tCtx.fillRect(rx, ry, 2, rt.len);
    tCtx.fillStyle = '#784c33';
    tCtx.fillRect(rx, ry, 1, rt.len - 2);
    if (rt.branch) {
      tCtx.fillStyle = '#573624';
      tCtx.fillRect(rx + 2, ry + Math.floor(rt.len * 0.45), 3, 2);
      tCtx.fillRect(rx - 3, ry + Math.floor(rt.len * 0.7), 3, 1);
    }
    if (rt.glow) {
      tCtx.fillStyle = rt.glow;
      tCtx.fillRect(rx, ry + rt.len, 2, 2);
    }
  });

  const ent = getChamberWithFallback('entrance');
  if (ent) {
    const ep = project25D(ent.cx * TILE, 4 * TILE, 0);
    const sc = ep.scale;
    const ex = Math.round(ep.x);
    const ey = Math.round(ep.y);
    tCtx.fillStyle = '#5c3317';
    tCtx.beginPath();
    tCtx.moveTo(ex - Math.round(68 * sc), ey);
    tCtx.quadraticCurveTo(ex, ey - Math.round(46 * sc), ex + Math.round(68 * sc), ey);
    tCtx.fill();
    tCtx.fillStyle = '#854d27';
    tCtx.beginPath();
    tCtx.moveTo(ex - Math.round(52 * sc), ey);
    tCtx.quadraticCurveTo(ex - Math.round(6 * sc), ey - Math.round(38 * sc), ex + Math.round(38 * sc), ey);
    tCtx.fill();
    tCtx.fillStyle = '#12080c';
    tCtx.fillRect(ex - 10, ey - 18, 20, 18);
    tCtx.strokeStyle = '#92400e';
    tCtx.lineWidth = 2;
    tCtx.strokeRect(ex - 10, ey - 18, 20, 18);
    tCtx.fillStyle = '#facc15';
    tCtx.fillRect(ex - 2, ey - 15, 4, 4);
  }

  const shadowShift = phase === 'sunset' ? 12 : (phase === 'dawn' ? -10 : 3);
  SURFACE_PROPS.forEach(pr => {
    const p = project25D(pr.wx, pr.wy, 0);
    const sx = Math.round(p.x);
    const sy = Math.round(p.y);
    if (pr.kind === 'pebble') {
      tCtx.fillStyle = 'rgba(0, 0, 0, 0.42)';
      tCtx.fillRect(sx - 5 + shadowShift, sy - 2, 12, 4);
      tCtx.fillStyle = '#475569';
      tCtx.fillRect(sx - 5, sy - 6, 10, 6);
      tCtx.fillStyle = '#94a3b8';
      tCtx.fillRect(sx - 4, sy - 5, 6, 3);
    } else if (pr.kind === 'tree') {
      tCtx.fillStyle = 'rgba(0, 0, 0, 0.42)';
      tCtx.fillRect(sx - 12 + shadowShift, sy - 3, 26, 6);
      tCtx.fillStyle = '#451a03';
      tCtx.fillRect(sx - 3, sy - 18, 6, 18);
      tCtx.fillStyle = '#78350f';
      tCtx.fillRect(sx - 2, sy - 18, 3, 18);
      const cDark = phase === 'night' ? '#064e3b' : '#14532d';
      const cMid = phase === 'night' ? '#047857' : '#16a34a';
      const cHi = phase === 'night' ? '#10b981' : '#4ade80';
      tCtx.fillStyle = cDark;
      tCtx.fillRect(sx - 14, sy - 34, 28, 18);
      tCtx.fillRect(sx - 10, sy - 40, 20, 8);
      tCtx.fillStyle = cMid;
      tCtx.fillRect(sx - 12, sy - 33, 24, 13);
      tCtx.fillRect(sx - 8, sy - 39, 16, 7);
      tCtx.fillStyle = cHi;
      tCtx.fillRect(sx - 9, sy - 37, 14, 5);
    }
  });

  CRYSTAL_CLUSTERS.forEach(cc => {
    const p = project25D(cc.wx, cc.wy, 0);
    const cx = Math.round(p.x);
    const cy = Math.round(p.y);
    const h = cc.size;
    tCtx.fillStyle = '#0f172a';
    tCtx.fillRect(cx - 5, cy - 2, 10, 3);
    tCtx.fillStyle = cc.palette[0];
    tCtx.fillRect(cx - 4, cy - h + 3, 3, h - 3);
    tCtx.fillRect(cx + 1, cy - h + 4, 3, h - 4);
    tCtx.fillStyle = cc.palette[1];
    tCtx.fillRect(cx - 2, cy - h, 4, h);
    tCtx.fillStyle = cc.palette[2];
    tCtx.fillRect(cx - 1, cy - h + 1, 2, Math.floor(h * 0.6));
  });

  terrainDirty = false;
}

function drawAnimatedWorldDS(tick) {
  const phase = getEffectiveTimePhase();
  if (terrainDirty || phase !== lastBakedPhase) {
    bakeStaticTerrainDS();
  }
  ds.drawImage(terrainCanvas, 0, 0);

  const hour = getSolarHour();
  const pal = computeSkyPalette(hour);

  if (pal.star > 0.05) {
    [[45,10],[120,20],[230,9],[340,18],[460,10],[580,20],[680,12]].forEach(([sx, sy], idx) => {
      const tw = 0.55 + 0.45 * Math.sin(tick * 0.04 + idx);
      ds.fillStyle = `rgba(248, 250, 252, ${pal.star * tw})`;
      ds.fillRect(sx, sy, 2, 2);
    });
  }

  if (pal.sunAlpha > 0.05) {
    const dayProg = Math.max(0, Math.min(1, (hour - 6) / 12));
    const sunX = Math.round(90 + dayProg * (DS_W - 180));
    const sunY = Math.round(48 - Math.sin(dayProg * Math.PI) * 34);
    ds.save();
    ds.globalAlpha = pal.sunAlpha;
    ds.fillStyle = '#facc15';
    ds.fillRect(sunX, sunY, 12, 12);
    ds.fillStyle = '#fef9c3';
    ds.fillRect(sunX + 2, sunY + 2, 8, 8);
    ds.restore();
  }

  if (pal.moonAlpha > 0.05) {
    const nightHour = hour >= 18 ? (hour - 18) : (hour + 6);
    const nightProg = Math.max(0, Math.min(1, nightHour / 12));
    const moonX = Math.round(100 + nightProg * (DS_W - 200));
    const moonY = Math.round(46 - Math.sin(nightProg * Math.PI) * 32);
    ds.save();
    ds.globalAlpha = pal.moonAlpha;
    ds.fillStyle = '#fef08a';
    ds.fillRect(moonX, moonY, 10, 10);
    ds.fillStyle = pal.top;
    ds.fillRect(moonX + 3, moonY - 1, 8, 8);
    ds.restore();
  }

  CLOUDS.forEach(cl => {
    cl.x += 0.05;
    if (cl.x > DS_W + 20) cl.x = -cl.w - 10;
    ds.fillStyle = pal.sunAlpha > 0.3 ? 'rgba(255, 255, 255, 0.85)' : 'rgba(148, 163, 184, 0.25)';
    ds.fillRect(Math.round(cl.x), cl.y, cl.w, 6);
    ds.fillRect(Math.round(cl.x) + 6, cl.y - 4, cl.w - 12, 4);
  });

  const grassHi = phase === 'day' ? '#80ed99' : (phase === 'sunset' ? '#f59e0b' : (phase === 'dawn' ? '#a3e635' : '#2dd4bf'));
  SURFACE_PROPS.filter(p => p.kind === 'grass_flower').forEach(pr => {
    const p = project25D(pr.wx, pr.wy, 0);
    const sx = Math.round(p.x);
    const sy = Math.round(p.y);
    const sway = Math.round(Math.sin(tick * 0.04 + pr.wx * 0.1));
    ds.fillStyle = grassHi;
    ds.fillRect(sx - 3 + sway, sy - 9, 2, 9);
    ds.fillRect(sx + sway, sy - 11, 2, 11);
    ds.fillRect(sx + 3 + sway, sy - 8, 2, 8);
    if (pr.variant === 0) {
      ds.fillStyle = phase === 'night' ? '#38bdf8' : '#fb7185';
      ds.fillRect(sx + sway, sy - 12, 3, 3);
    } else if (pr.variant === 1) {
      ds.fillStyle = '#facc15';
      ds.fillRect(sx - 2 + sway, sy - 10, 3, 3);
    }
  });

  if (phase === 'night') {
    FIREFLIES.forEach(ff => {
      const fx = ff.x + Math.sin(tick * 0.02 + ff.phase) * 10;
      const fy = ff.y + Math.cos(tick * 0.025 + ff.phase) * 4;
      const glow = 0.4 + 0.6 * Math.abs(Math.sin(tick * 0.04 + ff.phase));
      ds.fillStyle = `rgba(190, 242, 100, ${glow})`;
      ds.fillRect(Math.round(fx), Math.round(fy), 2, 2);
    });
  }

  CEILING_ROOTS.forEach((rt, idx) => {
    if (!rt.drip) return;
    const dropPhase = (tick + idx * 19) % 48;
    if (dropPhase < 24) {
      const rp = project25D(rt.wx, rt.wy, 9);
      ds.fillStyle = '#7dd3fc';
      ds.fillRect(Math.round(rp.x), Math.round(rp.y) + rt.len + Math.floor(dropPhase * 0.7), 2, 2);
    }
  });

  CHAMBERS.forEach(ch => {
    if (ch.kind === 'entrance') return;
    const cp = project25D(ch.cx * TILE, ch.cy * TILE, 0);
    const sc = cp.scale;
    const cx = Math.round(cp.x);
    const cy = Math.round(cp.y);

    if (ch.kind === 'royal') {
      ds.fillStyle = '#701a3c';
      ds.fillRect(cx - Math.round(30 * sc), cy - Math.round(10 * sc), Math.round(60 * sc), Math.round(20 * sc));
      ds.fillStyle = '#b45309';
      ds.fillRect(cx - Math.round(26 * sc), cy - Math.round(8 * sc), Math.round(52 * sc), Math.round(16 * sc));
      ds.fillStyle = '#f59e0b';
      ds.fillRect(cx - Math.round(22 * sc), cy - Math.round(6 * sc), Math.round(44 * sc), Math.round(12 * sc));
      ds.fillStyle = '#facc15';
      ds.fillRect(cx - 24, cy - 13, 8, 6);
      for (let e = 0; e < 5; e++) {
        ds.fillStyle = '#fef9c3';
        ds.fillRect(cx - 10 + e * 6, cy + 3, 3, 2);
      }
    } else if (ch.kind === 'cistern') {
      ds.fillStyle = '#3b2419';
      ds.fillRect(cx - Math.round(22 * sc), cy - Math.round(9 * sc), Math.round(44 * sc), Math.round(18 * sc));
      ds.fillStyle = '#0369a1';
      ds.fillRect(cx - Math.round(19 * sc), cy - Math.round(7 * sc), Math.round(38 * sc), Math.round(14 * sc));
      ds.fillStyle = '#38bdf8';
      ds.fillRect(cx - Math.round(16 * sc), cy - Math.round(5 * sc), Math.round(32 * sc), Math.round(9 * sc));
      const rip = Math.round(Math.sin(tick * 0.08) * 3);
      ds.fillStyle = '#bae6fd';
      ds.fillRect(cx - 8 + rip, cy - 3, 9, 2);
      ds.fillRect(cx + 2 - rip, cy + 1, 7, 1);
    } else if (ch.kind === 'nexus') {
      ds.fillStyle = '#141126';
      ds.fillRect(cx - Math.round(23 * sc), cy - Math.round(9 * sc), Math.round(46 * sc), Math.round(18 * sc));
      const pulse = 0.45 + 0.4 * Math.sin(tick * 0.08);
      ds.fillStyle = `rgba(57, 255, 20, ${pulse * 0.35})`;
      ds.fillRect(cx - 18, cy - 6, 36, 12);
      [-13, 0, 13].forEach((ox, idx) => {
        const col = idx === 0 ? '#38bdf8' : (idx === 1 ? '#39ff14' : '#e879f9');
        ds.fillStyle = col;
        ds.fillRect(cx + ox - 2, cy - 6 - (idx === 1 ? 4 : 0), 4, idx === 1 ? 12 : 8);
      });
    } else if (ch.kind === 'fungus') {
      ds.fillStyle = '#14452f';
      ds.fillRect(cx - Math.round(28 * sc), cy - Math.round(7 * sc), Math.round(56 * sc), Math.round(15 * sc));
      ds.fillStyle = '#1f6b47';
      ds.fillRect(cx - Math.round(24 * sc), cy - Math.round(5 * sc), Math.round(48 * sc), Math.round(11 * sc));
      [-19, 0, 19].forEach((ox, idx) => {
        const mx = Math.round(cx + ox * sc);
        const my = Math.round(cy - 3 * sc);
        ds.fillStyle = '#e7e5e4';
        ds.fillRect(mx - 2, my, 4, 6);
        ds.fillStyle = idx % 2 === 0 ? '#ea580c' : '#a855f7';
        ds.fillRect(mx - 5, my - 4, 10, 5);
        ds.fillStyle = '#fef08a';
        ds.fillRect(mx - 3, my - 3, 6, 1);
        if ((Math.floor(tick / 16) + idx) % 2 === 0) {
          ds.fillStyle = '#86efac';
          ds.fillRect(mx, my - 7, 2, 2);
        }
      });
    } else if (ch.kind === 'granary') {
      ds.fillStyle = '#5c341d';
      ds.fillRect(cx - Math.round(25 * sc), cy - Math.round(8 * sc), Math.round(50 * sc), Math.round(16 * sc));
      for (let i = 0; i < 12; i++) {
        const sx = Math.round(cx + (-20 + (i % 4) * 11) * sc);
        const sy = Math.round(cy + (-5 + Math.floor(i / 4) * 5) * sc);
        ds.fillStyle = '#facc15';
        ds.fillRect(sx, sy, 5, 3);
        ds.fillStyle = '#fef08a';
        ds.fillRect(sx + 1, sy, 2, 1);
      }
      ds.fillStyle = '#38bdf8';
      ds.fillRect(cx - 20, cy - 13, 8, 4);
      ds.fillRect(cx + 12, cy - 13, 8, 4);
    } else if (ch.kind === 'nursery') {
      ds.fillStyle = '#633824';
      ds.fillRect(cx - Math.round(24 * sc), cy - Math.round(8 * sc), Math.round(48 * sc), Math.round(16 * sc));
      const total = Math.max(4, Math.min(10, (latestState ? latestState.pending_count + latestState.done_count : 6)));
      for (let i = 0; i < total; i++) {
        const lx = Math.round(cx + (-18 + (i % 4) * 10) * sc);
        const ly = Math.round(cy + (-5 + Math.floor(i / 4) * 5) * sc);
        ds.fillStyle = (latestState && i < latestState.done_count) ? '#4ade80' : '#f8fafc';
        ds.fillRect(lx, ly, 5, 3);
      }
    } else if (ch.kind === 'rest') {
      ds.fillStyle = '#6b3b22';
      ds.fillRect(cx - Math.round(34 * sc), cy - Math.round(10 * sc), Math.round(68 * sc), Math.round(20 * sc));
      ds.fillStyle = '#7c472a';
      ds.fillRect(cx - Math.round(30 * sc), cy - Math.round(8 * sc), Math.round(60 * sc), Math.round(16 * sc));
      (ch.slots || []).forEach(([scol, srow]) => {
        const sp = project25D(scol * TILE + 8, srow * TILE + 8, 0);
        ds.fillStyle = '#5c311b';
        ds.fillRect(Math.round(sp.x) - 6, Math.round(sp.y) - 2, 12, 5);
      });
      const ember = 0.55 + 0.35 * Math.sin(tick * 0.05);
      ds.fillStyle = `rgba(249, 115, 22, ${ember})`;
      ds.fillRect(cx - 5, cy - 3, 10, 6);
      ds.fillStyle = '#fef08a';
      ds.fillRect(cx - 2, cy - 1, 4, 2);
    } else if (ch.kind === 'library') {
      ds.fillStyle = '#241736';
      ds.fillRect(cx - Math.round(22 * sc), cy - Math.round(8 * sc), Math.round(44 * sc), Math.round(16 * sc));
      [-14, -4, 6, 14].forEach((ox, idx) => {
        ds.fillStyle = idx % 2 === 0 ? '#a78bfa' : '#facc15';
        ds.fillRect(cx + ox - 2, cy - 6, 5, 9);
        ds.fillStyle = '#fef9c3';
        ds.fillRect(cx + ox - 1, cy - 5, 3, 2);
      });
      const hover = Math.round(Math.sin(tick * 0.08));
      ds.fillStyle = '#38bdf8';
      ds.fillRect(cx - 4, cy - 12 + hover, 8, 4);
    } else if (ch.kind === 'office') {
      ds.fillStyle = '#0d2b22';
      ds.fillRect(cx - Math.round(24 * sc), cy - Math.round(8 * sc), Math.round(48 * sc), Math.round(16 * sc));
      ds.fillStyle = '#10b981';
      ds.fillRect(cx - 18, cy - 5, 36, 10);
      ds.fillStyle = '#e2e8f0';
      for (let gx = -16; gx <= 12; gx += 9) {
        ds.fillRect(cx + gx, cy - 3, 6, 2);
        ds.fillRect(cx + gx, cy + 1, 6, 2);
      }
      ds.fillStyle = '#facc15';
      ds.fillRect(cx - 14, cy - 11, 3, 5);
      ds.fillRect(cx - 9, cy - 13, 3, 7);
      ds.fillRect(cx - 4, cy - 10, 3, 4);
    } else if (ch.kind === 'workshop3d') {
      ds.fillStyle = '#291a12';
      ds.fillRect(cx - Math.round(22 * sc), cy - Math.round(8 * sc), Math.round(44 * sc), Math.round(16 * sc));
      const spin = Math.round(Math.sin(tick * 0.08) * 3);
      ds.strokeStyle = '#38bdf8';
      ds.lineWidth = 1;
      ds.strokeRect(cx - 10 + spin, cy - 8, 12, 12);
      ds.strokeStyle = '#fb923c';
      ds.strokeRect(cx - 6 + spin, cy - 5, 12, 10);
      ds.fillStyle = '#facc15';
      ds.fillRect(cx + 10, cy - 4, 4, 4);
      ds.fillStyle = '#8b5cf6';
      ds.fillRect(cx + 15, cy - 4, 4, 4);
    } else if (ch.kind === 'audio') {
      ds.fillStyle = '#0c1f2e';
      ds.fillRect(cx - Math.round(22 * sc), cy - Math.round(8 * sc), Math.round(44 * sc), Math.round(16 * sc));
      [-14, -8, -2, 4, 10, 16].forEach((ox, idx) => {
        const barH = 4 + ((Math.floor(tick / 8) + idx * 2) % 5) * 2;
        ds.fillStyle = idx % 2 === 0 ? '#39ff14' : '#38bdf8';
        ds.fillRect(cx + ox - 2, cy + 5 - barH, 3, barH);
      });
    } else if (ch.kind === 'media') {
      ds.fillStyle = '#291124';
      ds.fillRect(cx - Math.round(22 * sc), cy - Math.round(8 * sc), Math.round(44 * sc), Math.round(16 * sc));
      ds.fillStyle = '#f8fafc';
      ds.fillRect(cx - 10, cy - 6, 12, 10);
      ds.fillStyle = '#ec4899';
      ds.fillRect(cx - 8, cy - 4, 8, 6);
      const scanX = cx - 8 + (tick % 8);
      ds.fillStyle = '#38bdf8';
      ds.fillRect(scanX, cy - 5, 2, 8);
      ds.fillStyle = '#39ff14';
      ds.fillRect(cx + 7, cy - 4, 7, 7);
    } else if (ch.kind === 're_vault') {
      ds.fillStyle = '#071c0e';
      ds.fillRect(cx - Math.round(23 * sc), cy - Math.round(8 * sc), Math.round(46 * sc), Math.round(16 * sc));
      for (let i = 0; i < 8; i++) {
        const bx = cx - 16 + (i % 4) * 9;
        const by = cy - 4 + Math.floor(i / 4) * 6;
        ds.fillStyle = ((tick >> 4) + i) % 3 === 0 ? '#39ff14' : '#15803d';
        ds.fillRect(bx, by, 6, 3);
      }
    } else if (ch.kind === 'quantum_lab') {
      ds.fillStyle = '#0d152b';
      ds.fillRect(cx - Math.round(24 * sc), cy - Math.round(8 * sc), Math.round(48 * sc), Math.round(16 * sc));
      const ang = tick * 0.08;
      const qx = Math.round(cx + Math.cos(ang) * 14);
      const qy = Math.round(cy + Math.sin(ang) * 5);
      ds.fillStyle = '#38bdf8';
      ds.fillRect(cx - 4, cy - 4, 8, 8);
      ds.fillStyle = '#e0f2fe';
      ds.fillRect(cx - 2, cy - 2, 4, 4);
      ds.fillStyle = '#c084fc';
      ds.fillRect(qx - 2, qy - 2, 4, 4);
    } else if (ch.kind === 'reflexion') {
      ds.fillStyle = '#241a0d';
      ds.fillRect(cx - Math.round(22 * sc), cy - Math.round(8 * sc), Math.round(44 * sc), Math.round(16 * sc));
      const glow = 0.55 + 0.4 * Math.sin(tick * 0.06);
      ds.fillStyle = `rgba(250, 204, 21, ${glow})`;
      ds.fillRect(cx - 12, cy - 4, 24, 8);
      ds.fillStyle = '#fef9c3';
      ds.fillRect(cx - 6, cy - 2, 12, 4);
    } else if (ch.kind === 'waste') {
      ds.fillStyle = '#1e1b24';
      ds.fillRect(cx - Math.round(20 * sc), cy - Math.round(6 * sc), Math.round(40 * sc), Math.round(12 * sc));
      ds.fillStyle = '#ef4444';
      ds.fillRect(cx - 8, cy - 2, 4, 3);
      ds.fillRect(cx + 4, cy - 1, 4, 3);
    } else if (ch.kind === 'webaudio') {
      [-12, -4, 4, 12].forEach((ox, idx) => {
        const h = 5 + ((Math.floor(tick / 10) + idx) % 3) * 3;
        ds.fillStyle = '#38bdf8';
        ds.fillRect(cx + ox, cy + 4 - h, 4, h);
      });
    }
  });
}

function toScreen(dsX, dsY) {
  return {
    x: cam.x + dsX * cam.scale,
    y: cam.y + dsY * cam.scale
  };
}

function drawCrispAntsAndHUD(tick) {
  ctx.font = 'bold 11px "Cascadia Code", Consolas, monospace';
  const signs = CHAMBERS.map(ch => {
    const anchorZ = ch.kind === 'entrance' ? 0 : 12;
    const p = project25D(ch.cx * TILE, ch.kind === 'entrance' ? 4 * TILE : ch.r1 * TILE, anchorZ);
    const scr = toScreen(p.x, p.y);
    const title = ch.name.toUpperCase();
    const tw = Math.ceil(ctx.measureText(title).width) + 18;
    const th = 22;
    let x = Math.round(scr.x - tw / 2);
    let y = Math.round(scr.y - th - 10);
    if (ch.kind === 'entrance') {
      x = Math.round(scr.x - tw - 48 * cam.scale);
      y = Math.round(scr.y - th - 12);
    }
    return { ch, title, x, y, w: tw, h: th, anchorX: scr.x, anchorY: scr.y };
  });

  signs.sort((a, b) => a.y - b.y || a.x - b.x);
  for (let iter = 0; iter < 25; iter++) {
    let moved = false;
    for (let i = 0; i < signs.length; i++) {
      for (let j = i + 1; j < signs.length; j++) {
        const a = signs[i];
        const b = signs[j];
        if (a.x < b.x + b.w + 8 && a.x + a.w + 8 > b.x && a.y < b.y + b.h + 6 && a.y + a.h + 6 > b.y) {
          moved = true;
          const shift = 6;
          if (a.anchorX <= b.anchorX) {
            a.x -= shift;
            b.x += shift;
          } else {
            b.x -= shift;
            a.x += shift;
          }
        }
      }
    }
    if (!moved) break;
  }

  signs.forEach(sg => {
    const isSel = selectedId === sg.ch.id;
    const midX = Math.round(sg.x + sg.w / 2);

    ctx.fillStyle = '#3b2110';
    ctx.fillRect(midX - 2, sg.y + sg.h, 4, 8);
    if (sg.ch.kind === 'entrance') {
      ctx.fillStyle = '#4d7c0f';
      ctx.fillRect(midX - 8, sg.y + sg.h + 6, 16, 4);
      ctx.fillStyle = '#84cc16';
      ctx.fillRect(midX - 5, sg.y + sg.h + 4, 3, 4);
      ctx.fillRect(midX + 2, sg.y + sg.h + 4, 3, 4);
    }

    ctx.fillStyle = 'rgba(0, 0, 0, 0.55)';
    ctx.fillRect(sg.x + 2, sg.y + 2, sg.w, sg.h);

    ctx.fillStyle = '#170d07';
    ctx.fillRect(sg.x - 1, sg.y - 1, sg.w + 2, sg.h + 2);
    ctx.fillStyle = '#8a5229';
    ctx.fillRect(sg.x, sg.y, sg.w, sg.h);
    ctx.fillStyle = '#c28246';
    ctx.fillRect(sg.x + 1, sg.y + 1, sg.w - 2, 3);
    ctx.fillStyle = '#63371a';
    ctx.fillRect(sg.x + 1, sg.y + sg.h - 3, sg.w - 2, 2);

    ctx.fillStyle = '#1f1108';
    ctx.fillRect(sg.x + 3, sg.y + 4, 2, 2);
    ctx.fillRect(sg.x + sg.w - 5, sg.y + 4, 2, 2);
    ctx.fillRect(sg.x + 3, sg.y + sg.h - 6, 2, 2);
    ctx.fillRect(sg.x + sg.w - 5, sg.y + sg.h - 6, 2, 2);

    if (isSel) {
      ctx.strokeStyle = '#39ff14';
      ctx.lineWidth = 2;
      ctx.strokeRect(sg.x - 1, sg.y - 1, sg.w + 2, sg.h + 2);
    }

    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = '#1c0f06';
    ctx.fillText(sg.title, sg.x + sg.w / 2 + 1, sg.y + sg.h / 2 + 1);
    ctx.fillStyle = isSel ? '#d9f99d' : '#fef9c3';
    ctx.fillText(sg.title, sg.x + sg.w / 2, sg.y + sg.h / 2);
  });

  const sortedAnts = ANTS.slice().sort((a, b) => a.y - b.y);
  const pendingBubbles = [];
  let ambientShownCount = 0;

  sortedAnts.forEach((ant, idx) => {
    const sp = antSpriteCache[ant.id];
    if (!sp) return;
    const isWorkingHere = ant.state !== 'SLEEP' && ant.path.length === 0 && ant.workCircuit && ant.workCircuit.length > 0;
    const boost = isWorkingHere ? 1.5 : 0;
    if ((tick + idx) % (isWorkingHere ? 3 : 5) === 0 || sp.lastTick < 0) {
      renderOrganicAnt96(sp.ctx, ant, tick, false, boost);
      sp.lastTick = tick;
    }

    const p = project25D(ant.x + 8, ant.y + 8, 0);
    const scr = toScreen(p.x, p.y);
    const spritePx = Math.round((ant.owSize || 36) * 0.88 * p.scale * cam.scale);
    const dx = Math.round(scr.x - spritePx / 2);
    const dy = Math.round(scr.y - spritePx * 0.84);

    if (dx + spritePx < -30 || dx > canvas.width + 30 || dy + spritePx < -30 || dy > canvas.height + 30) {
      return;
    }

    if (ant.id === selectedId) {
      ctx.strokeStyle = '#39ff14';
      ctx.lineWidth = 2;
      ctx.strokeRect(dx - 2, dy - 2, spritePx + 4, spritePx + 4);
    }

    ctx.save();
    ctx.imageSmoothingEnabled = false;
    if (ant.facing < 0) {
      ctx.translate(dx + spritePx, dy);
      ctx.scale(-1, 1);
      ctx.drawImage(sp.canvas, 0, 0, spritePx, spritePx);
    } else {
      ctx.drawImage(sp.canvas, dx, dy, spritePx, spritePx);
    }
    ctx.restore();

    if (ant.state === 'SLEEP') {
      const zOff = ((tick + idx * 17) % 100) / 100;
      ctx.fillStyle = `rgba(186, 230, 253, ${(1 - zOff) * 0.9})`;
      ctx.font = 'bold 11px "Cascadia Code", Consolas, monospace';
      ctx.textAlign = 'left';
      ctx.fillText('z', Math.round(scr.x + spritePx * 0.16), Math.round(dy + 6 - zOff * 18));
      if (zOff > 0.35) {
        ctx.fillStyle = `rgba(125, 211, 252, ${(1 - zOff) * 0.7})`;
        ctx.fillText('Z', Math.round(scr.x + spritePx * 0.28), Math.round(dy - 2 - (zOff - 0.25) * 20));
      }
      return;
    }

    let shownText = ant.bubble;
    if (!shownText && ant.ambientBubble && ambientShownCount < 2) {
      shownText = ant.ambientBubble;
      ambientShownCount++;
    }
    if (shownText) {
      pendingBubbles.push({ ant, text: shownText, scrX: scr.x, topY: dy });
    }
  });

  for (let i = WORK_FX.length - 1; i >= 0; i--) {
    const fx = WORK_FX[i];
    fx.x += fx.vx;
    fx.y += fx.vy;
    if (fx.kind === 'spark') fx.vy += 0.05;
    fx.life--;
    if (fx.life <= 0) {
      WORK_FX.splice(i, 1);
      continue;
    }
    const pp = project25D(fx.x, fx.y, 4);
    const ps = toScreen(pp.x, pp.y);
    const alpha = Math.max(0, fx.life / fx.maxLife);
    ctx.save();
    ctx.globalAlpha = alpha;
    if (fx.kind === 'ring') {
      ctx.strokeStyle = fx.col;
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.arc(ps.x, ps.y, (1 - alpha) * 26 * cam.scale + 4, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.fillStyle = fx.col;
      ctx.fillRect(Math.round(ps.x), Math.round(ps.y), 3, 3);
    }
    ctx.restore();
  }

  for (let i = PHEROMONES.length - 1; i >= 0; i--) {
    const ph = PHEROMONES[i];
    ph.life--;
    if (ph.life <= 0) { PHEROMONES.splice(i, 1); continue; }
    const pp = project25D(ph.x, ph.y, 0);
    const ps = toScreen(pp.x, pp.y);
    ctx.globalAlpha = (ph.life / 75) * 0.65;
    ctx.fillStyle = ph.col;
    ctx.fillRect(Math.round(ps.x), Math.round(ps.y), 3, 3);
  }
  ctx.globalAlpha = 1.0;

  SPORES.forEach(sp => {
    const sx = sp.x + Math.sin(tick * 0.02 + sp.ph) * 6;
    const sy = sp.y + Math.cos(tick * 0.018 + sp.ph) * 4;
    const pp = project25D(sx, sy, 4);
    const ps = toScreen(pp.x, pp.y);
    ctx.fillStyle = 'rgba(74, 222, 128, 0.35)';
    ctx.fillRect(Math.round(ps.x), Math.round(ps.y), 2, 2);
  });

  ctx.font = 'bold 11px "Cascadia Code", Consolas, monospace';
  const occupied = signs.map(s => ({ x: s.x, y: s.y, w: s.w, h: s.h }));
  const hitsAny = (box) => occupied.some(o => box.x < o.x + o.w + 6 && box.x + box.w + 6 > o.x && box.y < o.y + o.h + 5 && box.y + box.h + 5 > o.y);

  pendingBubbles.forEach(item => {
    const tw = Math.ceil(ctx.measureText(item.text).width);
    const bw = tw + 16;
    const bh = 21;
    let bx = Math.max(8, Math.min(canvas.width - bw - 8, Math.round(item.scrX - bw / 2)));
    let by = Math.max(8, Math.round(item.topY - bh - 8));
    let box = { x: bx, y: by, w: bw, h: bh };

    let tries = 0;
    while (tries < 8 && hitsAny(box)) {
      if (tries < 4) {
        box.y = Math.max(6, box.y - (bh + 6));
      } else {
        const dir = (tries % 2 === 0) ? 1 : -1;
        box.x = Math.max(8, Math.min(canvas.width - bw - 8, box.x + dir * (bw * 0.55 + 14)));
      }
      tries++;
    }
    occupied.push(box);

    ctx.strokeStyle = 'rgba(148, 163, 184, 0.55)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(Math.round(item.scrX), Math.round(item.topY + 2));
    ctx.lineTo(Math.round(box.x + box.w / 2), Math.round(box.y + box.h));
    ctx.stroke();

    ctx.fillStyle = 'rgba(10, 12, 18, 0.96)';
    ctx.fillRect(box.x, box.y, box.w, box.h);
    ctx.strokeStyle = item.ant.bubble ? item.ant.body : '#64748b';
    ctx.lineWidth = 1.5;
    ctx.strokeRect(box.x + 0.5, box.y + 0.5, box.w - 1, box.h - 1);

    ctx.fillStyle = '#f8fafc';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(item.text, box.x + box.w / 2, box.y + box.h / 2 + 0.5);
  });

  if (canvas.width > 540) {
    const mmW = Math.min(132, Math.round(canvas.width * 0.16));
    const mmH = Math.round(mmW * (DS_H / DS_W));
    const mmX = canvas.width - mmW - 14;
    const mmY = canvas.height - mmH - 14;
    ctx.fillStyle = 'rgba(12, 9, 7, 0.86)';
    ctx.fillRect(mmX - 3, mmY - 3, mmW + 6, mmH + 6);
    ctx.strokeStyle = '#543b2a';
    ctx.lineWidth = 1.5;
    ctx.strokeRect(mmX - 3, mmY - 3, mmW + 6, mmH + 6);
    ctx.drawImage(dsCanvas, mmX, mmY, mmW, mmH);
  }

  ctx.textAlign = 'left';
  ctx.textBaseline = 'alphabetic';
}

resizeCanvasViewport();

let frameTick = 0;
function loop() {
  requestAnimationFrame(loop);
  try {
    frameTick++;
    if (frameTick % 120 === 0) updateSkyButtonLabel();
    if (demoMode && frameTick % 320 === 0) {
      demoStep++;
      if (latestState) syncColonyBehavior(latestState);
    }

    ANTS.forEach(ant => {
      if (ant.state === 'SLEEP') {
        ant.ambientBubble = '';
      } else if (ant.ambientTimer > 0) {
        ant.ambientTimer--;
        if (ant.ambientTimer === 210) {
          const tMap = ant.thoughts || {};
          const pool = tMap[ant.state] || [];
          ant.ambientBubble = pool.length ? pool[Math.floor(Math.random() * pool.length)] : '';
        } else if (ant.ambientTimer === 0) {
          ant.ambientBubble = '';
          ant.ambientTimer = 640 + Math.floor(Math.random() * 520);
        }
      }

      if (ant.path.length > 0) {
        ant.state = 'WALK';
        const next = ant.path[0];
        const tx = next.c * TILE;
        const ty = next.r * TILE;
        const dx = tx - ant.x;
        const dy = ty - ant.y;
        if (Math.abs(dx) > 0.2) ant.facing = dx >= 0 ? 1 : -1;
        const dist = Math.hypot(dx, dy);
        const speed = ant.desiredState === 'SLEEP' ? 0.55 : 0.72;
        if (dist <= speed) {
          ant.x = tx;
          ant.y = ty;
          ant.path.shift();
          if (ant.path.length === 0) {
            ant.state = ant.desiredState || 'SLEEP';
            ant.workWait = 75 + Math.floor(Math.random() * 70);
          }
        } else {
          ant.x += (dx / dist) * speed;
          ant.y += (dy / dist) * speed;
          if (frameTick % 6 === 0 && PHEROMONES.length < 130 && ant.desiredState !== 'SLEEP') {
            PHEROMONES.push({ x: ant.x + 8, y: ant.y + 8, col: ant.body, life: 75 });
          }
        }
      } else {
        if (ant.desiredState) ant.state = ant.desiredState;
        if (ant.state !== 'SLEEP' && ant.workCircuit && ant.workCircuit.length > 1) {
          if (frameTick % 16 === 0 && WORK_FX.length < 80) {
            const fxKind = (ant.id === 'ast-scout' || ant.id === 'gate-guard' || ant.id === 'queen') ? 'ring' : 'spark';
            const fxCol = ant.id === 'queen' ? '#facc15' : (ant.id === 'ast-scout' ? '#38bdf8' : (ant.id === 'gate-guard' ? '#4ade80' : '#fbbf24'));
            WORK_FX.push({
              kind: fxKind,
              x: ant.x + 8 + ant.facing * 6,
              y: ant.y + 6,
              vx: fxKind === 'spark' ? (Math.random() - 0.5) * 1.4 : 0,
              vy: fxKind === 'spark' ? (-0.7 - Math.random() * 0.9) : 0,
              col: fxCol,
              life: fxKind === 'ring' ? 38 : 26,
              maxLife: fxKind === 'ring' ? 38 : 26
            });
          }
          ant.workWait = (ant.workWait || 80) - 1;
          if (ant.workWait <= 0) {
            ant.workIdx = ((ant.workIdx || 0) + 1) % ant.workCircuit.length;
            const nxtWp = ant.workCircuit[ant.workIdx];
            if (nxtWp) {
              sendAntTo(ant, nxtWp.c, nxtWp.r, ant.workBaseState || ant.state, ant.workEmotion || 'focused', ant.bubble || '', ant.workCarry || ant.carry, nxtWp.ch);
              ant.workWait = 85 + Math.floor(Math.random() * 65);
            }
          }
        }
      }
    });

    if (activeTab === 'dex') {
      drawDexViewport(frameTick);
      return;
    }

    drawAnimatedWorldDS(frameTick);

    ctx.fillStyle = '#07080c';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.translate(Math.round(cam.x), Math.round(cam.y));
    ctx.scale(cam.scale, cam.scale);
    ctx.drawImage(dsCanvas, 0, 0);
    ctx.restore();

    drawCrispAntsAndHUD(frameTick);
  } catch (err) {
    console.error(err);
  }
}

canvas.addEventListener('click', (ev) => {
  if (cam.moved) return;
  const rect = canvas.getBoundingClientRect();
  const mx = ev.clientX - rect.left;
  const my = ev.clientY - rect.top;

  let best = null;
  let bestDist = 34;
  ANTS.forEach(ant => {
    const p = project25D(ant.x + 8, ant.y + 8, 0);
    const scr = toScreen(p.x, p.y);
    const d = Math.hypot(scr.x - mx, (scr.y - 12 * cam.scale) - my);
    if (d < bestDist) {
      bestDist = d;
      best = ant;
    }
  });
  if (best) {
    selectedId = best.id;
    if (latestState) renderSidebar(latestState, latestState.active_model);
    return;
  }

  const sx = (mx - cam.x) / cam.scale;
  const sy = (my - cam.y) / cam.scale;
  const wpos = unproject25D(sx, sy);
  const tileC = Math.floor(wpos.x / TILE);
  const tileR = Math.floor(wpos.y / TILE);
  const hitChamber = CHAMBERS.find(ch => tileC >= ch.c1 && tileC <= ch.c2 && tileR >= ch.r1 && tileR <= ch.r2);
  if (hitChamber) {
    selectedId = hitChamber.id;
    if (latestState) renderSidebar(latestState, latestState.active_model);
  }
});

async function pollState() {
  try {
    const res = await fetch('/api/state');
    if (res.ok) {
      const data = await res.json();
      syncColonyBehavior(data);
      document.getElementById('clock-footer').textContent = 'Sincronizado: ' + new Date().toLocaleTimeString();
    }
  } catch (e) {
    document.getElementById('clock-footer').textContent = 'Esperando servidor local...';
  }
}

const _urlTab = new URLSearchParams(window.location.search).get('tab');
if (_urlTab && ['anthill', 'dex', 'tech'].includes(_urlTab)) {
  switchTab(_urlTab);
}
if (typeof ResizeObserver !== 'undefined') {
  const _cw = document.getElementById('canvas-wrap');
  if (_cw) new ResizeObserver(() => resizeCanvasViewport()).observe(_cw);
}
setInterval(pollState, 800);
pollState();
requestAnimationFrame(loop);
</script>
</body>
</html>
"""


def is_pid_alive(pid_str: str) -> bool:
    if not pid_str.isdigit():
        return False
    pid = int(pid_str)
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return False
    exit_code = ctypes.c_ulong()
    ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
    kernel32.CloseHandle(handle)
    return bool(ok and exit_code.value == 259)


def parse_ast_map(workspace_path: str) -> tuple[list[dict], dict]:
    map_file = Path(workspace_path) / ".agent_cache" / "CONTEXT_MAP.md"
    if not map_file.exists():
        return [], {"total_files": 0, "total_symbols": 0, "languages": []}
    files: list[dict] = []
    lang_counts: dict[str, int] = {}
    cur_file = ""
    sym_count = 0
    total_symbols = 0
    for ln in map_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ln.startswith("### `") and ln.endswith("`"):
            if cur_file:
                files.append({"file": cur_file, "symbols": sym_count})
                total_symbols += sym_count
                ext = Path(cur_file).suffix.lower() or "other"
                lang_counts[ext] = lang_counts.get(ext, 0) + 1
            cur_file = ln[5:-1]
            sym_count = 0
        elif ln.startswith("- `") and cur_file:
            sym_count += 1
    if cur_file:
        files.append({"file": cur_file, "symbols": sym_count})
        total_symbols += sym_count
        ext = Path(cur_file).suffix.lower() or "other"
        lang_counts[ext] = lang_counts.get(ext, 0) + 1
    langs_sorted = sorted(({"ext": k, "count": v} for k, v in lang_counts.items()), key=lambda x: -x["count"])[:8]
    summary = {"total_files": len(files), "total_symbols": total_symbols, "languages": langs_sorted}
    return files[:150], summary


def get_git_telemetry(workspace_path: str) -> dict:
    return get_cached_git_info(workspace_path, ttl_sec=5.0)


def inspect_toolchain() -> list[dict]:
    bins = [
        ("git", ["git"]),
        ("python", ["python"]),
        ("uv", ["uv"]),
        ("cargo", ["cargo"]),
        ("node", ["node"]),
        ("rg", ["rg"]),
        ("playwright", ["playwright"]),
        ("ollama", ["ollama"]),
        ("ffmpeg", ["ffmpeg"]),
        ("blender", ["blender"]),
        ("realesrgan", ["realesrgan-ncnn-vulkan", "upscayl-bin"]),
        ("edge-tts", ["edge-tts"]),
        ("rizin", ["rizin", "radare2", "r2"]),
        ("ghidra", ["analyzeHeadless", "analyzeHeadless.bat"]),
    ]
    return [{"name": label, "ok": any(bool(shutil.which(c)) for c in cmds)} for label, cmds in bins]


def inspect_cache_stats(workspace_path: str) -> dict[str, int]:
    base = Path(workspace_path) / ".agent_cache"
    buckets = ("research", "office", "3d", "audio", "media", "re", "science", "reflexion", "verify", "search", "web", "snapshots", "mcp")
    stats: dict[str, int] = {}
    for b in buckets:
        d = base / b
        stats[b] = sum(1 for p in d.rglob("*") if p.is_file()) if d.exists() else 0
    return stats


def inspect_context_budget(workspace_path: str) -> dict:
    map_file = Path(workspace_path) / ".agent_cache" / "CONTEXT_MAP.md"
    map_bytes = map_file.stat().st_size if map_file.exists() else 0
    prompt_file = get_runtime_dir() / "active_prompt.txt"
    prompt_txt = prompt_file.read_text(encoding="utf-8", errors="ignore") if prompt_file.exists() else ""
    return {
        "map_kb": round(map_bytes / 1024.0, 1),
        "map_tokens": int(map_bytes / 4),
        "prompt_tokens": int(len(prompt_txt) / 4),
        "prompt_preview": prompt_txt[:420].strip(),
    }


def delete_task_by_id(task_id: int) -> bool:
    db_file = get_profile_db_path()
    if not db_file.exists():
        return False
    try:
        conn = sqlite3.connect(str(db_file))
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False


def clean_noise_tasks_in_db(workspace_name: str) -> int:
    db_file = get_profile_db_path()
    if not db_file.exists():
        return 0
    removed = 0
    try:
        conn = sqlite3.connect(str(db_file))
        rows = conn.execute("SELECT id, title, status FROM tasks WHERE workspace = ? AND status != 'done'", (workspace_name,)).fetchall()
        for tid, title, _ in rows:
            if is_noise_task(str(title or "")):
                conn.execute("DELETE FROM tasks WHERE id = ?", (tid,))
                removed += 1
        conn.commit()
        conn.close()
    except Exception:
        return 0
    return removed
def workspace_seed(name: str) -> int:
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def parse_utc_age_sec(ts_str: str) -> int:
    if not ts_str:
        return 0
    try:
        dt = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        return max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
    except Exception:
        return 0


def enriched_ant_blueprints() -> list[dict]:
    out: list[dict] = []
    for bp in ANT_BLUEPRINTS:
        item = dict(bp)
        meta = MODEL_CATALOG.get(bp["id"])
        item["provider"] = str(meta["provider"]) if meta else ""
        out.append(item)
    return out


def build_live_payload() -> dict:
    mem = AgentMemory()
    router = AgentRouter(mem)
    workspaces = mem.list_workspaces()
    if not workspaces:
        default_sigs = detect_project_signals("", "generic", "IDLE", 0, 0, 0, 0, 0)
        return {
            "workspace": "sin-proyecto",
            "path": "",
            "stack": "generic",
            "seed": 1024,
            "stage": "IDLE",
            "stage_elapsed_sec": 0,
            "live_action_summary": "Sin proyectos registrados.",
            "active_task": None,
            "active_model": "gemini-neon",
            "auto_route_reason": "En espera",
            "routing_mode": "auto",
            "daemon_alive": False,
            "daemon_pid": "",
            "tokens_saved": 0,
            "pending_count": 0,
            "done_count": 0,
            "active_blueprints": select_chambers_for_project(default_sigs, force_all=False),
            "all_blueprints": select_chambers_for_project(default_sigs, force_all=True),
            "ant_blueprints": enriched_ant_blueprints(),
            "roster": [],
            "tool_metrics": {},
            "tasks": [],
            "waves": [],
            "findings": [],
            "ast_files": [],
            "git_dirty": [],
            "events": [],
        }

    active_name = mem.get_setting("active_workspace", workspaces[0]["name"])
    ws = mem.get_workspace(active_name) or workspaces[0]
    wname = ws["name"]
    wpath = ws["path"]
    stack = ws.get("stack", "generic")
    last_ev = mem.last_event(wname)
    stage = last_ev["kind"] if last_ev else "IDLE"
    stage_elapsed = parse_utc_age_sec(last_ev["created_at"]) if last_ev else 0

    daemon_pid_file = get_runtime_dir() / "daemon.pid"
    daemon_alive = False
    daemon_pid = ""
    if daemon_pid_file.exists():
        parts = daemon_pid_file.read_text(encoding="utf-8", errors="ignore").strip().split("|")
        if parts and is_pid_alive(parts[0]):
            daemon_alive = True
            daemon_pid = parts[0]

    tasks_list = mem.list_tasks(wname)[:50]
    in_progress_task = next((t for t in tasks_list if t["status"] == "in_progress"), None)
    active_task = in_progress_task or next((t for t in tasks_list if t["status"] == "pending"), None)
    noc_st = NOCTURNAL_SWARM.status()
    noc_on_ws = bool(noc_st.get("active")) and (not noc_st.get("workspace") or noc_st.get("workspace") == wname)
    if noc_on_ws:
        noc_phase = str(noc_st.get("phase") or "EXECUTING").upper()
        stage = "PLAN" if noc_phase == "PLANNING" else "PATCH"
        stage_elapsed = int(noc_st.get("elapsed_sec") or 0)
    elif in_progress_task:
        if stage in {"IDLE", "PASS"}:
            stage = "PATCH"
    elif not daemon_alive:
        if stage not in {"AST", "WAVE", "ROUTE", "PATCH", "PLAN", "GATE", "CHAT", "RESEARCH", "OFFICE", "MODEL3D", "AUDIO", "MEDIA", "RE", "SCIENCE", "REFLECT"} or stage_elapsed > 45:
            stage = "IDLE"
            stage_elapsed = 0
    task_text = active_task["title"] if active_task else ""

    rec = router.recommend_model_for_context(stack=stack, stage=stage, task_text=task_text)
    active_model = str(rec["model_id"])
    route_reason = str(rec["reason"])

    if stage in {"AST", "WAVE"}:
        summary = f"Forrajeo AST: Exploradora analizando estructura y firmas de {wname} (0 tokens)."
    elif stage in {"ROUTE", "PATCH"}:
        t_label = f"Tarea #{active_task['id']}: {active_task['title']}" if active_task else "auditoria tecnica"
        summary = f"Forrajeo activo: {active_model} ({route_reason}) sintetizando cambios para {t_label}."
    elif stage == "GATE":
        summary = f"Aduana Strict Gate detecto hallazgos; {active_model} corrigiendo antes del commit."
    elif stage == "CHAT":
        summary = f"Modelo {active_model} ({route_reason}) respondiendo consulta directa."
    elif stage == "PLAN":
        summary = f"Reina Myrmex y {active_model} planificando subtareas del forrajeo."
    elif stage == "RESEARCH":
        summary = last_ev["message"] if last_ev else "Erudita arXiv consultando bases cientificas (0 tokens)."
    elif stage == "OFFICE":
        summary = last_ev["message"] if last_ev else "Analista Ofimatica procesando documentos y datos (0 tokens)."
    elif stage == "MODEL3D":
        summary = last_ev["message"] if last_ev else "Escultora 3D generando mallas OBJ/GLB y mapas PBR (0 tokens)."
    elif stage == "AUDIO":
        summary = last_ev["message"] if last_ev else "Foley Acustica sintetizando SFX, locucion TTS o limpieza (0 tokens)."
    elif stage == "MEDIA":
        summary = last_ev["message"] if last_ev else "Restauradora HD procesando escalado GPU o inspeccion forense (0 tokens)."
    elif stage == "RE":
        summary = last_ev["message"] if last_ev else "Forense Binaria ejecutando analisis PE/ELF/WASM offline (0 tokens)."
    elif stage == "SCIENCE":
        summary = last_ev["message"] if last_ev else "Cuantica PennyLane ejecutando simulacion cientifica local (0 tokens)."
    elif stage == "REFLECT":
        summary = last_ev["message"] if last_ev else "Oraculo Reflexion auditando historial episodico (0 tokens)."
    elif stage == "PASS":
        summary = last_ev["message"] if last_ev else "Ultimo forrajeo completado y verificado."
    else:
        summary = f"Colonia en guardia sobre {wname}. Modelo recomendado: {active_model} ({route_reason})."

    counts = mem.count_tasks(wname)
    pending_total = counts["pending"] + counts["in_progress"]
    done_total = counts["done"]
    waves = mem.recent_waves(8)
    findings = mem.get_open_findings(wname)[:10]
    saved_tok = mem.total_tokens_saved(wname)

    signals = detect_project_signals(
        workspace_path=wpath,
        stack=stack,
        stage=stage,
        pending_count=pending_total,
        done_count=done_total,
        waves_count=len(waves),
        findings_count=len(findings),
        tokens_saved=saved_tok,
        has_api_keys=has_any_api_key(),
    )

    stats = mem.provider_stats()
    roster = []
    for r in router.roster_status():
        st = stats.get(r["name"], {})
        r["success_count"] = int(st.get("success_count", 0))
        r["fail_count"] = int(st.get("fail_count", 0))
        roster.append(r)

    ast_files, ast_summary = parse_ast_map(wpath)
    git_info = get_git_telemetry(wpath)
    enriched_tasks = [dict(t, is_noise=is_noise_task(str(t.get("title", "")))) for t in tasks_list]

    return {
        "workspace": wname,
        "path": wpath,
        "stack": stack,
        "seed": workspace_seed(wname),
        "stage": stage,
        "stage_elapsed_sec": stage_elapsed,
        "live_action_summary": summary,
        "active_task": active_task,
        "active_model": active_model,
        "auto_route_reason": route_reason,
        "routing_mode": mem.get_setting("routing_mode", "auto"),
        "daemon_alive": daemon_alive,
        "daemon_pid": daemon_pid,
        "pending_count": pending_total,
        "done_count": done_total,
        "tokens_saved": saved_tok,
        "active_blueprints": select_chambers_for_project(signals, force_all=False),
        "all_blueprints": select_chambers_for_project(signals, force_all=True),
        "ant_blueprints": enriched_ant_blueprints(),
        "roster": roster,
        "tool_metrics": mem.get_tool_metrics(),
        "tasks": enriched_tasks,
        "waves": waves,
        "findings": findings,
        "ast_files": ast_files,
        "ast_summary": ast_summary,
        "git_dirty": git_info["dirty"],
        "git_info": git_info,
        "toolchain": inspect_toolchain(),
        "cache_stats": inspect_cache_stats(wpath),
        "context_budget": inspect_context_budget(wpath),
        "active_rules": load_active_rules(wpath),
        "events": mem.recent_events(wname, limit=16),
    }


class AnthillHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            payload = json.dumps(build_live_payload(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path == "/api/model":
            query = parsed.query
            if query.startswith("set="):
                target = query.split("=", 1)[1]
                mem = AgentMemory()
                router = AgentRouter(mem)
                ok = router.set_active_model(target)
                self.send_response(200 if ok else 400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": ok, "active_model": router.active_model_id()}).encode("utf-8"))
                return

        if parsed.path == "/api/task":
            from urllib.parse import parse_qs

            qs = parse_qs(parsed.query)
            act = (qs.get("action") or [""])[0]
            mem = AgentMemory()
            wname = mem.get_setting("active_workspace", "")
            if act == "delete" and qs.get("id") and qs["id"][0].isdigit():
                ok_d = delete_task_by_id(int(qs["id"][0]))
                if ok_d and wname:
                    mem.emit_event(wname, "SYS", f"Tarea #{qs['id'][0]} eliminada desde Mapa Tecnico.")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": ok_d}).encode("utf-8"))
                return
            if act == "clean_noise" and wname:
                removed = clean_noise_tasks_in_db(wname)
                mem.emit_event(wname, "SYS", f"Limpieza anti-ruido: {removed} tareas basura eliminadas (0 tokens).")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True, "removed": removed}).encode("utf-8"))
                return

        if parsed.path == "/api/delta":
            from myrmex.core.delta_ast import run_delta_cmd
            mem = AgentMemory()
            workspaces = mem.list_workspaces()
            active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
            ws = mem.get_workspace(active_name) if active_name else None
            if ws:
                ok_d, msg_d = run_delta_cmd(ws["path"], "")
                mem.record_tool_use("DELTA_AST", "web_trigger")
                mem.emit_event(ws["name"], "AST" if ok_d else "ERROR", msg_d)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))
            return

        if parsed.path == "/api/verify":
            from myrmex.skills.verify_engine import run_verify

            mem = AgentMemory()
            workspaces = mem.list_workspaces()
            active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
            ws = mem.get_workspace(active_name) if active_name else None
            if ws:
                wname = ws["name"]
                wpath = ws["path"]
                mem.record_tool_use("VERIFY_GATE", "web_trigger")
                mem.emit_event(wname, "GATE", "Ejecutando verificacion determinista (/verify) desde Mapa Tecnico...")

                def _run_bg() -> None:
                    ok_v, msg_v = run_verify(wpath, "auto")
                    mem.emit_event(wname, "PASS" if ok_v else "GATE", msg_v)

                threading.Thread(target=_run_bg, daemon=True).start()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))
            return

        if parsed.path == "/mobile":
            body = MOBILE_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/api/mobile/state":
            from urllib.parse import parse_qs
            qs = parse_qs(parsed.query)
            pin_given = (qs.get("pin") or [""])[0]
            mdata = build_mobile_state(pin_given)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(mdata, ensure_ascii=False).encode("utf-8"))
            return

        if parsed.path == "/api/artifact":
            from urllib.parse import parse_qs
            qs = parse_qs(parsed.query)
            rel_p = (qs.get("path") or [""])[0]
            mem = AgentMemory()
            workspaces = mem.list_workspaces()
            active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
            ws = mem.get_workspace(active_name) if active_name else None
            target = resolve_safe_artifact(ws["path"], rel_p) if ws else None
            if target:
                ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                raw_b = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                self.wfile.write(raw_b)
            else:
                self.send_response(404)
                self.end_headers()
            return

        if parsed.path == "/api/system/version":
            vinfo = get_local_version_info()
            payload_v = {"version": str(vinfo.get("version", "")), "profile": get_active_profile(), "pid": os.getpid()}
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(payload_v, ensure_ascii=False).encode("utf-8"))
            return

        if parsed.path == "/api/desktop/bootstrap":
            from urllib.parse import parse_qs
            qs = parse_qs(parsed.query)
            sid = int(qs["session_id"][0]) if qs.get("session_id") and qs["session_id"][0].isdigit() else 0
            data = build_desktop_bootstrap(sid)
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(json.dumps(data, ensure_ascii=False).encode("utf-8"))
            return

        if parsed.path == "/anthill":
            body = HTML_PAGE.encode("utf-8")
        else:
            body = DESKTOP_HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            payload = {}

        result: dict = {"ok": False, "error": "Ruta POST desconocida."}
        if parsed.path == "/api/system/shutdown":
            if self.client_address and self.client_address[0] in {"127.0.0.1", "::1"}:
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(b'{"ok":true,"message":"Cerrando Myrmex Studio..."}')
                threading.Timer(0.2, lambda: os._exit(0)).start()
                return
            result = {"ok": False, "error": "Solo permitido desde localhost."}
        elif parsed.path == "/api/desktop/nocturnal":
            result = handle_nocturnal_api(payload)
        elif parsed.path == "/api/desktop/chat":
            result = handle_desktop_chat(payload)
        elif parsed.path == "/api/desktop/settings":
            result = handle_desktop_settings(payload)
        elif parsed.path == "/api/desktop/sessions":
            act = str(payload.get("action", ""))
            if act == "create":
                s = create_session(str(payload.get("workspace", "default")), str(payload.get("title", "Nueva conversacion")))
                result = {"ok": True, "session": s}
            elif act == "delete":
                result = {"ok": delete_session(int(payload.get("session_id", 0)))}
            elif act == "rename":
                result = {"ok": rename_session(int(payload.get("session_id", 0)), str(payload.get("title", "")))}
        elif parsed.path == "/api/desktop/projects":
            act = str(payload.get("action", ""))
            if act == "create":
                ok_p, msg_p = register_or_create_project(
                    str(payload.get("name", "")),
                    str(payload.get("path", "")),
                    str(payload.get("stack", "")),
                    bool(payload.get("init_git", False)),
                )
                result = {"ok": ok_p, "message": msg_p}
            elif act == "switch":
                mem = AgentMemory()
                target_ws = str(payload.get("name", ""))
                if mem.get_workspace(target_ws):
                    mem.set_setting("active_workspace", target_ws)
                    result = {"ok": True, "message": f"Cambiado a {target_ws}"}
                else:
                    result = {"ok": False, "message": "Proyecto no encontrado."}

        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))


def is_port_open(port: int = DEFAULT_PORT) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        return s.connect_ex(("127.0.0.1", port)) == 0


def serve_forever(port: int = DEFAULT_PORT) -> None:
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    server = ThreadingHTTPServer(("0.0.0.0", port), AnthillHandler)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        PID_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    if "--open" in sys.argv and not is_port_open(DEFAULT_PORT):
        url = "http:" + chr(47) * 2 + "127.0.0.1:" + str(DEFAULT_PORT)
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    serve_forever(DEFAULT_PORT)