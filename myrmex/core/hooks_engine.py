from __future__ import annotations

import importlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core import rules_engine
from myrmex.skills.verify_engine import run_verify

DEFAULT_HOOKS = {
    "pre_patch": {
        "enabled": True,
        "git_snapshot": True,
    },
    "post_patch": {
        "enabled": True,
        "secret_scan": True,
        "run_verify": True,
    },
}


def _hooks_file(workspace_path: str) -> Path:
    return Path(workspace_path) / ".myrmex" / "hooks.json"


def load_hooks_config(workspace_path: str) -> dict:
    hf = _hooks_file(workspace_path)
    if hf.exists():
        try:
            data = json.loads(hf.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_HOOKS))


def init_hooks_config(workspace_path: str) -> tuple[bool, str]:
    hf = _hooks_file(workspace_path)
    hf.parent.mkdir(parents=True, exist_ok=True)
    hf.write_text(json.dumps(DEFAULT_HOOKS, indent=2), encoding="utf-8")
    return True, "Hooks inicializados en .myrmex/hooks.json (0 tokens)."


def create_safety_snapshot(workspace_path: str) -> tuple[bool, str]:
    root = Path(workspace_path)
    snap_dir = root / ".agent_cache" / "snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    if not (root / ".git").exists():
        return True, "Workspace sin Git: snapshot omitido (sin errores)."

    res = subprocess.run(["git", "stash", "create", f"myrmex_snap_{ts}"], cwd=str(root), capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
    stash_hash = (res.stdout or "").strip()
    if not stash_hash:
        head_res = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(root), capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
        head_hash = (head_res.stdout or "").strip() or "HEAD"
        return True, f"Arbol limpio en {head_hash}; no se requirio snapshot extra."

    log_file = snap_dir / "snapshots.json"
    entries: list[dict] = []
    if log_file.exists():
        try:
            parsed = json.loads(log_file.read_text(encoding="utf-8"))
            if isinstance(parsed, list):
                entries = parsed
        except Exception:
            entries = []
    entries.append({"ts": ts, "hash": stash_hash})
    log_file.write_text(json.dumps(entries[-20:], indent=2), encoding="utf-8")
    return True, f"Snapshot pre-parche guardado: {stash_hash[:10]} (recuperable con /hooks rollback)."


def rollback_last_snapshot(workspace_path: str) -> tuple[bool, str]:
    root = Path(workspace_path)
    log_file = root / ".agent_cache" / "snapshots" / "snapshots.json"
    if not log_file.exists():
        return False, "No existen snapshots registrados en .agent_cache/snapshots/."
    try:
        entries = json.loads(log_file.read_text(encoding="utf-8"))
        if not entries:
            return False, "Lista de snapshots vacia."
        last = entries[-1]
        h = str(last["hash"])
    except Exception as exc:
        return False, f"Error leyendo snapshots: {exc}"

    res = subprocess.run(["git", "stash", "apply", h], cwd=str(root), capture_output=True, text=True, creationflags=(0x08000000 if os.name == 'nt' else 0))
    if res.returncode == 0:
        return True, f"Snapshot {h[:10]} ({last.get('ts', '')}) reaplicado con exito."
    return False, f"No se pudo reaplicar {h[:10]}: {(res.stderr or res.stdout or '')[:180]}"


def execute_hook(workspace_path: str, phase: str) -> tuple[bool, str]:
    cfg = load_hooks_config(workspace_path)
    p = phase.strip().lower()
    if p == "pre_patch":
        sec = cfg.get("pre_patch") or {}
        if not sec.get("enabled", True):
            return True, "Hook pre_patch desactivado."
        if sec.get("git_snapshot", True):
            return create_safety_snapshot(workspace_path)
        return True, "Hook pre_patch ejecutado."

    if p == "post_patch":
        sec = cfg.get("post_patch") or {}
        if not sec.get("enabled", True):
            return True, "Hook post_patch desactivado."
        notes: list[str] = []
        all_ok = True
        if sec.get("secret_scan", True):
            try:
                importlib.reload(rules_engine)
            except Exception:
                pass
            ok_s, msg_s = rules_engine.scan_secrets(workspace_path)
            all_ok = all_ok and ok_s
            notes.append(msg_s)
        if sec.get("run_verify", True):
            ok_v, msg_v = run_verify(workspace_path, "auto")
            all_ok = all_ok and ok_v
            notes.append(msg_v)
        return all_ok, " || ".join(notes) or "Hook post_patch OK."

    return False, "Fase desconocida. Usa: pre_patch o post_patch."


def run_hooks_cmd(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed or trimmed.lower() == "status":
        cfg = load_hooks_config(workspace_path)
        pre_on = (cfg.get("pre_patch") or {}).get("enabled", True)
        post_on = (cfg.get("post_patch") or {}).get("enabled", True)
        exists = _hooks_file(workspace_path).exists()
        return True, f"Hooks ({'custom' if exists else 'default'}): pre_patch={'ON' if pre_on else 'OFF'}, post_patch={'ON' if post_on else 'OFF'} | Uso: /hooks init|run pre_patch|run post_patch|rollback"
    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if sub == "init":
        return init_hooks_config(workspace_path)
    if sub == "rollback":
        return rollback_last_snapshot(workspace_path)
    if sub == "run" and rest:
        return execute_hook(workspace_path, rest)
    return False, "Uso: /hooks status | /hooks init | /hooks run <pre_patch|post_patch> | /hooks rollback"
