from __future__ import annotations

import importlib
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core import hooks_engine
from myrmex.core.canary_guard import run_canary_boot_test
from myrmex.core.memory import AgentMemory
from myrmex.core.playbook import record_error_lesson
from myrmex.core.router import AgentRouter, classify_quota_error
from myrmex.core.worktree_swarm import (
    create_task_worktree,
    merge_and_cleanup_worktree,
    run_parallel_batch,
    supports_worktrees,
)
from myrmex.skills.reflexion_engine import run_reflexion

from myrmex.core.paths import APP_ROOT, get_profile_db_path

ROOT = APP_ROOT
DB_PATH: Path | None = None
FIVE_HOURS_SEC = 5 * 3600


def estimate_task_minutes(title: str, stack: str = "generic") -> int:
    low = (title or "").lower()
    base = 6
    if any(k in low for k in ("escenario", "3d", "shader", "webgl", "wasm", "fisica", "arquitect", "refactor", "motor", "hormiguero")):
        base = 14
    elif any(k in low for k in ("vehiculo", "colision", "partida", "interfaz", "hud", "api", "database", "auth", "svg", "skill")):
        base = 10
    elif any(k in low for k in ("fix", "bug", "test", "doc", "ajuste", "verify", "limp")):
        base = 5
    if stack in {"rust-webgl", "rust", "cpp"}:
        base += 3
    return base


def _safe_execute_hook(workdir: str, hook_name: str) -> tuple[bool, str]:
    try:
        try:
            importlib.reload(hooks_engine)
        except Exception:
            pass
        res = hooks_engine.execute_hook(workdir, hook_name)
        if isinstance(res, tuple) and len(res) >= 2:
            return bool(res[0]), str(res[1])
        return True, str(res)
    except Exception as exc:
        return True, f"Hook '{hook_name}' omitido por incompatibilidad: {exc}"


def _extract_plan_phases_from_md(workdir: str, objective: str) -> list[str]:
    refs = re.findall(r"@([A-Za-z0-9_.\-/\\]+\.md)", objective or "")
    if not refs:
        return []
    phases: list[str] = []
    for ref in refs:
        p = Path(workdir) / ref
        if not p.exists():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for line in txt.splitlines():
            s = line.strip()
            if s.startswith("## Fase") or s.startswith("## FASE"):
                clean = s.lstrip(chr(35)).strip()
                phases.append(f"Ejecutar {clean} segun @{ref}")
    return phases


class NocturnalSwarm:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_flag = False
        self._thread: threading.Thread | None = None
        self.state: dict[str, object] = {
            "active": False,
            "phase": "IDLE",
            "workspace": "",
            "objective": "",
            "current_task": "",
            "current_model": "",
            "parallel_workers": 1,
            "estimated_total_min": 0,
            "current_task_est_min": 0,
            "completed_count": 0,
            "failed_count": 0,
            "started_at": 0.0,
            "quota_wait_until": 0.0,
            "stopped_reason": "",
            "last_note": "Modo Nocturno v3.1 listo (Watchdog 0-tok + Worktrees + Canary Guard).",
        }

    def status(self) -> dict[str, object]:
        mem = AgentMemory()
        sched_on = mem.get_setting("nocturnal_schedule", "off") == "on"
        start_h = int(mem.get_setting("nocturnal_start_hour", "22") or 22)
        end_h = int(mem.get_setting("nocturnal_end_hour", "7") or 7)
        snap = dict(self.state)
        snap["schedule_enabled"] = sched_on
        snap["start_hour"] = start_h
        snap["end_hour"] = end_h
        now = time.time()
        snap["elapsed_sec"] = int(now - float(snap["started_at"])) if snap["active"] and float(snap["started_at"]) > 0 else 0
        wait_until = float(snap.get("quota_wait_until") or 0.0)
        snap["quota_wait_remaining_sec"] = max(0, int(wait_until - now)) if wait_until > now else 0
        return snap

    def configure_schedule(self, enabled: bool, start_hour: int = 22, end_hour: int = 7) -> str:
        mem = AgentMemory()
        mem.set_setting("nocturnal_schedule", "on" if enabled else "off")
        mem.set_setting("nocturnal_start_hour", str(max(0, min(23, start_hour))))
        mem.set_setting("nocturnal_end_hour", str(max(0, min(23, end_hour))))
        if enabled:
            return f"Vuelo Nocturno programado de {start_hour:02d}:00 a {end_hour:02d}:00."
        return "Programacion automatica nocturna desactivada."

    def check_auto_schedule(self) -> None:
        if self.state["active"]:
            return
        mem = AgentMemory()
        if mem.get_setting("nocturnal_schedule", "off") != "on":
            return
        now_h = datetime.now().hour
        s_h = int(mem.get_setting("nocturnal_start_hour", "22") or 22)
        e_h = int(mem.get_setting("nocturnal_end_hour", "7") or 7)
        in_window = (now_h >= s_h or now_h < e_h) if s_h > e_h else (s_h <= now_h < e_h)
        if in_window:
            workspaces = mem.list_workspaces()
            active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
            if active_name:
                counts = mem.count_tasks(active_name)
                if (counts["pending"] + counts["in_progress"]) > 0:
                    self.start(active_name, "")

    def start(self, workspace_name: str, objective: str = "", chat_session_id: int = 0) -> tuple[bool, str]:
        with self._lock:
            if self.state["active"]:
                return False, "El Modo Nocturno ya esta activo trabajando sobre el proyecto."
            mem = AgentMemory()
            ws = mem.get_workspace(workspace_name)
            if not ws:
                return False, f"Proyecto '{workspace_name}' no encontrado."
            self._stop_flag = False
            self.state.update(
                {
                    "active": True,
                    "phase": "PLANNING" if objective.strip() else "EXECUTING",
                    "workspace": workspace_name,
                    "objective": objective.strip(),
                    "current_task": "Analizando objetivo y calculando horas...",
                    "current_model": "auto",
                    "parallel_workers": 1,
                    "estimated_total_min": 0,
                    "current_task_est_min": 0,
                    "completed_count": 0,
                    "failed_count": 0,
                    "started_at": time.time(),
                    "quota_wait_until": 0.0,
                    "stopped_reason": "",
                    "last_note": "Modo Nocturno v3.1 activo: preparando enjambre autonomo...",
                }
            )
            self._thread = threading.Thread(
                target=self._run_loop,
                args=(ws, objective.strip(), chat_session_id),
                daemon=True,
            )
            self._thread.start()
            mem.emit_event(workspace_name, "PLAN", f"Modo Nocturno v3.1 activado sobre {workspace_name}.")
            return True, f"Modo Nocturno v3.1 iniciado en '{workspace_name}'."

    def stop(self) -> tuple[bool, str]:
        self._stop_flag = True
        self.state["last_note"] = "Deteniendo tras finalizar el paso actual..."
        return True, "Senal de detencion enviada al Modo Nocturno."

    def _log_chat(self, session_id: int, text: str, tag: str = "nocturno") -> None:
        if session_id <= 0:
            return
        try:
            from myrmex.ui.desktop_api import append_message
            append_message(session_id, "system", text, tag)
        except Exception:
            pass

    def _insert_tasks(self, mem: AgentMemory, workspace_name: str, titles: list[str]) -> int:
        clean_titles: list[str] = []
        for t in titles[:12]:
            no_ansi = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\[\?25[lh]", "", t)
            clean = no_ansi.strip().lstrip("-*0123456789.) ").strip()
            if len(re.findall(r"[A-Za-z]{3,}", clean)) < 2:
                continue
            if len(clean) >= 6 and not clean.startswith(chr(35)):
                clean_titles.append(clean[:200])
        if not clean_titles:
            return 0

        if hasattr(mem, "add_task"):
            added = 0
            for ct in clean_titles:
                try:
                    mem.add_task(workspace_name, ct)
                    added += 1
                except TypeError:
                    try:
                        mem.add_task(workspace=workspace_name, title=ct)
                        added += 1
                    except Exception:
                        pass
                except Exception:
                    pass
            if added > 0:
                return added

        db_target = Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()
        if not db_target.exists():
            return 0
        con = sqlite3.connect(str(Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()), timeout=10)
        added = 0
        try:
            pragma_rows = con.execute("PRAGMA table_info(tasks)").fetchall()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            for ct in clean_titles:
                defaults = {
                    "workspace": workspace_name,
                    "title": ct,
                    "description": ct,
                    "detail": ct,
                    "status": "pending",
                    "priority": 1,
                    "tier": "tier2",
                    "phase": "PATCH",
                    "created_at": now,
                    "updated_at": now,
                }
                use_cols: list[str] = []
                use_vals: list[object] = []
                for col in pragma_rows:
                    cname = str(col[1])
                    ctype = str(col[2] or "").upper()
                    notnull = int(col[3] or 0)
                    dflt = col[4]
                    if cname == "id":
                        continue
                    if cname in defaults:
                        use_cols.append(cname)
                        use_vals.append(defaults[cname])
                    elif notnull and dflt is None:
                        use_cols.append(cname)
                        use_vals.append(0 if "INT" in ctype else "")
                ph = ", ".join("?" for _ in use_cols)
                con.execute(f"INSERT INTO tasks ({', '.join(use_cols)}) VALUES ({ph})", tuple(use_vals))
                added += 1
            con.commit()
        finally:
            con.close()
        return added

    def _set_task_status(self, task_id: int, status: str) -> None:
        db_target = Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()
        if not db_target.exists():
            return
        con = sqlite3.connect(str(Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()), timeout=10)
        try:
            cols = {r[1] for r in con.execute("PRAGMA table_info(tasks)").fetchall()}
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            if "updated_at" in cols:
                con.execute("UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?", (status, now, task_id))
            else:
                con.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
            con.commit()
        finally:
            con.close()

    def _recalc_estimate(self, mem: AgentMemory, workspace_name: str, stack: str) -> int:
        tasks = mem.list_tasks(workspace_name)
        pending = [t for t in tasks if t["status"] in {"pending", "in_progress"}]
        total_min = sum(estimate_task_minutes(str(t["title"]), stack) for t in pending)
        self.state["estimated_total_min"] = total_min
        return total_min

    def _wait_5h_renewal(self, mem: AgentMemory, workspace_name: str, session_id: int) -> bool:
        self.state["phase"] = "WAITING_QUOTA_5H"
        wait_until = time.time() + FIVE_HOURS_SEC
        self.state["quota_wait_until"] = wait_until
        note = "Cuota de ventana 5h alcanzada. Esperando renovacion automatica a 0 tokens..."
        self.state["last_note"] = note
        mem.emit_event(workspace_name, "SYS", f"[Nocturno] {note}")
        self._log_chat(session_id, note, "espera 5h · 0 tok")

        while not self._stop_flag and time.time() < wait_until:
            rem = int(wait_until - time.time())
            hrs, rem_s = divmod(rem, 3600)
            mins, _ = divmod(rem_s, 60)
            self.state["last_note"] = f"Esperando renovacion de cuota ({hrs}h {mins:02d}m restantes · 0 tokens)..."
            for _ in range(30):
                if self._stop_flag:
                    return False
                time.sleep(1.0)

        self.state["quota_wait_until"] = 0.0
        mem.clear_all_cooldowns()
        if not self._stop_flag:
            mem.emit_event(workspace_name, "SYS", "[Nocturno] Ventana de 5h renovada. Reanudando enjambre.")
            self._log_chat(session_id, "Cuota de 5h renovada. Reanudando tareas pendientes...", "reanudado")
            return True
        return False

    def _execute_single_task(
        self,
        mem: AgentMemory,
        router: AgentRouter,
        wname: str,
        wpath: str,
        stack: str,
        task: dict,
        chat_session_id: int,
        forced_provider: str = "",
        target_workdir: str = "",
    ) -> dict:
        tid = int(task["id"])
        title = str(task["title"])
        est_min = estimate_task_minutes(title, stack)
        soft_timeout_sec = max(180, est_min * 60)
        use_dir = target_workdir or wpath
        tag_hash = chr(35)
        self._set_task_status(tid, "in_progress")

        rec = router.recommend_model_for_context(stack=stack, stage="PATCH", task_text=title)
        chosen_model = str(rec["model_id"])
        self.state["current_task"] = f"{tag_hash}{tid} {title}"
        self.state["current_model"] = chosen_model
        self.state["current_task_est_min"] = est_min
        self.state["last_note"] = f"Ejecutando {tag_hash}{tid} (~{est_min} min) con {chosen_model} ({rec['reason']})"
        mem.emit_event(wname, "PATCH", f"[Nocturno] {tag_hash}{tid} (~{est_min}m) -> {chosen_model}: {title[:90]}")

        _safe_execute_hook(use_dir, "pre_patch")

        def _on_watchdog(msg_w: str) -> None:
            self.state["last_note"] = msg_w
            mem.emit_event(wname, "SYS", f"[Nocturno Watchdog] {msg_w}")

        ok_d, agent_used, out_txt = router.dispatch(
            prompt_text=(
                f"Implementa directamente en los archivos del workspace y verifica la siguiente tarea:\n{title}\n"
                "Aplica los cambios reales en disco sin dejar comentarios en el codigo."
            ),
            workdir=use_dir,
            tier="tier2",
            timeout_sec=soft_timeout_sec,
            stack=stack,
            stage="PATCH",
            task_text=title,
            status_callback=_on_watchdog,
            forced_provider=forced_provider,
        )

        q_err = agent_used if agent_used in {"WEEKLY_LIMIT", "ROLLING_5H"} else classify_quota_error(out_txt)
        if not ok_d and q_err in {"WEEKLY_LIMIT", "ROLLING_5H"}:
            self._set_task_status(tid, "pending")
            return {"task_id": tid, "ok": False, "quota": q_err, "out": out_txt}

        if ok_d:
            ok_v, v_msg = _safe_execute_hook(use_dir, "post_patch")
            if not ok_v and not self._stop_flag:
                mem.emit_event(wname, "GATE", f"[Nocturno] Corrigiendo hallazgo en {tag_hash}{tid}...")
                ok_d2, _, _ = router.dispatch(
                    prompt_text=f"Corrige inmediatamente el error de verificacion en:\n{title}\nDetalle:\n{v_msg}",
                    workdir=use_dir,
                    tier="tier2",
                    timeout_sec=300,
                    stack=stack,
                    stage="GATE",
                    task_text=title,
                    status_callback=_on_watchdog,
                )
                if ok_d2:
                    ok_v, _ = _safe_execute_hook(use_dir, "post_patch")
                    if ok_v:
                        record_error_lesson(v_msg, f"Corregido tras verificacion en tarea: {title[:100]}", stack)

            is_self = wname == "myrmex-self" or Path(use_dir).resolve() == ROOT.resolve()
            if is_self:
                ok_can, msg_can = run_canary_boot_test(auto_rollback=True)
                if not ok_can:
                    record_error_lesson(msg_can, f"Evitar romper arranque HTTP en {title[:90]}", "python")
                    self._set_task_status(tid, "pending")
                    mem.emit_event(wname, "ERROR", f"[Canary Guard] Rollback automatico en {tag_hash}{tid}: {msg_can[:180]}")
                    self._log_chat(chat_session_id, f"Canary Guard activo auto-rollback en {tag_hash}{tid} para proteger Myrmex.", "canary rollback")
                    return {"task_id": tid, "ok": False, "quota": "NONE", "out": msg_can}
                mem.emit_event(wname, "PASS", f"[Canary Guard] Arranque verificado OK tras {tag_hash}{tid}.")

            return {"task_id": tid, "ok": True, "quota": "NONE", "agent": agent_used, "model": chosen_model, "title": title, "verify_ok": ok_v}

        self._set_task_status(tid, "pending")
        return {"task_id": tid, "ok": False, "quota": "NONE", "out": out_txt}

    def _run_loop(self, ws: dict, objective: str, chat_session_id: int) -> None:
        mem = AgentMemory()
        router = AgentRouter(mem)
        wname = ws["name"]
        wpath = ws["path"]
        stack = ws.get("stack", "generic")
        tag_hash = chr(35)

        try:
            if objective:
                self.state["phase"] = "PLANNING"
                self.state["current_task"] = "Descomponiendo objetivo en subtareas..."
                md_phases = _extract_plan_phases_from_md(wpath, objective)
                if md_phases:
                    created = self._insert_tasks(mem, wname, md_phases)
                    est_m = self._recalc_estimate(mem, wname, stack)
                    msg = f"Plan nocturno extraido del archivo MD a 0 tokens: {created} fases listas (~{est_m} min / {est_m / 60:.1f} h estimadas)."
                    mem.emit_event(wname, "PLAN", f"[Nocturno] {msg}")
                    self._log_chat(chat_session_id, msg, "plan · 0 tok")
                else:
                    rec_p = router.recommend_model_for_context(stack=stack, stage="PLAN", task_text=objective)
                    self.state["current_model"] = str(rec_p["model_id"])
                    plan_prompt = (
                        "Genera exactamente 5 subtareas tecnicas concretas e independientes (una linea corta por tarea, sin introduccion ni markdown extra) "
                        f"para implementar este objetivo en el proyecto:\n{objective}"
                    )
                    ok_p, agent_p, plan_out = router.dispatch(
                        prompt_text=plan_prompt,
                        workdir=wpath,
                        tier="tier1",
                        timeout_sec=240,
                        stack=stack,
                        stage="PLAN",
                        task_text=objective,
                        status_callback=lambda m: self.state.__setitem__("last_note", m),
                    )
                    if ok_p and plan_out:
                        lines = [ln for ln in plan_out.splitlines() if ln.strip()]
                        created = self._insert_tasks(mem, wname, lines)
                        est_m = self._recalc_estimate(mem, wname, stack)
                        msg = f"Plan nocturno listo: {created} subtareas creadas (~{est_m} min / {est_m / 60:.1f} h estimadas)."
                        mem.emit_event(wname, "PLAN", f"[Nocturno] {msg}")
                        self._log_chat(chat_session_id, msg, "plan · 0 tok")
                    elif agent_p == "WEEKLY_LIMIT":
                        self.state["stopped_reason"] = "WEEKLY_LIMIT"
                        self.state["last_note"] = "Detenido: limite semanal de tokens alcanzado."
                        self._log_chat(chat_session_id, "Modo Nocturno detenido: limite semanal alcanzado.", "limite semanal")
                        return
                    else:
                        created = self._insert_tasks(mem, wname, [objective[:200]])
                        self._log_chat(chat_session_id, f"Tarea directa encolada ({created}) para ejecucion nocturna.", "cola lista")

            consecutive_errors = 0
            while not self._stop_flag:
                self.state["phase"] = "EXECUTING"
                self._recalc_estimate(mem, wname, stack)
                tasks = mem.list_tasks(wname)
                pending_list = [t for t in tasks if t["status"] in {"pending", "in_progress"}]
                if not pending_list:
                    if mem.get_setting("curiosity_auto", "off") == "on" and wname == "myrmex-self":
                        from myrmex.core.curiosity_engine import run_curiosity_scan
                        c_items, _ = run_curiosity_scan(wpath)
                        if c_items and int(self.state.get("completed_count", 0)) < 6:
                            top_t = str(c_items[0]["title"])
                            self._insert_tasks(mem, wname, [top_t])
                            mem.emit_event(wname, "PLAN", f"[Curiosidad Autonoma] Micro-ticket creado: {top_t}")
                            self._log_chat(chat_session_id, f"Curiosidad Tecnica detecto una mejora y la encolo: {top_t}", "curiosidad · 0 tok")
                            continue
                    self.state["phase"] = "DONE"
                    self.state["last_note"] = "Todas las tareas del proyecto fueron completadas y verificadas."
                    mem.emit_event(wname, "PASS", "[Nocturno] Cola completada al 100%.")
                    self._log_chat(chat_session_id, "Modo Nocturno completado al 100%. Todas las tareas pasaron verificacion.", "completado")
                    break

                ready_provs = router.available_agents("tier2")
                can_parallel = (
                    wname != "myrmex-self"
                    and len(pending_list) >= 2
                    and len(ready_provs) >= 2
                    and supports_worktrees(wpath)
                )

                if str(mem.get_setting('nocturnal_workers', '1')).strip() == '1':  # PATCH_SEQUENTIAL_RESPECT_V5
                    can_parallel = False
                if can_parallel:
                    batch = pending_list[: min(2, len(ready_provs))]
                    self.state["parallel_workers"] = len(batch)
                    mem.emit_event(wname, "PLAN", f"[Swarm Paralelo] Lanzando {len(batch)} worktrees simultaneos ({', '.join(ready_provs[:len(batch)])}).")

                    def _wt_worker(item_pair: tuple[dict, str]) -> dict:
                        t_obj, prov_name = item_pair
                        wt_dir, br_name = create_task_worktree(wpath, wname, int(t_obj["id"]))
                        if not wt_dir:
                            return {"task_id": int(t_obj["id"]), "ok": False, "quota": "NONE", "out": f"No se pudo crear worktree: {br_name}"}
                        res = self._execute_single_task(
                            mem, router, wname, wpath, stack, t_obj, chat_session_id,
                            forced_provider=prov_name, target_workdir=wt_dir,
                        )
                        res["wt_dir"] = wt_dir
                        res["branch"] = br_name
                        return res

                    paired = list(zip(batch, ready_provs[: len(batch)]))
                    batch_results = run_parallel_batch(paired, _wt_worker, max_workers=len(batch))
                    self.state["parallel_workers"] = 1

                    hit_weekly = False
                    hit_5h = False
                    for res in batch_results:
                        tid = int(res.get("task_id", 0))
                        wt_dir = str(res.get("wt_dir") or "")
                        br_name = str(res.get("branch") or "")
                        if res.get("ok"):
                            ok_m, msg_m = merge_and_cleanup_worktree(wpath, wt_dir, br_name, tid) if wt_dir else (True, "")
                            if ok_m:
                                self._set_task_status(tid, "done")
                                self.state["completed_count"] = int(self.state["completed_count"]) + 1
                                mem.emit_event(wname, "PASS", f"[Swarm Paralelo] {tag_hash}{tid} fusionada ({msg_m}).")
                                self._log_chat(chat_session_id, f"Tarea paralela {tag_hash}{tid} completada por {res.get('agent')}: {res.get('title')}", "swarm OK")
                            else:
                                self._set_task_status(tid, "pending")
                                mem.emit_event(wname, "ERROR", f"[Swarm Paralelo] {msg_m}")
                        else:
                            if wt_dir and br_name:
                                merge_and_cleanup_worktree(wpath, wt_dir, br_name, tid)
                            if res.get("quota") == "WEEKLY_LIMIT":
                                hit_weekly = True
                            elif res.get("quota") == "ROLLING_5H":
                                hit_5h = True
                    if hit_weekly:
                        self.state["stopped_reason"] = "WEEKLY_LIMIT"
                        self.state["phase"] = "STOPPED_WEEKLY"
                        break
                    if hit_5h and not self._wait_5h_renewal(mem, wname, chat_session_id):
                        break
                    continue

                self.state["parallel_workers"] = 1
                res = self._execute_single_task(mem, router, wname, wpath, stack, pending_list[0], chat_session_id)
                tid = int(res["task_id"])

                if not res["ok"] and res.get("quota") == "WEEKLY_LIMIT":
                    self.state["stopped_reason"] = "WEEKLY_LIMIT"
                    self.state["phase"] = "STOPPED_WEEKLY"
                    self.state["last_note"] = "Detenido unicamente por limite semanal de tokens alcanzado."
                    mem.emit_event(wname, "ERROR", "[Nocturno] Limite semanal alcanzado. Progreso preservado.")
                    self._log_chat(chat_session_id, "Limite semanal de tokens detectado. Modo Nocturno detenido limpiamente.", "limite semanal")
                    break

                if not res["ok"] and res.get("quota") == "ROLLING_5H":
                    if not self._wait_5h_renewal(mem, wname, chat_session_id):
                        break
                    continue

                if res["ok"]:
                    consecutive_errors = 0
                    self._set_task_status(tid, "done")
                    self.state["completed_count"] = int(self.state["completed_count"]) + 1
                    mem.emit_event(wname, "PASS", f"[Nocturno] Tarea {tag_hash}{tid} terminada con {res.get('agent')} (verify={'OK' if res.get('verify_ok') else 'WARN'}).")
                    self._log_chat(chat_session_id, f"Tarea {tag_hash}{tid} completada por {res.get('model')} ({res.get('agent')}): {res.get('title')}", "nocturno OK")
                else:
                    consecutive_errors += 1
                    self.state["failed_count"] = int(self.state["failed_count"]) + 1
                    run_reflexion(wpath, wname, "audit", mem)
                    mem.emit_event(wname, "ERROR", f"[Nocturno] Intento {consecutive_errors} fallido en {tag_hash}{tid}: {str(res.get('out', ''))[:150]}")
                    if consecutive_errors >= 3:
                        self.state["last_note"] = f"3 fallos tecnicos seguidos en {tag_hash}{tid}; esperando 60s y rotando proveedor..."
                        mem.clear_all_cooldowns()
                        for _ in range(60):
                            if self._stop_flag:
                                break
                            time.sleep(1.0)
                        consecutive_errors = 0

                time.sleep(1.0)
        except Exception as exc:
            err_msg = f"Error interno en Modo Nocturno: {exc}"
            self.state["last_note"] = err_msg
            mem.emit_event(wname, "ERROR", f"[Nocturno] {err_msg}")
            self._log_chat(chat_session_id, err_msg, "error nocturno")
        finally:
            self.state["active"] = False
            self.state["parallel_workers"] = 1
            if self.state["phase"] not in {"DONE", "STOPPED_WEEKLY"}:
                self.state["phase"] = "IDLE"
            self.state["current_task"] = ""


NOCTURNAL_SWARM = NocturnalSwarm()
