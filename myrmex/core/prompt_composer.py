from __future__ import annotations

from pathlib import Path

from myrmex.core.delta_ast import run_delta_ast
from myrmex.core.rules_engine import load_active_rules


def _read_trimmed(path: Path, max_chars: int) -> str:
    if not path.exists() or not path.is_file():
        return ""
    txt = path.read_text(encoding="utf-8", errors="ignore").strip()
    if len(txt) <= max_chars:
        return txt
    return txt[:max_chars] + "\n...[recortado para ahorro de tokens]..."


def compose_foraging_prompt(
    workspace_path: str,
    workspace_name: str,
    task_instruction: str,
    stack: str = "generic",
    max_total_chars: int = 9500,
) -> tuple[str, dict]:
    delta_info = run_delta_ast(workspace_path, force_full=False)
    root = Path(workspace_path)
    cache_dir = root / ".agent_cache"

    rules = load_active_rules(workspace_path)
    rules_block = "\n".join(f"- [{r['id']}] {r['description']}" for r in rules[:10])

    delta_md = _read_trimmed(cache_dir / "DELTA_CONTEXT.md", 2200)
    verify_md = _read_trimmed(cache_dir / "verify" / "LAST_VERIFY.md", 1600)
    search_md = _read_trimmed(cache_dir / "search" / "LAST_SEARCH.md", 1200)

    sections = [
        f"PROYECTO: {workspace_name} (stack={stack})",
        f"OBJETIVO DEL FORRAJEO:\n{task_instruction.strip()}",
        f"REGLAS OBLIGATORIAS Y MEMORIA EPISODICA:\n{rules_block}",
    ]
    if delta_md:
        sections.append(f"CAMBIOS INCREMENTALES (DELTA AST):\n{delta_md}")
    if verify_md and "FAIL" in verify_md:
        sections.append(f"ULTIMO FALLO DE VERIFICACION (CAUSA RAIZ):\n{verify_md}")
    if search_md:
        sections.append(f"ULTIMA BUSQUEDA QUIRURGICA:\n{search_md}")

    sections.append(
        "INSTRUCCIONES DE SALIDA: Responde de forma directa, entrega diffs quirurgicos "
        "sin reescribir archivos completos y respeta estrictamente todas las reglas."
    )

    compiled = "\n\n".join(sections)
    if len(compiled) > max_total_chars:
        compiled = compiled[:max_total_chars] + "\n...[presupuesto de contexto alcanzado]"

    meta = {
        "chars": len(compiled),
        "est_tokens": int(len(compiled) / 4),
        "rules_injected": len(rules[:10]),
        "delta_info": delta_info,
    }
    return compiled, meta
