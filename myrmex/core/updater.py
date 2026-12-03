from __future__ import annotations

import io
import json
import os
import py_compile
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core.memory import AgentMemory
from myrmex.core.paths import APP_ROOT, get_runtime_dir

ROOT = APP_ROOT
VERSION_FILE = ROOT / "VERSION.json"
HTTPS = "https:" + chr(47) * 2
HTTP = "http:" + chr(47) * 2
NO_WIN = 0x08000000 if os.name == "nt" else 0
PROTECTED_PATHS = {
    "core/memory.db",
    "core/memory.db-wal",
    "core/memory.db-shm",
    "runtime/secrets.json",
    "runtime/mcp_servers.json",
    ".env",
}

_UPDATE_CACHE: dict[str, object] = {
    "checked": False,
    "checked_at": "",
    "current_version": "0.9.0-beta.1",
    "latest_version": "0.9.0-beta.1",
    "channel": "beta",
    "update_available": False,
    "repo": "WingDingsPapu/myrmex-studio",
    "release_notes": "",
    "download_url": "",
    "error": "",
}


def _parse_semver(v: str) -> tuple[int, int, int, int]:
    clean = (v or "0.0.0").strip().lstrip("vV")
    is_pre = 0 if ("-" in clean) else 1
    core_part = clean.split("-", 1)[0]
    parts = core_part.split(".")
    nums: list[int] = []
    for i in range(3):
        try:
            nums.append(int("".join(ch for ch in parts[i] if ch.isdigit()) or "0"))
        except Exception:
            nums.append(0)
    return (nums[0], nums[1], nums[2], is_pre)


def get_local_version_info() -> dict:
    if VERSION_FILE.exists():
        try:
            data = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"version": "0.9.0-beta.1", "codename": "Myrmex Studio Public Beta", "channel": "beta", "repo": "WingDingsPapu/myrmex-studio"}


def get_update_channel(mem: AgentMemory | None = None) -> str:
    m = mem or AgentMemory()
    default_ch = str(get_local_version_info().get("channel") or "beta").strip().lower()
    ch = m.get_setting("update_channel", default_ch).strip().lower()
    return ch if ch in {"stable", "beta"} else "beta"


def set_update_channel(channel: str, mem: AgentMemory | None = None) -> tuple[bool, str]:
    clean = (channel or "stable").strip().lower()
    if clean not in {"stable", "beta"}:
        return False, "Canal invalido. Usa 'stable' o 'beta'."
    m = mem or AgentMemory()
    m.set_setting("update_channel", clean)
    _UPDATE_CACHE["channel"] = clean
    _UPDATE_CACHE["checked"] = False
    return True, f"Canal de actualizaciones cambiado a '{clean.upper()}'."


def get_update_repo(mem: AgentMemory | None = None) -> str:
    m = mem or AgentMemory()
    saved = m.get_setting("update_repo", "").strip()
    if saved:
        return saved
    info = get_local_version_info()
    return str(info.get("repo") or "").strip()


def set_update_repo(repo_input: str, mem: AgentMemory | None = None) -> tuple[bool, str]:
    clean = (repo_input or "").strip()
    clean = clean.replace(f"{HTTPS}github.com/", "").replace(f"{HTTP}github.com/", "")
    clean = clean.rstrip("/")
    if clean.endswith(".git"):
        clean = clean[:-4]
    if clean and "/" not in clean:
        return False, "Formato esperado: usuario/repositorio (ej: WingDingsPapu/myrmex-studio)."
    m = mem or AgentMemory()
    m.set_setting("update_repo", clean)
    info = get_local_version_info()
    info["repo"] = clean
    VERSION_FILE.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    _UPDATE_CACHE["repo"] = clean
    _UPDATE_CACHE["checked"] = False
    return True, f"Repositorio de actualizaciones configurado: {clean or '(desactivado)'}."


def check_for_updates(force: bool = False) -> dict:
    info = get_local_version_info()
    cur_v = str(info.get("version") or "0.9.0-beta.1")
    repo = get_update_repo()
    channel = get_update_channel()
    _UPDATE_CACHE["current_version"] = cur_v
    _UPDATE_CACHE["repo"] = repo
    _UPDATE_CACHE["channel"] = channel

    if not repo:
        _UPDATE_CACHE.update(
            {
                "checked": True,
                "latest_version": cur_v,
                "update_available": False,
                "release_notes": "Configura tu repositorio GitHub en Ajustes para recibir actualizaciones automaticas.",
                "download_url": "",
                "error": "",
            }
        )
        return dict(_UPDATE_CACHE)

    if _UPDATE_CACHE.get("checked") and not force:
        return dict(_UPDATE_CACHE)

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    api_url = f"{HTTPS}api.github.com/repos/{repo}/releases" if channel == "beta" else f"{HTTPS}api.github.com/repos/{repo}/releases/latest"
    raw_ver_url = f"{HTTPS}raw.githubusercontent.com/{repo}/main/VERSION.json"
    headers = {"User-Agent": "MyrmexStudio-Updater/0.9", "Accept": "application/vnd.github+json"}

    latest_v = cur_v
    notes = ""
    dl_url = ""
    err_msg = ""

    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw_obj = json.loads(resp.read().decode("utf-8", errors="ignore"))
            rel = raw_obj[0] if isinstance(raw_obj, list) and raw_obj else (raw_obj if isinstance(raw_obj, dict) else {})
            if rel:
                latest_v = str(rel.get("tag_name") or rel.get("name") or cur_v).lstrip("vV")
                notes = str(rel.get("body") or f"Nueva version ({channel}) disponible en GitHub Releases.")[:500]
                assets = rel.get("assets") or []
                zip_asset = next((a.get("browser_download_url") for a in assets if str(a.get("name", "")).endswith(".zip")), "")
                dl_url = str(zip_asset or rel.get("zipball_url") or "")
    except Exception:
        try:
            req2 = urllib.request.Request(raw_ver_url, headers={"User-Agent": "MyrmexStudio-Updater/0.9"})
            with urllib.request.urlopen(req2, timeout=8) as resp2:
                vdata = json.loads(resp2.read().decode("utf-8", errors="ignore"))
                latest_v = str(vdata.get("version") or cur_v).lstrip("vV")
                cl = vdata.get("changelog") or []
                notes = " | ".join(str(x) for x in cl[:4]) if isinstance(cl, list) else str(cl)
                dl_url = f"{HTTPS}github.com/{repo}/archive/refs/heads/main.zip"
        except Exception as exc2:
            err_msg = f"No se pudo consultar {repo}: {exc2}"

    is_newer = _parse_semver(latest_v) > _parse_semver(cur_v)
    _UPDATE_CACHE.update(
        {
            "checked": True,
            "checked_at": now_str,
            "current_version": cur_v,
            "latest_version": latest_v,
            "channel": channel,
            "update_available": is_newer,
            "release_notes": notes,
            "download_url": dl_url,
            "error": err_msg,
        }
    )
    return dict(_UPDATE_CACHE)


def _schedule_silent_restart() -> None:
    def _do_restart() -> None:
        time.sleep(1.2)
        exe = Path(sys.executable)
        pyw = exe.with_name("pythonw.exe")
        runner = str(pyw) if pyw.exists() else str(exe)
        subprocess.Popen([runner, "-m", "myrmex.ui.anthill_web"], cwd=str(ROOT), creationflags=NO_WIN, close_fds=True)
        os._exit(0)

    threading.Thread(target=_do_restart, daemon=True).start()


def apply_auto_update() -> tuple[bool, str]:
    status = check_for_updates(force=True)
    if not status.get("update_available"):
        return False, f"Ya tienes la ultima version instalada (v{status.get('current_version')})."

    dl_url = str(status.get("download_url") or "")
    if not dl_url:
        return False, "No se encontro un enlace de descarga valido en el repositorio."

    try:
        req = urllib.request.Request(dl_url, headers={"User-Agent": "MyrmexStudio-Updater/0.9"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            zip_bytes = resp.read()
    except Exception as exc:
        return False, f"Error descargando actualizacion: {exc}"

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_dir = get_runtime_dir() / "backups" / f"pre_update_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    src_pkg = ROOT / "myrmex"
    if src_pkg.exists():
        shutil.copytree(src_pkg, backup_dir / "myrmex", ignore=shutil.ignore_patterns("*.db*", "__pycache__"), dirs_exist_ok=True)

    allowed_roots = {"VERSION.json", "launch.bat", "install.bat", "README.md", "requirements.txt", "pyproject.toml", "LICENSE"}
    updated_count = 0
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = zf.namelist()
            prefix = ""
            if names and all("/" in n for n in names):
                first_seg = names[0].split("/", 1)[0] + "/"
                if all(n.startswith(first_seg) for n in names):
                    prefix = first_seg

            for member in names:
                if member.endswith("/"):
                    continue
                rel = member[len(prefix):] if prefix and member.startswith(prefix) else member
                rel_norm = rel.replace("\\", "/").lstrip("/")
                if not rel_norm or ".." in Path(rel_norm).parts or rel_norm in PROTECTED_PATHS or rel_norm.startswith("runtime/"):
                    continue
                if not (rel_norm.startswith(("myrmex/", "scripts/")) or rel_norm in allowed_roots):
                    continue
                dest = (ROOT / rel_norm).resolve()
                if not dest.is_relative_to(ROOT.resolve()):
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(member))
                if dest.suffix.lower() == ".py":
                    py_compile.compile(str(dest), doraise=True)
                updated_count += 1
    except Exception as exc:
        return False, f"Error aplicando actualizacion (respaldo intacto en {backup_dir}): {exc}"

    new_v = str(status.get("latest_version"))
    _UPDATE_CACHE["current_version"] = new_v
    _UPDATE_CACHE["update_available"] = False
    _schedule_silent_restart()
    return True, f"Actualizado a v{new_v} ({updated_count} archivos, perfiles y claves preservados). Reiniciando..."
