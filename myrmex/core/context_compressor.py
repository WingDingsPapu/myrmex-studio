from __future__ import annotations

import ast
import hashlib
import json
import re
import time
from pathlib import Path

from myrmex.core.paths import APP_ROOT, get_runtime_dir

ROOT = APP_ROOT
CACHE_FILE = get_runtime_dir() / "ast_response_cache.json"
MAX_CONTEXT_CHARS = 9500
CACHE_TTL_SEC = 1800


def summarize_python_ast(source_text: str) -> str:
    try:
        tree = ast.parse(source_text)
    except Exception:
        return source_text[:2400]

    lines: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = [ast.unparse(b) for b in node.bases] if hasattr(ast, "unparse") else []
            b_txt = f"({', '.join(bases)})" if bases else ""
            lines.append(f"class {node.name}{b_txt}:")
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [a.arg for a in item.args.args]
                    lines.append(f"  def {item.name}({', '.join(args)}) [L{item.lineno}]")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args]
            lines.append(f"def {node.name}({', '.join(args)}) [L{node.lineno}]")
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    lines.append(f"CONST {t.id} [L{node.lineno}]")
    return "\n".join(lines) if lines else source_text[:1800]


def summarize_js_symbols(source_text: str) -> str:
    rx = re.compile(
        r"^\s*(?:export\s+)?(?:async\s+)?(?:function\s+([A-Za-z0-9_$]+)|class\s+([A-Za-z0-9_$]+)|const\s+([A-Za-z0-9_$]+)\s*=\s*(?:async\s*)?\()",
        re.MULTILINE,
    )
    found: list[str] = []
    for idx, line in enumerate(source_text.splitlines(), 1):
        m = rx.match(line)
        if m:
            sym = m.group(1) or m.group(2) or m.group(3)
            found.append(f"{sym} [L{idx}]")
    return "\n".join(found) if found else source_text[:1800]


def compress_prompt_payload(prompt_text: str, workdir: str = "") -> tuple[str, int]:
    raw = (prompt_text or "").strip()
    if len(raw) <= MAX_CONTEXT_CHARS:
        return raw, 0

    compressed_lines: list[str] = []
    seen_blank = False
    for line in raw.splitlines():
        s = line.strip()
        if not s:
            if not seen_blank:
                seen_blank = True
            continue
        seen_blank = False
        compressed_lines.append(s)

    compact = "\n".join(compressed_lines)
    if len(compact) > MAX_CONTEXT_CHARS:
        head = compact[:6200]
        tail = compact[-2800:]
        compact = f"{head}\n...[CONTEXTO COMPRIMIDO A 0 TOKENS]...\n{tail}"

    saved_tokens = max(0, int((len(raw) - len(compact)) / 4))
    return compact, saved_tokens


def extract_file_map(workdir: str, max_files: int = 35) -> str:
    root = Path(workdir)
    if not root.exists():
        return ""
    skip = {".git", "node_modules", "__pycache__", ".agent_cache", "runtime", "dist", "build"}
    out: list[str] = []
    for p in sorted(root.rglob("*")):
        if any(part in skip for part in p.parts):
            continue
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if p.suffix.lower() == ".py":
            sig = summarize_python_ast(p.read_text(encoding="utf-8", errors="ignore"))
            out.append(f"[{rel}]\n{sig}")
        elif p.suffix.lower() in {".js", ".ts", ".jsx", ".tsx"}:
            sig = summarize_js_symbols(p.read_text(encoding="utf-8", errors="ignore"))
            out.append(f"[{rel}]\n{sig}")
        if len(out) >= max_files:
            break
    return "\n\n".join(out)[:MAX_CONTEXT_CHARS]


def _workspace_fingerprint(workdir: str) -> str:
    root = Path(workdir)
    if not root.exists():
        return "none"
    skip = {".git", "node_modules", "__pycache__", ".agent_cache", "runtime", "dist", "build"}
    parts: list[str] = []
    count = 0
    try:
        for p in sorted(root.rglob("*")):
            if any(x in skip for x in p.parts):
                continue
            if p.is_file():
                st = p.stat()
                parts.append(f"{p.name}:{int(st.st_mtime)}:{st.st_size}")
                count += 1
                if count >= 120:
                    break
    except Exception:
        return "err"
    return hashlib.sha1("|".join(parts).encode("utf-8", errors="ignore")).hexdigest()[:16]


def _load_cache() -> dict:
    if not CACHE_FILE.exists():
        return {}
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _save_cache(data: dict) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    now = time.time()
    pruned = {k: v for k, v in data.items() if isinstance(v, dict) and (now - float(v.get("ts", 0))) < CACHE_TTL_SEC}
    if len(pruned) > 60:
        keys = sorted(pruned.keys(), key=lambda k: float(pruned[k].get("ts", 0)))[-60:]
        pruned = {k: pruned[k] for k in keys}
    CACHE_FILE.write_text(json.dumps(pruned, ensure_ascii=False), encoding="utf-8")


def lookup_cached_response(prompt_text: str, workdir: str, stage: str) -> tuple[str | None, int]:
    if stage.upper() not in {"CHAT", "FREE_CHAT", "PLAN"}:
        return None, 0
    fp = _workspace_fingerprint(workdir) if workdir else "free"
    key = hashlib.sha256(f"{stage.upper()}|{fp}|{prompt_text.strip()}".encode("utf-8", errors="ignore")).hexdigest()[:24]
    cache = _load_cache()
    item = cache.get(key)
    if not isinstance(item, dict):
        return None, 0
    if (time.time() - float(item.get("ts", 0))) > CACHE_TTL_SEC:
        return None, 0
    resp = str(item.get("response") or "")
    saved = max(120, int((len(prompt_text) + len(resp)) / 4))
    return resp, saved


def store_cached_response(prompt_text: str, workdir: str, stage: str, response_text: str) -> None:
    if stage.upper() not in {"CHAT", "FREE_CHAT", "PLAN"} or not response_text:
        return
    fp = _workspace_fingerprint(workdir) if workdir else "free"
    key = hashlib.sha256(f"{stage.upper()}|{fp}|{prompt_text.strip()}".encode("utf-8", errors="ignore")).hexdigest()[:24]
    cache = _load_cache()
    cache[key] = {"ts": time.time(), "response": response_text[:4500]}
    _save_cache(cache)


def record_tokens_saved(mem, amount: int) -> int:
    if amount <= 0:
        return int(mem.get_setting("tokens_saved_total", "0") or 0)
    cur = int(mem.get_setting("tokens_saved_total", "0") or 0)
    new_total = cur + int(amount)
    mem.set_setting("tokens_saved_total", str(new_total))
    return new_total
