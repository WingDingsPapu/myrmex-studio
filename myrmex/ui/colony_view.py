from __future__ import annotations

import re
from datetime import datetime

try:
    from myrmex.core.colony_catalog import ANT_BLUEPRINTS
except Exception:
    ANT_BLUEPRINTS = []

ANSI_RX = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

RST = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[90m"
WHITE = "\033[97m"
NEON = "\033[38;5;82m"
CYAN = "\033[96m"
SKY = "\033[38;5;117m"
BLUE = "\033[38;5;39m"
VIOLET = "\033[38;5;141m"
MAGENTA = "\033[38;5;213m"
ANT_AMBER = "\033[38;5;208m"
CORAL = "\033[38;5;204m"
RED_ALERT = "\033[91m"
EARTH = "\033[38;5;130m"
CLAY = "\033[38;5;94m"
GRASS = "\033[38;5;70m"
GREEN = "\033[38;5;46m"
AMBER = "\033[93m"

MODEL_STYLES = {
    "queen": {"dex": "001", "label": "Reina Myrmex", "body": ANT_AMBER, "eye": CYAN, "crest": AMBER, "type": "REINA/AMBAR"},
    "gemini-neon": {"dex": "002", "label": "Gemini Neon", "body": CYAN, "eye": WHITE, "crest": MAGENTA, "type": "PLASMA/CIBER"},
    "gemini-flash": {"dex": "003", "label": "Gemini Flash", "body": AMBER, "eye": CYAN, "crest": WHITE, "type": "RAYO/VELOZ"},
    "gemini-carbon": {"dex": "004", "label": "Gemini Carbon", "body": DIM, "eye": ANT_AMBER, "crest": ANT_AMBER, "type": "ACERO/ROCA"},
    "gemini-hydrogen": {"dex": "005", "label": "Gemini Hydrogen", "body": SKY, "eye": AMBER, "crest": WHITE, "type": "HIELO/ETER"},
    "claude-opus": {"dex": "006", "label": "Claude Opus", "body": CORAL, "eye": WHITE, "crest": AMBER, "type": "PSIQ/REAL"},
    "claude-sonnet": {"dex": "007", "label": "Claude Sonnet", "body": MAGENTA, "eye": CYAN, "crest": WHITE, "type": "FUEGO/ARTE"},
    "ollama-qwen": {"dex": "008", "label": "Ollama Qwen-7B", "body": GREEN, "eye": AMBER, "crest": NEON, "type": "PLANTA/LOCAL"},
    "codex-5": {"dex": "009", "label": "Codex CLI", "body": BLUE, "eye": WHITE, "crest": CYAN, "type": "ELEC/CODIGO"},
    "groq-llama": {"dex": "012", "label": "Groq Rayo", "body": RED_ALERT, "eye": AMBER, "crest": ANT_AMBER, "type": "VELOZ/FUEGO"},
    "deepseek-r1": {"dex": "013", "label": "DeepSeek Abisal", "body": BLUE, "eye": CYAN, "crest": SKY, "type": "ABISAL/RAZON"},
    "mistral-devstral": {"dex": "014", "label": "Mistral Devstral", "body": AMBER, "eye": WHITE, "crest": ANT_AMBER, "type": "SOLAR/CODIGO"},
    "openrouter-free": {"dex": "015", "label": "OpenRouter Prisma", "body": CYAN, "eye": AMBER, "crest": MAGENTA, "type": "PRISMA/ROTA"},
    "cerebras-llama": {"dex": "016", "label": "Cerebras Foton", "body": VIOLET, "eye": CYAN, "crest": WHITE, "type": "FOTON/CRISTAL"},
}

PROVIDER_COLORS = {
    "agy": (ANT_AMBER, CYAN, "AGY"),
    "gemini_api": (AMBER, CYAN, "GemAPI"),
    "groq": (RED_ALERT, AMBER, "Groq"),
    "openrouter": (CYAN, MAGENTA, "OR"),
    "cerebras": (VIOLET, WHITE, "Cereb"),
    "mistral": (ANT_AMBER, WHITE, "Mistr"),
    "claude": (CORAL, WHITE, "Claude"),
    "ollama": (GREEN, AMBER, "Ollama"),
    "codex": (BLUE, WHITE, "Codex"),
}


def _vis_len(s: str) -> int:
    return len(ANSI_RX.sub("", s))


def _fit(s: str, width: int, align: str = "left") -> str:
    if width <= 0:
        return ""
    vlen = _vis_len(s)
    if vlen <= width:
        rem = width - vlen
        if align == "center":
            lpad = rem // 2
            return (" " * lpad) + s + (" " * (rem - lpad))
        if align == "right":
            return (" " * rem) + s
        return s + (" " * rem)

    out: list[str] = []
    vis = 0
    pos = 0
    for m in ANSI_RX.finditer(s):
        chunk = s[pos:m.start()]
        for ch in chunk:
            if vis >= width:
                break
            out.append(ch)
            vis += 1
        if vis >= width:
            break
        out.append(m.group(0))
        pos = m.end()
    if vis < width:
        for ch in s[pos:]:
            if vis >= width:
                break
            out.append(ch)
            vis += 1
    out.append(RST)
    return "".join(out)


def _ant_pair(body: str, eye: str, crest: str, active: bool, tick: int) -> tuple[str, str]:
    if not active:
        return f" {DIM}▝▄ ▄▘{RST} ", f" {DIM}▄█▀█▄{RST} "
    if tick % 2 == 1:
        return f" {crest}▘{body}▄ ▄{crest}▝{RST} ", f" {body}▀█{eye}▀{body}█▀{RST} "
    return f" {crest}▝{body}▄ ▄{crest}▘{RST} ", f" {body}▄█{eye}▀{body}█▄{RST} "


def _mini_ant(body: str, eye: str, tick: int, crystal: str = "") -> str:
    tag = f"{crystal}◈{RST}" if crystal else ""
    if tick % 2 == 0:
        return f"{body}▝▄{eye}▀{body}▄▘{RST}{tag}"
    return f"{body}▘▄{eye}▀{body}▄▝{RST}{tag}"


def _bar(ratio: float, bar_w: int, fill_col: str) -> str:
    clamped = max(0.0, min(1.0, ratio))
    filled = int(round(clamped * bar_w))
    return f"{fill_col}{'█' * filled}{DIM}{'░' * (bar_w - filled)}{RST}"


def _lighting_cycle(nocturnal: dict | None = None) -> tuple[str, str, str, str, str]:
    if nocturnal and nocturnal.get("active"):
        return "night", "NOCHE BIOLUM", CYAN, GREEN, NEON
    h = datetime.now().hour
    if 6 <= h < 17:
        return "day", "DIA AMBAR", EARTH, AMBER, AMBER
    if 17 <= h < 20:
        return "sunset", "ATARDECER COBRE", CORAL, ANT_AMBER, CORAL
    return "night", "NOCHE BIOLUM", CYAN, SKY, NEON


def _solar_badge(nocturnal: dict | None = None) -> tuple[str, str]:
    _, label, _, accent, _ = _lighting_cycle(nocturnal)
    return label, accent


def _pheromone_trail(width: int, pos: int, tick: int, col: str, worker_sprite: str, badge: str) -> str:
    usable = max(6, width)
    p = max(0, min(usable - 1, pos))
    glyphs = ("·", "∘", "•")
    left_chars: list[str] = []
    for i in range(p):
        dist = p - i
        if dist <= 3:
            left_chars.append(f"{col}{glyphs[min(2, 3 - dist)]}{RST}")
        elif (i + tick) % 5 == 0:
            left_chars.append(f"{DIM}·{RST}")
        else:
            left_chars.append(" ")
    right_len = max(0, usable - p - 8)
    right_chars = "".join("·" if (j + tick) % 4 == 0 else " " for j in range(right_len))
    return "".join(left_chars) + f"{worker_sprite}{badge}" + f"{DIM}{right_chars}{RST}"


def render_compact_colony(
    box_w: int,
    stage: str,
    active_agent: str,
    active_model: str,
    pending_tasks: int,
    tick: int,
    studio_online: bool = False,
    nocturnal: dict | None = None,
    parallel_workers: int = 1,
) -> list[str]:
    inner = max(32, box_w - 4)
    m = MODEL_STYLES.get(active_model, MODEL_STYLES["gemini-neon"])
    _, light_lbl, border_col, accent_col, spore_col = _lighting_cycle(nocturnal)
    workers_n = max(1, int((nocturnal or {}).get("parallel_workers", parallel_workers) or parallel_workers))
    wt_tag = f" {CYAN}WTx{workers_n}{RST}" if workers_n > 1 else ""
    st_tag = f"{NEON}WEB:ON{RST}" if studio_online else f"{DIM}/anthill{RST}"
    title = f" Formicarium 2.5D · #{m['dex']} {m['label']} [{light_lbl}] "
    top = f"{border_col}╭─{BOLD}{accent_col}{title}{RST}{border_col}{'─' * max(1, box_w - _vis_len(title) - 3)}╮{RST}"
    bot = f"{border_col}╰{'─' * (box_w - 2)}╯{RST}"

    ant_top, ant_bot = _ant_pair(m["body"], m["eye"], m["crest"], True, tick)
    track_w = max(10, inner - 32)
    pos = tick % max(1, track_w - 6)
    rev_pos = (track_w - 6) - pos
    crystal_col = CYAN if (nocturnal and nocturnal.get("active")) else accent_col
    walker = _mini_ant(m["body"], m["eye"], tick, crystal_col if stage != "IDLE" else "")

    if stage == "RESEARCH":
        trail = _pheromone_trail(track_w, pos, tick, VIOLET, walker, f"{VIOLET}[§]{RST}")
        cap = f"{VIOLET}Biblioteca Academica: consultando papers (0 tok)...{RST}"
    elif stage == "RE":
        trail = _pheromone_trail(track_w, pos, tick, NEON, walker, f"{NEON}[0x]{RST}")
        cap = f"{NEON}Boveda RE: analizando binario offline (0 tok)...{RST}"
    elif stage == "SCIENCE":
        trail = _pheromone_trail(track_w, pos, tick, CYAN, walker, f"{CYAN}[Q]{RST}")
        cap = f"{CYAN}Lab Cuantico: simulando Quantum/PINN/SNN (0 tok)...{RST}"
    elif stage == "REFLECT":
        trail = _pheromone_trail(track_w, pos, tick, AMBER, walker, f"{AMBER}[*]{RST}")
        cap = f"{AMBER}Sanctum Reflexion: auditando memoria episodica...{RST}"
    elif stage == "MODEL3D":
        trail = _pheromone_trail(track_w, pos, tick, ANT_AMBER, walker, f"{ANT_AMBER}[#]{RST}")
        cap = f"{ANT_AMBER}Taller 3D: generando mallas/PBR seamless (0 tok)...{RST}"
    elif stage == "AUDIO":
        trail = _pheromone_trail(track_w, pos, tick, CYAN, walker, f"{CYAN}[~]{RST}")
        cap = f"{CYAN}Estudio Acustico: sintetizando SFX/TTS (0 tok)...{RST}"
    elif stage == "MEDIA":
        trail = _pheromone_trail(track_w, pos, tick, MAGENTA, walker, f"{MAGENTA}[*]{RST}")
        cap = f"{MAGENTA}Camara Forense HD: escalado/analisis (0 tok)...{RST}"
    elif stage == "OFFICE":
        trail = _pheromone_trail(track_w, pos, tick, GREEN, walker, f"{GREEN}[#]{RST}")
        cap = f"{GREEN}Taller Ofimatico: procesando datos/documentos (0 tok)...{RST}"
    elif stage in {"AST", "WAVE"}:
        trail = _pheromone_trail(track_w, pos, tick, CYAN, walker, f"{CYAN}[≡]{RST}")
        cap = f"{CYAN}Granero AST indexando firmas...{RST}"
    elif stage in {"ROUTE", "PATCH"} or workers_n > 1:
        sp = f"{spore_col}✦{RST}" if tick % 2 == 0 else f"{NEON}✧{RST}"
        trail = _pheromone_trail(track_w, pos, tick, accent_col, walker, sp)
        cap = f"{accent_col}Worktree paralelo x{workers_n}: {active_model} forjando parche...{RST}"
    elif stage == "GATE":
        trail = _pheromone_trail(track_w, rev_pos, tick, RED_ALERT, walker, f"{RED_ALERT}!{RST}")
        cap = f"{RED_ALERT}Fosa Gate: corrigiendo hallazgos...{RST}"
    elif stage == "PASS":
        trail = _pheromone_trail(track_w, pos, tick, NEON, walker, f"{NEON}◆{RST}")
        cap = f"{NEON}Commit verificado en boveda Git.{RST}"
    elif stage in {"CHAT", "PLAN"}:
        pulse = f"{CYAN}◈{RST}" if tick % 2 == 0 else f"{SKY}◇{RST}"
        trail = f"{SKY}Camara Real {pulse} ({active_agent}){RST}"
        cap = f"{SKY}Reina Myrmex en consulta directa...{RST}"
    else:
        idle_p = (tick // 2) % max(1, track_w - 5)
        trail = _pheromone_trail(track_w, idle_p, tick, spore_col, walker, "")
        cap = f"{DIM}Descanso termico · {active_model} · P:{pending_tasks} · {st_tag}{RST}"

    r1 = _fit(f"{ant_top} {border_col}[AST]{RST} {trail} {border_col}[REAL]{RST}{wt_tag}", inner)
    r2 = _fit(f"{ant_bot} {cap}", inner)
    return [top, f"{border_col}│{RST} {r1} {border_col}│{RST}", f"{border_col}│{RST} {r2} {border_col}│{RST}", bot]


def render_colony_map(
    box_w: int,
    rows: int,
    stage: str,
    active_agent: str,
    roster: list[dict],
    tasks: list[dict],
    tool_metrics: dict[str, dict],
    saved_tokens: int,
    tick: int,
    forced_compact: bool = False,
    active_model: str = "gemini-neon",
    workspace: str = "",
    studio_online: bool = False,
    nocturnal: dict | None = None,
    parallel_workers: int = 1,
) -> list[str]:
    pending_list = [t for t in tasks if t["status"] in {"pending", "in_progress"}]
    done_count = sum(1 for t in tasks if t["status"] == "done")
    workers_n = max(1, int((nocturnal or {}).get("parallel_workers", parallel_workers) or parallel_workers))

    if forced_compact or box_w < 86 or rows < 28:
        return render_compact_colony(
            box_w,
            stage,
            active_agent,
            active_model,
            len(pending_list),
            tick,
            studio_online,
            nocturnal=nocturnal,
            parallel_workers=workers_n,
        )

    inner = box_w - 4
    m = MODEL_STYLES.get(active_model, MODEL_STYLES["gemini-neon"])
    phase_key, solar_name, border_col, solar_col, spore_col = _lighting_cycle(nocturnal)
    web_tag = f"{NEON}STUDIO :8787 ON{RST}" if studio_online else f"{DIM}STUDIO OFF (/anthill){RST}"
    wt_banner = f" · WORKTREE x{workers_n}" if workers_n > 1 else ""

    title = f" MYRMEX FORMICARIUM 2.5D · {solar_name}{wt_banner} · 0 TOKENS "
    top = f"{border_col}╭─{BOLD}{solar_col}{title}{RST}{border_col}{'─' * max(1, box_w - _vis_len(title) - 3)}╮{RST}"
    mid_div = f"{border_col}├{'─' * (box_w - 2)}┤{RST}"
    bot = f"{border_col}╰{'─' * (box_w - 2)}╯{RST}"

    def outer_row(content: str) -> str:
        return f"{border_col}│{RST} {_fit(content, inner)} {border_col}│{RST}"

    lead_top, lead_bot = _ant_pair(m["body"], m["eye"], m["crest"], True, tick)
    lead_w = 34
    roster_w = inner - lead_w - 3

    lead_l1 = _fit(f"{lead_top} {BOLD}{m['body']}#{m['dex']} {m['label']}{RST}", lead_w)
    lead_l2 = _fit(f"{lead_bot} {DIM}[{m['type']}]{RST} {CYAN}{active_agent}{RST}", lead_w)

    items = roster if roster else [{"name": "agy", "state": "ready"}]
    p_chips: list[str] = []
    for item in items:
        pname = item["name"]
        pstate = item["state"]
        pcol, _, plabel = PROVIDER_COLORS.get(pname, (ANT_AMBER, CYAN, pname))
        if pstate == "ready":
            dot = f"{NEON}●{RST}" if pname == active_agent else f"{pcol}○{RST}"
            p_chips.append(f"{dot}{pcol}{plabel}{RST}")
        elif pstate == "cooldown":
            p_chips.append(f"{AMBER}!{plabel}:cd{RST}")
        elif pstate == "nokey":
            continue
        elif pstate == "disabled":
            p_chips.append(f"{DIM}-{plabel}:off{RST}")
        else:
            p_chips.append(f"{DIM}.{plabel}:n/a{RST}")

    r_l1 = _fit(f"{DIM}Motores:{RST} " + "  ".join(p_chips), roster_w)
    ws_txt = f"{CYAN}{workspace}{RST}" if workspace else f"{DIM}workspace{RST}"
    r_l2 = _fit(f"{ws_txt} {DIM}·{RST} {solar_col}[{solar_name}]{RST} {DIM}·{RST} {web_tag}", roster_w)

    out_lines: list[str] = [
        top,
        outer_row(lead_l1 + f" {DIM}│{RST} " + r_l1),
        outer_row(lead_l2 + f" {DIM}│{RST} " + r_l2),
        mid_div,
    ]

    shaft_w = 5
    left_w = (inner - shaft_w) // 2
    right_w = inner - left_w - shaft_w

    crystal_col = CYAN if phase_key == "night" else solar_col
    walker = _mini_ant(m["body"], m["eye"], tick, crystal_col)
    queen_mini = _mini_ant(ANT_AMBER, CYAN, tick)
    scout_mini = _mini_ant(VIOLET, CYAN, tick, CYAN)
    qwen_mini = _mini_ant(GREEN, AMBER, tick, NEON if workers_n > 1 else "")

    surf_col = CYAN if phase_key == "night" else (CORAL if phase_key == "sunset" else GRASS)
    grass_l = f"{surf_col},,,^,,,{RST} {DIM}Superficie{RST} {surf_col},,,{RST}"
    mound_c = f"{border_col}/███\\{RST}"
    grass_r = f"{surf_col},,,{RST} {DIM}Entrada vigilada{RST} {surf_col},,,^,,,{RST}"

    active_task = pending_list[0] if pending_list else None
    t_title = active_task["title"][: max(12, left_w - 16)] if active_task else "Colonia en guardia"

    spore = f"{spore_col}✦{RST}" if tick % 2 == 0 else f"{CYAN}✧{RST}"
    phero = f"{solar_col}·∘•{RST}" if tick % 2 == 0 else f"{DIM}·{solar_col}∘{CYAN}•{RST}"
    ripple = f"{SKY}~≈~{RST}" if tick % 2 == 0 else f"{CYAN}≈~≈{RST}"
    zzz = f"{SKY}z Z{RST}" if tick % 2 == 0 else f"{DIM} z {RST}"

    l_rows: list[str] = []
    r_rows: list[str] = []

    l_rows.append(_fit(f"{grass_l} {DIM}~{saved_tokens:,} tok{RST}", left_w, "right"))
    r_rows.append(_fit(f"{grass_r}", right_w, "left"))

    if stage == "RESEARCH":
        l_rows.append(_fit(f"{VIOLET}[BIBLIOTECA]{RST} {phero}{scout_mini} {CYAN}arXiv/PubMed/OpenAlex...{RST}", left_w))
    elif stage == "RE":
        l_rows.append(_fit(f"{NEON}[BOVEDA RE]{RST} {phero}{walker} {GREEN}PE/ELF/WASM & Ghidra...{RST}", left_w))
    elif stage == "SCIENCE":
        l_rows.append(_fit(f"{CYAN}[LAB CUANTICO]{RST} {phero}{walker} {VIOLET}Quantum/PINN/SNN/Bio...{RST}", left_w))
    elif stage == "REFLECT":
        l_rows.append(_fit(f"{AMBER}[REFLEXION]{RST} {phero}{walker} {WHITE}autoevaluando olas...{RST}", left_w))
    elif stage == "MODEL3D":
        l_rows.append(_fit(f"{ANT_AMBER}[TALLER 3D]{RST} {phero}{walker} {CYAN}OBJ/GLB & PBR seamless...{RST}", left_w))
    elif stage == "AUDIO":
        l_rows.append(_fit(f"{CYAN}[ESTUDIO AUDIO]{RST} {phero}{walker} {NEON}SFX/TTS/DeepFilter...{RST}", left_w))
    elif stage == "MEDIA":
        l_rows.append(_fit(f"{MAGENTA}[FORENSE HD]{RST} {phero}{walker} {SKY}Real-ESRGAN/FFmpeg/SHA...{RST}", left_w))
    elif stage == "OFFICE":
        l_rows.append(_fit(f"{GREEN}[OFIMATICA]{RST} {phero}{qwen_mini} {NEON}MarkItDown/CSV/DOCX...{RST}", left_w))
    elif stage in {"AST", "WAVE"}:
        l_rows.append(_fit(f"{AMBER}[GRANERO AST]{RST} {phero}{scout_mini} {CYAN}indexando simbolos...{RST}", left_w))
    else:
        l_rows.append(_fit(f"{AMBER}[GRANERO AST]{RST} {DIM}:::{RST} {scout_mini} {DIM}·{RST} {SKY}[CISTERNA {ripple}]{RST}", left_w))

    if workers_n > 1:
        w2 = _mini_ant(CYAN, WHITE, tick + 1, NEON)
        l_rows.append(_fit(f"{NEON}[WORKTREE x{workers_n}]{RST} {walker} {phero} {w2} {CYAN}{active_model}{RST}", left_w))
        l_rows.append(_fit(f" {DIM}└─ Paralelo:{RST} {WHITE}{t_title}{RST}", left_w))
    elif stage in {"ROUTE", "PATCH"}:
        l_rows.append(_fit(f"{NEON}[HONGOS FORJA]{RST} {phero}{walker}{spore} {AMBER}{active_model}{RST}", left_w))
        l_rows.append(_fit(f" {DIM}└─ Tarea:{RST} {WHITE}{t_title}{RST}", left_w))
    else:
        l_rows.append(_fit(f"{NEON}[HONGOS FORJA]{RST} {spore} {DIM}cultivo bioluminiscente{RST}", left_w))
        l_rows.append(_fit(f" {DIM}└─ Estado:{RST} {DIM}{t_title}{RST}", left_w))

    if stage in {"CHAT", "PLAN"}:
        r_rows.append(_fit(f"{ANT_AMBER}[CAMARA REAL]{RST} {queen_mini} {SKY}en consulta directa{RST}", right_w))
    else:
        r_rows.append(_fit(f"{ANT_AMBER}[CAMARA REAL]{RST} {queen_mini} {DIM}Reina Myrmex supervisando{RST}", right_w))

    if len(pending_list) > 0:
        r_rows.append(_fit(f"{GREEN}[SALA DE CRIA]{RST} {qwen_mini} {AMBER}P:{len(pending_list)} larvas{RST} {DIM}· D:{done_count}{RST}", right_w))
    else:
        r_rows.append(_fit(f"{GREEN}[SALA DE CRIA]{RST} {DIM}nido limpio · D:{done_count} pupas{RST}", right_w))

    if stage == "GATE":
        r_rows.append(_fit(f"{RED_ALERT}[FOSA GATE]{RST} {walker}{RED_ALERT}! corrigiendo bloqueo{RST}", right_w))
    elif nocturnal and nocturnal.get("active"):
        r_rows.append(_fit(f"{CYAN}[VUELO NOCTURNO]{RST} {spore} {NEON}bioluminiscente · {active_model}{RST}", right_w))
    elif stage == "IDLE":
        r_rows.append(_fit(f"{DIM}[DESCANSO]{RST} {walker} {zzz} {DIM}· reposo termico{RST}", right_w))
    else:
        r_rows.append(_fit(f"{DIM}[DESCANSO]{RST} {NEON}● forrajeo activo ({stage}){RST}", right_w))

    ast_cnt = int(tool_metrics.get("AST_SCAN", {}).get("count", 0))
    patch_cnt = int(tool_metrics.get("PATCH_EDIT", {}).get("count", 0))
    gate_cnt = int(tool_metrics.get("STRICT_GATE", {}).get("count", 0))
    git_cnt = int(tool_metrics.get("GIT_SYNC", {}).get("count", 0))

    prog = 0.72 if stage in {"ROUTE", "PATCH", "GATE"} else 0.35 if stage in {"AST", "WAVE"} else 1.0 if stage == "PASS" else 0.0
    bar_w = max(8, min(16, left_w - 22))
    l_rows.append(_fit(f"{CLAY}▒▒{RST} {_bar(prog, bar_w, NEON)} {DIM}P:{len(pending_list)} D:{done_count}{RST}", left_w))
    r_rows.append(_fit(f"{CYAN}AST:{ast_cnt}{RST} {ANT_AMBER}PAT:{patch_cnt}{RST} {AMBER}GAT:{gate_cnt}{RST} {NEON}GIT:{git_cnt}{RST} {DIM}· /anthill{RST}", right_w))

    ant_row = tick % 4
    shaft_rows = [mound_c]
    for r_idx in range(4):
        if (stage != "IDLE" or workers_n > 1) and r_idx == ant_row:
            mid_ch = f"{m['body']}◆{RST}"
        elif r_idx in (0, 2):
            mid_ch = f"{spore_col}·{RST}"
        else:
            mid_ch = " "
        if r_idx in (0, 1, 2):
            shaft_rows.append(f"{border_col}┤{CLAY} {mid_ch} {border_col}├{RST}")
        else:
            shaft_rows.append(f"{border_col}│{CLAY}▒{mid_ch}▒{border_col}│{RST}")

    for lr, sh, rr in zip(l_rows, shaft_rows, r_rows):
        out_lines.append(outer_row(lr + sh + rr))

    out_lines.append(bot)
    return out_lines


def render_colony_25d_styles() -> str:
    return r"""
  .colony25d-shell {
    flex: 1;
    width: 100%;
    height: 100%;
    min-height: 0;
    display: flex;
    flex-direction: column;
    background: #07080c;
    overflow: hidden;
  }
  .colony25d-frame {
    flex: 1;
    width: 100%;
    height: 100%;
    min-height: 360px;
    border: none;
    display: block;
    background: #07080c;
  }
"""


def render_colony_25d_markup() -> str:
    return r"""
      <div class="colony25d-shell" id="colony25d-shell">
        <iframe id="anthill-frame" class="colony25d-frame" src="about:blank" title="Hormiguero 2.5D"></iframe>
      </div>
"""


def render_colony_25d_script() -> str:
    return r"""
const c25State = {
  studioMode: true,
  activeTab: 'anthill'
};

function bindColony25DEvents() {
  if (currentView !== 'anthill') return;
  const fr = document.getElementById('anthill-frame');
  if (fr && !anthillLoaded) {
    fr.src = '/anthill';
    anthillLoaded = true;
  }
}

function updateColony25D(data) {
  return data;
}

function openAnthillWithTab(tabName) {
  setView('anthill');
  const fr = document.getElementById('anthill-frame');
  if (!fr) return;
  const tab = tabName || 'anthill';
  const targetUrl = tab !== 'anthill' ? ('/anthill?tab=' + encodeURIComponent(tab)) : '/anthill';
  try {
    if (anthillLoaded && fr.contentWindow && typeof fr.contentWindow.switchTab === 'function') {
      fr.contentWindow.switchTab(tab);
      return;
    }
  } catch (_) {}
  fr.src = targetUrl;
  anthillLoaded = true;
}
"""


def build_colony_25d_bundle() -> dict[str, str]:
    return {
        "styles": render_colony_25d_styles(),
        "markup": render_colony_25d_markup(),
        "script": render_colony_25d_script(),
    }
