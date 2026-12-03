from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent.parent
PKG_ROOT = Path(__file__).resolve().parent.parent


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_app_root() -> Path:
    return APP_ROOT


def get_myrmex_home() -> Path:
    override = os.environ.get("MYRMEX_HOME", "").strip()
    if override:
        p = Path(override).expanduser().resolve()
    elif os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        p = Path(base) / "MyrmexStudio"
    else:
        p = Path.home() / ".myrmex-studio"
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_runtime_dir() -> Path:
    d = get_myrmex_home() / "runtime"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _global_config_path() -> Path:
    return get_myrmex_home() / "global_config.json"


def load_global_config() -> dict:
    p = _global_config_path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"active_profile": "default", "created_at": _utc_now()}


def save_global_config(cfg: dict) -> None:
    p = _global_config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def sanitize_profile_id(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", (name or "").strip().lower()).strip("-_")
    return clean[:36] or "default"


def get_profiles_root() -> Path:
    d = get_myrmex_home() / "profiles"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_active_profile() -> str:
    env_p = os.environ.get("MYRMEX_PROFILE", "").strip()
    if env_p:
        return sanitize_profile_id(env_p)
    cfg = load_global_config()
    pid = sanitize_profile_id(str(cfg.get("active_profile") or "default"))
    ensure_profile_dir(pid)
    return pid


def ensure_profile_dir(profile_id: str | None = None, display_name: str = "", role: str = "") -> Path:
    pid = sanitize_profile_id(profile_id or "default")
    pdir = get_profiles_root() / pid
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "cli_home").mkdir(parents=True, exist_ok=True)
    meta_file = pdir / "profile.json"
    if not meta_file.exists():
        meta = {
            "id": pid,
            "name": (display_name or ("Principal" if pid == "default" else pid.replace("-", " ").title())).strip(),
            "role": (role or "Agente General").strip(),
            "created_at": _utc_now(),
        }
        meta_file.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return pdir


def get_profile_dir(profile_id: str | None = None) -> Path:
    pid = sanitize_profile_id(profile_id) if profile_id else get_active_profile()
    return ensure_profile_dir(pid)


def get_profile_db_path(profile_id: str | None = None) -> Path:
    return get_profile_dir(profile_id) / "memory.db"


def get_profile_secrets_path(profile_id: str | None = None) -> Path:
    return get_profile_dir(profile_id) / "secrets.enc"


def get_profile_mcp_path(profile_id: str | None = None) -> Path:
    return get_profile_dir(profile_id) / "mcp_servers.json"


def get_profile_cli_env(profile_id: str | None = None) -> dict[str, str]:
    pid = sanitize_profile_id(profile_id) if profile_id else get_active_profile()
    cli_home = get_profile_dir(pid) / "cli_home"
    cli_home.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["MYRMEX_PROFILE"] = pid
    env["MYRMEX_PROFILE_HOME"] = str(cli_home)
    env["XDG_CONFIG_HOME"] = str(cli_home / "config")
    return env


def set_active_profile(profile_id: str) -> tuple[bool, str]:
    pid = sanitize_profile_id(profile_id)
    if not (get_profiles_root() / pid).exists():
        return False, f"El perfil '{pid}' no existe."
    cfg = load_global_config()
    cfg["active_profile"] = pid
    cfg["updated_at"] = _utc_now()
    save_global_config(cfg)
    return True, f"Perfil activo cambiado a '{pid}'."


def create_profile(name: str, role: str = "Agente Independiente") -> tuple[bool, str, str]:
    pid = sanitize_profile_id(name)
    if not name or not name.strip():
        return False, "Ingresa un nombre valido para el perfil.", ""
    target = get_profiles_root() / pid
    if target.exists():
        return False, f"Ya existe un perfil con id '{pid}'.", pid
    ensure_profile_dir(pid, display_name=name.strip(), role=role.strip() or "Agente Independiente")
    return True, f"Perfil '{name.strip()}' ({pid}) creado con memoria y credenciales aisladas.", pid


def delete_profile(profile_id: str) -> tuple[bool, str]:
    pid = sanitize_profile_id(profile_id)
    if pid == "default":
        return False, "No se puede eliminar el perfil principal 'default'."
    target = get_profiles_root() / pid
    if not target.exists():
        return False, f"Perfil '{pid}' no encontrado."
    cfg = load_global_config()
    if cfg.get("active_profile") == pid:
        cfg["active_profile"] = "default"
        save_global_config(cfg)
    shutil.rmtree(target, ignore_errors=True)
    return True, f"Perfil '{pid}' eliminado junto con su memoria y credenciales."


def list_profiles() -> list[dict]:
    ensure_profile_dir("default")
    active = get_active_profile()
    out: list[dict] = []
    for pdir in sorted(get_profiles_root().iterdir()):
        if not pdir.is_dir():
            continue
        pid = pdir.name
        meta = {"id": pid, "name": pid.title(), "role": "Agente", "created_at": ""}
        mf = pdir / "profile.json"
        if mf.exists():
            try:
                loaded = json.loads(mf.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    meta.update(loaded)
            except Exception:
                pass
        sec_path = pdir / "secrets.enc"
        db_path = pdir / "memory.db"
        out.append(
            {
                "id": pid,
                "name": str(meta.get("name") or pid),
                "role": str(meta.get("role") or "Agente"),
                "created_at": str(meta.get("created_at") or ""),
                "active": pid == active,
                "has_secrets": sec_path.exists() and sec_path.stat().st_size > 4,
                "has_db": db_path.exists(),
                "profile_dir": str(pdir),
            }
        )
    return out
