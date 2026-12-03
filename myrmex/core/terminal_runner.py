from __future__ import annotations

import os
import subprocess
from pathlib import Path

from myrmex.core.paths import APP_ROOT

NO_WIN = 0x08000000 if os.name == "nt" else 0
BLOCKED_FRAGMENTS = (
    "format c:",
    "format d:",
    "rd /s /q c:\\",
    "rmdir /s /q c:\\",
    "del /f /s /q c:\\",
    "remove-item c:\\ -recurse",
    "shutdown /",
)

LAST_TERMINAL_STATE: dict[str, object] = {
    "command": "",
    "workdir": "",
    "returncode": 0,
    "output": "Terminal integrada lista. Ejecuta comandos en tu proyecto activo.",
    "has_error": False,
}


def run_workspace_command(workdir: str, command: str, timeout_sec: int = 45) -> dict:
    cmd_clean = (command or "").strip()
    if not cmd_clean:
        return {"ok": False, "returncode": -1, "output": "Comando vacio.", "has_error": True}

    low = cmd_clean.lower()
    for bad in BLOCKED_FRAGMENTS:
        if bad in low:
            return {"ok": False, "returncode": -1, "output": f"Comando bloqueado por seguridad: {bad}", "has_error": True}

    wd = Path(workdir) if workdir and Path(workdir).exists() else APP_ROOT
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd_clean],
            cwd=str(wd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=max(5, min(120, timeout_sec)),
            creationflags=NO_WIN,
        )
        out = (res.stdout or "")
        err = (res.stderr or "")
        combined = (out + ("\n" + err if err else "")).strip()
        if not combined:
            combined = f"(Comando finalizado con codigo {res.returncode})"
        combined = combined[-6000:]
        has_err = res.returncode != 0
        LAST_TERMINAL_STATE.update(
            {
                "command": cmd_clean,
                "workdir": str(wd),
                "returncode": res.returncode,
                "output": combined,
                "has_error": has_err,
            }
        )
        return {
            "ok": not has_err,
            "returncode": res.returncode,
            "output": combined,
            "has_error": has_err,
            "command": cmd_clean,
        }
    except subprocess.TimeoutExpired:
        msg = f"Timeout ({timeout_sec}s) ejecutando: {cmd_clean}"
        LAST_TERMINAL_STATE.update({"command": cmd_clean, "workdir": str(wd), "returncode": -999, "output": msg, "has_error": True})
        return {"ok": False, "returncode": -999, "output": msg, "has_error": True, "command": cmd_clean}
    except Exception as exc:
        msg = f"Error ejecutando comando: {exc}"
        LAST_TERMINAL_STATE.update({"command": cmd_clean, "workdir": str(wd), "returncode": -1, "output": msg, "has_error": True})
        return {"ok": False, "returncode": -1, "output": msg, "has_error": True, "command": cmd_clean}
