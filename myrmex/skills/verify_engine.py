from __future__ import annotations

import shutil
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def _slice_error_lines(raw_text: str, max_lines: int = 18) -> list[str]:
    lines = [ln.rstrip() for ln in raw_text.splitlines() if ln.strip()]
    priority = [
        ln for ln in lines
        if any(k in ln.lower() for k in ("error", "failed", "panic", "traceback", "syntaxerror", "exception", "-->"))
    ]
    picked = priority[:max_lines] if priority else lines[-max_lines:]
    return picked[:max_lines]


def run_verify(workspace_path: str, raw_args: str = "") -> tuple[bool, str]:
    root = Path(workspace_path)
    if not root.exists():
        return False, f"Ruta inexistente: {workspace_path}"

    mode = raw_args.strip().lower() or "auto"
    checks: list[tuple[str, bool, list[str]]] = []

    if mode in {"auto", "rust", "cargo"} and (root / "Cargo.toml").exists():
        cargo = shutil.which("cargo")
        if cargo:
            res = subprocess.run([cargo, "check", "--message-format=short"], cwd=str(root), capture_output=True, text=True, timeout=180, creationflags=(0x08000000 if os.name == 'nt' else 0))
            combined = (res.stdout or "") + "\n" + (res.stderr or "")
            checks.append(("cargo check", res.returncode == 0, _slice_error_lines(combined, 14)))
        else:
            checks.append(("cargo check", False, ["cargo no encontrado en PATH"]))

    if mode in {"auto", "py", "python"}:
        py_files = [
            p for p in root.rglob("*.py")
            if not any(s in p.parts for s in (".git", ".venv", "venv", "__pycache__", "node_modules", ".agent_cache", "target"))
        ][:120]
        if py_files:
            bad: list[str] = []
            for pf in py_files:
                res = subprocess.run([sys.executable, "-m", "py_compile", str(pf)], capture_output=True, text=True, timeout=20, creationflags=(0x08000000 if os.name == 'nt' else 0))
                if res.returncode != 0:
                    bad.extend(_slice_error_lines((res.stderr or res.stdout or ""), 3))
                    if len(bad) >= 12:
                        break
            checks.append((f"py_compile ({len(py_files)} archivos)", len(bad) == 0, bad))

    if mode in {"auto", "js", "node", "web"} and (root / "package.json").exists():
        node = shutil.which("node")
        js_files = [
            p for p in root.rglob("*.js")
            if not any(s in p.parts for s in (".git", "node_modules", "dist", "build", ".agent_cache", "target"))
        ][:60]
        if node and js_files:
            bad_js: list[str] = []
            for jf in js_files:
                res = subprocess.run([node, "--check", str(jf)], capture_output=True, text=True, timeout=15, creationflags=(0x08000000 if os.name == 'nt' else 0))
                if res.returncode != 0:
                    bad_js.extend(_slice_error_lines((res.stderr or ""), 3))
                    if len(bad_js) >= 10:
                        break
            checks.append((f"node --check ({len(js_files)} archivos)", len(bad_js) == 0, bad_js))

    if not checks:
        return True, "Sin compiladores aplicables detectados para el modo solicitado (usa /verify auto|rust|py|js)."

    out_dir = root / ".agent_cache" / "verify"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "LAST_VERIFY.md"
    all_ok = all(ok for _, ok, _ in checks)

    md_lines = [
        f"# Reporte de Verificacion Determinista ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})",
        "",
        f"- **Estado global:** {'PASS' if all_ok else 'FAIL'}",
        "",
    ]
    summary_parts: list[str] = []
    for name, ok, errs in checks:
        tag = "PASS" if ok else "FAIL"
        summary_parts.append(f"{name}: {tag}")
        md_lines.append(f"## {name} -> {tag}")
        if errs:
            md_lines.append("```text")
            md_lines.extend(errs)
            md_lines.append("```")
        else:
            md_lines.append("Sin errores detectados.")
        md_lines.append("")

    report.write_text("\n".join(md_lines), encoding="utf-8")
    first_err = ""
    if not all_ok:
        for _, ok, errs in checks:
            if not ok and errs:
                first_err = f" | Causa: {errs[0][:110]}"
                break
    return all_ok, f"Verify ({' | '.join(summary_parts)}){first_err} -> .agent_cache/verify/LAST_VERIFY.md (0 tokens)."