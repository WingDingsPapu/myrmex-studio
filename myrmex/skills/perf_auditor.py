from __future__ import annotations

import ast
import json
import re
from datetime import datetime, timezone
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".agent_cache",
    "node_modules",
    "target",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    "reference",
    "runtime",
    ".myrmex",
    ".pytest_cache",
    ".mypy_cache",
}

DEFAULT_MAX_FUNC_LINES = 60

BLOCKING_IO_CALLS = {
    "subprocess.run",
    "subprocess.check_output",
    "subprocess.call",
    "urllib.request.urlopen",
    "requests.get",
    "requests.post",
    "requests.put",
    "requests.delete",
    "requests.request",
    "sqlite3.connect",
}

YIELD_HINTS = {
    "sleep",
    "time.sleep",
    "asyncio.sleep",
    "wait",
    "join",
    "poll",
    "select",
    "accept",
    "recv",
    "readline",
    "get",
}

IDENT_RX = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
JS_IMPORT_RX = re.compile(r"import\s*\{([^}]+)\}\s*from\s*['\"][^'\"]+['\"]")
JS_FUNC_RX = re.compile(
    r"(?:^|\s)(?:async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\("
    r"|(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>"
)
JS_SYNC_IO_RX = re.compile(r"\b(readFileSync|writeFileSync|execSync|spawnSync)\s*\(")
JS_LOOP_RX = re.compile(r"\b(for|while)\s*\(")


def _dotted_name(node: ast.AST) -> str:
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    parts.reverse()
    return ".".join(parts)


def _extract_exported_all(tree: ast.Module) -> set[str]:
    exported: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "__all__":
                    if isinstance(node.value, (ast.List, ast.Tuple, ast.Set)):
                        for elt in node.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                exported.add(elt.value)
    return exported


def _collect_annotation_idents(node: ast.AST, out: set[str]) -> None:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            out.add(sub.id)
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            for tok in IDENT_RX.findall(sub.value):
                out.add(tok)


def _collect_used_names(tree: ast.Module) -> set[str]:
    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            used.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None:
                _collect_annotation_idents(node.returns, used)
            for arg in list(node.args.args) + list(node.args.kwonlyargs) + list(node.args.posonlyargs):
                if arg.annotation is not None:
                    _collect_annotation_idents(arg.annotation, used)
            if node.args.vararg and node.args.vararg.annotation is not None:
                _collect_annotation_idents(node.args.vararg.annotation, used)
            if node.args.kwarg and node.args.kwarg.annotation is not None:
                _collect_annotation_idents(node.args.kwarg.annotation, used)
        elif isinstance(node, ast.AnnAssign) and node.annotation is not None:
            _collect_annotation_idents(node.annotation, used)
    used.update(_extract_exported_all(tree))
    return used


def _subtree_has_exit_or_wait(loop_node: ast.While) -> tuple[bool, bool]:
    has_exit = False
    has_wait = False
    for sub in ast.walk(loop_node):
        if isinstance(sub, (ast.Break, ast.Return, ast.Raise)):
            has_exit = True
        elif isinstance(sub, ast.Call):
            callee = _dotted_name(sub.func)
            tail = callee.split(".")[-1] if callee else ""
            if callee in YIELD_HINTS or tail in YIELD_HINTS:
                has_wait = True
    return has_exit, has_wait


def _audit_python_file(
    path: Path,
    rel: str,
    max_func_lines: int,
) -> tuple[list[dict], list[dict], list[dict]]:
    long_funcs: list[dict] = []
    unused_imports: list[dict] = []
    blocking_loops: list[dict] = []

    try:
        src = path.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(src, filename=rel)
    except Exception:
        return long_funcs, unused_imports, blocking_loops

    used_names = _collect_used_names(tree)
    has_dunder_all = bool(_extract_exported_all(tree))
    is_init = path.name == "__init__.py"

    for node in tree.body:
        if isinstance(node, ast.Import):
            if is_init and not has_dunder_all:
                continue
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if not bound.startswith("_") and bound not in used_names:
                    unused_imports.append(
                        {"file": rel, "line": node.lineno, "name": bound, "source": alias.name}
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__" or (is_init and not has_dunder_all):
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                if not bound.startswith("_") and bound not in used_names:
                    unused_imports.append(
                        {
                            "file": rel,
                            "line": node.lineno,
                            "name": bound,
                            "source": f"{node.module or ''}.{alias.name}".strip("."),
                        }
                    )

    def _visit(node: ast.AST, loop_depth: int, for_depth: int, in_async: bool, fn_name: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            span = end_ln - node.lineno + 1
            if span > max_func_lines:
                long_funcs.append(
                    {"file": rel, "name": node.name, "line": node.lineno, "lines": span}
                )
            next_async = isinstance(node, ast.AsyncFunctionDef)
            for child in ast.iter_child_nodes(node):
                _visit(child, 0, 0, next_async, node.name)
            return

        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            next_loop = loop_depth + 1
            next_for = for_depth + (1 if isinstance(node, (ast.For, ast.AsyncFor)) else 0)
            if next_loop == 3:
                blocking_loops.append(
                    {
                        "file": rel,
                        "line": node.lineno,
                        "function": fn_name or "<module>",
                        "kind": "nested_loop",
                        "detail": "Bucle anidado de profundidad >= 3 (posible cuello de botella O(n^3)).",
                    }
                )
            if (
                isinstance(node, ast.While)
                and isinstance(node.test, ast.Constant)
                and node.test.value is True
            ):
                has_exit, has_wait = _subtree_has_exit_or_wait(node)
                if not has_exit and not has_wait:
                    blocking_loops.append(
                        {
                            "file": rel,
                            "line": node.lineno,
                            "function": fn_name or "<module>",
                            "kind": "busy_wait",
                            "detail": "while True sin break/return ni pausa (posible spin-loop bloqueante).",
                        }
                    )
            for child in ast.iter_child_nodes(node):
                _visit(child, next_loop, next_for, in_async, fn_name)
            return

        if loop_depth >= 1 and isinstance(node, ast.Call):
            callee = _dotted_name(node.func)
            if callee in {"time.sleep", "sleep"}:
                if in_async:
                    blocking_loops.append(
                        {
                            "file": rel,
                            "line": node.lineno,
                            "function": fn_name or "<module>",
                            "kind": "async_blocking_sleep",
                            "detail": f"{callee}() bloqueante dentro de funcion async.",
                        }
                    )
                elif for_depth >= 1:
                    blocking_loops.append(
                        {
                            "file": rel,
                            "line": node.lineno,
                            "function": fn_name or "<module>",
                            "kind": "sleep_in_loop",
                            "detail": f"{callee}() dentro de bucle for (riesgo de latencia acumulada).",
                        }
                    )
            elif callee in BLOCKING_IO_CALLS:
                blocking_loops.append(
                    {
                        "file": rel,
                        "line": node.lineno,
                        "function": fn_name or "<module>",
                        "kind": "blocking_io_loop",
                        "detail": f"Llamada sincronica {callee}() dentro de bucle.",
                    }
                )

        for child in ast.iter_child_nodes(node):
            _visit(child, loop_depth, for_depth, in_async, fn_name)

    _visit(tree, 0, 0, False, "")
    return long_funcs, unused_imports, blocking_loops


def _audit_js_file(
    path: Path,
    rel: str,
    max_func_lines: int,
) -> tuple[list[dict], list[dict], list[dict]]:
    long_funcs: list[dict] = []
    unused_imports: list[dict] = []
    blocking_loops: list[dict] = []

    try:
        src = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return long_funcs, unused_imports, blocking_loops

    lines = src.splitlines()
    for match in JS_IMPORT_RX.finditer(src):
        body_wo_imp = src[: match.start()] + src[match.end() :]
        ln = src[: match.start()].count("\n") + 1
        for raw_item in match.group(1).split(","):
            clean = raw_item.strip()
            if not clean:
                continue
            parts = re.split(r"\s+as\s+", clean)
            bound = parts[-1].strip()
            if bound and not re.search(rf"\b{re.escape(bound)}\b", body_wo_imp):
                unused_imports.append({"file": rel, "line": ln, "name": bound, "source": clean})

    total = len(lines)
    for idx, ln_txt in enumerate(lines):
        m_fn = JS_FUNC_RX.search(ln_txt)
        if m_fn:
            fname = m_fn.group(1) or m_fn.group(2) or "anonymous"
            depth = 0
            opened = False
            end_i = idx
            for j in range(idx, min(total, idx + 450)):
                for ch in lines[j]:
                    if ch == "{":
                        depth += 1
                        opened = True
                    elif ch == "}":
                        depth -= 1
                end_i = j
                if opened and depth <= 0:
                    break
            span = end_i - idx + 1
            if opened and span > max_func_lines:
                long_funcs.append({"file": rel, "name": fname, "line": idx + 1, "lines": span})

        if JS_LOOP_RX.search(ln_txt):
            window = "\n".join(lines[idx : min(total, idx + 18)])
            m_sync = JS_SYNC_IO_RX.search(window)
            if m_sync:
                blocking_loops.append(
                    {
                        "file": rel,
                        "line": idx + 1,
                        "function": "<js>",
                        "kind": "blocking_io_loop",
                        "detail": f"Llamada bloqueante {m_sync.group(1)}() dentro de bucle.",
                    }
                )

    return long_funcs, unused_imports, blocking_loops


def _is_test_file(path: Path, rel: str) -> bool:
    low_rel = rel.lower()
    low_name = path.name.lower()
    if any(part in {"tests", "test", "__tests__"} for part in path.parts):
        return True
    if low_name.startswith("test_") or low_name.endswith("_test.py"):
        return True
    if ".test." in low_name or ".spec." in low_name:
        return True
    return low_rel.startswith("tests/")


def _find_untested_files(root: Path, scan_root: Path) -> tuple[list[str], int]:
    source_exts = {".py", ".js", ".ts", ".jsx", ".tsx", ".rs"}
    ignore_names = {"__init__.py", "setup.py", "conftest.py", "manage.py"}

    test_files: list[Path] = []
    source_files: list[tuple[Path, str]] = []

    for p in root.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in source_exts:
            continue
        rel = p.relative_to(root).as_posix()
        if _is_test_file(p, rel):
            test_files.append(p)

    candidates_to_scan = [scan_root] if scan_root.is_file() else sorted(scan_root.rglob("*"))
    for p in candidates_to_scan:
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.suffix.lower() not in source_exts:
            continue
        rel = p.relative_to(root).as_posix()
        if _is_test_file(p, rel) or p.name in ignore_names:
            continue
        source_files.append((p, rel))

    test_stems = {tf.stem.lower() for tf in test_files}
    test_tokens: set[str] = set()
    for tf in test_files[:200]:
        try:
            txt = tf.read_text(encoding="utf-8", errors="ignore")
            test_tokens.update(IDENT_RX.findall(txt))
        except Exception:
            continue

    untested: list[str] = []
    for p, rel in sorted(source_files, key=lambda item: item[1]):
        stem = p.stem
        low = stem.lower()
        candidates = {
            f"test_{low}",
            f"{low}_test",
            f"{low}.test",
            f"{low}.spec",
        }
        if candidates & test_stems:
            continue
        if stem in test_tokens:
            continue
        if p.suffix.lower() == ".rs":
            try:
                rs_txt = p.read_text(encoding="utf-8", errors="ignore")
                if "#[test]" in rs_txt or "#[cfg(test)]" in rs_txt:
                    continue
            except Exception:
                pass
        untested.append(rel)

    return untested, len(test_files)


def audit_workspace(
    workspace_path: str,
    max_func_lines: int = DEFAULT_MAX_FUNC_LINES,
    focus: str = "all",
    subpath: str = "",
) -> dict:
    root = Path(workspace_path).resolve()
    scan_root = (root / subpath).resolve() if subpath else root
    if not scan_root.exists():
        scan_root = root

    long_functions: list[dict] = []
    unused_imports: list[dict] = []
    blocking_loops: list[dict] = []
    files_scanned = 0

    targets = [scan_root] if scan_root.is_file() else sorted(scan_root.rglob("*"))
    for p in targets:
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
            continue
        ext = p.suffix.lower()
        if ext not in {".py", ".js", ".ts", ".jsx", ".tsx"}:
            continue
        if p.stat().st_size > 600_000:
            continue
        rel = p.relative_to(root).as_posix()
        files_scanned += 1
        if ext == ".py":
            lf, ui, bl = _audit_python_file(p, rel, max_func_lines)
        else:
            lf, ui, bl = _audit_js_file(p, rel, max_func_lines)
        long_functions.extend(lf)
        unused_imports.extend(ui)
        blocking_loops.extend(bl)

    long_functions.sort(key=lambda item: (-int(item["lines"]), item["file"], item["line"]))
    untested_files, test_files_count = _find_untested_files(root, scan_root)

    if focus == "long":
        unused_imports, blocking_loops, untested_files = [], [], []
    elif focus == "imports":
        long_functions, blocking_loops, untested_files = [], [], []
    elif focus == "loops":
        long_functions, unused_imports, untested_files = [], [], []
    elif focus == "tests":
        long_functions, unused_imports, blocking_loops = [], [], []

    penalty = (
        min(35, len(long_functions) * 2)
        + min(25, len(unused_imports) * 2)
        + min(25, len(blocking_loops) * 4)
        + min(15, len(untested_files))
    )
    health_score = max(0, 100 - penalty)

    return {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "workspace": str(root),
        "scope": subpath or ".",
        "focus": focus,
        "max_func_lines": max_func_lines,
        "files_scanned": files_scanned,
        "test_files_found": test_files_count,
        "health_score": health_score,
        "counts": {
            "long_functions": len(long_functions),
            "unused_imports": len(unused_imports),
            "blocking_loops": len(blocking_loops),
            "untested_files": len(untested_files),
        },
        "long_functions": long_functions,
        "unused_imports": unused_imports,
        "blocking_loops": blocking_loops,
        "untested_files": untested_files,
    }


def format_audit_markdown(report: dict) -> str:
    c = report["counts"]
    lines = [
        f"# Auditoria Estatica de Rendimiento y Deuda Tecnica ({report['generated_utc']})",
        "",
        f"- **Workspace:** `{report['workspace']}` (scope: `{report['scope']}`)",
        f"- **Archivos analizados:** {report['files_scanned']} | **Archivos de prueba detectados:** {report['test_files_found']}",
        f"- **Indice de salud:** {report['health_score']}/100",
        f"- **Resumen:** Funciones largas (>{report['max_func_lines']}L): **{c['long_functions']}** | "
        f"Imports sin usar: **{c['unused_imports']}** | "
        f"Bucles bloqueantes: **{c['blocking_loops']}** | "
        f"Archivos sin pruebas: **{c['untested_files']}**",
        "",
        "## Funciones Demasiado Largas",
    ]
    if report["long_functions"]:
        for item in report["long_functions"][:30]:
            lines.append(f"- `{item['file']}:{item['line']}` `{item['name']}()` -> {item['lines']} lineas")
    else:
        lines.append("- Ninguna detectada.")

    lines.extend(["", "## Imports Sin Usar"])
    if report["unused_imports"]:
        for item in report["unused_imports"][:40]:
            lines.append(f"- `{item['file']}:{item['line']}` -> `{item['name']}` ({item['source']})")
    else:
        lines.append("- Ninguno detectado.")

    lines.extend(["", "## Bucles Bloqueantes o Costosos"])
    if report["blocking_loops"]:
        for item in report["blocking_loops"][:30]:
            lines.append(
                f"- `{item['file']}:{item['line']}` [{item['kind']}] en `{item['function']}`: {item['detail']}"
            )
    else:
        lines.append("- Ninguno detectado.")

    lines.extend(["", "## Archivos Sin Pruebas Asociadas"])
    if report["untested_files"]:
        for rel in report["untested_files"][:40]:
            lines.append(f"- `{rel}`")
    else:
        lines.append("- Cobertura de archivos de prueba detectada.")

    return "\n".join(lines) + "\n"


def run_perf_audit(workspace_path: str, raw_args: str = "") -> tuple[bool, str]:
    root = Path(workspace_path)
    if not root.exists():
        return False, f"Ruta inexistente: {workspace_path}"

    focus = "all"
    max_lines = DEFAULT_MAX_FUNC_LINES
    subpath = ""
    tokens = raw_args.strip().split()
    for tok in tokens:
        low = tok.lower()
        if low in {"all", "long", "imports", "loops", "tests"}:
            focus = low
        elif low.startswith("--max-lines="):
            val = low.split("=", 1)[1]
            if val.isdigit():
                max_lines = max(15, min(400, int(val)))
        elif low.isdigit():
            max_lines = max(15, min(400, int(low)))
        elif (root / tok).exists():
            subpath = tok

    report = audit_workspace(
        workspace_path=workspace_path,
        max_func_lines=max_lines,
        focus=focus,
        subpath=subpath,
    )
    out_dir = root / ".agent_cache" / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "LAST_AUDIT.md"
    json_path = out_dir / "last_audit.json"
    md_path.write_text(format_audit_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    c = report["counts"]
    top_hints: list[str] = []
    if report["long_functions"]:
        top_f = report["long_functions"][0]
        top_hints.append(f"Top larga: {top_f['file']}:{top_f['line']} {top_f['name']} ({top_f['lines']}L)")
    if report["unused_imports"]:
        top_i = report["unused_imports"][0]
        top_hints.append(f"Import sin usar: {top_i['file']}:{top_i['line']} ({top_i['name']})")
    if report["blocking_loops"]:
        top_b = report["blocking_loops"][0]
        top_hints.append(f"Bucle: {top_b['file']}:{top_b['line']} [{top_b['kind']}]")

    hint_str = (" | " + " · ".join(top_hints)) if top_hints else ""
    summary = (
        f"Perf Auditor ({report['files_scanned']} archivos, Salud {report['health_score']}/100): "
        f"Largas={c['long_functions']}, ImportsSinUsar={c['unused_imports']}, "
        f"BuclesBloq={c['blocking_loops']}, SinPruebas={c['untested_files']}"
        f"{hint_str} -> .agent_cache/audit/LAST_AUDIT.md (0 tokens)."
    )
    return True, summary
