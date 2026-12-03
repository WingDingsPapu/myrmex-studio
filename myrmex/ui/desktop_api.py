from __future__ import annotations

import importlib
import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core import hooks_engine, rules_engine
from myrmex.core.auth_manager import (
    detect_accounts_status,
    get_plan_tier,
    set_plan_tier,
    test_provider_connection,
    link_cli_provider,
    trigger_cli_login,
    unlink_cli_provider,
)
from myrmex.core.colony_catalog import ANT_BLUEPRINTS
from myrmex.core.hooks_engine import init_hooks_config, load_hooks_config, rollback_last_snapshot
from myrmex.core.memory import AgentMemory
from myrmex.core.paths import (
    APP_ROOT,
    create_profile,
    delete_profile,
    get_active_profile,
    get_myrmex_home,
    get_profile_db_path,
    get_profile_mcp_path,
    get_runtime_dir,
    list_profiles,
    set_active_profile,
)
from myrmex.core.nocturnal_engine import NOCTURNAL_SWARM
from myrmex.core.proc_util import run_silent
from myrmex.core.qr_native import get_lan_ip, make_qr_svg
from myrmex.core.router import ALL_PROVIDERS, MODEL_CATALOG, AgentRouter
from myrmex.core.rules_engine import add_project_rule, load_active_rules
from myrmex.core.secrets_vault import delete_api_key, masked_keys_summary, set_api_key
from myrmex.core.canary_guard import approve_and_merge_evolution, discard_evolution, get_evolution_diff, run_canary_boot_test
from myrmex.core.curiosity_engine import calibrate_prompts_from_elo, run_curiosity_scan
from myrmex.core.mcp_bridge import add_mcp_server, list_mcp_servers, probe_mcp_server
from myrmex.core.playbook import list_elo_ranking, list_playbook_lessons
from myrmex.core.semantic_memory import count_semantic_notes, recall_notes, remember_note
from myrmex.core.terminal_runner import LAST_TERMINAL_STATE, run_workspace_command
from myrmex.core.updater import apply_auto_update, check_for_updates, set_update_channel, set_update_repo
from myrmex.skills.release_engine import build_release_bundle
from myrmex.skills.visual_qa import run_visual_qa
from myrmex.core.skill_router import dispatch_skill_command

ROOT = APP_ROOT
DB_PATH: Path | None = None
INTERRUPT_FLAG = get_runtime_dir() / "INTERRUPT.flag"
FREE_WORKSPACE_ID = "__free__"

_GIT_CACHE: dict[str, tuple[float, dict]] = {}
_CHAT_STATE: dict[str, object] = {
    "busy": False,
    "session_id": 0,
    "model": "",
    "started_at": 0.0,
    "status_text": "",
}


def _run_hook_live(wpath: str, phase: str) -> tuple[bool, str]:
    try:
        importlib.reload(hooks_engine)
    except Exception:
        pass
    return hooks_engine.execute_hook(wpath, phase)


def _scan_secrets_live(wpath: str) -> tuple[bool, str]:
    try:
        importlib.reload(rules_engine)
    except Exception:
        pass
    return rules_engine.scan_secrets(wpath)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _conn() -> sqlite3.Connection:
    target = Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(target), timeout=10)
    con.row_factory = sqlite3.Row
    return con


def ensure_desktop_tables() -> None:
    con = _conn()
    try:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS desktop_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workspace TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS desktop_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model_tag TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        con.commit()
    finally:
        con.close()


def get_cached_git_info(workspace_path: str, ttl_sec: float = 5.0) -> dict:
    now = time.time()
    cached = _GIT_CACHE.get(workspace_path)
    if cached and (now - cached[0]) < ttl_sec:
        return cached[1]

    root = Path(workspace_path)
    if not workspace_path or not (root / ".git").exists():
        data = {"branch": "sin-git", "dirty": [], "commits": [], "diff_stat": ""}
        _GIT_CACHE[workspace_path] = (now, data)
        return data

    try:
        b_res = run_silent(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=str(root), timeout=5)
        branch = (b_res.stdout or "").strip() or "HEAD"
        s_res = run_silent(["git", "status", "-s"], cwd=str(root), timeout=5)
        dirty = [ln.rstrip() for ln in (s_res.stdout or "").splitlines() if ln.strip()][:40]
        d_res = run_silent(["git", "diff", "--shortstat"], cwd=str(root), timeout=5)
        diff_stat = (d_res.stdout or "").strip()
        l_res = run_silent(["git", "log", "-n", "5", "--pretty=format:%h|%s|%ar"], cwd=str(root), timeout=5)
        commits: list[dict] = []
        for ln in (l_res.stdout or "").splitlines():
            parts = ln.split("|", 2)
            if len(parts) == 3:
                commits.append({"hash": parts[0], "msg": parts[1][:64], "ago": parts[2]})
        data = {"branch": branch, "dirty": dirty, "commits": commits, "diff_stat": diff_stat}
    except Exception:
        data = {"branch": "git", "dirty": [], "commits": [], "diff_stat": ""}

    _GIT_CACHE[workspace_path] = (now, data)
    return data


def detect_stack(folder: Path) -> str:
    if (folder / "Cargo.toml").exists():
        if any(folder.rglob("*.wgsl")) or any(folder.rglob("*.glsl")) or (folder / "index.html").exists():
            return "rust-webgl"
        return "rust"
    if (folder / "package.json").exists():
        return "web"
    if (folder / "pyproject.toml").exists() or any(folder.glob("*.py")):
        return "python"
    if any(folder.glob("*.cpp")) or (folder / "CMakeLists.txt").exists():
        return "cpp"
    return "generic"


def register_or_create_project(name: str, folder_path: str, stack: str = "", init_git: bool = False) -> tuple[bool, str]:
    clean_name = name.strip()
    clean_path = folder_path.strip().strip('"').strip("'")
    if not clean_name or not clean_path:
        return False, "Nombre y ruta del proyecto son obligatorios."

    p = Path(clean_path)
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        return False, f"No se pudo crear la carpeta: {exc}"

    if init_git and not (p / ".git").exists():
        run_silent(["git", "init"], cwd=str(p), timeout=10)

    resolved_stack = stack.strip() or detect_stack(p)
    mem = AgentMemory()
    if hasattr(mem, "register_workspace"):
        try:
            mem.register_workspace(clean_name, str(p), resolved_stack)
        except Exception:
            pass
    elif hasattr(mem, "add_workspace"):
        try:
            mem.add_workspace(clean_name, str(p), resolved_stack)
        except Exception:
            pass

    if not mem.get_workspace(clean_name):
        con = _conn()
        try:
            cols = [r["name"] for r in con.execute("PRAGMA table_info(workspaces)").fetchall()]
            now = _now_iso()
            row_vals = {
                "name": clean_name,
                "path": str(p),
                "stack": resolved_stack,
                "created_at": now,
                "updated_at": now,
            }
            use_cols = [c for c in cols if c in row_vals]
            placeholders = ", ".join("?" for _ in use_cols)
            col_sql = ", ".join(use_cols)
            con.execute(
                f"INSERT OR REPLACE INTO workspaces ({col_sql}) VALUES ({placeholders})",
                tuple(row_vals[c] for c in use_cols),
            )
            con.commit()
        except Exception as exc:
            return False, f"Error registrando proyecto en SQLite: {exc}"
        finally:
            con.close()

    mem.set_setting("active_workspace", clean_name)
    mem.emit_event(clean_name, "SYS", f"Proyecto '{clean_name}' ({resolved_stack}) activado.")
    return True, f"Proyecto '{clean_name}' listo en {p}."


def list_sessions(workspace: str = "") -> list[dict]:
    ensure_desktop_tables()
    con = _conn()
    try:
        if workspace:
            rows = con.execute(
                "SELECT id, workspace, title, created_at, updated_at FROM desktop_sessions WHERE workspace = ? ORDER BY updated_at DESC, id DESC LIMIT 70",
                (workspace,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT id, workspace, title, created_at, updated_at FROM desktop_sessions ORDER BY updated_at DESC, id DESC LIMIT 70"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def get_session(session_id: int) -> dict | None:
    if session_id <= 0:
        return None
    ensure_desktop_tables()
    con = _conn()
    try:
        row = con.execute(
            "SELECT id, workspace, title, created_at, updated_at FROM desktop_sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        con.close()


def create_session(workspace: str, title: str = "Nueva conversacion") -> dict:
    ensure_desktop_tables()
    now = _now_iso()
    ws_clean = workspace.strip() or FREE_WORKSPACE_ID
    default_title = "Chat libre (0 ctx)" if ws_clean == FREE_WORKSPACE_ID and title == "Nueva conversacion" else title
    con = _conn()
    try:
        cur = con.execute(
            "INSERT INTO desktop_sessions (workspace, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (ws_clean, default_title.strip() or "Nueva conversacion", now, now),
        )
        sid = int(cur.lastrowid)
        con.commit()
        return {"id": sid, "workspace": ws_clean, "title": default_title, "created_at": now, "updated_at": now}
    finally:
        con.close()


def delete_session(session_id: int) -> bool:
    ensure_desktop_tables()
    con = _conn()
    try:
        con.execute("DELETE FROM desktop_messages WHERE session_id = ?", (session_id,))
        con.execute("DELETE FROM desktop_sessions WHERE id = ?", (session_id,))
        con.commit()
        return True
    finally:
        con.close()


def rename_session(session_id: int, new_title: str) -> bool:
    ensure_desktop_tables()
    clean = new_title.strip()[:80]
    if not clean:
        return False
    con = _conn()
    try:
        con.execute(
            "UPDATE desktop_sessions SET title = ?, updated_at = ? WHERE id = ?",
            (clean, _now_iso(), session_id),
        )
        con.commit()
        return True
    finally:
        con.close()


def get_session_messages(session_id: int) -> list[dict]:
    ensure_desktop_tables()
    con = _conn()
    try:
        rows = con.execute(
            "SELECT id, session_id, role, content, model_tag, created_at FROM desktop_messages WHERE session_id = ? ORDER BY id ASC LIMIT 200",
            (session_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def append_message(session_id: int, role: str, content: str, model_tag: str = "") -> dict:
    ensure_desktop_tables()
    now = _now_iso()
    con = _conn()
    try:
        cur = con.execute(
            "INSERT INTO desktop_messages (session_id, role, content, model_tag, created_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, model_tag, now),
        )
        mid = int(cur.lastrowid)
        row = con.execute("SELECT title FROM desktop_sessions WHERE id = ?", (session_id,)).fetchone()
        if role == "user" and row and row["title"] in {"Nueva conversacion", "New Conversation", "Chat libre (0 ctx)"}:
            auto_title = content.strip().splitlines()[0][:54]
            con.execute("UPDATE desktop_sessions SET title = ?, updated_at = ? WHERE id = ?", (auto_title, now, session_id))
        else:
            con.execute("UPDATE desktop_sessions SET updated_at = ? WHERE id = ?", (now, session_id))
        con.commit()
        return {"id": mid, "session_id": session_id, "role": role, "content": content, "model_tag": model_tag, "created_at": now}
    finally:
        con.close()


def _extract_mentions(workspace_path: str, prompt: str) -> str:
    if not workspace_path:
        return prompt
    root = Path(workspace_path)
    extra_blocks: list[str] = []
    for token in prompt.split():
        if not token.startswith("@") or len(token) < 3:
            continue
        rel = token[1:].strip(",.;:()[]{}\"'")
        target = (root / rel).resolve()
        try:
            target.relative_to(root.resolve())
        except Exception:
            continue
        if target.exists() and target.is_file() and target.stat().st_size <= 80_000:
            content = target.read_text(encoding="utf-8", errors="ignore")[:9000]
            extra_blocks.append(f"ARCHIVO ADJUNTO ({rel}):\n```\n{content}\n```")
    if not extra_blocks:
        return prompt
    return prompt + "\n\n" + "\n\n".join(extra_blocks)


def _list_ast_file_names(workspace_path: str) -> list[str]:
    map_file = Path(workspace_path) / ".agent_cache" / "CONTEXT_MAP.md"
    if not map_file.exists():
        return []
    out: list[str] = []
    for ln in map_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ln.startswith("### `") and ln.endswith("`"):
            out.append(ln[5:-1])
            if len(out) >= 120:
                break
    return out


def _list_mcp_servers(workspace_path: str) -> list[dict]:
    merged: dict[str, dict] = {}
    for p in (get_profile_mcp_path(), Path(workspace_path) / ".myrmex" / "mcp_servers.json"):
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(v, dict) and v.get("command"):
                            merged[str(k)] = v
            except Exception:
                pass
    return [{"name": k, "command": v.get("command", ""), "args": v.get("args", [])} for k, v in merged.items()]


def list_workspace_artifacts(workspace_path: str) -> list[dict]:
    base = Path(workspace_path) / ".agent_cache"
    if not workspace_path or not base.exists():
        return []
    allowed_exts = {".png", ".jpg", ".jpeg", ".gif", ".wav", ".mp3", ".md", ".json", ".obj", ".glb", ".txt", ".docx", ".xlsx"}
    items: list[dict] = []
    for f in base.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in allowed_exts:
            continue
        if f.name in {"CONTEXT_MAP.md", "DELTA_CONTEXT.md", "ast_index.json"}:
            continue
        rel = str(f.relative_to(base)).replace("\\", "/")
        bucket = rel.split("/")[0] if "/" in rel else "root"
        ext = f.suffix.lower()
        kind = "image" if ext in {".png", ".jpg", ".jpeg", ".gif"} else (
            "audio" if ext in {".wav", ".mp3"} else (
                "doc" if ext in {".md", ".txt", ".json"} else "file"
            )
        )
        items.append(
            {
                "name": f.name,
                "rel": rel,
                "bucket": bucket,
                "kind": kind,
                "size_kb": round(f.stat().st_size / 1024.0, 1),
                "mtime": f.stat().st_mtime,
            }
        )
    items.sort(key=lambda x: -float(x["mtime"]))
    return items[:40]


def resolve_safe_artifact(workspace_path: str, rel_path: str) -> Path | None:
    if not workspace_path or not rel_path:
        return None
    base = (Path(workspace_path) / ".agent_cache").resolve()
    target = (base / rel_path.lstrip("/\\")).resolve()
    try:
        target.relative_to(base)
    except Exception:
        return None
    if target.exists() and target.is_file():
        return target
    return None


def build_desktop_bootstrap(requested_session_id: int = 0) -> dict:
    ensure_desktop_tables()
    NOCTURNAL_SWARM.check_auto_schedule()
    mem = AgentMemory()
    router = AgentRouter(mem)
    workspaces = mem.list_workspaces()
    active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
    ws = mem.get_workspace(active_name) if active_name else (workspaces[0] if workspaces else None)
    wname = ws["name"] if ws else "sin-proyecto"
    wpath = ws["path"] if ws else ""
    stack = ws.get("stack", "generic") if ws else "generic"

    all_sessions = list_sessions("")
    cur_sess = get_session(requested_session_id) if requested_session_id > 0 else None
    if not cur_sess:
        ws_sessions = [s for s in all_sessions if s["workspace"] == wname]
        cur_sess = ws_sessions[0] if ws_sessions else (all_sessions[0] if all_sessions else None)

    cur_sid = int(cur_sess["id"]) if cur_sess else 0
    is_free_chat = bool(cur_sess and cur_sess.get("workspace") == FREE_WORKSPACE_ID)
    messages = get_session_messages(cur_sid) if cur_sid > 0 else []
    git_info = get_cached_git_info(wpath, ttl_sec=5.0) if wpath else {"branch": "sin-git", "dirty": [], "commits": [], "diff_stat": ""}
    rec = router.recommend_model_for_context(stack=stack, stage="IDLE", task_text="")

    models_list = [
        {"id": "auto", "label": f"Auto ({rec['model_id']})", "provider": "auto", "tag": str(rec["reason"])}
    ]
    for bp in ANT_BLUEPRINTS:
        if bp.get("activatable"):
            meta = MODEL_CATALOG.get(bp["id"], {})
            models_list.append(
                {
                    "id": bp["id"],
                    "label": bp["name"],
                    "provider": str(meta.get("provider", "")),
                    "tag": bp.get("modelTag", ""),
                    "color": bp.get("body", "#38bdf8"),
                }
            )

    routing_mode = mem.get_setting("routing_mode", "auto")
    selected_model = "auto" if routing_mode == "auto" else router.active_model_id()

    lan_ip = get_lan_ip()
    mobile_url = f"http:{chr(47) * 2}{lan_ip}:8787/mobile"

    return {
        "active_workspace": {"name": wname, "path": wpath, "stack": stack, "branch": git_info["branch"]},
        "workspaces": workspaces,
        "sessions": all_sessions,
        "current_session_id": cur_sid,
        "is_free_chat": is_free_chat,
        "messages": messages,
        "chat_state": dict(_CHAT_STATE),
        "selected_model": selected_model,
        "recommended_model": str(rec["model_id"]),
        "route_reason": str(rec["reason"]),
        "plan_tier": get_plan_tier(mem),
        "theme": mem.get_setting("ui_theme", "formicarium"),
        "mobile_pin": mem.get_setting("mobile_pin", ""),
        "mobile_url": mobile_url,
        "mobile_qr_svg": make_qr_svg(mobile_url),
        "nocturnal": NOCTURNAL_SWARM.status(),
        "update_info": check_for_updates(force=False),
        "evolution_diff": get_evolution_diff(),
        "elo_ranking": list_elo_ranking(),
        "playbook_lessons": list_playbook_lessons(10),
        "tokens_saved_total": int(mem.get_setting("tokens_saved_total", "0") or 0),
        "accounts": detect_accounts_status(mem),
        "models": models_list,
        "roster": router.roster_status(),
        "keys": [{"provider": k, "masked": v} for k, v in masked_keys_summary()],
        "rules": load_active_rules(wpath) if wpath else [],
        "hooks": load_hooks_config(wpath) if wpath else {},
        "mcp_servers": _list_mcp_servers(wpath) if wpath else [],
        "ast_files": _list_ast_file_names(wpath) if wpath else [],
        "artifacts": list_workspace_artifacts(wpath) if wpath else [],
        "tokens_saved": mem.total_tokens_saved(wname) if ws else 0,
        "git_dirty_count": len(git_info.get("dirty") or []),
        "bootstrap_tasks": mem.list_tasks(wname)[:50] if ws else [],
        "semantic_count": count_semantic_notes(wname) if ws else 0,
        "curiosity_auto": mem.get_setting("curiosity_auto", "off") == "on",
        "active_profile": get_active_profile(),
        "profiles": list_profiles(),
        "myrmex_home": str(get_myrmex_home()),
    }


def _check_pin(payload: dict, mem: AgentMemory) -> bool:
    required_pin = mem.get_setting("mobile_pin", "").strip()
    if not required_pin:
        return True
    given = str(payload.get("pin") or "").strip()
    return given == required_pin


def handle_desktop_chat(payload: dict) -> dict:
    ensure_desktop_tables()
    mem = AgentMemory()
    if "pin" in payload and not _check_pin(payload, mem):
        return {"ok": False, "error": "PIN movil incorrecto."}

    router = AgentRouter(mem)
    text = str(payload.get("text") or "").strip()
    mode = str(payload.get("mode") or "chat").strip().lower()
    session_id = int(payload.get("session_id") or 0)
    free_mode_req = bool(payload.get("free_chat", False))

    if not text:
        return {"ok": False, "error": "Mensaje vacio."}

    workspaces = mem.list_workspaces()
    active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
    ws = mem.get_workspace(active_name) if active_name else (workspaces[0] if workspaces else None)
    wname = ws["name"] if ws else FREE_WORKSPACE_ID
    wpath = ws["path"] if ws else str(ROOT)
    stack = ws.get("stack", "generic") if ws else "generic"

    sess = get_session(session_id) if session_id > 0 else None
    if not sess:
        target_ws = FREE_WORKSPACE_ID if (free_mode_req or not ws) else wname
        sess = create_session(target_ws, text[:54])
        session_id = int(sess["id"])

    is_free_chat = sess["workspace"] == FREE_WORKSPACE_ID
    append_message(session_id, "user", text, "user")

    if text.startswith("/"):
        parts = text.split(None, 1)
        cmd = parts[0].lower()
        arg_str = parts[1].strip() if len(parts) > 1 else ""

        zero_tok_cmds = {
            "/research", "/office", "/3d", "/audio", "/media", "/re",
            "/science", "/reflect", "/verify", "/search", "/web",
            "/rules", "/delta", "/hooks", "/mcp", "/icons", "/audit",
            "/qa", "/canary", "/release", "/elo", "/playbook",
        }
        if cmd in zero_tok_cmds and ws:
            _run_local_skill_to_chat(cmd, arg_str, mem, ws, session_id)
            return {"ok": True, "session_id": session_id, "async": True}

        if cmd == "/model" and arg_str:
            if arg_str.lower() == "auto":
                mem.set_setting("routing_mode", "auto")
                append_message(session_id, "assistant", "Enrutador cambiado a modo **Auto (Inteligente)**.", "0 tokens")
            elif router.set_active_model(arg_str):
                append_message(session_id, "assistant", f"Modelo lider actualizado a **{router.active_model_id()}**.", "0 tokens")
            else:
                append_message(session_id, "assistant", f"Modelo '{arg_str}' no reconocido.", "error")
            return {"ok": True, "session_id": session_id, "async": False}

        if cmd == "/keys":
            kparts = arg_str.split()
            if len(kparts) >= 3 and kparts[0].lower() == "set":
                ok_k, msg_k = set_api_key(kparts[1], kparts[2])
                mem.clear_all_cooldowns()
                append_message(session_id, "assistant", msg_k, "vault")
            else:
                rows_k = masked_keys_summary()
                txt_k = "\n".join(f"- **{k}**: `{v}`" for k, v in rows_k)
                append_message(session_id, "assistant", "Claves configuradas localmente:\n" + txt_k, "vault")
            return {"ok": True, "session_id": session_id, "async": False}

        if cmd == "/do" and arg_str:
            text = arg_str
            mode = "turbo"
            is_free_chat = False
        elif cmd == "/plan" and arg_str:
            text = arg_str
            mode = "plan"

    if mode == "nocturnal" and not is_free_chat and ws:
        ok_n, msg_n = NOCTURNAL_SWARM.start(wname, text, chat_session_id=session_id)
        append_message(session_id, "system", msg_n, "modo nocturno")
        return {"ok": ok_n, "session_id": session_id, "async": True}

    if _CHAT_STATE["busy"]:
        return {"ok": False, "error": "Ya hay una consulta en ejecucion. Espera o pulsa Detener."}

    if is_free_chat:
        stage = "FREE_CHAT"
        prompt_body = f"Responde de forma directa, clara y util:\n\n{text}"
        rec = router.recommend_model_for_context(stack="generic", stage="CHAT", task_text=text)
    else:
        stage = "PATCH" if mode == "turbo" else ("PLAN" if mode == "plan" else "CHAT")
        prompt_body = _extract_mentions(wpath, text)
        if mode == "plan":
            prompt_body = (
                "Divide el siguiente objetivo en subtareas tecnicas concretas, ordenadas y accionables "
                "para este proyecto sin reescribir archivos:\n\n" + prompt_body
            )
        rec = router.recommend_model_for_context(stack=stack, stage=stage, task_text=text)

    chosen_model = str(rec["model_id"])

    _CHAT_STATE["busy"] = True
    _CHAT_STATE["session_id"] = session_id
    _CHAT_STATE["model"] = chosen_model
    _CHAT_STATE["started_at"] = time.time()
    _CHAT_STATE["status_text"] = f"{chosen_model} ({'Chat Libre' if is_free_chat else stage})"

    if ws and not is_free_chat:
        mem.emit_event(wname, stage, f"Myrmex Studio ({stage}): {text[:80]}")

    def _worker() -> None:
        try:
            if mode == "turbo" and not is_free_chat and ws:
                _run_hook_live(wpath, "pre_patch")
            ok_d, agent_used, out_txt = router.dispatch(
                prompt_text=prompt_body,
                workdir=wpath,
                tier="tier2",
                timeout_sec=360,
                stack="generic" if is_free_chat else stack,
                stage=stage,
                task_text=text,
            )
            mode_lbl = "chat libre · min-tok" if is_free_chat else agent_used
            tag = f"{chosen_model} ({mode_lbl})" if ok_d else f"error ({agent_used})"
            append_message(session_id, "assistant", out_txt or "(Sin respuesta)", tag)
            if ok_d and mode == "turbo" and not is_free_chat and ws:
                ok_post, post_msg = _run_hook_live(wpath, "post_patch")
                append_message(session_id, "system", f"Post-patch hook: {post_msg}", "0 tokens")
                mem.emit_event(wname, "PASS" if ok_post else "GATE", post_msg[:180])
            elif ws and not is_free_chat:
                mem.emit_event(wname, "PASS" if ok_d else "ERROR", f"Respuesta recibida de {agent_used}.")
        except Exception as exc:
            append_message(session_id, "assistant", f"Error ejecutando consulta: {exc}", "error")
        finally:
            _CHAT_STATE["busy"] = False
            _CHAT_STATE["status_text"] = ""

    threading.Thread(target=_worker, daemon=True).start()
    return {"ok": True, "session_id": session_id, "async": True, "model": chosen_model}


def _run_local_skill_to_chat(cmd: str, arg_str: str, mem: AgentMemory, ws: dict, session_id: int) -> None:
    wname = ws["name"]
    wpath = ws["path"]

    def _bg() -> None:
        ok = False
        msg = ""
        try:
            if cmd == "/verify":
                from myrmex.skills.verify_engine import run_verify
                ok, msg = run_verify(wpath, arg_str)
            elif cmd == "/delta":
                from myrmex.core.delta_ast import run_delta_cmd
                ok, msg = run_delta_cmd(wpath, arg_str)
            elif cmd == "/search":
                from myrmex.skills.search_engine import run_search
                ok, msg = run_search(wpath, arg_str)
            elif cmd == "/web":
                from myrmex.skills.search_engine import run_web_fetch
                ok, msg = run_web_fetch(wpath, arg_str)
            elif cmd == "/rules":
                from myrmex.core.rules_engine import run_rules_cmd
                ok, msg = run_rules_cmd(wpath, arg_str)
            elif cmd == "/hooks":
                from myrmex.core.hooks_engine import run_hooks_cmd
                ok, msg = run_hooks_cmd(wpath, arg_str)
            elif cmd == "/mcp":
                from myrmex.core.mcp_bridge import run_mcp_cmd
                ok, msg = run_mcp_cmd(wpath, arg_str)
            elif cmd == "/research":
                from myrmex.skills.research_engine import run_research
                ok, msg = run_research(wpath, arg_str)
            elif cmd == "/office":
                from myrmex.skills.office_engine import run_office
                ok, msg = run_office(wpath, arg_str)
            elif cmd == "/3d":
                from myrmex.skills.model3d_engine import run_3d
                ok, msg = run_3d(wpath, arg_str)
            elif cmd == "/audio":
                from myrmex.skills.audio_engine import run_audio
                ok, msg = run_audio(wpath, arg_str)
            elif cmd == "/media":
                from myrmex.skills.media_engine import run_media
                ok, msg = run_media(wpath, arg_str)
            elif cmd == "/re":
                from myrmex.skills.re_engine import run_re
                ok, msg = run_re(wpath, arg_str)
            elif cmd == "/science":
                from myrmex.skills.science_engine import run_science
                ok, msg = run_science(wpath, arg_str)
            elif cmd == "/reflect":
                from myrmex.skills.reflexion_engine import run_reflexion
                ok, msg = run_reflexion(wpath, wname, arg_str, mem)
            elif cmd == "/icons":
                from myrmex.skills.asset_svg_engine import run_icons
                ok, msg = run_icons(wpath, arg_str)
            elif cmd == "/audit":
                from myrmex.skills.perf_auditor import run_perf_audit
                ok, msg = run_perf_audit(wpath, arg_str)
            elif cmd == "/qa":
                from myrmex.skills.visual_qa import run_visual_qa
                ok, msg = run_visual_qa(wpath, arg_str)
            elif cmd == "/canary":
                from myrmex.core.canary_guard import run_canary_boot_test
                ok, msg = run_canary_boot_test(auto_rollback=False)
            elif cmd == "/release":
                from myrmex.skills.release_engine import build_release_bundle
                bump = arg_str.strip().lower() if arg_str.strip().lower() in {"major", "minor", "patch"} else "patch"
                ok, msg = build_release_bundle(bump=bump)
            elif cmd == "/elo":
                from myrmex.core.playbook import list_elo_ranking
                rows = list_elo_ranking()
                if not rows:
                    ok, msg = True, "Ranking Elo (0 tok): aun sin partidas registradas. Se actualizara automaticamente tras cada tarea."
                else:
                    lines = [f"- {r['model_id']} ({r['stack']}): Elo {r['elo']} | {r['wins']}W/{r['losses']}L | ~{r['avg_sec']}s" for r in rows[:10]]
                    ok, msg = True, "Ranking Elo Local de Modelos (0 tok):\n" + "\n".join(lines)
            elif cmd == "/playbook":
                from myrmex.core.playbook import list_playbook_lessons
                rows = list_playbook_lessons()
                if not rows:
                    ok, msg = True, "Playbook de Feromonas (0 tok): vacio aun. Aprende automaticamente de cada error resuelto."
                else:
                    lines = [f"- [{r['stack']}] ({r['hits']}x) {r['root_cause']} -> {r['fix_rule']}" for r in rows[:10]]
                    ok, msg = True, "Playbook de Feromonas (0 tok):\n" + "\n".join(lines)
            else:
                dispatch_skill_command(cmd, arg_str, mem, ws, session_id)
                ok, msg = True, f"Comando {cmd} despachado."
        except Exception as exc:
            ok, msg = False, f"Error en {cmd}: {exc}"

        mem.emit_event(wname, "PASS" if ok else "ERROR", msg[:180])
        append_message(session_id, "assistant", msg, f"{cmd} · 0 tokens")

    threading.Thread(target=_bg, daemon=True).start()


def handle_desktop_settings(payload: dict) -> dict:
    mem = AgentMemory()
    router = AgentRouter(mem)
    action = str(payload.get("action") or "").strip().lower()
    workspaces = mem.list_workspaces()
    active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
    ws = mem.get_workspace(active_name) if active_name else None
    wpath = ws["path"] if ws else ""

    if action == "switch_profile":
        ok_p, msg_p = set_active_profile(str(payload.get("profile_id", "default")))
        if ok_p:
            _GIT_CACHE.clear()
        return {"ok": ok_p, "message": msg_p, "active_profile": get_active_profile(), "profiles": list_profiles()}
    if action == "create_profile":
        ok_c, msg_c, new_pid = create_profile(str(payload.get("name", "")), str(payload.get("role", "Agente Independiente")))
        if ok_c and payload.get("activate", True):
            set_active_profile(new_pid)
        return {"ok": ok_c, "message": msg_c, "profile_id": new_pid, "active_profile": get_active_profile(), "profiles": list_profiles()}
    if action == "delete_profile":
        ok_d, msg_d = delete_profile(str(payload.get("profile_id", "")))
        return {"ok": ok_d, "message": msg_d, "active_profile": get_active_profile(), "profiles": list_profiles()}
    if action == "set_key":
        ok, msg = set_api_key(str(payload.get("provider", "")), str(payload.get("value", "")))
        if ok:
            mem.clear_all_cooldowns()
        return {"ok": ok, "message": msg}
    if action == "del_key":
        ok, msg = delete_api_key(str(payload.get("provider", "")))
        return {"ok": ok, "message": msg}
    if action == "set_model":
        target = str(payload.get("model", "auto")).strip().lower()
        if target == "auto":
            mem.set_setting("routing_mode", "auto")
            mem.set_setting("auto_route_reason", "Enrutamiento automatico inteligente")
            return {"ok": True, "message": "Modo Auto activado."}
        ok = router.set_active_model(target)
        return {"ok": ok, "message": f"Modelo {target} activado." if ok else "Modelo invalido."}
    if action == "set_plan":
        ok, msg = set_plan_tier(str(payload.get("tier", "free")), mem)
        return {"ok": ok, "message": msg}
    if action == "set_theme":
        th = str(payload.get("theme", "formicarium")).strip().lower()
        if th in {"formicarium", "obsidian", "unova", "biolume"}:
            mem.set_setting("ui_theme", th)
            return {"ok": True, "message": f"Tema cambiado a {th}."}
        return {"ok": False, "message": "Tema invalido."}
    if action == "set_mobile_pin":
        pin = str(payload.get("pin", "")).strip()
        mem.set_setting("mobile_pin", pin[:6])
        return {"ok": True, "message": "PIN movil actualizado." if pin else "PIN movil desactivado (acceso directo en Wi-Fi local)."}
    if action == "link_cli":
        ok, msg = link_cli_provider(str(payload.get("provider", "")), mem)
        return {"ok": ok, "message": msg}
    if action == "unlink_cli":
        ok, msg = unlink_cli_provider(str(payload.get("provider", "")), mem)
        return {"ok": ok, "message": msg}
    if action == "cli_login":
        ok, msg = trigger_cli_login(str(payload.get("provider", "")), mem)
        return {"ok": ok, "message": msg}
    if action == "test_provider":
        ok, msg = test_provider_connection(str(payload.get("provider", "")), mem)
        return {"ok": ok, "message": msg}
    if action == "toggle_provider":
        prov = str(payload.get("provider", "")).strip().lower()
        if prov not in ALL_PROVIDERS:
            return {"ok": False, "message": "Proveedor invalido."}
        raw = mem.get_setting("disabled_providers", "codex")
        cur = {x.strip().lower() for x in raw.split(",") if x.strip()}
        if prov in cur:
            cur.discard(prov)
            state_msg = f"{prov} habilitado."
        else:
            cur.add(prov)
            state_msg = f"{prov} deshabilitado."
        mem.set_setting("disabled_providers", ",".join(sorted(cur)))
        return {"ok": True, "message": state_msg}
    if action == "add_rule" and wpath:
        ok, msg = add_project_rule(wpath, str(payload.get("rule", "")))
        return {"ok": ok, "message": msg}
    if action == "scan_secrets" and wpath:
        ok, msg = scan_secrets(wpath)
        return {"ok": ok, "message": msg}
    if action == "hooks_init" and wpath:
        ok, msg = init_hooks_config(wpath)
        return {"ok": ok, "message": msg}
    if action == "hooks_run" and wpath:
        ok, msg = execute_hook(wpath, str(payload.get("phase", "pre_patch")))
        return {"ok": ok, "message": msg}
    if action == "hooks_rollback" and wpath:
        ok, msg = rollback_last_snapshot(wpath)
        return {"ok": ok, "message": msg}
    if action == "mcp_add" and wpath:
        from myrmex.core.mcp_bridge import run_mcp_cmd
        name = str(payload.get("name", "")).strip()
        cmd = str(payload.get("command", "")).strip()
        ok, msg = run_mcp_cmd(wpath, f"add {name} {cmd}")
        return {"ok": ok, "message": msg}
    if action == "set_update_channel":
        ok_ch, msg_ch = set_update_channel(str(payload.get("channel", "stable")), mem)
        return {"ok": ok_ch, "message": msg_ch}
    if action == "delete_workspace":
        target_ws = str(payload.get("workspace", "")).strip()
        if not target_ws or target_ws == "myrmex-self":
            return {"ok": False, "message": "Proyecto invalido o protegido (myrmex-self)."}
        _con = sqlite3.connect(str(Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()), timeout=10)
        try:
            _tbls = {r[0] for r in _con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            for _tname in ("tasks", "events", "waves", "gate_findings", "semantic_notes"):
                if _tname in _tbls:
                    _cols = {r[1] for r in _con.execute(f"PRAGMA table_info({_tname})").fetchall()}
                    if "workspace" in _cols:
                        _con.execute(f"DELETE FROM {_tname} WHERE workspace=?", (target_ws,))
            if "desktop_sessions" in _tbls:
                if "desktop_messages" in _tbls:
                    _con.execute("DELETE FROM desktop_messages WHERE session_id IN (SELECT id FROM desktop_sessions WHERE workspace=?)", (target_ws,))
                _con.execute("DELETE FROM desktop_sessions WHERE workspace=?", (target_ws,))
            if "workspaces" in _tbls:
                _con.execute("DELETE FROM workspaces WHERE name=?", (target_ws,))
            _con.execute("DELETE FROM settings WHERE key=?", (f"active_session_{target_ws}",))
            _rem = _con.execute("SELECT name FROM workspaces ORDER BY name LIMIT 1").fetchone()
            if mem.get_setting("active_workspace", "") == target_ws:
                next_ws = _rem[0] if _rem else ""
                _con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('active_workspace', ?)", (next_ws,))
            _con.commit()
        finally:
            _con.close()
        return {"ok": True, "message": f"Proyecto '{target_ws}' eliminado de Myrmex (tus archivos en disco siguen intactos)."}
    if action == "run_terminal":
        ws_t = mem.get_workspace(mem.get_setting("active_workspace", ""))
        wd_t = ws_t["path"] if ws_t else str(APP_ROOT)
        res_t = run_workspace_command(wd_t, str(payload.get("command", "")))
        return {"ok": res_t["ok"], "message": res_t["output"], "terminal": res_t}
    if action == "mcp_add":
        raw_args = str(payload.get("args", "")).split()
        ok_a, msg_a = add_mcp_server(str(payload.get("name", "")), str(payload.get("command", "")), raw_args, str(payload.get("description", "")))
        return {"ok": ok_a, "message": msg_a}
    if action == "mcp_probe":
        ok_p, msg_p = probe_mcp_server(str(payload.get("name", "")))
        return {"ok": ok_p, "message": msg_p}
    if action == "toggle_curiosity":
        cur_on = mem.get_setting("curiosity_auto", "off") == "on"
        nxt = "off" if cur_on else "on"
        mem.set_setting("curiosity_auto", nxt)
        return {"ok": True, "message": f"Bucle de Curiosidad Autonoma: {nxt.upper()}."}
    if action == "run_curiosity_scan":
        ws_c = mem.get_workspace(mem.get_setting("active_workspace", ""))
        wd_c = ws_c["path"] if ws_c else str(APP_ROOT)
        _, msg_c = run_curiosity_scan(wd_c)
        return {"ok": True, "message": msg_c}
    if action == "remember_note":
        ws_n = mem.get_setting("active_workspace", "global")
        ok_n, msg_n = remember_note(ws_n, str(payload.get("topic", "nota")), str(payload.get("content", "")))
        return {"ok": ok_n, "message": msg_n}
    if action == "calibrate_prompts":
        ok_cal, msg_cal = calibrate_prompts_from_elo(mem, force=True)
        return {"ok": ok_cal, "message": msg_cal}
    if action == "canary_check":
        ok_c, msg_c = run_canary_boot_test(auto_rollback=False)
        return {"ok": ok_c, "message": msg_c}
    if action == "approve_merge":
        ok_m, msg_m = approve_and_merge_evolution()
        return {"ok": ok_m, "message": msg_m}
    if action == "discard_evolution":
        ok_d, msg_d = discard_evolution()
        return {"ok": ok_d, "message": msg_d}
    if action == "build_release":
        ok_b, msg_b = build_release_bundle(str(payload.get("bump", "patch")), str(payload.get("channel", "stable")))
        return {"ok": ok_b, "message": msg_b}
    if action == "run_visual_qa":
        ws_q = mem.get_workspace(mem.get_setting("active_workspace", ""))
        wd_q = ws_q["path"] if ws_q else str(APP_ROOT)
        ok_q, msg_q = run_visual_qa(wd_q, str(payload.get("url", "")))
        return {"ok": ok_q, "message": msg_q}
    if action == "set_update_repo":
        ok_r, msg_r = set_update_repo(str(payload.get("repo", "")), mem)
        return {"ok": ok_r, "message": msg_r}
    if action == "check_update":
        u_info = check_for_updates(force=True)
        msg_u = f"Nueva version v{u_info['latest_version']} disponible!" if u_info.get("update_available") else f"Al dia (v{u_info['current_version']})."
        if u_info.get("error"):
            msg_u = str(u_info["error"])
        return {"ok": True, "message": msg_u, "update_info": u_info}
    if action == "apply_update":
        ok_u, msg_u = apply_auto_update()
        return {"ok": ok_u, "message": msg_u}
    if action == "stop_chat":
        INTERRUPT_FLAG.parent.mkdir(parents=True, exist_ok=True)
        INTERRUPT_FLAG.write_text("STOP", encoding="utf-8")
        _CHAT_STATE["busy"] = False
        return {"ok": True, "message": "Senal de detencion enviada."}
    return {"ok": False, "message": "Accion de ajustes no reconocida."}


def handle_nocturnal_api(payload: dict) -> dict:
    mem = AgentMemory()
    if "pin" in payload and not _check_pin(payload, mem):
        return {"ok": False, "error": "PIN movil incorrecto."}
    act = str(payload.get("action") or "status").strip().lower()
    workspaces = mem.list_workspaces()
    active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
    if act == "start":
        ws_target = str(payload.get("workspace") or active_name)
        obj = str(payload.get("objective") or "")
        ok, msg = NOCTURNAL_SWARM.start(ws_target, obj)
        return {"ok": ok, "message": msg, "nocturnal": NOCTURNAL_SWARM.status()}
    if act == "stop":
        ok, msg = NOCTURNAL_SWARM.stop()
        return {"ok": ok, "message": msg, "nocturnal": NOCTURNAL_SWARM.status()}
    if act == "schedule":
        en = bool(payload.get("enabled", False))
        sh = int(payload.get("start_hour", 22))
        eh = int(payload.get("end_hour", 7))
        msg = NOCTURNAL_SWARM.configure_schedule(en, sh, eh)
        return {"ok": True, "message": msg, "nocturnal": NOCTURNAL_SWARM.status()}
    return {"ok": True, "nocturnal": NOCTURNAL_SWARM.status()}


def build_mobile_state(pin_given: str) -> dict:
    mem = AgentMemory()
    required_pin = mem.get_setting("mobile_pin", "").strip()
    if required_pin and pin_given.strip() != required_pin:
        return {"locked": True}
    router = AgentRouter(mem)
    workspaces = mem.list_workspaces()
    active_name = mem.get_setting("active_workspace", workspaces[0]["name"] if workspaces else "")
    ws = mem.get_workspace(active_name) if active_name else (workspaces[0] if workspaces else None)
    wname = ws["name"] if ws else "sin-proyecto"
    stack = ws.get("stack", "generic") if ws else "generic"
    counts = mem.count_tasks(wname) if ws else {"pending": 0, "in_progress": 0, "done": 0}
    last_ev = mem.last_event(wname) if ws else None
    rec = router.recommend_model_for_context(stack=stack, stage=last_ev["kind"] if last_ev else "IDLE", task_text="")
    return {
        "locked": False,
        "workspace": wname,
        "stack": stack,
        "stage": last_ev["kind"] if last_ev else "EN GUARDIA",
        "active_model": str(rec["model_id"]),
        "route_reason": str(rec["reason"]),
        "tokens_saved": mem.total_tokens_saved(wname) if ws else 0,
        "pending_count": counts["pending"] + counts["in_progress"],
        "done_count": counts["done"],
        "nocturnal": NOCTURNAL_SWARM.status(),
        "events": mem.recent_events(wname, limit=10) if ws else [],
    }
