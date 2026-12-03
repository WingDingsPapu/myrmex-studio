from __future__ import annotations
from myrmex.ui.colony_view import build_colony_25d_bundle

try:
    from myrmex.skills.asset_svg_engine import CASTE_SPECS, render_colony_icons_svg
except Exception:
    CASTE_SPECS = []
    render_colony_icons_svg = None


def _badge_svg(inner: str, glow: str, size: int = 18) -> str:
    return (
        f'<span class="nav-svg-badge" style="--badge-glow:{glow};">'
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">{inner}</svg>'
        f'</span>'
    )


def _build_ui_assets() -> dict[str, str]:
    caste_svgs = render_colony_icons_svg(size=30, glow=True) if render_colony_icons_svg else {}
    caste_strip_svgs = render_colony_icons_svg(size=38, glow=True) if render_colony_icons_svg else {}

    queen_brand = caste_svgs.get("queen") or (
        '<svg width="30" height="30" viewBox="0 0 64 64" fill="none">'
        '<polygon points="32,3 57,17 57,47 32,61 7,47 7,17" fill="#231507" stroke="#fbbf24" stroke-width="2.2"/>'
        '<circle cx="32" cy="24" r="6" fill="#f59e0b"/>'
        '<ellipse cx="32" cy="43" rx="9" ry="10" fill="#d97706"/>'
        '</svg>'
    )
    anthill_emblem = caste_svgs.get("patch_worker") or _badge_svg(
        '<ellipse cx="12" cy="16" rx="4.5" ry="4.5" stroke="#34d399"/><circle cx="12" cy="8" r="2.8" stroke="#67e8f9"/>'
        '<path d="M8 12 L4 10 M16 12 L20 10 M8 16 L4 18 M16 16 L20 18" stroke="#34d399"/>',
        "#34d399",
    )

    strip_parts: list[str] = []
    for sp in CASTE_SPECS:
        cid = sp["id"]
        svg_s = caste_strip_svgs.get(cid, "")
        strip_parts.append(
            f'<div class="caste-svg-chip" title="{sp["role"]}" onclick="runStudioCmd(\'/icons {cid}\')">'
            f'{svg_s}<span>{sp["name"]}</span></div>'
        )

    return {
        "__SVG_BRAND__": f'<span class="brand-svg-wrap">{queen_brand}</span>',
        "__SVG_PROJ__": _badge_svg(
            '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" stroke="#fbbf24"/>'
            '<path d="M12 11v4M10 13h4" stroke="#fde047"/>',
            "#f59e0b",
            15,
        ),
        "__SVG_FREE__": _badge_svg(
            '<path d="M5 19C6 11 12 5 20 4c-1 8-7 14-15 15z" stroke="#34d399"/>'
            '<path d="M5 19l7-7" stroke="#67e8f9"/>',
            "#34d399",
            15,
        ),
        "__SVG_CHAT__": _badge_svg(
            '<path d="M4 6a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H9l-5 4V6z" stroke="#38bdf8"/>'
            '<path d="M8 9h8M8 13h5" stroke="#a5f3fc"/>',
            "#38bdf8",
        ),
        "__SVG_SKILLS__": _badge_svg(
            '<path d="M9 3h6M10 3v5l-5 9a2 2 0 0 0 1.7 3h10.6A2 2 0 0 0 19 17l-5-9V3" stroke="#c084fc"/>'
            '<path d="M7.5 15h9" stroke="#34d399"/>',
            "#c084fc",
        ),
        "__SVG_NOCTURNAL__": _badge_svg(
            '<path d="M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z" stroke="#22d3ee"/>'
            '<circle cx="17" cy="6" r="1.2" fill="#34d399" stroke="none"/>'
            '<circle cx="20" cy="9" r="0.9" fill="#67e8f9" stroke="none"/>',
            "#22d3ee",
        ),
        "__SVG_MODELS__": _badge_svg(
            '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z" stroke="#fbbf24"/>'
            '<path d="M8 14l2.5-3 2.5 2 3-4" stroke="#34d399"/>',
            "#fbbf24",
        ),
        "__SVG_AUTO__": _badge_svg(
            '<polygon points="13 2 4 14 11 14 10 22 20 10 13 10 13 2" stroke="#f59e0b"/>',
            "#f59e0b",
        ),
        "__SVG_RULES__": _badge_svg(
            '<path d="M12 3l7 3v5c0 4.6-3 8.3-7 10-4-1.7-7-5.4-7-10V6l7-3z" stroke="#34d399"/>'
            '<path d="M9 12l2 2 4-4" stroke="#a7f3d0"/>',
            "#34d399",
        ),
        "__SVG_ANTHILL__": f'<span class="nav-svg-badge caste-mini" style="--badge-glow:#34d399;">{anthill_emblem}</span>',
        "__SVG_MOBILE__": _badge_svg(
            '<rect x="6" y="2.5" width="12" height="19" rx="2.5" stroke="#38bdf8"/>'
            '<line x1="10.5" y1="18" x2="13.5" y2="18" stroke="#67e8f9"/>',
            "#38bdf8",
        ),
        "__SVG_SETTINGS__": _badge_svg(
            '<circle cx="12" cy="12" r="3" stroke="#fbbf24"/>'
            '<path d="M12 3v2.2M12 18.8V21M4.2 7.5l1.9 1.1M17.9 15.4l1.9 1.1M4.2 16.5l1.9-1.1M17.9 8.6l1.9-1.1" stroke="#f59e0b"/>',
            "#f59e0b",
        ),
        "__CASTE_STRIP_HTML__": "".join(strip_parts),
    }


_DESKTOP_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Myrmex · Hogar de la Colonia</title>
<style>
  :root, [data-theme="formicarium"] {
    --bg-app: #0c0907;
    --bg-sidebar: #130e0b;
    --bg-surface: #1a130e;
    --bg-hover: #251b14;
    --bg-input: #17110c;
    --border: #33241a;
    --border-hi: #543b2a;
    --text: #f6efe6;
    --muted: #a69586;
    --accent: #f59e0b;
    --accent-fg: #120b05;
    --neon: #4ade80;
    --cyan: #38bdf8;
    --coral: #fb7185;
    --glow: rgba(245, 158, 11, 0.16);
  }
  [data-theme="obsidian"] {
    --bg-app: #0a0a0c;
    --bg-sidebar: #111114;
    --bg-surface: #16161a;
    --bg-hover: #1e1e24;
    --bg-input: #141418;
    --border: #24242b;
    --border-hi: #363644;
    --text: #eceef2;
    --muted: #8b8d98;
    --accent: #3b82f6;
    --accent-fg: #ffffff;
    --neon: #39ff14;
    --cyan: #38bdf8;
    --coral: #fb7185;
    --glow: rgba(59, 130, 246, 0.16);
  }
  [data-theme="unova"] {
    --bg-app: #080a10;
    --bg-sidebar: #0e121b;
    --bg-surface: #141926;
    --bg-hover: #1c2336;
    --bg-input: #111622;
    --border: #263047;
    --border-hi: #3b4b6e;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #39ff14;
    --accent-fg: #050a05;
    --neon: #39ff14;
    --cyan: #38bdf8;
    --coral: #fb7185;
    --glow: rgba(57, 255, 20, 0.16);
  }
  [data-theme="biolume"] {
    --bg-app: #060b09;
    --bg-sidebar: #0b1410;
    --bg-surface: #101d17;
    --bg-hover: #172921;
    --bg-input: #0e1914;
    --border: #1e382c;
    --border-hi: #2f5745;
    --text: #ecfdf5;
    --muted: #8fb3a2;
    --accent: #10b981;
    --accent-fg: #04120c;
    --neon: #34d399;
    --cyan: #22d3ee;
    --coral: #fb7185;
    --glow: rgba(16, 185, 129, 0.16);
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg-app);
    color: var(--text);
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, 'Inter', sans-serif;
    height: 100vh;
    display: flex;
    overflow: hidden;
    font-size: 13px;
  }
  .sidebar {
    width: 284px;
    min-width: 284px;
    background: var(--bg-sidebar);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    transition: width 0.18s ease, min-width 0.18s ease;
  }
  .sidebar.collapsed { width: 0; min-width: 0; overflow: hidden; border-right: none; }
  .sb-top {
    padding: 12px 12px 8px 12px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .sb-brand {
    display: flex;
    align-items: center;
    gap: 9px;
    font-weight: 700;
    font-size: 14.5px;
    letter-spacing: 0.2px;
  }
  .sb-sub-tag { font-size: 10px; color: var(--accent); font-weight: 600; display: block; }
  .icon-btn {
    background: transparent;
    border: 1px solid transparent;
    color: var(--muted);
    width: 28px;
    height: 28px;
    border-radius: 6px;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
  }
  .icon-btn:hover { background: var(--bg-hover); color: var(--text); }
  .sb-dual-new {
    padding: 4px 12px 8px 12px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
  }
  .btn-new-chat {
    background: var(--bg-surface);
    border: 1px solid var(--border-hi);
    color: var(--text);
    padding: 7px 9px;
    border-radius: 8px;
    cursor: pointer;
    font-size: 12px;
    font-weight: 600;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
  }
  .btn-new-chat:hover { background: var(--bg-hover); border-color: var(--accent); }
  .btn-new-chat.free { border-color: #1f4d36; color: var(--neon); }

  .sb-nav { padding: 2px 8px 8px 8px; display: flex; flex-direction: column; gap: 2px; }
  .nav-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 7px 10px;
    border-radius: 7px;
    color: var(--muted);
    cursor: pointer;
    font-size: 12.5px;
    border: none;
    background: transparent;
    width: 100%;
    text-align: left;
  }
  .nav-item:hover { background: var(--bg-hover); color: var(--text); }
  .nav-item.active { background: var(--bg-hover); color: var(--text); font-weight: 600; border-left: 3px solid var(--accent); }
  .nav-left { display: flex; align-items: center; gap: 9px; }
  .brand-svg-wrap {
    width: 32px;
    height: 32px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    filter: drop-shadow(0 0 8px rgba(251, 191, 36, 0.45));
  }
  .nav-svg-badge {
    width: 20px;
    height: 20px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    filter: drop-shadow(0 0 5px var(--badge-glow, rgba(56, 189, 248, 0.55)));
    transition: transform 0.16s ease, filter 0.16s ease;
  }
  .nav-svg-badge.caste-mini svg { width: 20px; height: 20px; }
  .nav-item:hover .nav-svg-badge, .nav-item.active .nav-svg-badge {
    transform: scale(1.09);
    filter: drop-shadow(0 0 9px var(--badge-glow, rgba(56, 189, 248, 0.85)));
  }
  .mini-svg-ic {
    width: 14px;
    height: 14px;
    vertical-align: -2px;
    margin-right: 4px;
    display: inline-block;
    filter: drop-shadow(0 0 4px rgba(56, 189, 248, 0.45));
  }
  .caste-svg-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    max-width: 1180px;
  }
  .caste-svg-chip {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 11px;
    border-radius: 10px;
    background: var(--bg-surface);
    border: 1px solid var(--border-hi);
    font-size: 11.5px;
    font-weight: 600;
    color: var(--text);
    cursor: pointer;
  }
  .caste-svg-chip:hover { border-color: var(--accent); background: var(--bg-hover); }
  .elo-stack-bar { display: flex; flex-wrap: wrap; gap: 7px; }
  .elo-stack-chip {
    background: var(--bg-surface);
    border: 1px solid var(--border-hi);
    color: var(--muted);
    padding: 5px 11px;
    border-radius: 99px;
    font-size: 11.5px;
    font-weight: 600;
    cursor: pointer;
  }
  .elo-stack-chip:hover { color: var(--text); border-color: var(--cyan); }
  .elo-stack-chip.active {
    background: rgba(56, 189, 248, 0.16);
    border-color: var(--cyan);
    color: var(--cyan);
    box-shadow: 0 0 10px rgba(56, 189, 248, 0.25);
  }
  .elo-spotlight {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.14), rgba(16, 185, 129, 0.10));
    border: 1px solid var(--accent);
    border-radius: 12px;
    padding: 14px 16px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 12px;
    max-width: 1180px;
    box-shadow: 0 8px 26px var(--glow);
  }
  .elo-row-card {
    display: grid;
    grid-template-columns: 44px minmax(170px, 1.3fr) minmax(150px, 1.4fr) 110px 92px;
    align-items: center;
    gap: 10px;
    padding: 9px 12px;
    background: var(--bg-app);
    border: 1px solid var(--border);
    border-radius: 9px;
    font-size: 12px;
  }
  .elo-row-card.top1 { border-color: var(--accent); box-shadow: 0 0 14px var(--glow); }
  .elo-rank-badge {
    width: 32px;
    height: 26px;
    border-radius: 7px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-weight: 800;
    font-size: 11.5px;
    background: var(--bg-hover);
    color: var(--muted);
    border: 1px solid var(--border-hi);
  }
  .elo-rank-badge.r1 { background: rgba(251, 191, 36, 0.2); color: #fde047; border-color: #fbbf24; }
  .elo-rank-badge.r2 { background: rgba(56, 189, 248, 0.18); color: #7dd3fc; border-color: #38bdf8; }
  .elo-rank-badge.r3 { background: rgba(52, 211, 153, 0.18); color: #6ee7b7; border-color: #34d399; }
  .elo-bar-track {
    width: 100%;
    height: 7px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.07);
    overflow: hidden;
    margin-top: 4px;
  }
  .elo-bar-fill {
    height: 100%;
    border-radius: 99px;
    background: linear-gradient(90deg, var(--cyan), var(--neon));
  }
  .nav-pill {
    font-size: 10px;
    padding: 1px 6px;
    border-radius: 99px;
    background: rgba(74, 222, 128, 0.14);
    color: var(--neon);
    font-weight: 700;
  }
  .nav-pill.noc { background: rgba(245, 158, 11, 0.2); color: var(--accent); }
  .sb-scroll {
    flex: 1;
    overflow-y: auto;
    padding: 6px 8px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .sb-section-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 8px 4px 8px;
    font-size: 10.5px;
    font-weight: 700;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }
  .proj-group { margin-bottom: 5px; }
  .proj-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 6px 8px;
    border-radius: 7px;
    cursor: pointer;
    color: var(--text);
    opacity: 0.85;
    font-weight: 500;
  }
  .proj-row:hover { background: var(--bg-hover); opacity: 1; }
  .proj-row.active-proj { background: var(--bg-hover); opacity: 1; color: var(--accent); }
  .proj-sub-list { padding-left: 12px; margin-top: 2px; display: flex; flex-direction: column; gap: 1px; }
  .conv-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 5px 8px;
    border-radius: 6px;
    cursor: pointer;
    color: var(--muted);
    font-size: 12px;
    gap: 6px;
  }
  .conv-row:hover { background: var(--bg-hover); color: var(--text); }
  .conv-row.active-conv { background: var(--bg-surface); color: var(--text); border: 1px solid var(--border); }
  .conv-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
  .conv-del {
    opacity: 0;
    background: transparent;
    border: none;
    color: var(--coral);
    cursor: pointer;
    font-size: 12px;
    padding: 0 4px;
  }
  .conv-row:hover .conv-del { opacity: 1; }
  .sb-footer {
    border-top: 1px solid var(--border);
    padding: 8px;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .main { flex: 1; display: flex; flex-direction: column; min-width: 0; background: var(--bg-app); }
  .topbar {
    height: 46px;
    border-bottom: 1px solid var(--border);
    padding: 0 14px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    background: var(--bg-sidebar);
  }
  .tb-left, .tb-right { display: flex; align-items: center; gap: 8px; }
  .status-chip {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 99px;
    padding: 3px 10px;
    font-size: 11px;
    color: var(--muted);
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .status-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--neon); }
  .status-dot.busy { background: var(--accent); }
  .btn-pill {
    background: var(--bg-surface);
    border: 1px solid var(--border-hi);
    color: var(--text);
    padding: 5px 11px;
    border-radius: 99px;
    font-size: 11.5px;
    cursor: pointer;
    font-weight: 500;
  }
  .btn-pill:hover { border-color: var(--accent); color: var(--accent); }
  .btn-pill.primary { background: var(--accent); border-color: var(--accent); color: var(--accent-fg); font-weight: 700; }

  .stage { flex: 1; position: relative; display: flex; flex-direction: column; min-height: 0; }
  .view-pane { flex: 1; display: flex; flex-direction: column; min-height: 0; }
  .hidden { display: none !important; }

  .chat-scroll {
    flex: 1;
    overflow-y: auto;
    padding: 22px 20px 14px 20px;
    display: flex;
    flex-direction: column;
    align-items: center;
  }
  .welcome-box {
    margin: auto;
    text-align: center;
    max-width: 680px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12px;
  }
  .mascot-card {
    width: 82px;
    height: 82px;
    border-radius: 22px;
    background: radial-gradient(circle at 35% 30%, var(--bg-hover), var(--bg-surface));
    border: 1px solid var(--border-hi);
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 14px 36px var(--glow);
    animation: floatMascot 3.6s ease-in-out infinite;
  }
  @keyframes floatMascot {
    0%, 100% { transform: translateY(0px); }
    50% { transform: translateY(-5px); }
  }
  .welcome-title { font-size: 24px; font-weight: 700; color: var(--text); }
  .welcome-sub { font-size: 13px; color: var(--muted); line-height: 1.45; }
  .quick-chips { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-top: 6px; }
  .q-chip {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 6px 12px;
    border-radius: 99px;
    font-size: 12px;
    cursor: pointer;
  }
  .q-chip:hover { border-color: var(--accent); color: var(--accent); background: var(--bg-hover); }

  .msg-thread { width: 100%; max-width: 840px; display: flex; flex-direction: column; gap: 15px; }
  .msg-row { display: flex; flex-direction: column; gap: 4px; }
  .msg-row.user { align-items: flex-end; }
  .msg-row.assistant, .msg-row.system { align-items: flex-start; }
  .msg-meta { font-size: 11px; color: var(--muted); padding: 0 4px; }
  .msg-bubble {
    max-width: 88%;
    padding: 11px 15px;
    border-radius: 13px;
    line-height: 1.55;
    font-size: 13.5px;
    white-space: pre-wrap;
    word-break: break-word;
  }
  .msg-row.user .msg-bubble { background: var(--bg-hover); border: 1px solid var(--border-hi); color: var(--text); }
  .msg-row.assistant .msg-bubble { background: var(--bg-surface); border: 1px solid var(--border); color: var(--text); }
  .msg-row.system .msg-bubble { background: rgba(74, 222, 128, 0.08); border: 1px solid rgba(74, 222, 128, 0.3); color: var(--neon); font-size: 12px; }
  .msg-bubble code {
    background: rgba(0, 0, 0, 0.35);
    padding: 1px 5px;
    border-radius: 4px;
    font-family: 'Cascadia Code', Consolas, monospace;
    font-size: 12px;
    color: var(--cyan);
  }
  .code-card {
    background: #090a0e;
    border: 1px solid var(--border-hi);
    border-radius: 8px;
    margin: 8px 0;
    overflow: hidden;
  }
  .code-head {
    background: #13151d;
    padding: 4px 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 11px;
    color: var(--muted);
    border-bottom: 1px solid #222634;
  }
  .copy-btn {
    background: #1f2433;
    border: 1px solid #32394f;
    color: var(--text);
    padding: 2px 8px;
    border-radius: 4px;
    font-size: 10.5px;
    cursor: pointer;
  }
  .code-body {
    padding: 10px 12px;
    overflow-x: auto;
    font-family: 'Cascadia Code', Consolas, monospace;
    font-size: 12px;
    line-height: 1.45;
  }
  .diff-add { color: #4ade80; background: rgba(74, 222, 128, 0.1); display: block; }
  .diff-del { color: #fb7185; background: rgba(251, 113, 133, 0.1); display: block; }
  .diff-hunk { color: #38bdf8; display: block; }

  .composer-outer { padding: 10px 20px 18px 20px; display: flex; justify-content: center; position: relative; }
  .composer-box {
    width: 100%;
    max-width: 840px;
    background: var(--bg-input);
    border: 1px solid var(--border-hi);
    border-radius: 15px;
    padding: 10px 13px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    box-shadow: 0 12px 34px rgba(0, 0, 0, 0.45);
    position: relative;
  }
  .composer-box:focus-within { border-color: var(--accent); }
  .comp-top { display: flex; align-items: center; gap: 9px; font-size: 12px; color: var(--muted); flex-wrap: wrap; }
  .inline-select {
    background: transparent;
    border: 1px solid transparent;
    color: var(--text);
    font-family: inherit;
    font-size: 12px;
    padding: 3px 6px;
    border-radius: 6px;
    cursor: pointer;
  }
  .inline-select:hover { background: var(--bg-hover); }
  .inline-select option { background: #141418; color: #f3f4f6; }
  textarea#chat-input {
    width: 100%;
    background: transparent;
    border: none;
    color: var(--text);
    font-family: inherit;
    font-size: 14px;
    resize: none;
    min-height: 44px;
    max-height: 180px;
    outline: none;
    line-height: 1.45;
  }
  .comp-bot { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .comp-bot-left, .comp-bot-right { display: flex; align-items: center; gap: 6px; }
  .btn-send {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    border: none;
    background: var(--accent);
    color: var(--accent-fg);
    cursor: pointer;
    font-weight: 800;
    font-size: 16px;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .btn-send:hover { transform: scale(1.05); }
  .btn-send.stop { background: var(--coral); color: #fff; }

  .suggest-pop {
    position: absolute;
    bottom: 100%;
    left: 12px;
    right: 12px;
    margin-bottom: 6px;
    background: var(--bg-surface);
    border: 1px solid var(--border-hi);
    border-radius: 10px;
    max-height: 220px;
    overflow-y: auto;
    padding: 4px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.75);
    z-index: 30;
  }
  .suggest-item { padding: 6px 10px; border-radius: 6px; cursor: pointer; display: flex; justify-content: space-between; font-size: 12px; }
  .suggest-item:hover { background: var(--bg-hover); }

  .panel-scroll { flex: 1; overflow-y: auto; padding: 20px 26px; display: flex; flex-direction: column; gap: 16px; }
  .panel-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; max-width: 1180px; }
  .panel-grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; max-width: 1180px; }
  .desk-card {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 15px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .desk-card h3 { font-size: 14px; font-weight: 700; color: var(--text); }
  .desk-card p { font-size: 12px; color: var(--muted); line-height: 1.45; }
  .field-row { display: flex; gap: 8px; }
  .text-in {
    flex: 1;
    background: var(--bg-app);
    border: 1px solid var(--border-hi);
    border-radius: 7px;
    color: var(--text);
    padding: 7px 10px;
    font-family: inherit;
    font-size: 12.5px;
  }
  .text-in:focus { outline: none; border-color: var(--accent); }
  .btn-act {
    background: var(--bg-hover);
    border: 1px solid var(--border-hi);
    color: var(--text);
    padding: 7px 12px;
    border-radius: 7px;
    cursor: pointer;
    font-size: 12px;
    font-weight: 600;
  }
  .btn-act:hover { border-color: var(--accent); color: var(--accent); }
  .btn-act.green { background: rgba(74, 222, 128, 0.14); border-color: var(--neon); color: var(--neon); }
  .btn-act.amber { background: var(--accent); border-color: var(--accent); color: var(--accent-fg); }
  .list-line {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 7px 10px;
    background: var(--bg-app);
    border: 1px solid var(--border);
    border-radius: 7px;
    font-size: 12px;
    gap: 8px;
  }
  .art-preview {
    background: var(--bg-app);
    border: 1px solid var(--border-hi);
    border-radius: 8px;
    padding: 12px;
    max-height: 300px;
    overflow-y: auto;
  }
  .qr-wrap {
    width: 196px;
    height: 196px;
    padding: 8px;
    background: #fffbeb;
    border-radius: 12px;
    border: 2px solid var(--accent);
  }
  iframe#anthill-frame { flex: 1; width: 100%; height: 100%; border: none; background: #07080c; }

  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.72);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 50;
  }
  .modal-box {
    width: 470px;
    max-width: 92vw;
    background: var(--bg-surface);
    border: 1px solid var(--border-hi);
    border-radius: 13px;
    padding: 18px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    box-shadow: 0 20px 60px rgba(0, 0, 0, 0.75);
  }
  .toast {
    position: fixed;
    right: 18px;
    bottom: 18px;
    background: var(--bg-surface);
    border: 1px solid var(--neon);
    color: var(--text);
    padding: 9px 14px;
    border-radius: 8px;
    font-size: 12px;
    z-index: 60;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.65);
  }
  @media (max-width: 960px) {
    .panel-grid, .panel-grid-3 { grid-template-columns: 1fr; }
    .elo-row-card { grid-template-columns: 38px 1fr 90px; }
    .sidebar { width: 235px; min-width: 235px; }
  }

  body { height: 100dvh; max-width: 100vw; overflow: hidden; }
  .main { flex: 1; display: flex; flex-direction: column; min-width: 0; max-width: 100%; overflow: hidden; }
  .topbar {
    height: auto !important;
    min-height: 46px;
    padding: 6px 12px !important;
    flex-wrap: wrap;
    row-gap: 6px;
    column-gap: 8px;
  }
  .tb-left, .tb-right {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
    min-width: 0;
  }
  #tb-project-name {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: min(220px, 44vw);
  }
  .status-chip, .btn-pill { white-space: nowrap; }
  .stage, .view-pane { min-width: 0; max-width: 100%; }
  .msg-bubble, .msg-row, .desk-card, .panel-scroll { min-width: 0; max-width: 100%; }
  .msg-bubble { overflow-wrap: anywhere; word-break: break-word; }
  .msg-bubble pre { max-width: 100%; overflow-x: auto; }
  .field-row { flex-wrap: wrap; }
  .field-row > input, .field-row > select { min-width: 0; }
  .comp-bot { flex-wrap: wrap; }
  .comp-bot-left, .comp-bot-right { flex-wrap: wrap; }
  .proj-row { gap: 6px; }
  .proj-row-left {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .proj-row-right {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    flex-shrink: 0;
  }
  .proj-del-btn {
    background: transparent;
    border: 1px solid transparent;
    color: var(--muted);
    width: 20px;
    height: 20px;
    border-radius: 5px;
    cursor: pointer;
    font-size: 13px;
    line-height: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    opacity: 0.72;
  }
  .proj-del-btn:hover {
    background: rgba(251, 113, 133, 0.16);
    border-color: var(--coral);
    color: var(--coral);
    opacity: 1;
  }
  .sb-backdrop {
    display: none;
    position: fixed;
    inset: 0;
    background: rgba(0, 0, 0, 0.58);
    z-index: 880;
  }
  .sb-backdrop.open { display: block; }
  .term-drawer {
    border-top: 1px solid var(--border);
    background: var(--bg-sidebar);
    padding: 6px 16px;
    max-width: 100%;
  }
  .term-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    font-size: 11px;
  }
  .term-out {
    background: #070606;
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 8px;
    max-height: min(22vh, 140px);
    overflow: auto;
    font-size: 11px;
    color: #d6d3d1;
    margin: 0;
    white-space: pre-wrap;
    word-break: break-word;
    font-family: Consolas, monospace;
  }
  .ma-hero {
    background: linear-gradient(135deg, rgba(245,158,11,0.12), rgba(56,189,248,0.08));
    border: 1px solid var(--border-hi);
    border-radius: 12px;
    padding: 14px 16px;
    max-width: 1180px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }
  .ma-hero.working { border-color: var(--neon); box-shadow: 0 0 18px rgba(74,222,128,0.14); }
  .ma-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 10px;
    max-width: 1180px;
  }
  .ma-kpi {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 11px 13px;
    min-width: 0;
  }
  .ma-kpi-lbl { font-size: 11px; color: var(--muted); }
  .ma-kpi-val {
    font-size: 17px;
    font-weight: 700;
    color: var(--text);
    margin-top: 3px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .ma-kpi-sub {
    font-size: 11px;
    color: var(--cyan);
    margin-top: 2px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .ma-pipeline {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 8px;
    max-width: 1180px;
  }
  .ma-step {
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px;
    min-width: 0;
  }
  .ma-step.active {
    border-color: var(--neon);
    background: rgba(74, 222, 128, 0.08);
  }
  .ma-step-title { font-size: 11.5px; font-weight: 700; color: var(--accent); margin-bottom: 3px; }
  .ma-step-meta { font-size: 11px; font-weight: 600; color: var(--text); }
  .ma-step-desc { font-size: 10.5px; color: var(--muted); margin-top: 4px; line-height: 1.38; }
  .ma-table-wrap { width: 100%; overflow-x: auto; -webkit-overflow-scrolling: touch; }
  .ma-table { width: 100%; border-collapse: collapse; font-size: 11.5px; min-width: 320px; }
  .ma-table th, .ma-table td {
    text-align: left;
    padding: 7px 8px;
    border-bottom: 1px solid var(--border);
    vertical-align: middle;
  }
  .ma-table th { color: var(--muted); font-weight: 600; white-space: nowrap; }
  .ma-pill {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 99px;
    font-size: 10px;
    font-weight: 700;
    white-space: nowrap;
  }
  .ma-pill.ok { background: rgba(74,222,128,0.16); color: var(--neon); }
  .ma-pill.warn { background: rgba(245,158,11,0.18); color: var(--accent); }
  .ma-pill.dim { background: rgba(148,163,184,0.14); color: var(--muted); }
  @media (max-width: 1120px) {
    .ma-pipeline { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .panel-grid-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @media (max-width: 880px) {
    .sidebar {
      position: fixed;
      top: 0;
      bottom: 0;
      left: 0;
      width: min(284px, 84vw) !important;
      min-width: 0 !important;
      z-index: 920;
      transform: translateX(0);
      transition: transform 0.2s ease;
      box-shadow: 12px 0 36px rgba(0, 0, 0, 0.65);
    }
    .sidebar.collapsed {
      width: min(284px, 84vw) !important;
      min-width: 0 !important;
      transform: translateX(-108%);
      border-right: none;
    }
    .panel-grid, .panel-grid-3 { grid-template-columns: 1fr; }
    .panel-scroll { padding: 14px 12px; }
    .chat-scroll { padding: 14px 10px 10px 10px; }
    .composer-outer { padding: 8px 10px 12px 10px; }
    .term-drawer { padding: 6px 10px; }
    .tb-right .btn-pill { padding: 4px 8px; font-size: 11px; }
  }
  @media (max-width: 560px) {
    .ma-pipeline { grid-template-columns: 1fr; }
    .ma-kpi-grid { grid-template-columns: 1fr 1fr; }
    .elo-row-card { grid-template-columns: 1fr; }
    .field-row > * { flex: 1 1 100%; max-width: 100%; }
  }

__COLONY_25D_STYLES__
</style>
</head>
<body data-theme="formicarium">
<div class="sb-backdrop" id="sb-backdrop" onclick="toggleSidebar(false)"></div>
<aside class="sidebar" id="sidebar">
  <div class="sb-top">
    <div class="sb-brand">
      __SVG_BRAND__
      <div>
        <span>Myrmex</span>
        <span class="sb-sub-tag">Hogar de la Colonia</span>
      </div>
    </div>
    <button class="icon-btn" onclick="toggleSidebar()" title="Ocultar barra">◧</button>
  </div>

  <div class="sb-dual-new">
    <button class="btn-new-chat" onclick="newConversation(false)" title="Chat conectado al proyecto activo">
      __SVG_PROJ__<span>+ Proyecto</span>
    </button>
    <button class="btn-new-chat free" onclick="newConversation(true)" title="Chat general sin contexto de proyecto (minimo gasto de tokens)">
      __SVG_FREE__<span>+ Libre</span>
    </button>
  </div>

  <div class="sb-nav">
    <button class="nav-item active" id="nav-chat" onclick="setView('chat')">
      <span class="nav-left">__SVG_CHAT__<span>Chat Workspace</span></span>
    </button>
    <button class="nav-item" id="nav-map" onclick="setView('map')">
      <span class="nav-left">__SVG_AUTO__<span>Mapa Agente</span></span>
      <span class="nav-pill">0 tok</span>
    </button>
    <button class="nav-item" id="nav-models" onclick="setView('models')">
      <span class="nav-left">__SVG_MODELS__<span>Modelos & Ranking Elo</span></span>
      <span class="nav-pill" id="elo-nav-badge">ELO</span>
    </button>
    <button class="nav-item" id="nav-skills" onclick="setView('skills')">
      <span class="nav-left">__SVG_SKILLS__<span>Skills Studio</span></span>
      <span class="nav-pill">0 tok</span>
    </button>
    <button class="nav-item" id="nav-nocturnal" onclick="setView('nocturnal')">
      <span class="nav-left">__SVG_NOCTURNAL__<span>Modo Nocturno</span></span>
      <span class="nav-pill noc" id="noc-nav-badge">OFF</span>
    </button>
    <button class="nav-item" id="nav-automations" onclick="setView('automations')">
      <span class="nav-left">__SVG_AUTO__<span>Automations & Hooks</span></span>
    </button>
    <button class="nav-item" id="nav-customizations" onclick="setView('customizations')">
      <span class="nav-left">__SVG_RULES__<span>Reglas & MCP</span></span>
    </button>
    <button class="nav-item" id="nav-anthill" onclick="setView('anthill')">
      <span class="nav-left">__SVG_ANTHILL__<span>Hormiguero 2.5D</span></span>
    </button>
  </div>

  <div class="sb-scroll">
    <div style="margin-bottom:8px;padding:8px;border:1px solid var(--border);border-radius:10px;background:rgba(255,255,255,0.02);">
      <div class="sb-section-head" style="margin-bottom:5px;">
        <span>Perfil / Agente Activo</span>
        <button class="icon-btn" style="width:20px;height:20px;" onclick="setView('settings')" title="Gestionar perfiles">+</button>
      </div>
      <select class="text-in" id="sb-profile-sel" style="width:100%;padding:4px 8px;font-size:12px;" onchange="switchAgentProfile(this.value)"><option value="default">Principal (default)</option></select>
    </div>
    <div>
      <div class="sb-section-head">
        <span>Chats Libres (Min. Tokens)</span>
        <button class="icon-btn" style="width:20px;height:20px;" onclick="newConversation(true)">+</button>
      </div>
      <div id="free-chats-list"></div>
    </div>

    <div>
      <div class="sb-section-head">
        <span>Projects</span>
        <button class="icon-btn" style="width:20px;height:20px;" onclick="openProjectModal()" title="Crear proyecto">+</button>
      </div>
      <div id="projects-tree"></div>
    </div>
  </div>

  <div class="sb-footer">
    <button class="nav-item" id="nav-mobile" onclick="setView('mobile')">
      <span class="nav-left">__SVG_MOBILE__<span>Conectar Celular (QR)</span></span>
    </button>
    <button class="nav-item" id="nav-settings" onclick="setView('settings')">
      <span class="nav-left">__SVG_SETTINGS__<span>Cuentas, Plan & Ajustes</span></span>
    </button>
  </div>
</aside>

<main class="main">
  <div class="topbar">
    <div class="tb-left">
      <button class="icon-btn" onclick="toggleSidebar()">☰</button>
      <span style="font-weight:700;" id="tb-project-name">Myrmex</span>
      <span class="status-chip">
        <span class="status-dot" id="tb-dot"></span>
        <span id="tb-status-text">En guardia · 0 tok UI</span>
      </span>
      <span class="status-chip" id="tb-plan-chip" style="color:var(--accent);">PLAN: FREE</span>
      <select class="text-in" id="tb-profile-sel" style="max-width:170px;padding:3px 8px;font-size:11px;border-color:var(--neon);" onchange="switchAgentProfile(this.value)" title="Perfil de agente independiente"><option value="default">Agente: Principal</option></select>
    </div>
    <div class="tb-right">
      <span class="status-chip" id="tb-tokens">~0 tok ahorrados</span>
      <button class="btn-pill" onclick="setView('map')">Mapa Agente</button>
      <button class="btn-pill" onclick="setView('models')">Ranking Elo</button>
      <button class="btn-pill" onclick="setView('nocturnal')">Nocturno</button>
      <button class="btn-pill" onclick="setView('anthill')">Hormiguero 2.5D</button>
      <button class="btn-pill primary" onclick="openProjectModal()">+ Proyecto</button>
    </div>
  </div>

  <div id="update-banner" class="hidden" style="background:rgba(74,222,128,0.12);border-bottom:1px solid var(--neon);padding:7px 14px;display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:12px;">
    <span id="update-banner-txt" style="color:var(--neon);font-weight:600;">Nueva version de Myrmex disponible.</span>
    <div style="display:flex;gap:8px;">
      <button class="btn-act green" onclick="applyAutoUpdate()">Actualizar Automaticamente</button>
      <button class="btn-act" onclick="document.getElementById('update-banner').classList.add('hidden')">Luego</button>
    </div>
  </div>
  <div class="stage">
    <section class="view-pane" id="pane-chat">
      <div id="chat-noc-banner" class="hidden" style="background:rgba(245,158,11,0.13);border-bottom:1px solid var(--accent);padding:8px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:12px;">
        <div>
          <strong style="color:var(--accent);" id="chat-noc-title">🌙 Modo Nocturno Activo</strong>
          <span style="color:var(--text); margin-left:8px;" id="chat-noc-desc">Trabajando en segundo plano...</span>
        </div>
        <div style="display:flex;gap:6px;">
          <button class="btn-act green" style="padding:4px 10px;font-size:11px;" onclick="setView('anthill')">🐜 Ver Hormigas Trabajando</button>
          <button class="btn-act" style="padding:4px 10px;font-size:11px;" onclick="setView('nocturnal')">Panel Nocturno</button>
          <button class="btn-act" style="padding:4px 10px;font-size:11px;color:var(--coral);" onclick="stopNocturnal()">Detener</button>
        </div>
      </div>
      <div class="chat-scroll" id="chat-scroll">
        <div class="welcome-box" id="welcome-box">
          <div class="mascot-card">
            <svg width="54" height="54" viewBox="0 0 64 64" fill="none">
              <ellipse cx="21" cy="39" rx="11" ry="8" transform="rotate(-18 21 39)" fill="#f59e0b"/>
              <ellipse cx="34" cy="35" rx="7" ry="5.5" fill="#d97706"/>
              <circle cx="45" cy="28" r="7" fill="#fbbf24"/>
              <circle cx="47" cy="27" r="2.2" fill="#0c0907"/>
              <circle cx="47.6" cy="26.3" r="0.8" fill="#38bdf8"/>
              <path d="M42 21 L37 12 M47 21 L53 13" stroke="#fde047" stroke-width="2.2" stroke-linecap="round"/>
              <path d="M41 19 L44 14 L47 19 L50 15 L50 20 L41 20 Z" fill="#facc15"/>
              <path d="M26 44 L20 53 M34 40 L33 53 M40 39 L47 52" stroke="#92400e" stroke-width="2.4" stroke-linecap="round"/>
            </svg>
          </div>
          <div class="welcome-title">Bienvenido al Hogar de la Colonia, Josué</div>
          <div class="welcome-sub" id="welcome-sub">Usa un Chat de Proyecto para editar codigo con Delta AST, o abre un Chat Libre (+ Libre) para conversar gastando el minimo absoluto de tokens.</div>
          <div class="quick-chips">
            <button class="q-chip" onclick="newConversation(true)">🍃 Chat Libre (Min. Tokens)</button>
            <button class="q-chip" onclick="quickSend('/delta')">⚡ Escaneo /delta AST</button>
            <button class="q-chip" onclick="quickSend('/verify')">🛡 Ejecutar /verify</button>
            <button class="q-chip" onclick="setView('nocturnal')">🌙 Activar Modo Nocturno</button>
          </div>
        </div>
        <div class="msg-thread hidden" id="msg-thread"></div>
      </div>

      <div class="term-drawer" id="term-drawer">
        <div class="term-head">
          <button class="btn-act" style="padding:3px 9px;font-size:11px;" onclick="toggleTermBody()">Terminal Integrada (0 tok)</button>
          <button class="btn-act" style="padding:3px 9px;font-size:11px;color:var(--coral);" onclick="sendTermErrorToChat()">Enviar Error a Myrmex</button>
        </div>
        <div id="term-body" class="hidden" style="margin-top:6px;">
          <div class="field-row" style="margin-bottom:6px;">
            <input class="text-in" id="term-cmd-in" placeholder="Ej: dir | git status | python -m unittest" style="font-size:12px;padding:6px 10px;" onkeydown="if(event.key==='Enter'){runTermCmd();}">
            <button class="btn-act amber" style="padding:6px 12px;font-size:12px;" onclick="runTermCmd()">Ejecutar</button>
          </div>
          <pre id="term-out-box" class="term-out">Terminal lista.</pre>
        </div>
      </div>
      <div class="composer-outer">
        <div class="composer-box">
          <div class="suggest-pop hidden" id="suggest-pop"></div>
          <div class="comp-top">
            <span id="comp-scope-icon">📁</span>
            <select class="inline-select" id="ws-select" onchange="switchWorkspace(this.value)"></select>
            <span style="opacity:0.4;">|</span>
            <span id="git-branch-pill">⎇ main</span>
            <span style="opacity:0.4;">|</span>
            <span id="route-reason-pill" style="color:var(--cyan);">Auto</span>
          </div>
          <textarea id="chat-input" placeholder="Escribe tu consulta, @archivo para adjuntar o / para invocar una casta de 0 tokens..." oninput="handleInputSuggest()" onkeydown="handleInputKey(event)"></textarea>
          <div class="comp-bot">
            <div class="comp-bot-left">
              <button class="icon-btn" onclick="insertPrefix('/')" title="Comandos /">/</button>
              <select class="inline-select" id="model-select" onchange="changeModel(this.value)"></select>
            </div>
            <div class="comp-bot-right">
              <select class="inline-select" id="mode-select">
                <option value="chat">🛡 Seguro (Chat)</option>
                <option value="turbo">⚡ Turbo (Forrajeo /do)</option>
                <option value="plan">🗺 Plan (/plan)</option>
                <option value="nocturnal">🌙 Nocturno (Autonomo 5h)</option>
              </select>
              <button class="btn-send" id="btn-send" onclick="sendOrStop()">↑</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-skills">
      <div class="panel-scroll">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; max-width:1180px;">
          <div>
            <h2 style="font-size:18px;">Skills Studio · Castas Especializadas (0 Tokens)</h2>
            <p style="font-size:12px; color:var(--muted);">Ejecuta motores locales SVG, Auditoria, 3D/PBR, Audio, Forense, Ingenieria Inversa, Ciencia y Papers con vista previa instantanea.</p>
          </div>
          <div style="display:flex; gap:8px;">
            <button class="btn-act green" onclick="runStudioCmd('/icons')">Exportar Emblemas /icons</button>
            <button class="btn-act" onclick="runStudioCmd('/audit')">Auditar Rendimiento /audit</button>
          </div>
        </div>
        <div class="caste-svg-strip">__CASTE_STRIP_HTML__</div>
        <div class="panel-grid-3">
          <div class="desk-card">
            <h3>🗿 Escultora 3D & Texturas PBR</h3>
            <p>Genera sets seamless (Albedo, Normal, Roughness, AO) y mallas OBJ/GLB.</p>
            <div class="field-row">
              <select class="text-in" id="sk-pbr-mat">
                <option value="crystal">crystal</option>
                <option value="stone">stone</option>
                <option value="wood">wood</option>
                <option value="soil">soil</option>
                <option value="metal">metal</option>
                <option value="moss">moss</option>
              </select>
              <button class="btn-act green" onclick="runStudioCmd('/3d pbr ' + document.getElementById('sk-pbr-mat').value)">Generar PBR</button>
            </div>
            <div class="field-row">
              <select class="text-in" id="sk-mesh-shape">
                <option value="crystal">crystal.obj</option>
                <option value="pillar">pillar.obj</option>
                <option value="terrain">terrain.obj</option>
                <option value="pyramid">pyramid.obj</option>
              </select>
              <button class="btn-act" onclick="runStudioCmd('/3d mesh ' + document.getElementById('sk-mesh-shape').value)">Generar Malla</button>
            </div>
          </div>

          <div class="desk-card">
            <h3>🔊 Foley Acustica & Locucion TTS</h3>
            <p>Sintetiza efectos WAV procedurales o locuciones locales sin API.</p>
            <div class="field-row">
              <select class="text-in" id="sk-sfx-kind">
                <option value="chime">chime</option>
                <option value="laser">laser</option>
                <option value="boom">boom</option>
                <option value="step">step</option>
                <option value="ambient">ambient</option>
              </select>
              <button class="btn-act green" onclick="runStudioCmd('/audio sfx ' + document.getElementById('sk-sfx-kind').value)">Crear SFX</button>
            </div>
            <div class="field-row">
              <input class="text-in" id="sk-tts-txt" placeholder="Texto a locutar en voz local...">
              <button class="btn-act" onclick="runStudioCmd('/audio tts ' + document.getElementById('sk-tts-txt').value)">Locutar</button>
            </div>
          </div>

          <div class="desk-card">
            <h3>📚 Erudita arXiv & Ciencia Extrema</h3>
            <p>Papers reales (arXiv/OpenAlex/PubMed) y simulacion Quantum/PINN/SNN.</p>
            <div class="field-row">
              <input class="text-in" id="sk-res-q" placeholder="Tema academico...">
              <button class="btn-act green" onclick="runStudioCmd('/research ' + document.getElementById('sk-res-q').value)">Buscar</button>
            </div>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              <button class="btn-act" onclick="runStudioCmd('/science quantum grover')">Quantum Grover</button>
              <button class="btn-act" onclick="runStudioCmd('/science pinn heat')">PINN Calor</button>
              <button class="btn-act" onclick="runStudioCmd('/science snn 1.5')">SNN Impulsos</button>
            </div>
          </div>
        </div>

        <div class="panel-grid">
          <div class="desk-card">
            <h3>Artefactos Generados en .agent_cache (Clic para Previsualizar)</h3>
            <div id="studio-artifacts-list" style="display:flex; flex-direction:column; gap:5px; max-height:260px; overflow-y:auto;"></div>
          </div>
          <div class="desk-card">
            <h3>Visor Multimedia & Dossiers</h3>
            <div class="art-preview" id="studio-preview-box">
              <span style="color:var(--muted);">Selecciona una textura PBR, audio WAV/MP3 o reporte Markdown de la izquierda para verlo aqui.</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-nocturnal">
      <div class="panel-scroll">
        <h2 style="font-size:18px;">🌙 Vuelo Nocturno · Desarrollo Autonomo sin Supervision</h2>
        <div class="panel-grid">
          <div class="desk-card">
            <h3>Control de Ejecucion Autonoma</h3>
            <p>La Reina Myrmex descompone el objetivo, asigna la mejor IA a cada tarea segun el stack y plan, ejecuta snapshots Git y valida compilacion automaticamente.</p>
            <input class="text-in" id="noc-obj-in" placeholder="Objetivo nocturno opcional (ej: Optimizar shaders y pasar verify)...">
            <div style="display:flex; gap:8px;">
              <button class="btn-act amber" id="noc-start-btn" onclick="startNocturnal()">Iniciar Modo Nocturno Ahora</button>
              <button class="btn-act" style="color:var(--coral);" onclick="stopNocturnal()">Detener</button>
            </div>
            <div id="noc-live-card" style="background:var(--bg-app); border:1px solid var(--border); border-radius:8px; padding:10px; font-size:12px; line-height:1.5;"></div>
          </div>

          <div class="desk-card">
            <h3>Horario Automatico Nocturno</h3>
            <p>Activa el encendido automatico de la colonia durante la noche si existen tareas pendientes en el proyecto activo.</p>
            <div class="field-row">
              <input class="text-in" id="noc-sh-in" type="number" min="0" max="23" value="22" style="max-width:90px;">
              <span style="align-self:center; color:var(--muted);">hasta</span>
              <input class="text-in" id="noc-eh-in" type="number" min="0" max="23" value="7" style="max-width:90px;">
              <button class="btn-act green" onclick="saveNocturnalSchedule(true)">Programar</button>
              <button class="btn-act" onclick="saveNocturnalSchedule(false)">Desactivar</button>
            </div>
            <div id="noc-sched-info" style="font-size:12px; color:var(--cyan);"></div>
          </div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-automations">
      <div class="panel-scroll">
        <h2 style="font-size:18px;">⚡ Automations, Delta AST & Hooks</h2>
        <div class="panel-grid">
          <div class="desk-card">
            <h3>Optimizacion de Tokens & Verificacion</h3>
            <p>Escaneo AST incremental por hash, validacion determinista y auditoria de secretos a 0 tokens.</p>
            <div style="display:flex; flex-wrap:wrap; gap:8px;">
              <button class="btn-act green" onclick="runQuickSkill('/delta')">Ejecutar /delta AST</button>
              <button class="btn-act" onclick="runQuickSkill('/verify')">Ejecutar /verify</button>
              <button class="btn-act" onclick="runSettingsAction({action:'scan_secrets'})">Auditar Secretos</button>
              <button class="btn-act" onclick="runQuickSkill('/reflect audit')">Auditoria Reflexion</button>
            </div>
          </div>
          <div class="desk-card">
            <h3>Hooks Pre/Post-Parche & Rollback</h3>
            <p>Crea snapshots en Git antes de tocar codigo y revierte cualquier cambio fallido con un clic.</p>
            <div id="hooks-status-box" style="font-size:12px; color:var(--cyan);"></div>
            <div style="display:flex; flex-wrap:wrap; gap:8px;">
              <button class="btn-act" onclick="runSettingsAction({action:'hooks_init'})">Crear .myrmex/hooks.json</button>
              <button class="btn-act green" onclick="runSettingsAction({action:'hooks_run', phase:'pre_patch'})">Snapshot Pre-Parche</button>
              <button class="btn-act" style="color:var(--coral);" onclick="runSettingsAction({action:'hooks_rollback'})">Rollback Snapshot</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-customizations">
      <div class="panel-scroll">
        <h2 style="font-size:18px;">📜 Reglas del Nido & Puente MCP Perezoso</h2>
        <div class="panel-grid">
          <div class="desk-card">
            <h3>Reglas Activas (.myrmex/rules.json)</h3>
            <p>Se inyectan automaticamente en los forrajeos de proyecto (nunca en Chats Libres).</p>
            <div class="field-row">
              <input class="text-in" id="new-rule-in" placeholder="Nueva regla del proyecto...">
              <button class="btn-act green" onclick="addRule()">Agregar</button>
            </div>
            <div id="rules-list-box" style="display:flex; flex-direction:column; gap:5px; max-height:260px; overflow-y:auto;"></div>
          </div>
          <div class="desk-card">
            <h3>Servidores MCP Perezosos (0 Tokens en Reposo)</h3>
            <p>Solo cargan sus herramientas cuando ejecutas /mcp discover o /mcp call.</p>
            <div class="field-row">
              <input class="text-in" id="mcp-name-in" style="max-width:130px;" placeholder="nombre">
              <input class="text-in" id="mcp-cmd-in" placeholder="comando stdio">
              <button class="btn-act green" onclick="addMcp()">Guardar</button>
            </div>
            <div id="mcp-list-box" style="display:flex; flex-direction:column; gap:5px;"></div>
          </div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-mobile">
      <div class="panel-scroll">
        <h2 style="font-size:18px;">📱 Conectar Celular · Myrmex Pocket</h2>
        <div class="panel-grid">
          <div class="desk-card" style="align-items:center; text-align:center;">
            <h3>Escanea el Codigo QR desde tu Celular</h3>
            <p>Asegurate de estar en la misma red Wi-Fi. Podras monitorear el Modo Nocturno, ver tokens ahorrados y enviar ordenes al nido.</p>
            <div class="qr-wrap" id="mobile-qr-box"></div>
            <div style="font-family:monospace; font-size:13px; color:var(--cyan); font-weight:700;" id="mobile-url-txt">127.0.0.1:8787/mobile</div>
          </div>
          <div class="desk-card">
            <h3>Seguridad & PIN de Acceso Movil</h3>
            <p>Opcionalmente protege el acceso desde tu celular con un PIN numerico de 4 a 6 digitos.</p>
            <div class="field-row">
              <input class="text-in" id="mobile-pin-in" maxlength="6" placeholder="PIN (dejar vacio para acceso libre en Wi-Fi)">
              <button class="btn-act green" onclick="saveMobilePin()">Guardar PIN</button>
            </div>
            <div style="font-size:12px; color:var(--muted);">Estado actual: <strong style="color:var(--neon);" id="mobile-pin-status">Sin PIN</strong></div>
          </div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-settings">
      <div class="panel-scroll">
        <h2 style="font-size:18px;">⚙ Cuentas de IA, Planes Pro & Apariencia</h2>
        <div class="desk-card" style="max-width:1180px;">
          <h3>Perfiles de Agente Independientes (Memoria, Proyectos & API Keys Aisladas)</h3>
          <p>Cada perfil tiene su propia base SQLite, conversaciones, sesiones CLI y boveda cifrada fuera del repositorio Git.</p>
          <div class="field-row">
            <input class="text-in" id="new-prof-name" placeholder="Nombre del nuevo agente (ej: Trabajo, Cliente X)" style="max-width:260px;">
            <input class="text-in" id="new-prof-role" placeholder="Rol (ej: Backend Senior)" style="max-width:200px;">
            <button class="btn-act green" onclick="createAgentProfile()">+ Crear Perfil</button>
          </div>
          <div id="profiles-list-box" style="display:flex;flex-wrap:wrap;gap:8px;margin-top:8px;"></div>
          <div id="myrmex-home-txt" style="font-size:11px;color:var(--muted);margin-top:6px;"></div>
        </div>

        <div class="panel-grid">
          <div class="desk-card">
            <h3>Nivel de Suscripcion / Plan del Usuario</h3>
            <p>Si cuentas con suscripcion Pro/Max en Claude, Gemini o ChatGPT/Codex, activa el modo Pro para priorizar los modelos mas potentes.</p>
            <div style="display:flex; gap:8px;">
              <button class="btn-act" id="plan-free-btn" onclick="runSettingsAction({action:'set_plan', tier:'free'})">Plan Free (0 Coste)</button>
              <button class="btn-act" id="plan-pro-btn" onclick="runSettingsAction({action:'set_plan', tier:'pro'})">Plan Pro (Opus / Carbon)</button>
              <button class="btn-act" id="plan-ultra-btn" onclick="runSettingsAction({action:'set_plan', tier:'ultra'})">Plan Ultra / Max</button>
            </div>
            <h3 style="margin-top:8px;">Tema Visual del Hogar</h3>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <button class="btn-act" onclick="setTheme('formicarium')">🍯 Formicarium Amber</button>
              <button class="btn-act" onclick="setTheme('obsidian')">🌑 Antigravity Obsidian</button>
              <button class="btn-act" onclick="setTheme('unova')">🎮 Unova DS Slate</button>
              <button class="btn-act" onclick="setTheme('biolume')">🌿 Biolume Moss</button>
            </div>
          </div>

          <div class="desk-card">
            <h3>Boveda Local de API Keys Gratuitas</h3>
            <p>Registra claves gratuitas para respaldo multi-modelo automatico.</p>
            <div class="field-row">
              <select class="text-in" id="key-prov-sel" style="max-width:145px;">
                <option value="gemini_api">Google Gemini (Nube)</option>
                <option value="anthropic_api">Anthropic Claude (Nube)</option>
                <option value="openai_api">OpenAI / Codex (Nube)</option>
                <option value="groq">Groq</option>
                <option value="openrouter">OpenRouter</option>
                <option value="cerebras">Cerebras</option>
                <option value="mistral">Mistral</option>
              </select>
              <input class="text-in" id="key-val-in" type="password" placeholder="Pega tu API Key...">
              <button class="btn-act green" onclick="saveKey()">Guardar</button>
            </div>
            <div id="keys-list-box" style="display:flex; flex-direction:column; gap:5px;"></div>
          </div>
        </div>

        <div class="desk-card" style="max-width:1180px;">
          <h3>Repositorio GitHub & Sistema de Auto-Actualizaciones</h3>
          <p>Publica Myrmex en tu GitHub y todos los usuarios recibiran avisos automaticos al sacar nuevas versiones.</p>
          <div class="field-row">
            <input class="text-in" id="upd-repo-in" placeholder="WingDingsPapu/myrmex-studio">
            <button class="btn-act" onclick="saveUpdateRepo()">Guardar Repo</button>
            <button class="btn-act green" onclick="runSettingsAction({action:'check_update'})">Buscar Actualizaciones</button>
            <select class="text-in" id="upd-channel-sel" style="max-width:120px;" onchange="runSettingsAction({action:'set_update_channel', channel:this.value})"><option value="stable">Stable</option><option value="beta">Beta</option></select>
            <button class="btn-act amber" onclick="applyAutoUpdate()">Actualizar Ahora</button>
            <button class="btn-act" onclick="runSettingsAction({action:'build_release', bump:'patch', channel:document.getElementById('upd-channel-sel').value})">Empaquetar Release</button>
          </div>
          <div id="upd-status-txt" style="font-size:12px; color:var(--cyan);">Version instalada: v0.9.0-beta.1</div>
        </div>

        <div class="desk-card" style="max-width:1180px;">
          <h3>Colmena Cognitiva v8 (MCP · Memoria FTS5 · Curiosidad Autonoma)</h3>
          <p>Activa el Bucle de Curiosidad Tecnica para que Myrmex se audite solo al terminar la cola nocturna, gestiona servidores MCP y calibra prompts por Elo.</p>
          <div class="field-row">
            <button class="btn-act amber" id="btn-curiosity-toggle" onclick="runSettingsAction({action:'toggle_curiosity'})">Curiosidad Autonoma: OFF</button>
            <button class="btn-act" onclick="runSettingsAction({action:'run_curiosity_scan'})">Auditar Codigo Ahora (0 tok)</button>
            <button class="btn-act" onclick="runSettingsAction({action:'calibrate_prompts'})">Calibrar Prompts por Elo</button>
          </div>
          <div class="field-row" style="margin-top:8px;">
            <input class="text-in" id="mcp-name-in" placeholder="Nombre MCP (ej: github)" style="max-width:160px;">
            <input class="text-in" id="mcp-cmd-in" placeholder="Comando (ej: npx)" style="max-width:130px;">
            <input class="text-in" id="mcp-args-in" placeholder="Argumentos (ej: -y @modelcontextprotocol/server-github)">
            <button class="btn-act green" onclick="addMcpQuick()">+ MCP</button>
          </div>
          <div id="v8-status-line" style="font-size:12px;color:var(--cyan);margin-top:8px;">Memoria FTS5 y Puente MCP listos (0 tokens).</div>
        </div>

        <div class="desk-card" style="max-width:1180px;">
          <h3>Bandeja de Auto-Evolucion Segura (Canary Guard · main vs dev/auto-mejora)</h3>
          <p>Revisa visualmente lo que Myrmex mejoro sobre si mismo, valida arranque Canary en puerto 8799 y fusiona en 1 clic.</p>
          <div class="field-row">
            <button class="btn-act" onclick="runSettingsAction({action:'canary_check'})">Probar Arranque Canary (0 tok)</button>
            <button class="btn-act green" onclick="runSettingsAction({action:'approve_merge'})">Aprobar y Fusionar a main</button>
            <button class="btn-act" style="color:var(--coral);" onclick="runSettingsAction({action:'discard_evolution'})">Descartar Experimento</button>
            <button class="btn-act" onclick="runSettingsAction({action:'run_visual_qa'})">QA Visual Headless</button>
          </div>
          <pre id="evo-diff-box" style="background:#0d0b0a;border:1px solid var(--border);border-radius:8px;padding:10px;max-height:190px;overflow:auto;font-size:11px;color:#cbd5e1;white-space:pre-wrap;">Sin cambios pendientes en dev/auto-mejora.</pre>
          <div id="elo-playbook-box" style="font-size:12px;color:var(--cyan);margin-top:8px;">Ranking Elo & Playbook activos (0 tokens).</div>
        </div>

        <div class="desk-card" style="max-width:1180px;">
          <h3>Centro de Inicio de Sesion Directo (Sin Apps de Escritorio)</h3>
          <p>Inicia sesion en tus CLIs instalados o verifica la conexion de cada API con un clic.</p>
          <div id="accounts-list-box" style="display:grid; grid-template-columns:repeat(2, 1fr); gap:8px;"></div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-models">
      <div class="panel-scroll">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; max-width:1180px;">
          <div>
            <h2 style="font-size:18px;">Panel de Modelos & Ranking Elo Aprendido por Stack</h2>
            <p style="font-size:12px; color:var(--muted);">Myrmex evalua victorias, compilacion y latencia real por stack para priorizar automaticamente la mejor IA (0 tokens).</p>
          </div>
          <button class="btn-act green" onclick="changeModel('auto')">Activar Auto-Enrutado por Elo</button>
        </div>
        <div class="elo-stack-bar" id="elo-stack-filters"></div>
        <div class="elo-spotlight" id="elo-spotlight-card"></div>
        <div class="desk-card" style="max-width:1180px;">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
            <h3 id="models-elo-heading">Ranking Elo del Stack Activo</h3>
            <span style="font-size:11px; color:var(--cyan);" id="models-route-badge">Modo: Auto</span>
          </div>
          <div id="models-elo-list" style="display:flex; flex-direction:column; gap:8px;"></div>
        </div>
        <div class="desk-card" style="max-width:1180px;">
          <h3>Playbook de Feromonas (Lecciones Aprendidas por Stack)</h3>
          <div id="models-playbook-list" style="display:flex; flex-direction:column; gap:6px;"></div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-map">
      <div class="panel-scroll">
        <div class="ma-hero" id="ma-hero-banner">
          <div style="min-width:0; flex:1;">
            <div style="font-size:11px; color:var(--accent); font-weight:700; letter-spacing:0.4px;" id="ma-live-tag">MAPA AGENTE - CENTRO DE TRANSPARENCIA TECNICA (0 TOKENS)</div>
            <h2 style="font-size:17px; margin-top:2px;" id="ma-human-title">Colonia sincronizada y en reposo</h2>
            <p style="font-size:12px; color:var(--muted); margin-top:4px; line-height:1.45;" id="ma-human-desc">Cuando no envias ordenes, todas las hormigas descansan a 0 tokens. Al iniciar una tarea o Modo Nocturno, veras aqui cada paso tecnico en lenguaje claro.</p>
          </div>
          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <button class="btn-act" onclick="refreshAgentMap(true)">Actualizar (0 tok)</button>
            <button class="btn-act green" onclick="openAnthillWithTab('tech')">Vista Tecnica Avanzada (/anthill)</button>
          </div>
        </div>

        <div class="ma-kpi-grid" id="ma-kpi-grid"></div>

        <div style="max-width:1180px;">
          <div style="font-size:11px; color:var(--muted); font-weight:700; margin-bottom:6px; letter-spacing:0.4px;">COMO TRABAJA MYRMEX PASO A PASO (FLUJO COGNITIVO REAL)</div>
          <div class="ma-pipeline" id="ma-pipeline"></div>
        </div>

        <div class="panel-grid">
          <div class="desk-card">
            <h3>Proyectos Registrados (Eliminar no borra archivos del disco)</h3>
            <div class="ma-table-wrap">
              <table class="ma-table">
                <thead><tr><th>Proyecto</th><th>Ruta Local</th><th>Accion</th></tr></thead>
                <tbody id="ma-projects-tbody"></tbody>
              </table>
            </div>
          </div>
          <div class="desk-card">
            <h3>Proveedores IA & Ranking Elo Aprendido</h3>
            <div class="ma-table-wrap">
              <table class="ma-table">
                <thead><tr><th>Proveedor</th><th>Estado</th><th>Modelo / Elo</th></tr></thead>
                <tbody id="ma-providers-tbody"></tbody>
              </table>
            </div>
          </div>
        </div>

        <div class="panel-grid">
          <div class="desk-card">
            <h3>Cola de Tareas del Proyecto Activo</h3>
            <div id="ma-tasks-list" style="max-height:210px; overflow-y:auto; font-size:12px; line-height:1.5;">Sin tareas registradas.</div>
          </div>
          <div class="desk-card">
            <h3>Actividad Tecnica Reciente (0 tokens)</h3>
            <div id="ma-events-list" style="max-height:210px; overflow-y:auto; font-size:11.5px; line-height:1.5; font-family:Consolas, monospace; color:var(--muted);">Sin eventos recientes.</div>
          </div>
        </div>
      </div>
    </section>

    <section class="view-pane hidden" id="pane-anthill">
__COLONY_25D_MARKUP__
    </section>
  </div>
</main>

<div class="modal-backdrop hidden" id="proj-modal">
  <div class="modal-box">
    <h3 style="font-size:16px;">Crear o Registrar Proyecto</h3>
    <div style="font-size:12px; color:var(--muted);">Si la carpeta no existe, Myrmex la creara automaticamente.</div>
    <input class="text-in" id="proj-name-in" placeholder="Nombre del proyecto (ej: mi-app-web)">
    <input class="text-in" id="proj-path-in" placeholder="Ruta local (ej: C:\Projects\my-web-app)">
    <select class="text-in" id="proj-stack-sel">
      <option value="">Auto-detectar stack</option>
      <option value="rust-webgl">Rust + WebGL2 / WASM</option>
      <option value="python">Python</option>
      <option value="web">HTML / JS / React / PHP</option>
      <option value="cpp">C / C++</option>
      <option value="generic">Generico</option>
    </select>
    <label style="display:flex; align-items:center; gap:8px; font-size:12px; color:var(--muted);">
      <input type="checkbox" id="proj-git-chk" checked> Inicializar repositorio Git si no existe
    </label>
    <div style="display:flex; justify-content:flex-end; gap:8px; margin-top:4px;">
      <button class="btn-act" onclick="closeProjectModal()">Cancelar</button>
      <button class="btn-act amber" onclick="submitNewProject()">Crear y Abrir</button>
    </div>
  </div>
</div>

<div class="toast hidden" id="toast"></div>

<script>
let boot = null;
let currentView = 'chat';
let currentSessionId = 0;
let anthillLoaded = false;
let codeBlocksCache = [];
let selectedEloStack = '';

const MINI_SVG_LEAF = '<svg class="mini-svg-ic" viewBox="0 0 24 24" fill="none" stroke="#34d399" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 19C6 11 12 5 20 4c-1 8-7 14-15 15z"/><path d="M5 19l7-7"/></svg>';
const MINI_SVG_FOLDER = '<svg class="mini-svg-ic" viewBox="0 0 24 24" fill="none" stroke="#fbbf24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>';

const SLASH_COMMANDS = [
  { cmd: '/delta', desc: 'AST incremental por hash (0 tok)' },
  { cmd: '/verify', desc: 'Compilacion y validacion local (0 tok)' },
  { cmd: '/icons', desc: 'Generar emblemas SVG vectoriales de castas (0 tok)' },
  { cmd: '/audit', desc: 'Auditoria estatica de deuda tecnica y rendimiento (0 tok)' },
  { cmd: '/search ', desc: 'Busqueda quirurgica de simbolos (0 tok)' },
  { cmd: '/rules ', desc: 'Reglas del proyecto y auditoria secretos (0 tok)' },
  { cmd: '/hooks ', desc: 'Snapshots Git pre/post-parche y rollback (0 tok)' },
  { cmd: '/research ', desc: 'Papers arXiv/OpenAlex/PubMed/S2 (0 tok)' },
  { cmd: '/office ', desc: 'MarkItDown, perfiles CSV/SQLite, DOCX/XLSX (0 tok)' },
  { cmd: '/3d ', desc: 'Texturas PBR seamless y mallas OBJ/GLB (0 tok)' },
  { cmd: '/audio ', desc: 'SFX procedural, locucion TTS y limpieza (0 tok)' },
  { cmd: '/media ', desc: 'Escalado GPU Real-ESRGAN, video y forense (0 tok)' },
  { cmd: '/re ', desc: 'Auditoria binaria PE/ELF/WASM y strings (0 tok)' },
  { cmd: '/science ', desc: 'Quantum, PINNs, SNNs y AlphaFold 3 JSON (0 tok)' },
  { cmd: '/reflect ', desc: 'Memoria episodica y autoevaluacion (0 tok)' },
  { cmd: '/mcp ', desc: 'Puente MCP perezoso sobre stdio (0 tok)' },
  { cmd: '/plan ', desc: 'Descomponer objetivo en subtareas' },
  { cmd: '/do ', desc: 'Ejecutar forrajeo con parches' }
];

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(window._toastT);
  window._toastT = setTimeout(() => el.classList.add('hidden'), 3400);
}

function toggleSidebar(forceOpen) {
  const sb = document.getElementById('sidebar');
  const bd = document.getElementById('sb-backdrop');
  if (!sb) return;
  if (typeof forceOpen === 'boolean') {
    sb.classList.toggle('collapsed', !forceOpen);
  } else {
    sb.classList.toggle('collapsed');
  }
  if (bd) {
    bd.classList.toggle('open', window.innerWidth <= 880 && !sb.classList.contains('collapsed'));
  }
}
function syncResponsiveSidebar() {
  const sb = document.getElementById('sidebar');
  const bd = document.getElementById('sb-backdrop');
  if (!sb) return;
  if (window.innerWidth <= 880) {
    sb.classList.add('collapsed');
    if (bd) bd.classList.remove('open');
  } else if (bd) {
    bd.classList.remove('open');
  }
}
window.addEventListener('resize', () => {
  const bd = document.getElementById('sb-backdrop');
  const sb = document.getElementById('sidebar');
  if (bd && sb) bd.classList.toggle('open', window.innerWidth <= 880 && !sb.classList.contains('collapsed'));
});

function setView(view) {
  currentView = view;
  ['chat', 'map', 'models', 'skills', 'nocturnal', 'automations', 'customizations', 'mobile', 'settings', 'anthill'].forEach(v => {
    const pane = document.getElementById('pane-' + v);
    if (pane) pane.classList.toggle('hidden', v !== view);
    const nav = document.getElementById('nav-' + v);
    if (nav) nav.classList.toggle('active', v === view);
  });
  if (view === 'anthill') {
    bindColony25DEvents();
    if (boot) updateColony25D(boot);
    if (c25State.studioMode && !anthillLoaded) {
      document.getElementById('anthill-frame').src = '/anthill';
      anthillLoaded = true;
    }
  }
  if (view === 'models' && boot) {
    renderModelsEloPanel(boot);
  }
  if (view === 'map') {
    refreshAgentMap(true);
  }
  if (window.innerWidth <= 880) {
    toggleSidebar(false);
  }
}

function setTheme(themeName) {
  document.body.setAttribute('data-theme', themeName);
  runSettingsAction({ action: 'set_theme', theme: themeName });
}

function openProjectModal() { document.getElementById('proj-modal').classList.remove('hidden'); }
function closeProjectModal() { document.getElementById('proj-modal').classList.add('hidden'); }

async function submitNewProject() {
  const name = document.getElementById('proj-name-in').value.trim();
  const path = document.getElementById('proj-path-in').value.trim();
  const stack = document.getElementById('proj-stack-sel').value;
  const init_git = document.getElementById('proj-git-chk').checked;
  if (!name || !path) return showToast('Completa el nombre y la ruta del proyecto.');
  const res = await fetch('/api/desktop/projects', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'create', name, path, stack, init_git })
  });
  const data = await res.json();
  showToast(data.message || (data.ok ? 'Proyecto creado.' : 'Error'));
  if (data.ok) {
    closeProjectModal();
    document.getElementById('proj-name-in').value = '';
    document.getElementById('proj-path-in').value = '';
    currentSessionId = 0;
    await loadBootstrap();
  }
}

async function switchWorkspace(wsName) {
  if (wsName === '__free__') {
    await newConversation(true);
    return;
  }
  await fetch('/api/desktop/projects', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'switch', name: wsName })
  });
  currentSessionId = 0;
  await loadBootstrap();
  showToast('Proyecto activo: ' + wsName);
}

async function newConversation(isFree) {
  const wsTarget = isFree ? '__free__' : (boot && boot.active_workspace ? boot.active_workspace.name : '__free__');
  const res = await fetch('/api/desktop/sessions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'create', workspace: wsTarget })
  });
  const data = await res.json();
  if (data.session) {
    currentSessionId = data.session.id;
    setView('chat');
    await loadBootstrap();
    document.getElementById('chat-input').focus();
  }
}

async function selectConversation(sid, wsName) {
  if (boot && wsName && wsName !== '__free__' && wsName !== boot.active_workspace.name) {
    await fetch('/api/desktop/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'switch', name: wsName })
    });
  }
  currentSessionId = sid;
  setView('chat');
  await loadBootstrap();
}


async function deleteWorkspace(ev, wsName) {
  if (ev) ev.stopPropagation();
  if (!wsName || wsName === 'myrmex-self') {
    showToast('myrmex-self esta protegido.');
    return;
  }
  const ok = confirm("Quitar el proyecto '" + wsName + "' de Myrmex Studio?\n\nTus carpetas y archivos reales en Windows NO se borraran; solo se elimina de la lista de Myrmex.");
  if (!ok) return;
  const res = await fetch('/api/desktop/settings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'delete_workspace', workspace: wsName })
  });
  const data = await res.json();
  showToast(data.message || 'Proyecto eliminado.');
  currentSessionId = 0;
  await loadBootstrap();
  if (currentView === 'map') refreshAgentMap(true);
}

let lastTechState = null;
async function refreshAgentMap(forceFetch) {
  if (forceFetch || !lastTechState) {
    try {
      const r = await fetch('/api/state');
      if (r.ok) lastTechState = await r.json();
    } catch (_) {}
  }
  if (boot) renderAgentMap(boot, lastTechState);
}

function renderAgentMap(data, tech) {
  const t = tech || {};
  const ws = data.active_workspace || { name: '-', path: '', stack: 'generic', branch: 'sin-git' };
  const noc = data.nocturnal || {};
  const stage = t.stage || (noc.active ? (noc.phase || 'PATCH') : 'IDLE');
  const isWorking = Boolean(noc.active || t.daemon_alive || (stage && stage !== 'IDLE' && stage !== 'PASS'));
  const tasks = (t.tasks && t.tasks.length) ? t.tasks : (data.bootstrap_tasks || []);
  const pendN = tasks.filter(x => x.status === 'pending' || x.status === 'in_progress').length;
  const doneN = tasks.filter(x => x.status === 'done').length;
  const hero = document.getElementById('ma-hero-banner');
  if (hero) hero.classList.toggle('working', isWorking);
  const hTitle = document.getElementById('ma-human-title');
  const hDesc = document.getElementById('ma-human-desc');
  if (hTitle && hDesc) {
    if (noc.active) {
      hTitle.textContent = 'Modo Nocturno en marcha sobre ' + ws.name;
      hDesc.textContent = 'Trabajando ahora: ' + (noc.current_task || noc.last_note || 'Ejecutando subtareas') + ' | Modelo: ' + (noc.current_model || data.recommended_model || 'auto');
    } else if (isWorking) {
      hTitle.textContent = 'Colonia trabajando activamente (Fase ' + stage + ')';
      hDesc.textContent = t.live_action_summary || ('Ejecutando con ' + (data.recommended_model || 'auto'));
    } else if (pendN > 0) {
      hTitle.textContent = 'Listo con ' + pendN + ' fase(s) en cola en ' + ws.name;
      hDesc.textContent = 'Las hormigas descansan a 0 tokens esperando que inicies Modo Nocturno o envies un mensaje. Ruta: ' + (ws.path || '-');
    } else {
      hTitle.textContent = 'En reposo total (0 tokens) - Todo al dia en ' + ws.name;
      hDesc.textContent = 'Sin procesos activos. Las hormigas duermen hasta tu proxima orden. Ruta: ' + (ws.path || '-');
    }
  }
  const astS = t.ast_summary || { total_files: (data.ast_files || []).length, total_symbols: 0 };
  const gitI = t.git_info || { branch: ws.branch || 'sin-git', dirty: [], diff_stat: 'Sin cambios' };
  const budget = t.context_budget || { map_kb: 0, prompt_tokens: 0 };
  const envList = t.toolchain || [];
  const envOk = envList.filter(x => x.ok).length;
  const savedAll = Math.max(Number(data.tokens_saved || 0), Number(data.tokens_saved_total || 0), Number(t.tokens_saved || 0));
  const kpiGrid = document.getElementById('ma-kpi-grid');
  if (kpiGrid) {
    kpiGrid.innerHTML = `
      <div class="ma-kpi"><div class="ma-kpi-lbl">Ahorro Real (0 tok)</div><div class="ma-kpi-val" style="color:var(--neon);">~${savedAll.toLocaleString()}</div><div class="ma-kpi-sub">Prompt actual: ~${(budget.prompt_tokens || 0).toLocaleString()} tok</div></div>
      <div class="ma-kpi"><div class="ma-kpi-lbl">Mapa AST Local</div><div class="ma-kpi-val">${astS.total_files || 0} arch</div><div class="ma-kpi-sub">${astS.total_symbols || 0} simbolos | ${budget.map_kb || 0} KB</div></div>
      <div class="ma-kpi"><div class="ma-kpi-lbl">Modelo Recomendado</div><div class="ma-kpi-val" style="color:var(--cyan);">${data.recommended_model || 'auto'}</div><div class="ma-kpi-sub">${data.route_reason || 'Auto Elo'}</div></div>
      <div class="ma-kpi"><div class="ma-kpi-lbl">Cola de Tareas</div><div class="ma-kpi-val" style="color:var(--accent);">${doneN} OK / ${pendN} pend.</div><div class="ma-kpi-sub">Git: ${gitI.branch || 'sin-git'} (${(gitI.dirty || []).length} mod)</div></div>
      <div class="ma-kpi"><div class="ma-kpi-lbl">Memoria Cognitiva</div><div class="ma-kpi-val">${data.semantic_count || 0} FTS5</div><div class="ma-kpi-sub">Playbook: ${(data.playbook_lessons || []).length} | Reglas: ${(data.rules || []).length} | MCP: ${(data.mcp_servers || []).length}</div></div>
      <div class="ma-kpi"><div class="ma-kpi-lbl">Entorno & Canary</div><div class="ma-kpi-val">${envOk}/${envList.length || 0} CLI</div><div class="ma-kpi-sub">Canary 8799 | Curiosidad ${data.curiosity_auto ? 'ON' : 'OFF'}</div></div>
    `;
  }
  const pipe = document.getElementById('ma-pipeline');
  if (pipe) {
    const steps = [
      { k: 'AST', t: '1. Mapa AST (0 tok)', m: (astS.total_files || 0) + ' archivos indexados', d: 'Lee la estructura del proyecto sin gastar tokens leyendo archivos enteros.' },
      { k: 'MEM', t: '2. Memoria & Feromonas', m: (data.semantic_count || 0) + ' notas / ' + ((data.playbook_lessons || []).length) + ' reglas', d: 'Recuerda decisiones previas y evita repetir errores ya corregidos.' },
      { k: 'ROUTE', t: '3. Compresor + Elo', m: (data.recommended_model || 'auto'), d: 'Comprime contexto y elige la IA con mejor tasa de exito real.' },
      { k: 'PATCH', t: '4. Parche Quirurgico', m: 'SEARCH / REPLACE', d: 'Edita solo las lineas exactas en disco ahorrando hasta 80% de tokens.' },
      { k: 'CANARY', t: '5. Guardia Canary', m: 'Compile + Puerto 8799', d: 'Verifica compilacion y arranque HTTP antes de aprobar cambios.' }
    ];
    const activeK = (stage === 'AST' || stage === 'WAVE') ? 'AST' : ((stage === 'PLAN' || stage === 'CHAT') ? 'ROUTE' : ((stage === 'PATCH' || stage === 'ROUTE') ? 'PATCH' : (stage === 'GATE' ? 'CANARY' : '')));
    pipe.innerHTML = steps.map(s => `<div class="ma-step ${s.k === activeK ? 'active' : ''}"><div class="ma-step-title">${s.t}</div><div class="ma-step-meta">${s.m}</div><div class="ma-step-desc">${s.d}</div></div>`).join('');
  }
  const ptb = document.getElementById('ma-projects-tbody');
  if (ptb) {
    ptb.innerHTML = (data.workspaces || []).map(w => `
      <tr>
        <td><strong>${w.name}</strong> ${w.name === ws.name ? '<span class="ma-pill ok">ACTIVO</span>' : ''}</td>
        <td style="color:var(--muted); word-break:break-all;">${w.path || ''}</td>
        <td>${w.name !== 'myrmex-self' ? `<button class="btn-act" style="color:var(--coral); padding:3px 8px; font-size:11px;" onclick="deleteWorkspace(event, '${w.name}')">Eliminar</button>` : '<span class="ma-pill dim">Nucleo</span>'}</td>
      </tr>
    `).join('');
  }
  const prb = document.getElementById('ma-providers-tbody');
  if (prb) {
    const elos = data.elo_ranking || [];
    prb.innerHTML = (data.roster || []).map(r => {
      const cls = r.state === 'ready' ? 'ok' : (r.state === 'cooldown' ? 'warn' : 'dim');
      const hit = elos.find(e => String(e.model_id || '').includes(r.name.split('_')[0]));
      return `<tr><td><strong>${r.name}</strong></td><td><span class="ma-pill ${cls}">${r.state}</span></td><td style="color:var(--muted);">${hit ? (hit.model_id + ' | Elo ' + hit.elo + ' (' + hit.wins + 'W/' + hit.losses + 'L)') : '-'}</td></tr>`;
    }).join('');
  }
  const tList = document.getElementById('ma-tasks-list');
  if (tList) {
    tList.innerHTML = tasks.length
      ? tasks.map(tk => `<div style="margin-bottom:6px;"><span class="ma-pill ${tk.status === 'done' ? 'ok' : (tk.status === 'in_progress' ? 'warn' : 'dim')}">${tk.status}</span> <strong>#${tk.id}</strong> ${String(tk.title || '').replace(/</g, '&lt;')}</div>`).join('')
      : 'Sin tareas pendientes en este proyecto.';
  }
  const eList = document.getElementById('ma-events-list');
  if (eList) {
    const evs = (t.events || []).slice().reverse().slice(0, 18);
    eList.innerHTML = evs.length
      ? evs.map(ev => `<div style="margin-bottom:4px;"><strong style="color:var(--cyan);">[${ev.kind || 'SYS'}]</strong> ${String(ev.message || '').replace(/</g, '&lt;')}</div>`).join('')
      : 'Sin eventos recientes.';
  }
}

async function deleteConversation(ev, sid) {
  ev.stopPropagation();
  await fetch('/api/desktop/sessions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'delete', session_id: sid })
  });
  if (currentSessionId === sid) currentSessionId = 0;
  await loadBootstrap();
}

async function changeModel(modelId) {
  await runSettingsAction({ action: 'set_model', model: modelId });
}

async function runSettingsAction(body) {
  const res = await fetch('/api/desktop/settings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  const data = await res.json();
  if (data.message) showToast(data.message);
  await loadBootstrap();
}

async function saveKey() {
  const provider = document.getElementById('key-prov-sel').value;
  const value = document.getElementById('key-val-in').value.trim();
  if (!value) return showToast('Ingresa una clave API.');
  document.getElementById('key-val-in').value = '';
  await runSettingsAction({ action: 'set_key', provider, value });
}

async function saveUpdateRepo() {
  const repo = (document.getElementById('upd-repo-in').value || '').trim();
  if (!repo) return showToast('Ingresa un repositorio GitHub valido.');
  await runSettingsAction({ action: 'set_update_repo', repo });
}

async function applyAutoUpdate() {
  await runSettingsAction({ action: 'apply_update' });
}

async function quickConnectAccount(provider, name) {
  const val = window.prompt('Pega tu API Key para ' + name + ':');
  if (!val || !val.trim()) return;
  await runSettingsAction({ action: 'set_key', provider, value: val.trim() });
}

function selectEloStack(stack) {
  selectedEloStack = stack;
  if (boot) renderModelsEloPanel(boot);
}

function renderModelsEloPanel(data) {
  const ws = data.active_workspace || { stack: 'generic' };
  const activeStack = (ws.stack || 'generic').toLowerCase();
  const eloRows = data.elo_ranking || [];
  const models = (data.models || []).filter(m => m.id !== 'auto');
  const rosterByProv = {};
  (data.roster || []).forEach(r => { rosterByProv[r.name] = r.state; });

  const stackSet = new Set([activeStack, 'python', 'web', 'rust-webgl', 'cpp', 'generic']);
  eloRows.forEach(r => { if (r.stack) stackSet.add(String(r.stack).toLowerCase()); });
  const stacks = Array.from(stackSet);
  if (!selectedEloStack || (selectedEloStack !== '__all__' && !stackSet.has(selectedEloStack))) {
    selectedEloStack = activeStack;
  }

  const filterBar = document.getElementById('elo-stack-filters');
  if (filterBar) {
    const chips = stacks.map(st => `
      <button class="elo-stack-chip ${selectedEloStack === st ? 'active' : ''}" onclick="selectEloStack('${st}')">
        ${st}${st === activeStack ? ' (activo)' : ''}
      </button>
    `).join('');
    filterBar.innerHTML = chips + `
      <button class="elo-stack-chip ${selectedEloStack === '__all__' ? 'active' : ''}" onclick="selectEloStack('__all__')">Todos los stacks</button>
    `;
  }

  const eloLookup = {};
  eloRows.forEach(r => {
    const st = String(r.stack || 'generic').toLowerCase();
    if (selectedEloStack === '__all__' || st === selectedEloStack) {
      const prev = eloLookup[r.model_id];
      if (!prev || Number(r.elo) > Number(prev.elo)) {
        eloLookup[r.model_id] = r;
      }
    }
  });

  const combined = models.map(m => {
    const rec = eloLookup[m.id];
    const wins = rec ? Number(rec.wins || 0) : 0;
    const losses = rec ? Number(rec.losses || 0) : 0;
    const total = wins + losses;
    return {
      id: m.id,
      label: m.label,
      provider: m.provider || '',
      color: m.color || '#38bdf8',
      elo: rec ? Number(rec.elo || 1200) : 1200,
      wins,
      losses,
      total,
      winRate: total > 0 ? Math.round((wins / total) * 100) : 0,
      avgSec: rec ? Number(rec.avg_sec || 0) : 0,
      stack: rec ? rec.stack : (selectedEloStack === '__all__' ? activeStack : selectedEloStack),
      learned: Boolean(rec && total > 0),
      state: rosterByProv[m.provider] || 'ready'
    };
  });

  eloRows.forEach(r => {
    const st = String(r.stack || 'generic').toLowerCase();
    if (selectedEloStack !== '__all__' && st !== selectedEloStack) return;
    if (!combined.some(c => c.id === r.model_id)) {
      const wins = Number(r.wins || 0);
      const losses = Number(r.losses || 0);
      const total = wins + losses;
      combined.push({
        id: r.model_id,
        label: r.model_id,
        provider: 'auto',
        color: '#38bdf8',
        elo: Number(r.elo || 1200),
        wins,
        losses,
        total,
        winRate: total > 0 ? Math.round((wins / total) * 100) : 0,
        avgSec: Number(r.avg_sec || 0),
        stack: st,
        learned: total > 0,
        state: 'ready'
      });
    }
  });

  combined.sort((a, b) => (b.elo - a.elo) || (b.wins - a.wins) || a.label.localeCompare(b.label));

  const navBadge = document.getElementById('elo-nav-badge');
  if (navBadge) {
    navBadge.textContent = combined.length ? String(Math.round(combined[0].elo)) : 'ELO';
  }

  const headEl = document.getElementById('models-elo-heading');
  if (headEl) {
    headEl.textContent = selectedEloStack === '__all__'
      ? 'Ranking Elo Global (Todos los Stacks)'
      : ('Ranking Elo Aprendido · Stack ' + selectedEloStack.toUpperCase());
  }
  const routeBadge = document.getElementById('models-route-badge');
  if (routeBadge) {
    routeBadge.textContent = 'Recomendado: ' + (data.recommended_model || 'auto') + ' · ' + (data.route_reason || 'Auto');
  }

  const spotEl = document.getElementById('elo-spotlight-card');
  if (spotEl && combined.length) {
    const top = combined[0];
    spotEl.innerHTML = `
      <div>
        <div style="font-size:11px; color:var(--accent); font-weight:700; text-transform:uppercase; letter-spacing:0.5px;">
          TOP 1 · Lider Elo en ${selectedEloStack === '__all__' ? 'Global' : selectedEloStack}
        </div>
        <div style="font-size:18px; font-weight:800; margin-top:3px; display:flex; align-items:center; gap:8px;">
          <span style="width:10px;height:10px;border-radius:50%;background:${top.color};display:inline-block;"></span>
          <span>${top.label}</span>
          <span style="font-size:13px; color:var(--neon);">Elo ${top.elo.toFixed(1)}</span>
        </div>
        <div style="font-size:12px; color:var(--muted); margin-top:3px;">
          ${top.learned ? (`${top.wins} victorias · ${top.losses} fallos (${top.winRate}% exito) · Promedio ${top.avgSec.toFixed(1)}s`) : 'Calibracion base 1200 · Aprende automaticamente en cada forrajeo y vuelo nocturno.'}
        </div>
      </div>
      <div style="display:flex; gap:8px; align-items:center;">
        <button class="btn-act amber" onclick="changeModel('${top.id}')">Usar ${top.label}</button>
      </div>
    `;
  }

  const listEl = document.getElementById('models-elo-list');
  if (listEl) {
    listEl.innerHTML = combined.map((m, idx) => {
      const rank = idx + 1;
      const rCls = rank === 1 ? 'r1' : (rank === 2 ? 'r2' : (rank === 3 ? 'r3' : ''));
      const pct = Math.max(8, Math.min(100, Math.round(((m.elo - 800) / 1200) * 100)));
      const isSelected = data.selected_model === m.id || (data.selected_model === 'auto' && data.recommended_model === m.id);
      const stCol = m.state === 'ready' ? 'var(--neon)' : (m.state === 'cooldown' ? 'var(--accent)' : 'var(--muted)');
      return `
        <div class="elo-row-card ${rank === 1 ? 'top1' : ''}">
          <span class="elo-rank-badge ${rCls}">#${rank}</span>
          <div>
            <div style="font-weight:700; display:flex; align-items:center; gap:7px;">
              <span style="width:8px;height:8px;border-radius:50%;background:${m.color};display:inline-block;"></span>
              <span>${m.label}</span>
            </div>
            <div style="font-size:11px; color:var(--muted); margin-top:2px;">
              ${m.provider || 'local'} · <span style="color:${stCol};">${m.state}</span> · stack ${m.stack}
            </div>
          </div>
          <div>
            <div style="display:flex; justify-content:space-between; font-size:11.5px;">
              <strong style="color:var(--cyan);">Elo ${m.elo.toFixed(1)}</strong>
              <span style="color:var(--muted);">${m.learned ? (m.winRate + '% · ' + m.avgSec.toFixed(1) + 's') : 'base'}</span>
            </div>
            <div class="elo-bar-track"><div class="elo-bar-fill" style="width:${pct}%;"></div></div>
          </div>
          <div style="font-size:11.5px; color:var(--muted); text-align:right;">
            <span style="color:var(--neon); font-weight:700;">${m.wins}W</span> / <span style="color:var(--coral);">${m.losses}L</span>
          </div>
          <div style="text-align:right;">
            ${isSelected
              ? '<span class="nav-pill">ACTIVO</span>'
              : `<button class="btn-act" style="padding:4px 10px;font-size:11px;" onclick="changeModel('${m.id}')">Activar</button>`}
          </div>
        </div>
      `;
    }).join('');
  }

  const pbEl = document.getElementById('models-playbook-list');
  if (pbEl) {
    const lessons = data.playbook_lessons || [];
    pbEl.innerHTML = lessons.length
      ? lessons.map(l => `
          <div class="list-line">
            <span><strong style="color:var(--accent);">[${l.stack || 'generic'}]</strong> ${l.fix_rule || l.root_cause || ''}</span>
            <span style="font-size:11px; color:var(--cyan);">${l.hits || 1}x</span>
          </div>
        `).join('')
      : '<div style="font-size:12px; color:var(--muted);">Aun sin lecciones registradas; el Playbook guarda automaticamente soluciones verificadas de cada error.</div>';
  }
}

async function saveMobilePin() {
  const pin = document.getElementById('mobile-pin-in').value.trim();
  await runSettingsAction({ action: 'set_mobile_pin', pin });
}

async function addRule() {
  const inp = document.getElementById('new-rule-in');
  const rule = inp.value.trim();
  if (!rule) return;
  inp.value = '';
  await runSettingsAction({ action: 'add_rule', rule });
}

async function addMcp() {
  const n = document.getElementById('mcp-name-in');
  const c = document.getElementById('mcp-cmd-in');
  if (!n.value.trim() || !c.value.trim()) return;
  await runSettingsAction({ action: 'mcp_add', name: n.value.trim(), command: c.value.trim() });
  n.value = '';
  c.value = '';
}

async function startNocturnal() {
  const obj = document.getElementById('noc-obj-in').value.trim();
  const res = await fetch('/api/desktop/nocturnal', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'start', objective: obj })
  });
  const data = await res.json();
  if (data.message) showToast(data.message);
  await loadBootstrap();
}

async function stopNocturnal() {
  const res = await fetch('/api/desktop/nocturnal', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'stop' })
  });
  const data = await res.json();
  if (data.message) showToast(data.message);
  await loadBootstrap();
}

async function saveNocturnalSchedule(enabled) {
  const sh = parseInt(document.getElementById('noc-sh-in').value || '22', 10);
  const eh = parseInt(document.getElementById('noc-eh-in').value || '7', 10);
  const res = await fetch('/api/desktop/nocturnal', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'schedule', enabled, start_hour: sh, end_hour: eh })
  });
  const data = await res.json();
  if (data.message) showToast(data.message);
  await loadBootstrap();
}

function quickSend(cmdText) {
  document.getElementById('chat-input').value = cmdText;
  sendOrStop();
}

async function runQuickSkill(cmdText) {
  setView('chat');
  quickSend(cmdText);
}

async function runStudioCmd(cmdText) {
  showToast('Ejecutando: ' + cmdText);
  await fetch('/api/desktop/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: cmdText, mode: 'chat', session_id: currentSessionId })
  });
  setTimeout(loadBootstrap, 1100);
}

async function previewArtifact(rel, kind, name) {
  const box = document.getElementById('studio-preview-box');
  const url = '/api/artifact?path=' + encodeURIComponent(rel);
  if (kind === 'image') {
    box.innerHTML = `<div style="margin-bottom:6px;font-weight:600;">${name}</div><img src="${url}" style="max-width:220px; border-radius:6px; border:1px solid var(--border-hi);">`;
  } else if (kind === 'audio') {
    box.innerHTML = `<div style="margin-bottom:8px;font-weight:600;">${name}</div><audio controls autoplay src="${url}" style="width:100%;"></audio>`;
  } else {
    const res = await fetch(url);
    const txt = await res.text();
    const esc = txt.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    box.innerHTML = `<div style="margin-bottom:6px;font-weight:600;color:var(--cyan);">${name}</div><pre style="white-space:pre-wrap;font-size:11.5px;line-height:1.45;">${esc}</pre>`;
  }
}

async function sendOrStop() {
  if (boot && boot.chat_state && boot.chat_state.busy) {
    await runSettingsAction({ action: 'stop_chat' });
    return;
  }
  const inp = document.getElementById('chat-input');
  const text = inp.value.trim();
  if (!text) return;
  inp.value = '';
  document.getElementById('suggest-pop').classList.add('hidden');
  const mode = document.getElementById('mode-select').value;
  const res = await fetch('/api/desktop/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, mode, session_id: currentSessionId })
  });
  const data = await res.json();
  if (!data.ok && data.error) showToast(data.error);
  if (data.session_id) currentSessionId = data.session_id;
  await loadBootstrap();
}

function handleInputKey(ev) {
  if (ev.key === 'Enter' && !ev.shiftKey) {
    ev.preventDefault();
    sendOrStop();
  }
}

function insertPrefix(ch) {
  const inp = document.getElementById('chat-input');
  inp.value = ch;
  inp.focus();
  handleInputSuggest();
}

function handleInputSuggest() {
  const inp = document.getElementById('chat-input');
  const pop = document.getElementById('suggest-pop');
  const val = inp.value;

  if (val.startsWith('/')) {
    const q = val.toLowerCase();
    const matches = SLASH_COMMANDS.filter(x => x.cmd.startsWith(q));
    if (matches.length === 0) { pop.classList.add('hidden'); return; }
    pop.innerHTML = matches.map(m => `
      <div class="suggest-item" onclick="pickSuggest('${m.cmd.replace(/'/g, '')}', true)">
        <strong style="color:var(--neon);">${m.cmd}</strong>
        <span style="color:var(--muted);">${m.desc}</span>
      </div>
    `).join('');
    pop.classList.remove('hidden');
    return;
  }

  const lastAt = val.lastIndexOf('@');
  if (lastAt >= 0 && (lastAt === 0 || val[lastAt - 1] === ' ')) {
    const frag = val.slice(lastAt + 1).toLowerCase();
    const files = (boot && boot.ast_files ? boot.ast_files : []).filter(f => f.toLowerCase().includes(frag)).slice(0, 10);
    if (files.length === 0) { pop.classList.add('hidden'); return; }
    pop.innerHTML = files.map(f => `
      <div class="suggest-item" onclick="pickSuggest('${f.replace(/'/g, '')}', false)">
        <span style="color:var(--cyan);">@${f}</span>
        <span style="color:var(--muted);">AST</span>
      </div>
    `).join('');
    pop.classList.remove('hidden');
    return;
  }

  pop.classList.add('hidden');
}

function pickSuggest(val, isSlash) {
  const inp = document.getElementById('chat-input');
  if (isSlash) {
    inp.value = val;
  } else {
    const lastAt = inp.value.lastIndexOf('@');
    inp.value = inp.value.slice(0, lastAt) + '@' + val + ' ';
  }
  document.getElementById('suggest-pop').classList.add('hidden');
  inp.focus();
}

function copyCodeBlock(idx) {
  const txt = codeBlocksCache[idx] || '';
  navigator.clipboard.writeText(txt);
  showToast('Codigo copiado al portapapeles.');
}

function formatMessageHtml(raw) {
  let s = (raw || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  s = s.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocksCache.length;
    const rawUnescaped = code.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
    codeBlocksCache.push(rawUnescaped);
    const lines = code.split('\n').map(ln => {
      if (ln.startsWith('+') && !ln.startsWith('+++')) return `<span class="diff-add">${ln}</span>`;
      if (ln.startsWith('-') && !ln.startsWith('---')) return `<span class="diff-del">${ln}</span>`;
      if (ln.startsWith('@@')) return `<span class="diff-hunk">${ln}</span>`;
      return ln;
    }).join('\n');
    return `<div class="code-card"><div class="code-head"><span>${lang || 'code'}</span><button class="copy-btn" onclick="copyCodeBlock(${idx})">Copiar</button></div><pre class="code-body">${lines}</pre></div>`;
  });
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
  s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  return s;
}

function renderAll(data) {
  boot = data;
  try { renderProfilesUI(data); } catch (e) {}
  if (data.theme) {
    document.body.setAttribute('data-theme', data.theme);
  }
  if (!currentSessionId && data.current_session_id) {
    currentSessionId = data.current_session_id;
  }

  const ws = data.active_workspace || { name: 'Myrmex', branch: 'main', stack: 'generic' };
  const isFree = Boolean(data.is_free_chat);
  document.getElementById('tb-project-name').textContent = isFree ? 'Chat Libre (Sin Proyecto)' : ws.name;
  document.getElementById('tb-tokens').textContent = '~' + (data.tokens_saved || 0).toLocaleString() + ' tok ahorrados';
  document.getElementById('tb-plan-chip').textContent = 'PLAN: ' + (data.plan_tier || 'free').toUpperCase();
  document.getElementById('git-branch-pill').textContent = isFree ? '🍃 0 contexto repo' : ('⎇ ' + (ws.branch || 'sin-git'));
  document.getElementById('route-reason-pill').textContent = isFree ? 'Modo Minimo Tokens' : (data.route_reason || 'Auto');
  document.getElementById('comp-scope-icon').textContent = isFree ? '🍃' : '📁';

  const nocNow = data.nocturnal || {};
  const busy = Boolean((data.chat_state && data.chat_state.busy) || nocNow.active);
  const dot = document.getElementById('tb-dot');
  dot.classList.toggle('busy', busy);
  document.getElementById('tb-status-text').textContent = nocNow.active
    ? ('🌙 Nocturno (' + (nocNow.elapsed_sec || 0) + 's): ' + (nocNow.current_model || 'auto'))
    : (busy ? ('Ejecutando: ' + (data.chat_state.status_text || 'forrajeo...')) : 'En guardia · 0 tok UI');
  const chatNoc = document.getElementById('chat-noc-banner');
  if (chatNoc) {
    chatNoc.classList.toggle('hidden', !nocNow.active);
    if (nocNow.active) {
      document.getElementById('chat-noc-title').textContent = '🌙 Nocturno (' + (nocNow.phase || 'ACTIVO') + ' · ' + (nocNow.elapsed_sec || 0) + 's)';
      document.getElementById('chat-noc-desc').textContent = (nocNow.current_task || nocNow.last_note || '') + ' [' + (nocNow.current_model || 'auto') + ']';
    }
  }
  const sendBtn = document.getElementById('btn-send');
  sendBtn.textContent = busy ? '■' : '↑';
  sendBtn.classList.toggle('stop', busy);

  const wsSel = document.getElementById('ws-select');
  const freeOpt = `<option value="__free__" ${isFree ? 'selected' : ''}>🍃 Chat Libre (Sin Proyecto)</option>`;
  wsSel.innerHTML = freeOpt + (data.workspaces || []).map(w =>
    `<option value="${w.name}" ${(!isFree && w.name === ws.name) ? 'selected' : ''}>${w.name}</option>`
  ).join('');

  const mSel = document.getElementById('model-select');
  const activeStackLow = (ws.stack || 'generic').toLowerCase();
  const stackEloByModel = {};
  (data.elo_ranking || []).forEach(r => {
    if (String(r.stack || '').toLowerCase() === activeStackLow) {
      stackEloByModel[r.model_id] = Math.round(Number(r.elo || 1200));
    }
  });
  mSel.innerHTML = (data.models || []).map(m => {
    const eloTag = stackEloByModel[m.id] ? (' · Elo ' + stackEloByModel[m.id]) : '';
    return `<option value="${m.id}" ${m.id === data.selected_model ? 'selected' : ''}>${m.label}${eloTag}</option>`;
  }).join('');

  const sessions = data.sessions || [];
  const freeSessions = sessions.filter(s => s.workspace === '__free__');
  document.getElementById('free-chats-list').innerHTML = freeSessions.length
    ? freeSessions.slice(0, 10).map(s => `
        <div class="conv-row ${s.id === currentSessionId ? 'active-conv' : ''}" onclick="selectConversation(${s.id}, '__free__')">
          <span class="conv-title">${MINI_SVG_LEAF}${s.title}</span>
          <button class="conv-del" onclick="deleteConversation(event, ${s.id})">×</button>
        </div>
      `).join('')
    : '<div style="font-size:11px; color:var(--muted); padding:4px 8px;">Pulsa + Libre para preguntar sin gastar contexto</div>';

  const projTree = document.getElementById('projects-tree');
  projTree.innerHTML = (data.workspaces || []).map(p => {
    const pSess = sessions.filter(s => s.workspace === p.name).slice(0, 5);
    const subHtml = pSess.length
      ? pSess.map(s => `
          <div class="conv-row ${s.id === currentSessionId ? 'active-conv' : ''}" onclick="selectConversation(${s.id}, '${p.name}')">
            <span class="conv-title">${s.title}</span>
            <button class="conv-del" onclick="deleteConversation(event, ${s.id})">×</button>
          </div>
        `).join('')
      : `<div style="font-size:11px; color:var(--muted); opacity:0.6; padding:3px 8px;">Sin chats aun</div>`;
    return `
      <div class="proj-group">
        <div class="proj-row ${(!isFree && p.name === ws.name) ? 'active-proj' : ''}" onclick="switchWorkspace('${p.name}')">
          <span class="proj-row-left" title="${p.path || p.name}">${MINI_SVG_FOLDER}${p.name}</span>
          <span class="proj-row-right">
            <span style="font-size:10px; color:var(--muted);">${p.stack || ''}</span>
            ${p.name !== 'myrmex-self' ? `<button class="proj-del-btn" title="Quitar proyecto de Myrmex (no borra archivos del disco)" onclick="deleteWorkspace(event, '${p.name}')">×</button>` : ''}
          </span>
        </div>
        <div class="proj-sub-list">${subHtml}</div>
      </div>
    `;
  }).join('');

  codeBlocksCache = [];
  const msgs = data.messages || [];
  const welcome = document.getElementById('welcome-box');
  const thread = document.getElementById('msg-thread');
  if (msgs.length === 0) {
    welcome.classList.remove('hidden');
    thread.classList.add('hidden');
  } else {
    welcome.classList.add('hidden');
    thread.classList.remove('hidden');
    const prevCount = thread.childElementCount;
    thread.innerHTML = msgs.map(m => `
      <div class="msg-row ${m.role}">
        <div class="msg-meta">${m.role === 'user' ? 'Josué' : ('Myrmex · ' + (m.model_tag || 'colonia'))}</div>
        <div class="msg-bubble">${formatMessageHtml(m.content)}</div>
      </div>
    `).join('');
    if (busy) {
      thread.innerHTML += `
        <div class="msg-row assistant">
          <div class="msg-meta">Myrmex · ${data.chat_state.model || 'procesando'}</div>
          <div class="msg-bubble" style="color:var(--accent);">Procesando en segundo plano...</div>
        </div>
      `;
    }
    if (msgs.length !== prevCount) {
      const sc = document.getElementById('chat-scroll');
      sc.scrollTop = sc.scrollHeight;
    }
  }

  const arts = data.artifacts || [];
  document.getElementById('studio-artifacts-list').innerHTML = arts.length
    ? arts.map(a => `
        <div class="list-line" style="cursor:pointer;" onclick="previewArtifact('${a.rel}', '${a.kind}', '${a.name}')">
          <span><strong style="color:var(--accent);">[${a.bucket}]</strong> ${a.name}</span>
          <span style="color:var(--muted);">${a.size_kb} KB</span>
        </div>
      `).join('')
    : '<div style="font-size:12px; color:var(--muted);">Usa los botones superiores para generar texturas PBR, audio o dossiers.</div>';

  const noc = data.nocturnal || {};
  const nocBadge = document.getElementById('noc-nav-badge');
  nocBadge.textContent = noc.active ? 'ACTIVO' : 'OFF';
  document.getElementById('noc-live-card').innerHTML = `
    <div><strong>Estado:</strong> <span style="color:${noc.active ? 'var(--neon)' : 'var(--muted)'};">${noc.active ? (noc.phase + ' · ' + noc.elapsed_sec + 's') : (noc.phase || 'En guardia')}</span></div>
    <div><strong>Tiempo estimado cola:</strong> <span style="color:var(--accent);">~${noc.estimated_total_min || 0} min (${((noc.estimated_total_min || 0) / 60).toFixed(1)} h)</span> · Tarea actual: ~${noc.current_task_est_min || 0} min</div>
    <div><strong>Tarea actual:</strong> ${noc.current_task || 'Ninguna'}</div>
    <div><strong>IA asignada:</strong> <span style="color:var(--cyan);">${noc.current_model || 'Auto'}</span></div>
    <div><strong>Completadas / Fallidas:</strong> <span style="color:var(--neon);">${noc.completed_count || 0}</span> / <span style="color:var(--coral);">${noc.failed_count || 0}</span></div>
    <div style="color:var(--muted); margin-top:4px;">${noc.last_note || ''}</div>
  `;
  document.getElementById('noc-sched-info').textContent = noc.schedule_enabled
    ? `Horario activo: ${String(noc.start_hour).padStart(2, '0')}:00 a ${String(noc.end_hour).padStart(2, '0')}:00`
    : 'Horario automatico desactivado.';

  if (data.mobile_qr_svg) {
    document.getElementById('mobile-qr-box').innerHTML = data.mobile_qr_svg;
  }
  if (data.mobile_url) {
    document.getElementById('mobile-url-txt').textContent = data.mobile_url;
  }
  document.getElementById('mobile-pin-status').textContent = data.mobile_pin ? ('PIN activo (' + data.mobile_pin.length + ' digitos)') : 'Sin PIN (acceso directo en Wi-Fi)';

  const planTier = data.plan_tier || 'free';
  ['free', 'pro', 'ultra'].forEach(t => {
    const b = document.getElementById('plan-' + t + '-btn');
    if (b) b.classList.toggle('amber', planTier === t);
  });

  const hooks = data.hooks || {};
  document.getElementById('hooks-status-box').textContent =
    `pre_patch: ${(hooks.pre_patch && hooks.pre_patch.enabled !== false) ? 'ON (Snapshot Git)' : 'OFF'} · post_patch: ${(hooks.post_patch && hooks.post_patch.enabled !== false) ? 'ON (Secretos + Verify)' : 'OFF'}`;

  document.getElementById('rules-list-box').innerHTML = (data.rules || []).map(r => `
    <div class="list-line">
      <span><strong style="color:var(--cyan);">[${r.id}]</strong> ${r.description}</span>
      <span style="font-size:10px; color:var(--muted);">${r.scope}</span>
    </div>
  `).join('');

  const mcps = data.mcp_servers || [];
  document.getElementById('mcp-list-box').innerHTML = mcps.length
    ? mcps.map(m => `
        <div class="list-line">
          <span><strong>${m.name}</strong> · <code>${m.command}</code></span>
          <button class="btn-act" style="padding:3px 8px;font-size:11px;" onclick="runQuickSkill('/mcp discover ${m.name}')">Discover</button>
        </div>
      `).join('')
    : '<div style="font-size:12px; color:var(--muted);">Sin servidores MCP registrados aun.</div>';

  document.getElementById('keys-list-box').innerHTML = (data.keys || []).map(k => `
    <div class="list-line">
      <span><strong>${k.provider}</strong>: <span style="color:${k.masked === 'sin configurar' ? 'var(--muted)' : 'var(--neon)'};">${k.masked}</span></span>
      ${k.masked !== 'sin configurar' ? `<button class="btn-act" style="padding:2px 8px;color:var(--coral);" onclick="runSettingsAction({action:'del_key', provider:'${k.provider}'})">Borrar</button>` : ''}
    </div>
  `).join('');

  const tokSaved = Number(data.tokens_saved_total || 0);
  const tbSaved = document.getElementById('tb-saved-tok');
  if (tbSaved && tokSaved > 0) { tbSaved.textContent = '~' + tokSaved + ' tok ahorrados'; }
  const evo = data.evolution_diff || {};
  const diffBox = document.getElementById('evo-diff-box');
  if (diffBox) {
    diffBox.textContent = evo.has_changes
      ? ('Rama: ' + (evo.branch || '') + '\n' + (evo.stat || evo.working_tree || '') + '\n\n' + (evo.diff || '').slice(0, 4500))
      : ('Rama actual: ' + (evo.branch || 'main') + ' · Arbol limpio sin cambios pendientes.');
  }
  const eloBox = document.getElementById('elo-playbook-box');
  if (eloBox) {
    const elos = (data.elo_ranking || []).slice(0, 4).map(r => `${r.model_id}(${r.stack}): ${r.elo}`).join(' | ');
    const pbN = (data.playbook_lessons || []).length;
    eloBox.textContent = `Elo Top: ${elos || 'aprendiendo...'} · Playbook de Feromonas: ${pbN} lecciones`;
  }
  const curBtn = document.getElementById('btn-curiosity-toggle');
  if (curBtn) { curBtn.textContent = 'Curiosidad Autonoma: ' + (data.curiosity_auto ? 'ON' : 'OFF'); }
  const v8Line = document.getElementById('v8-status-line');
  if (v8Line) {
    const mcps = (data.mcp_servers || []).map(s => s.name + (s.enabled ? '(ON)' : '(OFF)')).join(', ');
    v8Line.textContent = 'Memoria FTS5: ' + (data.semantic_count || 0) + ' notas · MCP: ' + (mcps || 'ninguno');
  }
  renderProfilesUI(data);
  const upd = data.update_info || {};
  const chSel = document.getElementById('upd-channel-sel');
  if (chSel && upd.channel) { chSel.value = upd.channel; }
  const updEl = document.getElementById('upd-status-txt');
  if (updEl) {
    updEl.textContent = `Version actual: v${upd.current_version || '0.9.0-beta.1'} · Remota: v${upd.latest_version || '0.9.0-beta.1'} · Repo: ${upd.repo || '(sin configurar)'}`;
  }
  const repoIn = document.getElementById('upd-repo-in');
  if (repoIn && !repoIn.value && upd.repo) repoIn.value = upd.repo;
  const uBanner = document.getElementById('update-banner');
  if (uBanner && upd.update_available) {
    document.getElementById('update-banner-txt').textContent = `Nueva version v${upd.latest_version} disponible: ${upd.release_notes || ''}`;
    uBanner.classList.remove('hidden');
  }

  document.getElementById('accounts-list-box').innerHTML = (data.accounts || []).map(a => {
    const loginBtn = a.kind === 'cli'
      ? (a.linked
          ? `<button class="btn-act" style="padding:3px 8px;font-size:11px;" onclick="runSettingsAction({action:'cli_login', provider:'${a.id}'})">Iniciar Sesion CLI</button><button class="btn-act" style="padding:3px 8px;font-size:11px;color:var(--coral);" onclick="runSettingsAction({action:'unlink_cli', provider:'${a.id}'})">Desvincular</button>`
          : `<button class="btn-act green" style="padding:3px 8px;font-size:11px;" onclick="runSettingsAction({action:'link_cli', provider:'${a.id}'})">Vincular CLI</button>`)
      : `<a href="${a.signup_url}" target="_blank" class="btn-act" style="padding:3px 8px;font-size:11px;text-decoration:none;">Abrir Login</a><button class="btn-act green" style="padding:3px 8px;font-size:11px;" onclick="quickConnectAccount('${a.id}', '${a.name}')">Conectar Cuenta</button>`;
    return `
      <div class="list-line" style="flex-direction:column; align-items:stretch;">
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <strong>${a.name}</strong>
          <span style="font-size:11px; color:${a.authenticated ? 'var(--neon)' : 'var(--muted)'};">${a.authenticated ? '● Conectado' : '○ Pendiente'}</span>
        </div>
        <div style="font-size:11px; color:var(--muted);">${a.detail}</div>
        <div style="display:flex; gap:6px; margin-top:4px;">
          ${loginBtn}
          <button class="btn-act" style="padding:3px 8px;font-size:11px;" onclick="runSettingsAction({action:'test_provider', provider:'${a.id}'})">Probar</button>
          <button class="btn-act" style="padding:3px 8px;font-size:11px;" onclick="runSettingsAction({action:'toggle_provider', provider:'${a.id}'})">${a.enabled ? 'Pausar' : 'Activar'}</button>
        </div>
      </div>
    `;
  }).join('');
  renderModelsEloPanel(data);
  updateColony25D(data);
  if (currentView === 'map') renderAgentMap(data, lastTechState);
}

__COLONY_25D_SCRIPT__

async function loadBootstrap() {
  try {
    const res = await fetch('/api/desktop/bootstrap?session_id=' + encodeURIComponent(currentSessionId));
    if (res.ok) {
      const data = await res.json();
      renderAll(data);
    }
  } catch (e) {}
}

setInterval(() => {
  if (currentView !== 'anthill' || !c25State.studioMode) {
    loadBootstrap();
  }
}, 1400);

syncResponsiveSidebar();
bindColony25DEvents();
loadBootstrap();

function toggleTermBody() {
  const b = document.getElementById('term-body');
  if (b) b.classList.toggle('hidden');
}
async function runTermCmd() {
  const inp = document.getElementById('term-cmd-in');
  const out = document.getElementById('term-out-box');
  const cmd = inp ? inp.value.trim() : '';
  if (!cmd) return;
  if (out) out.textContent = 'Ejecutando: ' + cmd + '...';
  const res = await fetch('/api/desktop/settings', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({action: 'run_terminal', command: cmd})
  });
  const data = await res.json();
  if (out) {
    out.textContent = data.message || 'Sin salida.';
    out.style.color = data.ok ? '#86efac' : '#fca5a5';
  }
}
function sendTermErrorToChat() {
  const out = document.getElementById('term-out-box');
  const txt = out ? out.textContent.trim() : '';
  if (!txt || txt === 'Terminal lista.') return;
  const chatIn = document.getElementById('chat-input') || document.querySelector('textarea');
  if (chatIn) {
    chatIn.value = 'Diagnostica y corrige este error de terminal usando parches quirurgicos:\n' + txt.slice(0, 2200);
    chatIn.focus();
  }
}
async function addMcpQuick() {
  const name = (document.getElementById('mcp-name-in') || {}).value || '';
  const command = (document.getElementById('mcp-cmd-in') || {}).value || '';
  const args = (document.getElementById('mcp-args-in') || {}).value || '';
  await runSettingsAction({action: 'mcp_add', name, command, args});
}
function renderProfilesUI(data) {
  const profs = (data.profiles && data.profiles.length) ? data.profiles : [{id: 'default', name: 'Principal', role: 'Agente General'}];
  const active = data.active_profile || 'default';
  const sel = document.getElementById('tb-profile-sel');
  if (sel && document.activeElement !== sel) {
    sel.innerHTML = profs.map(p => `<option value="${p.id}" ${p.id === active ? 'selected' : ''}>Agente: ${p.name}</option>`).join('');
  }
  const sbSel = document.getElementById('sb-profile-sel');
  if (sbSel && document.activeElement !== sbSel) {
    sbSel.innerHTML = profs.map(p => `<option value="${p.id}" ${p.id === active ? 'selected' : ''}>${p.name} (${p.id})</option>`).join('');
  }
  const box = document.getElementById('profiles-list-box');
  if (box) {
    box.innerHTML = profs.map(p => {
      const isAct = p.id === active;
      const delBtn = p.id !== 'default' ? `<button class="btn-act" style="color:var(--coral);padding:2px 7px;" onclick="deleteAgentProfile('${p.id}')">x</button>` : '';
      return `<div style="display:flex;align-items:center;gap:6px;padding:6px 10px;border:1px solid ${isAct ? 'var(--neon)' : 'var(--border)'};border-radius:8px;background:rgba(255,255,255,0.03);">`
        + `<button class="btn-act ${isAct ? 'green' : ''}" onclick="switchAgentProfile('${p.id}')">${p.name} (${p.id})</button>`
        + `<span style="font-size:11px;color:var(--muted);">${p.role || ''}</span>${delBtn}</div>`;
    }).join('');
  }
  const hTxt = document.getElementById('myrmex-home-txt');
  if (hTxt && data.myrmex_home) {
    hTxt.textContent = 'Almacenamiento local aislado (fuera de Git): ' + data.myrmex_home;
  }
}
async function switchAgentProfile(pid) {
  if (!pid) return;
  currentSessionId = 0;
  await runSettingsAction({action: 'switch_profile', profile_id: pid});
  await loadBootstrap();
}
async function createAgentProfile() {
  const nEl = document.getElementById('new-prof-name');
  const rEl = document.getElementById('new-prof-role');
  const name = nEl ? nEl.value.trim() : '';
  const role = rEl ? rEl.value.trim() : '';
  if (!name) return;
  currentSessionId = 0;
  await runSettingsAction({action: 'create_profile', name, role, activate: true});
  if (nEl) nEl.value = '';
  if (rEl) rEl.value = '';
  await loadBootstrap();
}
async function deleteAgentProfile(pid) {
  if (!pid || pid === 'default') return;
  currentSessionId = 0;
  await runSettingsAction({action: 'delete_profile', profile_id: pid});
  await loadBootstrap();
}
</script>
</body>
</html>
"""


def _compile_desktop_html() -> str:
    html = _DESKTOP_HTML_TEMPLATE
    colony_bundle = build_colony_25d_bundle()
    assets = _build_ui_assets()
    replacements = {
        "__COLONY_25D_STYLES__": colony_bundle["styles"],
        "__COLONY_25D_MARKUP__": colony_bundle["markup"],
        "__COLONY_25D_SCRIPT__": colony_bundle["script"],
        **assets,
    }
    for token, val in replacements.items():
        html = html.replace(token, val)
    return html


DESKTOP_HTML = _compile_desktop_html()
