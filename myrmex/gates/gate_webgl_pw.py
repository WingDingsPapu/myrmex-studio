from __future__ import annotations

import subprocess
from pathlib import Path


def check_webgl_web(workspace_path: str) -> list[tuple[str, str]]:
    root = Path(workspace_path)
    findings: list[tuple[str, str]] = []
    for pkg in root.rglob("package.json"):
        if "node_modules" in pkg.parts:
            continue
        app_dir = pkg.parent
        if not (app_dir / "node_modules").exists():
            continue
        res = subprocess.run(["npm", "run", "build"], cwd=str(app_dir), capture_output=True, text=True, shell=True)
        if res.returncode != 0:
            err_tail = (res.stderr or res.stdout).strip().splitlines()[-8:]
            findings.append(("WEB_BUILD", f"Fallo npm run build en `{app_dir.name}`: {' | '.join(err_tail)}"))
    return findings