from __future__ import annotations

import subprocess
from pathlib import Path


def check_rust_wasm(workspace_path: str) -> list[tuple[str, str]]:
    root = Path(workspace_path)
    findings: list[tuple[str, str]] = []
    for cargo in root.rglob("Cargo.toml"):
        if "target" in cargo.parts:
            continue
        crate_dir = cargo.parent
        res = subprocess.run(["cargo", "check", "--message-format=short"], cwd=str(crate_dir), capture_output=True, text=True)
        if res.returncode != 0:
            err_tail = (res.stderr or res.stdout).strip().splitlines()[-8:]
            findings.append(("CARGO_CHECK", f"Fallo en `{crate_dir.name}`: {' | '.join(err_tail)}"))
    return findings