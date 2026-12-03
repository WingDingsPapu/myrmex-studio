from __future__ import annotations

import ast
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "target", "dist", "build",
    "__pycache__", ".venv", "venv", ".agent_cache", ".myrmex", ".idea", ".vscode",
}

SUPPORTED_EXTS = {
    ".py", ".rs", ".js", ".ts", ".jsx", ".tsx", ".c", ".cpp", ".h", ".hpp",
    ".glsl", ".wgsl", ".vert", ".frag", ".java", ".php", ".cs", ".go",
}

RX_RUST = re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?(?:fn|struct|enum|trait|impl|mod|type)\s+([A-Za-z_][A-Za-z0-9_]*)")
RX_JS = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function|class|interface|type|const|let)\s+([A-Za-z_$][A-Za-z0-9_$]*)")
RX_CPP = re.compile(r"^\s*(?:class|struct|enum|namespace|void|int|float|double|bool|auto|std::[A-Za-z0-9_:<>]+)\s+([A-Za-z_][A-Za-z0-9_:]*)\s*(?:\(|\{|:)")
RX_GLSL = re.compile(r"^\s*(?:void|float|vec[234]|mat[234]|int|uint|bool|struct|fn)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(|\{)")


def _extract_python_symbols(text: str) -> list[str]:
    symbols: list[str] = []
    try:
        tree = ast.parse(text)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args[:5]]
                symbols.append(f"def {node.name}({', '.join(args)}) @L{node.lineno}")
            elif isinstance(node, ast.ClassDef):
                methods = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))][:6]
                m_txt = f" [{', '.join(methods)}]" if methods else ""
                symbols.append(f"class {node.name}{m_txt} @L{node.lineno}")
    except SyntaxError:
        for idx, ln in enumerate(text.splitlines(), 1):
            m = re.match(r"^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_][A-Za-z0-9_]*)", ln)
            if m:
                symbols.append(f"{m.group(1)} @L{idx}")
    return symbols[:40]


def _extract_regex_symbols(text: str, ext: str) -> list[str]:
    rx = RX_RUST if ext == ".rs" else (
        RX_GLSL if ext in {".glsl", ".wgsl", ".vert", ".frag"} else (
            RX_CPP if ext in {".c", ".cpp", ".h", ".hpp", ".java", ".cs"} else RX_JS
        )
    )
    symbols: list[str] = []
    seen: set[str] = set()
    for idx, ln in enumerate(text.splitlines(), 1):
        m = rx.match(ln)
        if m:
            name = m.group(1)
            if name not in seen and name not in {"if", "for", "while", "switch", "return"}:
                seen.add(name)
                symbols.append(f"{name} @L{idx}")
                if len(symbols) >= 40:
                    break
    return symbols


def _extract_symbols(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if path.suffix.lower() == ".py":
        return _extract_python_symbols(text)
    return _extract_regex_symbols(text, path.suffix.lower())


def _file_sha12(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()[:12]


def run_delta_ast(workspace_path: str, force_full: bool = False) -> dict:
    root = Path(workspace_path)
    cache_dir = root / ".agent_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    index_file = cache_dir / "ast_index.json"

    old_index: dict[str, dict] = {}
    if not force_full and index_file.exists():
        try:
            loaded = json.loads(index_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                old_index = loaded.get("files") or {}
        except Exception:
            old_index = {}

    new_index: dict[str, dict] = {}
    added: list[str] = []
    modified: list[str] = []
    unchanged = 0
    total_bytes = 0

    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_EXTS:
            continue
        try:
            st = path.stat()
        except OSError:
            continue
        if st.st_size > 600_000:
            continue
        total_bytes += st.st_size
        rel = str(path.relative_to(root)).replace("\\", "/")
        prev = old_index.get(rel)

        if prev and prev.get("mtime_ns") == st.st_mtime_ns and prev.get("size") == st.st_size:
            new_index[rel] = prev
            unchanged += 1
            continue

        sha = _file_sha12(path)
        if prev and prev.get("sha") == sha:
            prev["mtime_ns"] = st.st_mtime_ns
            prev["size"] = st.st_size
            new_index[rel] = prev
            unchanged += 1
            continue

        syms = _extract_symbols(path)
        new_index[rel] = {
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
            "sha": sha,
            "symbols": syms,
        }
        if prev is None:
            added.append(rel)
        else:
            modified.append(rel)

    removed = sorted(set(old_index.keys()) - set(new_index.keys()))
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    payload = {
        "updated_at": ts,
        "total_files": len(new_index),
        "unchanged": unchanged,
        "added": sorted(added),
        "modified": sorted(modified),
        "removed": removed,
        "files": new_index,
    }
    index_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    map_lines = [
        f"# CONTEXT MAP (Delta Incremental · {ts})",
        "",
        f"- Archivos indexados: {len(new_index)} | Nuevos: {len(added)} | Modificados: {len(modified)} | Sin cambios (cache): {unchanged}",
        "",
    ]
    for rel in sorted(new_index.keys()):
        syms = new_index[rel].get("symbols") or []
        map_lines.append(f"### `{rel}`")
        if syms:
            for s in syms:
                map_lines.append(f"- `{s}`")
        else:
            map_lines.append("- `(sin simbolos top-level)`")
        map_lines.append("")
    (cache_dir / "CONTEXT_MAP.md").write_text("\n".join(map_lines), encoding="utf-8")

    delta_lines = [
        f"# DELTA CONTEXT ({ts})",
        f"- Nuevos: {len(added)} | Modificados: {len(modified)} | Eliminados: {len(removed)} | Reutilizados de cache: {unchanged}",
        "",
    ]
    touched = sorted(set(added + modified))
    if touched:
        delta_lines.append("## Archivos Cambiados Desde el Ultimo Escaneo")
        for rel in touched[:30]:
            syms = (new_index.get(rel) or {}).get("symbols") or []
            sym_preview = ", ".join(syms[:8]) if syms else "sin simbolos"
            delta_lines.append(f"- `{rel}`: {sym_preview}")
    else:
        delta_lines.append("Sin cambios de codigo desde el ultimo escaneo incremental.")
    if removed:
        delta_lines.append("")
        delta_lines.append("## Eliminados")
        for rel in removed[:15]:
            delta_lines.append(f"- `{rel}`")
    (cache_dir / "DELTA_CONTEXT.md").write_text("\n".join(delta_lines) + "\n", encoding="utf-8")

    est_tokens_saved = max(0, int((total_bytes - len("\n".join(delta_lines))) / 4))
    return {
        "total_files": len(new_index),
        "added": len(added),
        "modified": len(modified),
        "removed": len(removed),
        "unchanged": unchanged,
        "tokens_saved": est_tokens_saved,
        "updated_at": ts,
    }


def run_delta_cmd(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    arg = raw_args.strip().lower()
    force = arg in {"full", "rebuild", "--full"}
    res = run_delta_ast(workspace_path, force_full=force)
    mode = "FULL" if force else "DELTA"
    return True, (
        f"AST {mode}: {res['total_files']} archivos ({res['unchanged']} de cache, "
        f"+{res['added']} nuevos, ~{res['modified']} mod, -{res['removed']} elim) · "
        f"~{res['tokens_saved']:,} tok ahorrados -> .agent_cache/DELTA_CONTEXT.md (0 tokens)."
    )
