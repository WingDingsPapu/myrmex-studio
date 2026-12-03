from __future__ import annotations

import json
import re
from pathlib import Path

DEFAULT_RULES = [
    {
        "id": "NO_COMMENTS",
        "scope": "global",
        "severity": "strict",
        "description": "Codigo C++, Python y JS limpio sin comentarios de linea o bloque.",
    },
    {
        "id": "SURGICAL_DIFF",
        "scope": "global",
        "severity": "strict",
        "description": "Entregar parches minimos SEARCH/REPLACE sobre simbolos exactos sin reescribir archivos completos.",
    },
    {
        "id": "ZERO_TOKEN_FIRST",
        "scope": "global",
        "severity": "advisory",
        "description": "Usar /search, /verify, /office, /re y AST local antes de consumir tokens en modelos remotos.",
    },
    {
        "id": "TASK_NOISE_GUARD",
        "scope": "global",
        "severity": "advisory",
        "description": "Bloquear saludos o comandos breves (ola, hola, exit, buenos dias) para no contaminar la cola.",
    },
]

NOISE_TOKENS = {
    "ola", "hola", "holi", "holis", "exit", "quit", "salir", "bye",
    "adios", "buenos dias", "buenos días", "buenas tardes", "buenas noches",
    "test", "prueba", "ok", "si", "sí", "no", "gracias", "ayuda", "help",
}

SECRET_PATTERNS = [
    ("OPENAI_KEY", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("GOOGLE_KEY", re.compile(r"AIza[0-9A-Za-z\-_]{30,}")),
    ("GROQ_KEY", re.compile(r"gsk_[A-Za-z0-9]{20,}")),
    ("GITHUB_TOKEN", re.compile(r"ghp_[A-Za-z0-9]{30,}")),
    ("AWS_ACCESS", re.compile(r"AKIA[0-9A-Z]{16}")),
]


def is_noise_task(title: str) -> bool:
    clean = re.sub(r"[^a-zA-ZáéíóúÁÉÍÓÚñÑ0-9\s]", "", (title or "").strip().lower())
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        return True
    if clean in NOISE_TOKENS:
        return True
    if len(clean) <= 3 and clean.isalpha():
        return True
    return False


def load_active_rules(workspace_path: str) -> list[dict]:
    rules = [dict(r) for r in DEFAULT_RULES]
    root = Path(workspace_path)
    proj_file = root / ".myrmex" / "rules.json"
    if proj_file.exists():
        try:
            custom = json.loads(proj_file.read_text(encoding="utf-8"))
            if isinstance(custom, list):
                for idx, item in enumerate(custom, 1):
                    if isinstance(item, dict) and item.get("description"):
                        rules.append(
                            {
                                "id": str(item.get("id") or f"PROJ_{idx}"),
                                "scope": "project",
                                "severity": str(item.get("severity") or "strict"),
                                "description": str(item["description"]),
                            }
                        )
        except Exception:
            pass

    ep_file = root / ".agent_cache" / "reflexion" / "episodes.json"
    if ep_file.exists():
        try:
            eps = json.loads(ep_file.read_text(encoding="utf-8"))
            if isinstance(eps, list):
                for idx, ep in enumerate(eps[-6:], 1):
                    rule_txt = str(ep.get("rule") or "").strip()
                    if rule_txt:
                        rules.append(
                            {
                                "id": f"REFLEX_{idx}",
                                "scope": "reflexion",
                                "severity": "learned",
                                "description": rule_txt,
                            }
                        )
        except Exception:
            pass
    return rules


def add_project_rule(workspace_path: str, rule_text: str) -> tuple[bool, str]:
    clean = rule_text.strip()
    if len(clean) < 5:
        return False, "Uso: /rules add <descripcion de la regla del proyecto>"
    proj_file = Path(workspace_path) / ".myrmex" / "rules.json"
    proj_file.parent.mkdir(parents=True, exist_ok=True)
    current: list[dict] = []
    if proj_file.exists():
        try:
            parsed = json.loads(proj_file.read_text(encoding="utf-8"))
            if isinstance(parsed, list):
                current = parsed
        except Exception:
            current = []
    new_id = f"PROJ_{len(current) + 1}"
    current.append({"id": new_id, "severity": "strict", "description": clean})
    proj_file.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    return True, f"Regla {new_id} guardada en .myrmex/rules.json (0 tokens)."


def scan_secrets(workspace_path: str) -> tuple[bool, str]:
    root = Path(workspace_path)
    if not root.exists():
        return False, "Workspace invalido."
    skip_dirs = {".git", "node_modules", "target", ".agent_cache", "dist", "build", "__pycache__", ".venv", "venv"}
    skip_rel_files = {"runtime/secrets.json", "runtime/mcp_servers.json"}
    exts = {".py", ".rs", ".js", ".ts", ".jsx", ".tsx", ".json", ".toml", ".yaml", ".yml", ".env", ".txt", ".md", ".bat", ".ps1"}
    hits: list[str] = []
    scanned = 0
    for path in root.rglob("*"):
        if any(p in skip_dirs for p in path.parts):
            continue
        if not path.is_file() or path.suffix.lower() not in exts:
            continue
        rel = str(path.relative_to(root)).replace("\\", "/")
        rel_low = rel.lower()
        if rel_low in skip_rel_files or rel_low.startswith("runtime/backups/") or rel_low.startswith("runtime/worktrees/"):
            continue
        if path.stat().st_size > 400_000:
            continue
        scanned += 1
        if scanned > 1500:
            break
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, rx in SECRET_PATTERNS:
            if rx.search(text):
                hits.append(f"[{label}] {rel}")
                break
    if not hits:
        return True, f"Auditoria de secretos limpia ({scanned} archivos revisados, 0 fugas, 0 tokens)."
    return False, f"Alerta de secretos ({len(hits)}): " + " | ".join(hits[:6])


def run_rules_cmd(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed or trimmed.lower() == "list":
        rules = load_active_rules(workspace_path)
        preview = " | ".join(f"[{r['id']}] {r['description'][:48]}" for r in rules[:6])
        return True, f"Reglas activas ({len(rules)}): {preview}"
    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if sub == "add" and rest:
        return add_project_rule(workspace_path, rest)
    if sub == "sec":
        return scan_secrets(workspace_path)
    return False, "Uso: /rules list | /rules add <regla> | /rules sec"