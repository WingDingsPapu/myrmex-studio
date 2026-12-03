from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core.memory import AgentMemory


def _store_path(workspace_path: str) -> Path:
    d = Path(workspace_path) / ".agent_cache" / "reflexion"
    d.mkdir(parents=True, exist_ok=True)
    return d / "episodes.json"


def _load_episodes(workspace_path: str) -> list[dict]:
    p = _store_path(workspace_path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_episodes(workspace_path: str, episodes: list[dict]) -> None:
    p = _store_path(workspace_path)
    p.write_text(json.dumps(episodes[-50:], indent=2, ensure_ascii=False), encoding="utf-8")
    md_path = p.parent / "REFLEXION_LOG.md"
    lines = ["# Memoria Episodica Reflexion (Myrmex)", ""]
    for ep in reversed(episodes[-20:]):
        lines.append(f"## [{ep.get('ts', '')}] {ep.get('kind', 'RULE')}")
        lines.append(f"- **Diagnostico:** {ep.get('critique', '')}")
        lines.append(f"- **Regla preventiva:** {ep.get('rule', '')}")
        lines.append("")
    md_path.write_text("\n".join(lines), encoding="utf-8")


def run_reflexion(workspace_path: str, workspace_name: str, raw_args: str, mem: AgentMemory) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    parts = trimmed.split(None, 1) if trimmed else ["audit"]
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""

    if sub == "clear":
        _save_episodes(workspace_path, [])
        return True, "Memoria episodica Reflexion reiniciada (0 tokens)."

    if sub == "add":
        if not rest:
            return False, "Uso: /reflect add <regla o leccion aprendida>"
        eps = _load_episodes(workspace_path)
        eps.append(
            {
                "ts": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                "kind": "MANUAL_RULE",
                "critique": "Leccion registrada por el operador.",
                "rule": rest,
            }
        )
        _save_episodes(workspace_path, eps)
        return True, f"Regla episodica #{len(eps)} guardada -> .agent_cache/reflexion/REFLEXION_LOG.md (0 tokens)."

    if sub == "rules":
        eps = _load_episodes(workspace_path)
        if not eps:
            return True, "Sin reglas episodicas aun. Ejecuta /reflect audit o /reflect add <leccion>."
        top = " | ".join(f"#{i + 1}: {e['rule'][:55]}" for i, e in enumerate(eps[-4:]))
        return True, f"Reglas activas ({len(eps)}): {top}"

    waves = mem.recent_waves(12)
    findings = mem.get_open_findings(workspace_name)
    stats = mem.provider_stats()
    counts = mem.count_tasks(workspace_name)

    total_w = len(waves)
    pass_w = sum(1 for w in waves if str(w.get("status", "")).upper() == "PASS")
    rate = (pass_w / total_w * 100.0) if total_w > 0 else 100.0

    weak_provs = [k for k, v in stats.items() if int(v.get("fail_count", 0)) > int(v.get("success_count", 0))]
    if findings:
        critique = f"{len(findings)} bloqueos abiertos en Strict Gate (regla principal: {findings[0].get('rule', 'GATE')})."
        rule = f"Antes de parchear, validar regla {findings[0].get('rule', 'GATE')} y entregar diffs minimos sin comentarios."
    elif weak_provs:
        critique = f"Proveedores con alta tasa de error detectados: {', '.join(weak_provs)}."
        rule = f"Priorizar modelos saludables o enrutamiento /model auto evitando {', '.join(weak_provs)} en tareas criticas."
    else:
        critique = f"Estabilidad de colonia: {rate:.0f}% en {total_w} olas · Cola P:{counts['pending']} D:{counts['done']}."
        rule = "Mantener contexto AST focalizado y verificacion determinista antes de cada commit."

    eps = _load_episodes(workspace_path)
    eps.append(
        {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "kind": "SELF_AUDIT",
            "critique": critique,
            "rule": rule,
        }
    )
    _save_episodes(workspace_path, eps)
    return True, f"Reflexion #{len(eps)}: {critique} Regla: {rule} -> .agent_cache/reflexion/REFLEXION_LOG.md"