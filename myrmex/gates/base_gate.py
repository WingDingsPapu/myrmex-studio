from __future__ import annotations

import py_compile
import re
from pathlib import Path

IGNORE_DIRS = {".git", ".agent_cache", "node_modules", "target", "dist", "build", "__pycache__", ".venv", "venv"}
INLINE_COMMENT_RX = re.compile(r"(^|\s)//.*$")
BLOCK_COMMENT_RX = re.compile(r"/\*[\s\S]*?\*/")
HASH_COMMENT_RX = re.compile(r"^\s*#.*$")


def check_base_rules(workspace_path: str, enforce_no_comments: bool = True) -> list[tuple[str, str]]:
    root = Path(workspace_path)
    findings: list[tuple[str, str]] = []

    for f in root.rglob("*"):
        if not f.is_file() or any(part in IGNORE_DIRS for part in f.parts):
            continue
        rel = f.relative_to(root).as_posix()
        ext = f.suffix.lower()

        if f.name == ".env" or (f.name.startswith(".env.") and not f.name.endswith(".example")):
            findings.append(("SEC_ENV", f"Archivo sensible `{rel}` expuesto fuera de .gitignore."))

        if ext == ".py":
            try:
                py_compile.compile(str(f), doraise=True)
            except Exception as exc:
                findings.append(("PY_SYNTAX", f"Error de sintaxis en `{rel}`: {exc}"))
            if enforce_no_comments:
                for i, ln in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                    if HASH_COMMENT_RX.match(ln):
                        findings.append(("NO_COMMENTS", f"`{rel}:{i}` contiene comentario # prohibido."))

        if enforce_no_comments and ext in {".ts", ".tsx", ".js", ".jsx", ".rs", ".cpp", ".hpp", ".c", ".h"}:
            txt = f.read_text(encoding="utf-8", errors="ignore")
            no_urls = re.sub(r"https?://\S+", "", txt)
            if BLOCK_COMMENT_RX.search(no_urls):
                findings.append(("NO_COMMENTS", f"`{rel}` contiene comentario /* */ prohibido."))
            for i, ln in enumerate(no_urls.splitlines(), 1):
                if INLINE_COMMENT_RX.search(ln):
                    findings.append(("NO_COMMENTS", f"`{rel}:{i}` contiene comentario // prohibido."))

    return findings