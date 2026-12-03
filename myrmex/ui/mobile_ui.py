from __future__ import annotations

MOBILE_HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Myrmex Pocket · Monitor Móvil</title>
<style>
  :root {
    --bg: #0c0907;
    --card: #16100c;
    --border: #332319;
    --amber: #f59e0b;
    --neon: #4ade80;
    --cyan: #38bdf8;
    --coral: #fb7185;
    --text: #f5efe6;
    --muted: #a69588;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    padding: 14px 14px 86px 14px;
    font-size: 14px;
  }
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 14px;
  }
  .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 16px; color: var(--amber); }
  .pill {
    padding: 4px 10px;
    border-radius: 99px;
    font-size: 11px;
    font-weight: 600;
    background: #1f1610;
    border: 1px solid var(--border);
    color: var(--neon);
  }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px;
    margin-bottom: 12px;
  }
  .card-title {
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    color: var(--muted);
    margin-bottom: 6px;
    font-weight: 700;
  }
  .big-val { font-size: 20px; font-weight: 700; color: var(--text); }
  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 12px; }
  .btn {
    width: 100%;
    padding: 11px 12px;
    border-radius: 10px;
    border: 1px solid var(--border);
    background: #221710;
    color: var(--text);
    font-weight: 600;
    font-size: 13px;
    cursor: pointer;
  }
  .btn.amber { background: #d97706; border-color: #f59e0b; color: #0c0907; }
  .btn.stop { background: #be123c; border-color: #fb7185; color: #fff; }
  .ev-row {
    padding: 8px 0;
    border-bottom: 1px dashed #291c14;
    font-size: 12.5px;
    line-height: 1.4;
    color: var(--muted);
  }
  .ev-row strong { color: var(--cyan); }
  .chat-bar {
    position: fixed;
    left: 0; right: 0; bottom: 0;
    background: #120c09;
    border-top: 1px solid var(--border);
    padding: 10px 12px;
    display: flex;
    gap: 8px;
  }
  .chat-in {
    flex: 1;
    background: #1c140f;
    border: 1px solid var(--border);
    border-radius: 99px;
    padding: 10px 14px;
    color: var(--text);
    font-size: 14px;
    outline: none;
  }
  .send-btn {
    background: var(--amber);
    color: #0c0907;
    border: none;
    border-radius: 99px;
    padding: 0 18px;
    font-weight: 700;
    font-size: 14px;
  }
  .pin-box {
    max-width: 340px;
    margin: 60px auto;
    text-align: center;
  }
</style>
</head>
<body>
<div id="pin-gate" class="card pin-box" style="display:none;">
  <div style="font-size:28px; margin-bottom:8px;">🐜</div>
  <h3 style="margin-bottom:6px;">Myrmex Pocket · PIN Requerido</h3>
  <p style="font-size:12px; color:var(--muted); margin-bottom:12px;">Ingresa el PIN de 4 digitos configurado en Settings.</p>
  <input id="pin-in" class="chat-in" type="password" inputmode="numeric" maxlength="6" placeholder="PIN" style="width:100%; text-align:center; margin-bottom:10px;">
  <button class="btn amber" onclick="unlockPin()">Desbloquear</button>
</div>

<div id="app-body">
  <div class="header">
    <div class="brand"><span>🐜</span><span>Myrmex Pocket</span></div>
    <span class="pill" id="m-stage">EN GUARDIA</span>
  </div>

  <div class="card">
    <div class="card-title">Proyecto Activo & Casta Lider</div>
    <div class="big-val" id="m-ws">Cargando...</div>
    <div style="font-size:12px; color:var(--cyan); margin-top:4px;" id="m-model">Modelo: auto</div>
  </div>

  <div class="grid-2">
    <div class="card" style="margin:0;">
      <div class="card-title">Tokens Ahorrados</div>
      <div class="big-val" style="color:var(--neon);" id="m-tok">~0</div>
    </div>
    <div class="card" style="margin:0;">
      <div class="card-title">Cola de Tareas</div>
      <div class="big-val" style="color:var(--amber);" id="m-tasks">0 pend</div>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Modo Nocturno Autonomo</div>
    <div style="font-size:13px; margin-bottom:10px; line-height:1.4;" id="m-noc-text">En espera</div>
    <button class="btn amber" id="m-noc-btn" onclick="toggleNocturnal()">Iniciar Modo Nocturno</button>
  </div>

  <div class="grid-2">
    <button class="btn" onclick="remoteCmd('/delta')">⚡ Delta AST</button>
    <button class="btn" onclick="remoteCmd('/verify')">🛡 Verify</button>
  </div>

  <div class="card">
    <div class="card-title">Actividad en Vivo</div>
    <div id="m-events"></div>
  </div>
</div>

<div class="chat-bar" id="chat-bar">
  <input class="chat-in" id="m-chat-in" placeholder="Orden o consulta rapida al nido...">
  <button class="send-btn" onclick="sendMobileMsg()">Enviar</button>
</div>

<script>
let savedPin = localStorage.getItem('myrmex_pin') || '';
let nocActive = false;

function unlockPin() {
  savedPin = document.getElementById('pin-in').value.trim();
  localStorage.setItem('myrmex_pin', savedPin);
  refreshMobile();
}

async function refreshMobile() {
  try {
    const res = await fetch('/api/mobile/state?pin=' + encodeURIComponent(savedPin));
    const data = await res.json();
    if (data.locked) {
      document.getElementById('pin-gate').style.display = 'block';
      document.getElementById('app-body').style.display = 'none';
      document.getElementById('chat-bar').style.display = 'none';
      return;
    }
    document.getElementById('pin-gate').style.display = 'none';
    document.getElementById('app-body').style.display = 'block';
    document.getElementById('chat-bar').style.display = 'flex';

    document.getElementById('m-ws').textContent = data.workspace;
    document.getElementById('m-model').textContent = `Casta: ${data.active_model} (${data.route_reason})`;
    document.getElementById('m-stage').textContent = data.stage;
    document.getElementById('m-tok').textContent = '~' + (data.tokens_saved || 0).toLocaleString();
    document.getElementById('m-tasks').textContent = `${data.pending_count} pend · ${data.done_count} ok`;

    const noc = data.nocturnal || {};
    nocActive = Boolean(noc.active);
    document.getElementById('m-noc-text').textContent = nocActive
      ? `ACTIVO (${noc.elapsed_sec}s): ${noc.current_task} [${noc.current_model}]`
      : (noc.last_note || 'Listo para trabajar de noche sin supervision.');
    const nBtn = document.getElementById('m-noc-btn');
    nBtn.textContent = nocActive ? 'Detener Modo Nocturno' : 'Iniciar Modo Nocturno';
    nBtn.className = nocActive ? 'btn stop' : 'btn amber';

    document.getElementById('m-events').innerHTML = (data.events || []).slice().reverse().slice(0, 8).map(e =>
      `<div class="ev-row"><strong>[${e.kind}]</strong> ${e.message}</div>`
    ).join('');
  } catch (e) {}
}

async function toggleNocturnal() {
  await fetch('/api/desktop/nocturnal', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: nocActive ? 'stop' : 'start', pin: savedPin })
  });
  refreshMobile();
}

async function remoteCmd(cmd) {
  await fetch('/api/desktop/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: cmd, mode: 'chat', session_id: 0, pin: savedPin })
  });
  refreshMobile();
}

async function sendMobileMsg() {
  const inp = document.getElementById('m-chat-in');
  const txt = inp.value.trim();
  if (!txt) return;
  inp.value = '';
  await fetch('/api/desktop/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: txt, mode: 'chat', session_id: 0, pin: savedPin })
  });
  refreshMobile();
}

setInterval(refreshMobile, 1500);
refreshMobile();
</script>
</body>
</html>
"""
