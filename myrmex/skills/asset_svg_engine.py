from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

SVG_NS = "http:" + chr(47) * 2 + "www.w3.org/2000/svg"

CASTE_SPECS: list[dict[str, str]] = [
    {
        "id": "queen",
        "name": "Reina Orquestadora",
        "role": "Coordina el hormiguero, descompone planes DAG y dirige las castas.",
        "primary": "#f59e0b",
        "secondary": "#92400e",
        "accent": "#fde047",
        "glow": "#fbbf24",
        "bg_top": "#231507",
        "bg_bot": "#0f0a06",
    },
    {
        "id": "ast_scout",
        "name": "Exploradora AST",
        "role": "Indexa arboles sintacticos y delta-contexto determinista a 0 tokens.",
        "primary": "#a855f7",
        "secondary": "#581c87",
        "accent": "#38bdf8",
        "glow": "#c084fc",
        "bg_top": "#1a1030",
        "bg_bot": "#090814",
    },
    {
        "id": "patch_worker",
        "name": "Obrera de Parches",
        "role": "Sintetiza diffs quirurgicos SEARCH/REPLACE limpios sobre ramas worktree.",
        "primary": "#10b981",
        "secondary": "#065f46",
        "accent": "#67e8f9",
        "glow": "#34d399",
        "bg_top": "#07211a",
        "bg_bot": "#061110",
    },
    {
        "id": "canary_guard",
        "name": "Guardia Canary",
        "role": "Custodia compilacion, Strict Gate y Canary Boot con auto-rollback.",
        "primary": "#eab308",
        "secondary": "#713f12",
        "accent": "#fb7185",
        "glow": "#facc15",
        "bg_top": "#241908",
        "bg_bot": "#120a0a",
    },
    {
        "id": "alchemist_3d",
        "name": "Alquimista 3D",
        "role": "Forja mallas procedurales OBJ/GLB, texturas PBR seamless y shaders.",
        "primary": "#ea580c",
        "secondary": "#7c2d12",
        "accent": "#38bdf8",
        "glow": "#fb923c",
        "bg_top": "#251208",
        "bg_bot": "#0b111a",
    },
    {
        "id": "nocturnal_messenger",
        "name": "Mensajera Nocturna",
        "role": "Orquesta el enjambre nocturno autonomo y reportes bioluminiscentes.",
        "primary": "#06b6d4",
        "secondary": "#164e63",
        "accent": "#34d399",
        "glow": "#22d3ee",
        "bg_top": "#071b29",
        "bg_bot": "#051018",
    },
]

CASTE_ALIASES: dict[str, str] = {
    "reina": "queen",
    "orquestadora": "queen",
    "queen": "queen",
    "ast": "ast_scout",
    "scout": "ast_scout",
    "exploradora": "ast_scout",
    "ast_scout": "ast_scout",
    "obrera": "patch_worker",
    "parches": "patch_worker",
    "patch": "patch_worker",
    "worker": "patch_worker",
    "patch_worker": "patch_worker",
    "canary": "canary_guard",
    "guardia": "canary_guard",
    "guard": "canary_guard",
    "canary_guard": "canary_guard",
    "3d": "alchemist_3d",
    "alquimista": "alchemist_3d",
    "sculptor": "alchemist_3d",
    "alchemist_3d": "alchemist_3d",
    "nocturna": "nocturnal_messenger",
    "mensajera": "nocturnal_messenger",
    "night": "nocturnal_messenger",
    "nocturnal": "nocturnal_messenger",
    "nocturnal_messenger": "nocturnal_messenger",
}


def _resolve_caste(caste_id: str) -> dict[str, str]:
    key = CASTE_ALIASES.get(caste_id.strip().lower(), caste_id.strip().lower())
    for spec in CASTE_SPECS:
        if spec["id"] == key:
            return spec
    return CASTE_SPECS[0]


def _caste_emblem_overlay(cid: str, accent: str, primary: str) -> str:
    if cid == "queen":
        return (
            f'<polygon points="22,18 26,11 32,16 38,11 42,18" fill="{accent}" stroke="#fef9c3" stroke-width="1.1" stroke-linejoin="round"/>'
            f'<circle cx="26" cy="10.5" r="1.4" fill="#ffffff"/>'
            f'<circle cx="32" cy="12" r="1.7" fill="#ffffff"/>'
            f'<circle cx="38" cy="10.5" r="1.4" fill="#ffffff"/>'
            f'<path d="M23 48 Q32 54 41 48" fill="none" stroke="{accent}" stroke-width="1.3" stroke-linecap="round" opacity="0.85"/>'
        )
    if cid == "ast_scout":
        return (
            f'<circle cx="21" cy="16" r="2.2" fill="{accent}"/>'
            f'<circle cx="43" cy="16" r="2.2" fill="{accent}"/>'
            f'<path d="M13 26 L9 32 L13 38" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path d="M51 26 L55 32 L51 38" fill="none" stroke="{accent}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle cx="32" cy="45" r="2.2" fill="#e9d5ff"/>'
            f'<line x1="27" y1="49" x2="32" y2="45" stroke="{accent}" stroke-width="1.2"/>'
            f'<line x1="37" y1="49" x2="32" y2="45" stroke="{accent}" stroke-width="1.2"/>'
            f'<circle cx="27" cy="49.5" r="1.4" fill="{accent}"/>'
            f'<circle cx="37" cy="49.5" r="1.4" fill="{accent}"/>'
        )
    if cid == "patch_worker":
        return (
            f'<rect x="11" y="25" width="7" height="14" rx="2" fill="none" stroke="{accent}" stroke-width="1.3" opacity="0.8"/>'
            f'<line x1="14.5" y1="28.5" x2="14.5" y2="33.5" stroke="#6ee7b7" stroke-width="1.5" stroke-linecap="round"/>'
            f'<line x1="12" y1="31" x2="17" y2="31" stroke="#6ee7b7" stroke-width="1.5" stroke-linecap="round"/>'
            f'<rect x="46" y="25" width="7" height="14" rx="2" fill="none" stroke="{primary}" stroke-width="1.3" opacity="0.8"/>'
            f'<line x1="47.5" y1="32" x2="51.5" y2="32" stroke="{accent}" stroke-width="1.5" stroke-linecap="round"/>'
            f'<path d="M27 45 L31 49 L38 42" fill="none" stroke="#ecfdf5" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    if cid == "canary_guard":
        return (
            f'<path d="M32 10 L43 15 V25 C43 32 38 36 32 39 C26 36 21 32 21 25 V15 Z" fill="none" stroke="{accent}" stroke-width="1.4" opacity="0.85"/>'
            f'<path d="M27 45 L30.5 48.5 L37.5 41.5" fill="none" stroke="#fef08a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle cx="32" cy="13.5" r="1.8" fill="{accent}"/>'
        )
    if cid == "alchemist_3d":
        return (
            f'<polygon points="32,10 40,14.5 40,22.5 32,27 24,22.5 24,14.5" fill="none" stroke="{accent}" stroke-width="1.3" opacity="0.9"/>'
            f'<line x1="32" y1="10" x2="32" y2="18.5" stroke="{accent}" stroke-width="1.1"/>'
            f'<line x1="32" y1="18.5" x2="40" y2="14.5" stroke="{accent}" stroke-width="1.1"/>'
            f'<line x1="32" y1="18.5" x2="24" y2="14.5" stroke="{accent}" stroke-width="1.1"/>'
            f'<polygon points="32,40 37,45 32,50 27,45" fill="{accent}" opacity="0.85"/>'
        )
    return (
        f'<path d="M43 12 A7 7 0 1 0 51 20 A5.4 5.4 0 1 1 43 12 Z" fill="{accent}"/>'
        f'<circle cx="16" cy="18" r="1.6" fill="{accent}" opacity="0.9"/>'
        f'<circle cx="13" cy="27" r="1.1" fill="#67e8f9" opacity="0.8"/>'
        f'<circle cx="50" cy="39" r="1.4" fill="{accent}" opacity="0.85"/>'
        f'<circle cx="17" cy="46" r="1.5" fill="#38bdf8" opacity="0.75"/>'
        f'<path d="M26 44 Q32 49 38 44" fill="none" stroke="{accent}" stroke-width="1.5" stroke-linecap="round"/>'
    )


def render_caste_icon_svg(caste_id: str, size: int = 48, glow: bool = True) -> str:
    spec = _resolve_caste(caste_id)
    cid = spec["id"]
    p = spec["primary"]
    s = spec["secondary"]
    a = spec["accent"]
    g = spec["glow"]
    bg_t = spec["bg_top"]
    bg_b = spec["bg_bot"]
    px = max(16, min(512, int(size)))

    filter_def = (
        f'<filter id="glow_{cid}" x="-25%" y="-25%" width="150%" height="150%">'
        f'<feGaussianBlur stdDeviation="1.9" result="blur"/>'
        f'<feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>'
        f'</filter>'
    ) if glow else ""
    filter_attr = f' filter="url(#glow_{cid})"' if glow else ""
    overlay = _caste_emblem_overlay(cid, a, p)

    return (
        f'<svg xmlns="{SVG_NS}" width="{px}" height="{px}" viewBox="0 0 64 64" role="img" aria-label="{spec["name"]}">'
        f'<defs>'
        f'<linearGradient id="bg_{cid}" x1="0%" y1="0%" x2="100%" y2="100%">'
        f'<stop offset="0%" stop-color="{bg_t}"/>'
        f'<stop offset="100%" stop-color="{bg_b}"/>'
        f'</linearGradient>'
        f'<linearGradient id="body_{cid}" x1="0%" y1="0%" x2="0%" y2="100%">'
        f'<stop offset="0%" stop-color="{p}"/>'
        f'<stop offset="100%" stop-color="{s}"/>'
        f'</linearGradient>'
        f'{filter_def}'
        f'</defs>'
        f'<polygon points="32,3 57,17 57,47 32,61 7,47 7,17" fill="url(#bg_{cid})" stroke="{g}" stroke-width="2"/>'
        f'<polygon points="32,7 53,19 53,45 32,57 11,45 11,19" fill="none" stroke="{a}" stroke-width="0.7" opacity="0.35"/>'
        f'<g{filter_attr}>'
        f'<path d="M26 24 L18 20 M38 24 L46 20 M25 32 L15 33 M39 32 L49 33 M26 40 L17 47 M38 40 L47 47" '
        f'fill="none" stroke="{p}" stroke-width="2" stroke-linecap="round"/>'
        f'<path d="M29 21 Q25 14 21 16 M35 21 Q39 14 43 16" fill="none" stroke="{a}" stroke-width="1.6" stroke-linecap="round"/>'
        f'<ellipse cx="32" cy="45" rx="9.2" ry="10.2" fill="url(#body_{cid})" stroke="{a}" stroke-width="1.1"/>'
        f'<ellipse cx="32" cy="32" rx="6.2" ry="5.5" fill="url(#body_{cid})" stroke="{g}" stroke-width="1"/>'
        f'<circle cx="32" cy="22.5" r="5.5" fill="url(#body_{cid})" stroke="{a}" stroke-width="1.1"/>'
        f'<circle cx="29.8" cy="21.8" r="1.25" fill="#ffffff"/>'
        f'<circle cx="34.2" cy="21.8" r="1.25" fill="#ffffff"/>'
        f'{overlay}'
        f'</g>'
        f'</svg>'
    )


def render_colony_icons_svg(size: int = 48, glow: bool = True) -> dict[str, str]:
    return {
        spec["id"]: render_caste_icon_svg(spec["id"], size=size, glow=glow)
        for spec in CASTE_SPECS
    }


def render_colony_sprite_sheet_svg(size: int = 72) -> str:
    tile_w = 180
    tile_h = 132
    cols = 3
    rows = 2
    width = cols * tile_w + 32
    height = rows * tile_h + 70
    cards: list[str] = []
    for idx, spec in enumerate(CASTE_SPECS):
        col = idx % cols
        row = idx // cols
        x = 16 + col * tile_w
        y = 54 + row * tile_h
        raw_svg = render_caste_icon_svg(spec["id"], size=size, glow=True)
        inner = re.sub(r"^<svg[^>]*>", "", raw_svg)
        inner = re.sub(r"</svg>$", "", inner)
        ix = x + (tile_w - size) // 2
        iy = y + 12
        cards.append(
            f'<g>'
            f'<rect x="{x + 6}" y="{y + 4}" width="{tile_w - 12}" height="{tile_h - 10}" rx="12" '
            f'fill="#0f172a" stroke="{spec["glow"]}" stroke-opacity="0.45" stroke-width="1.2"/>'
            f'<svg x="{ix}" y="{iy}" width="{size}" height="{size}" viewBox="0 0 64 64">{inner}</svg>'
            f'<text x="{x + tile_w // 2}" y="{y + 98}" text-anchor="middle" fill="#f8fafc" '
            f'font-family="Segoe UI, sans-serif" font-size="12" font-weight="700">{spec["name"]}</text>'
            f'<text x="{x + tile_w // 2}" y="{y + 114}" text-anchor="middle" fill="{spec["accent"]}" '
            f'font-family="Consolas, monospace" font-size="10">{spec["id"]}</text>'
            f'</g>'
        )
    return (
        f'<svg xmlns="{SVG_NS}" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" rx="16" fill="#070b14"/>'
        f'<text x="24" y="33" fill="#fde047" font-family="Segoe UI, sans-serif" font-size="16" font-weight="700">'
        f'MYRMEX COLONY · EMBLEMAS VECTORIALES DE CASTAS (0 TOKENS)</text>'
        + "".join(cards)
        + "</svg>"
    )


def export_colony_icons(
    workspace_path: str,
    size: int = 64,
    caste_filter: str = "",
) -> tuple[bool, list[Path], str]:
    root = Path(workspace_path)
    if not root.exists():
        return False, [], f"Ruta de workspace inexistente: {workspace_path}"
    out_dir = root / ".agent_cache" / "icons"
    out_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    if caste_filter:
        spec = _resolve_caste(caste_filter)
        svg_txt = render_caste_icon_svg(spec["id"], size=size, glow=True)
        out_file = out_dir / f"{spec['id']}.svg"
        out_file.write_text(svg_txt, encoding="utf-8")
        written.append(out_file)
        return True, written, (
            f"Emblema SVG '{spec['name']}' ({size}px) generado -> "
            f".agent_cache/icons/{out_file.name} (0 tokens)."
        )

    icons = render_colony_icons_svg(size=size, glow=True)
    for cid, svg_txt in icons.items():
        fpath = out_dir / f"{cid}.svg"
        fpath.write_text(svg_txt, encoding="utf-8")
        written.append(fpath)

    sheet_path = out_dir / "colony_emblems_sheet.svg"
    sheet_path.write_text(render_colony_sprite_sheet_svg(size=max(64, size)), encoding="utf-8")
    written.append(sheet_path)

    manifest = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "size": size,
        "castes": [
            {
                "id": sp["id"],
                "name": sp["name"],
                "role": sp["role"],
                "primary": sp["primary"],
                "accent": sp["accent"],
                "file": f".agent_cache/icons/{sp['id']}.svg",
            }
            for sp in CASTE_SPECS
        ],
        "sheet": ".agent_cache/icons/colony_emblems_sheet.svg",
    }
    (out_dir / "icons_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    md_lines = [
        "# Catalogo SVG de Castas Myrmex",
        "",
        f"- Generado: {manifest['generated_utc']}",
        f"- Tamano: {size}x{size}px",
        f"- Hoja completa: `.agent_cache/icons/colony_emblems_sheet.svg`",
        "",
    ]
    for sp in CASTE_SPECS:
        md_lines.append(f"- **{sp['name']}** (`{sp['id']}`): `.agent_cache/icons/{sp['id']}.svg` · {sp['role']}")
    (out_dir / "ICONS_CATALOG.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return True, written, (
        f"Asset SVG Engine: {len(icons)} emblemas vectoriales + hoja completa -> "
        f".agent_cache/icons/colony_emblems_sheet.svg (0 tokens)."
    )


def run_icons(workspace_path: str, raw_args: str = "") -> tuple[bool, str]:
    tokens = raw_args.strip().split()
    if tokens and tokens[0].lower() == "list":
        summary = " | ".join(f"{sp['id']} ({sp['name']})" for sp in CASTE_SPECS)
        return True, f"Castas SVG disponibles ({len(CASTE_SPECS)}): {summary}"

    size = 64
    caste_filter = ""
    sheet_only = False
    for tok in tokens:
        low = tok.lower()
        if low.isdigit():
            size = max(16, min(512, int(low)))
        elif low == "sheet":
            sheet_only = True
        elif low in {"export", "all", "build"}:
            continue
        elif low in CASTE_ALIASES:
            caste_filter = CASTE_ALIASES[low]

    if sheet_only:
        root = Path(workspace_path)
        if not root.exists():
            return False, f"Ruta inexistente: {workspace_path}"
        out_dir = root / ".agent_cache" / "icons"
        out_dir.mkdir(parents=True, exist_ok=True)
        sheet_path = out_dir / "colony_emblems_sheet.svg"
        sheet_path.write_text(render_colony_sprite_sheet_svg(size=size), encoding="utf-8")
        return True, f"Hoja SVG de castas ({size}px) generada -> .agent_cache/icons/colony_emblems_sheet.svg (0 tokens)."

    ok, _, msg = export_colony_icons(workspace_path, size=size, caste_filter=caste_filter)
    return ok, msg
