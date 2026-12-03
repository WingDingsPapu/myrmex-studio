from __future__ import annotations

import json
import os
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core.canary_guard import run_canary_boot_test

from myrmex.core.paths import APP_ROOT, get_runtime_dir

ROOT = APP_ROOT
VERSION_FILE = ROOT / "VERSION.json"
NO_WIN = 0x08000000 if os.name == "nt" else 0


def _git_log_recent(limit: int = 8) -> list[str]:
    res = subprocess.run(
        ["git", "log", f"-n{limit}", "--pretty=format:%s"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        creationflags=NO_WIN,
    )
    if res.returncode != 0:
        return []
    return [ln.strip() for ln in (res.stdout or "").splitlines() if ln.strip()]


def build_release_bundle(bump: str = "patch", channel: str = "stable") -> tuple[bool, str]:
    ok_can, msg_can = run_canary_boot_test(auto_rollback=False)
    if not ok_can:
        return False, f"Release abortado: Canary Boot fallo.\n{msg_can}"

    info = {}
    if VERSION_FILE.exists():
        try:
            info = json.loads(VERSION_FILE.read_text(encoding="utf-8"))
        except Exception:
            info = {}

    cur_v = str(info.get("version") or "7.0.0").split("-", 1)[0]
    parts = [int(x) for x in (cur_v.split(".") + ["0", "0", "0"])[:3]]
    if bump == "major":
        parts = [parts[0] + 1, 0, 0]
    elif bump == "minor":
        parts = [parts[0], parts[1] + 1, 0]
    elif bump == "patch":
        parts = [parts[0], parts[1], parts[2] + 1]

    new_v = f"{parts[0]}.{parts[1]}.{parts[2]}"
    if channel == "beta":
        new_v += "-beta.1"

    commits = _git_log_recent(8)
    info.update(
        {
            "version": new_v,
            "channel": channel,
            "released_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "changelog": commits or info.get("changelog") or ["Mejoras generales de Myrmex Studio"],
        }
    )
    VERSION_FILE.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")

    rel_dir = get_runtime_dir() / "releases"
    rel_dir.mkdir(parents=True, exist_ok=True)
    zip_path = rel_dir / f"myrmex_studio_v{new_v}.zip"
    skip_dirs = {"__pycache__", ".git", "runtime", ".agent_cache"}

    added = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for folder in ("myrmex", "scripts"):
            d = ROOT / folder
            if not d.exists():
                continue
            for p in sorted(d.rglob("*")):
                if any(s in p.parts for s in skip_dirs) or not p.is_file():
                    continue
                if p.suffix.lower() in {".db", ".db-wal", ".db-shm", ".bak", ".pyc"}:
                    continue
                zf.write(p, p.relative_to(ROOT).as_posix())
                added += 1
        for top in ("VERSION.json", "launch.bat", "install.bat", "README.md", "requirements.txt", "pyproject.toml", "LICENSE"):
            tp = ROOT / top
            if tp.exists():
                zf.write(tp, top)
                added += 1

    return True, f"Release v{new_v} ({channel}) generado con Canary PASS ({added} archivos) -> {zip_path}"
