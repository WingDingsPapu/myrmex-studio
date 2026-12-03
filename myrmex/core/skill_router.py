from __future__ import annotations

import threading
from myrmex.core.memory import AgentMemory


def dispatch_skill_command(
    cmd: str,
    arg_str: str,
    mem: AgentMemory,
    ws: dict,
    session_id: int,
) -> bool:
    wname = ws["name"]
    wpath = ws["path"]

    if cmd == "/research":
        from myrmex.skills.research_engine import run_research

        if not arg_str.strip() or arg_str.strip().lower() == "list":
            ok, msg = run_research(wpath, arg_str)
            mem.emit_event(wname, "RESEARCH" if ok else "ERROR", msg, session_id=session_id)
            return True
        mem.record_tool_use("RESEARCH_QUERY", arg_str[:80])
        mem.emit_event(wname, "RESEARCH", f"Erudita arXiv consultando bases academicas: '{arg_str[:70]}'...", session_id=session_id)

        def _bg_research() -> None:
            ok_r, msg_r = run_research(wpath, arg_str)
            mem.emit_event(wname, "RESEARCH" if ok_r else "ERROR", msg_r, session_id=session_id)

        threading.Thread(target=_bg_research, daemon=True).start()
        return True

    if cmd == "/office":
        from myrmex.skills.office_engine import run_office

        if not arg_str.strip() or arg_str.strip().lower() == "list":
            ok, msg = run_office(wpath, arg_str)
            mem.emit_event(wname, "OFFICE" if ok else "ERROR", msg, session_id=session_id)
            return True
        mem.record_tool_use("OFFICE_TOOL", arg_str[:80])
        mem.emit_event(wname, "OFFICE", f"Analista Ofimatica procesando: {arg_str[:70]}...", session_id=session_id)

        def _bg_office() -> None:
            ok_o, msg_o = run_office(wpath, arg_str)
            mem.emit_event(wname, "OFFICE" if ok_o else "ERROR", msg_o, session_id=session_id)

        threading.Thread(target=_bg_office, daemon=True).start()
        return True

    if cmd == "/3d":
        from myrmex.skills.model3d_engine import run_3d

        if not arg_str.strip() or arg_str.strip().lower() == "list":
            ok, msg = run_3d(wpath, arg_str)
            mem.emit_event(wname, "MODEL3D" if ok else "ERROR", msg, session_id=session_id)
            return True
        mem.record_tool_use("MODEL3D_TOOL", arg_str[:80])
        mem.emit_event(wname, "MODEL3D", f"Escultora 3D sintetizando mallas/PBR: {arg_str[:70]}...", session_id=session_id)

        def _bg_3d() -> None:
            ok_3, msg_3 = run_3d(wpath, arg_str)
            mem.emit_event(wname, "MODEL3D" if ok_3 else "ERROR", msg_3, session_id=session_id)

        threading.Thread(target=_bg_3d, daemon=True).start()
        return True

    if cmd == "/audio":
        from myrmex.skills.audio_engine import run_audio

        if not arg_str.strip() or arg_str.strip().lower() == "list":
            ok, msg = run_audio(wpath, arg_str)
            mem.emit_event(wname, "AUDIO" if ok else "ERROR", msg, session_id=session_id)
            return True
        mem.record_tool_use("AUDIO_TOOL", arg_str[:80])
        mem.emit_event(wname, "AUDIO", f"Foley Acustica procesando sonido/voz: {arg_str[:70]}...", session_id=session_id)

        def _bg_audio() -> None:
            ok_a, msg_a = run_audio(wpath, arg_str)
            mem.emit_event(wname, "AUDIO" if ok_a else "ERROR", msg_a, session_id=session_id)

        threading.Thread(target=_bg_audio, daemon=True).start()
        return True

    if cmd == "/media":
        from myrmex.skills.media_engine import run_media

        if not arg_str.strip() or arg_str.strip().lower() == "list":
            ok, msg = run_media(wpath, arg_str)
            mem.emit_event(wname, "MEDIA" if ok else "ERROR", msg, session_id=session_id)
            return True
        mem.record_tool_use("MEDIA_TOOL", arg_str[:80])
        mem.emit_event(wname, "MEDIA", f"Restauradora HD analizando archivo: {arg_str[:70]}...", session_id=session_id)

        def _bg_media() -> None:
            ok_m, msg_m = run_media(wpath, arg_str)
            mem.emit_event(wname, "MEDIA" if ok_m else "ERROR", msg_m, session_id=session_id)

        threading.Thread(target=_bg_media, daemon=True).start()
        return True

    if cmd == "/re":
        from myrmex.skills.re_engine import run_re

        if not arg_str.strip() or arg_str.strip().lower() == "list":
            ok, msg = run_re(wpath, arg_str)
            mem.emit_event(wname, "RE" if ok else "ERROR", msg, session_id=session_id)
            return True
        mem.record_tool_use("RE_BINARY", arg_str[:80])
        mem.emit_event(wname, "RE", f"Forense Binaria auditando: {arg_str[:70]}...", session_id=session_id)

        def _bg_re() -> None:
            ok_re, msg_re = run_re(wpath, arg_str)
            mem.emit_event(wname, "RE" if ok_re else "ERROR", msg_re, session_id=session_id)

        threading.Thread(target=_bg_re, daemon=True).start()
        return True

    if cmd == "/science":
        from myrmex.skills.science_engine import run_science

        if not arg_str.strip() or arg_str.strip().lower() == "list":
            ok, msg = run_science(wpath, arg_str)
            mem.emit_event(wname, "SCIENCE" if ok else "ERROR", msg, session_id=session_id)
            return True
        mem.record_tool_use("SCIENCE_SIM", arg_str[:80])
        mem.emit_event(wname, "SCIENCE", f"Cuantica PennyLane ejecutando simulacion: {arg_str[:70]}...", session_id=session_id)

        def _bg_sci() -> None:
            ok_s, msg_s = run_science(wpath, arg_str)
            mem.emit_event(wname, "SCIENCE" if ok_s else "ERROR", msg_s, session_id=session_id)

        threading.Thread(target=_bg_sci, daemon=True).start()
        return True

    if cmd == "/reflect":
        from myrmex.skills.reflexion_engine import run_reflexion

        mem.record_tool_use("REFLEXION_AUDIT", arg_str[:80] or "audit")
        ok_rf, msg_rf = run_reflexion(wpath, wname, arg_str, mem)
        mem.emit_event(wname, "REFLECT" if ok_rf else "ERROR", msg_rf, session_id=session_id)
        return True

    if cmd == "/curiosity":
        from myrmex.core.curiosity_engine import run_curiosity_scan
        _, msg_cur = run_curiosity_scan(workdir)
        return True, msg_cur
    if cmd == "/calibrate":
        from myrmex.core.curiosity_engine import calibrate_prompts_from_elo
        _, msg_cal = calibrate_prompts_from_elo(mem, force=True)
        return True, msg_cal
    if cmd == "/remember":
        from myrmex.core.semantic_memory import remember_note
        parts = arg_str.split(":", 1)
        topic = parts[0].strip() if len(parts) == 2 else "arquitectura"
        body = parts[1].strip() if len(parts) == 2 else arg_str.strip()
        _, msg_rem = remember_note(Path(workdir).name, topic, body)
        return True, msg_rem
    if cmd == "/recall":
        from myrmex.core.semantic_memory import recall_notes
        notes = recall_notes(Path(workdir).name, arg_str, limit=5)
        if not notes:
            return True, "Memoria Semantica FTS5 (0 tok): sin notas coincidentes."
        lines = [f"- [{n['topic']}] {n['content']}" for n in notes]
        return True, "Memoria Semantica FTS5 (0 tok):\n" + "\n".join(lines)
    if cmd == "/mcp":
        from myrmex.core.mcp_bridge import list_mcp_servers, probe_mcp_server
        tok = arg_str.strip()
        if tok.startswith("probe "):
            _, msg_p = probe_mcp_server(tok[6:].strip())
            return True, msg_p
        srvs = list_mcp_servers()
        lines = [f"- {s['name']} ({'ON' if s['enabled'] else 'OFF'}): {s['command']} {' '.join(s['args'])}" for s in srvs]
        return True, "Servidores MCP (0 tok · usa /mcp probe <nombre>):\n" + ("\n".join(lines) or "(vacio)")
    if cmd == "/term":
        from myrmex.core.terminal_runner import run_workspace_command
        res_t = run_workspace_command(workdir, arg_str)
        return True, f"Terminal (rc={res_t['returncode']}):\n{res_t['output']}"
    if cmd == "/qa":
        from myrmex.skills.visual_qa import run_visual_qa

        mem.record_tool_use("VISUAL_QA", arg_str[:60] or "default")
        ok_q, msg_q = run_visual_qa(wpath, arg_str)
        mem.emit_event(wname, "PASS" if ok_q else "GATE", msg_q, session_id=session_id)
        return True

    if cmd == "/canary":
        from myrmex.core.canary_guard import run_canary_boot_test

        mem.record_tool_use("CANARY_BOOT", "8799")
        ok_c, msg_c = run_canary_boot_test(auto_rollback=False)
        mem.emit_event(wname, "PASS" if ok_c else "GATE", msg_c, session_id=session_id)
        return True

    if cmd == "/release":
        from myrmex.skills.release_engine import build_release_bundle

        bump = arg_str.strip().lower() if arg_str.strip().lower() in {"major", "minor", "patch"} else "patch"
        mem.record_tool_use("RELEASE_BUNDLE", bump)
        ok_r, msg_r = build_release_bundle(bump=bump)
        mem.emit_event(wname, "PASS" if ok_r else "ERROR", msg_r, session_id=session_id)
        return True

    if cmd == "/elo":
        from myrmex.core.playbook import list_elo_ranking

        rows = list_elo_ranking()
        if not rows:
            msg_e = "Ranking Elo (0 tok): aun sin partidas registradas. Se actualizara automaticamente tras cada tarea."
        else:
            lines = [f"- {r['model_id']} ({r['stack']}): Elo {r['elo']} | {r['wins']}W/{r['losses']}L | ~{r['avg_sec']}s" for r in rows[:10]]
            msg_e = "Ranking Elo Local de Modelos (0 tok):\n" + "\n".join(lines)
        mem.emit_event(wname, "MODEL", msg_e, session_id=session_id)
        return True

    if cmd == "/playbook":
        from myrmex.core.playbook import list_playbook_lessons

        rows = list_playbook_lessons()
        if not rows:
            msg_p = "Playbook de Feromonas (0 tok): vacio aun. Aprende automaticamente de cada error resuelto."
        else:
            lines = [f"- [{r['stack']}] ({r['hits']}x) {r['root_cause']} -> {r['fix_rule']}" for r in rows[:10]]
            msg_p = "Playbook de Feromonas (0 tok):\n" + "\n".join(lines)
        mem.emit_event(wname, "AST", msg_p, session_id=session_id)
        return True
    if cmd == "/verify":
        from myrmex.skills.verify_engine import run_verify

        mem.record_tool_use("VERIFY_GATE", arg_str[:60] or "auto")
        mem.emit_event(wname, "GATE", f"Verificador determinista ejecutando ({arg_str or 'auto'})...", session_id=session_id)

        def _bg_verify() -> None:
            ok_v, msg_v = run_verify(wpath, arg_str)
            mem.emit_event(wname, "PASS" if ok_v else "GATE", msg_v, session_id=session_id)

        threading.Thread(target=_bg_verify, daemon=True).start()
        return True

    if cmd == "/search":
        from myrmex.skills.search_engine import run_search

        mem.record_tool_use("SEARCH_LOCAL", arg_str[:60])
        ok_s, msg_s = run_search(wpath, arg_str)
        mem.emit_event(wname, "AST" if ok_s else "ERROR", msg_s, session_id=session_id)
        return True

    if cmd == "/web":
        from myrmex.skills.search_engine import run_web_fetch

        mem.record_tool_use("WEB_EXTRACT", arg_str[:60])
        mem.emit_event(wname, "RESEARCH", f"Extrayendo documentacion limpia de {arg_str[:60]}...", session_id=session_id)

        def _bg_web() -> None:
            ok_w, msg_w = run_web_fetch(wpath, arg_str)
            mem.emit_event(wname, "RESEARCH" if ok_w else "ERROR", msg_w, session_id=session_id)

        threading.Thread(target=_bg_web, daemon=True).start()
        return True

    if cmd == "/rules":
        from myrmex.core.rules_engine import run_rules_cmd

        mem.record_tool_use("RULES_AUDIT", arg_str[:60] or "list")
        ok_rl, msg_rl = run_rules_cmd(wpath, arg_str)
        mem.emit_event(wname, "PASS" if ok_rl else "GATE", msg_rl, session_id=session_id)
        return True

    if cmd == "/delta":
        from myrmex.core.delta_ast import run_delta_cmd

        mem.record_tool_use("DELTA_AST", arg_str[:40] or "delta")
        ok_d, msg_d = run_delta_cmd(wpath, arg_str)
        mem.emit_event(wname, "AST" if ok_d else "ERROR", msg_d, session_id=session_id)
        return True

    if cmd == "/hooks":
        from myrmex.core.hooks_engine import run_hooks_cmd

        mem.record_tool_use("HOOKS_ENGINE", arg_str[:40] or "status")
        ok_h, msg_h = run_hooks_cmd(wpath, arg_str)
        mem.emit_event(wname, "PASS" if ok_h else "GATE", msg_h, session_id=session_id)
        return True

    if cmd == "/mcp":
        from myrmex.core.mcp_bridge import run_mcp_cmd

        mem.record_tool_use("MCP_LAZY", arg_str[:60] or "list")
        ok_m, msg_m = run_mcp_cmd(wpath, arg_str)
        mem.emit_event(wname, "SYS" if ok_m else "ERROR", msg_m, session_id=session_id)
        return True

    if cmd == "/icons":
        from myrmex.skills.asset_svg_engine import run_icons

        mem.record_tool_use("SVG_ICONS", arg_str[:60] or "export")
        ok_i, msg_i = run_icons(wpath, arg_str)
        mem.emit_event(wname, "SVG" if ok_i else "ERROR", msg_i, session_id=session_id)
        return True

    if cmd == "/audit":
        from myrmex.skills.perf_auditor import run_perf_audit

        mem.record_tool_use("PERF_AUDIT", arg_str[:60] or "all")
        ok_a, msg_a = run_perf_audit(wpath, arg_str)
        mem.emit_event(wname, "AUDIT" if ok_a else "ERROR", msg_a, session_id=session_id)
        return True

    return False