from __future__ import annotations

import ast
import json
import py_compile
import re
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core.memory import AgentMemory
from myrmex.core.playbook import list_elo_ranking

from myrmex.core.paths import APP_ROOT, get_runtime_dir

ROOT = APP_ROOT
TESTS_FILE = ROOT / "tests" / "test_regressions.py"
CUSTOM_SKILLS_INDEX = get_runtime_dir() / "custom_skills.json"


def run_curiosity_scan(workdir: str = "") -> tuple[list[dict], str]:
    target = Path(workdir) if workdir else ROOT
    if not target.exists():
        return [], f"Carpeta no encontrada: {target}"

    skip = {".git", "node_modules", "__pycache__", "runtime", ".agent_cache", "dist", "build"}
    findings: list[dict] = []
    scanned = 0

    for pyf in sorted(target.rglob("*.py")):
        if any(part in skip for part in pyf.parts):
            continue
        rel = pyf.relative_to(target).as_posix()
        scanned += 1
        src = pyf.read_text(encoding="utf-8", errors="ignore")
        try:
            tree = ast.parse(src)
        except SyntaxError as exc:
            findings.append(
                {
                    "severity": "HIGH",
                    "file": rel,
                    "title": f"Corregir SyntaxError en {rel} linea {exc.lineno}",
                    "detail": str(exc),
                }
            )
            continue

        imported: dict[str, int] = {}
        used_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported[alias.asname or alias.name.split(".")[0]] = node.lineno
            elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
                for alias in node.names:
                    if alias.name != "*":
                        imported[alias.asname or alias.name] = node.lineno
            elif isinstance(node, ast.Name):
                used_names.add(node.id)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
                length = end_ln - node.lineno
                if length >= 110:
                    findings.append(
                        {
                            "severity": "MEDIUM",
                            "file": rel,
                            "title": f"Refactorizar funcion extensa {node.name} ({length} lineas) en {rel}",
                            "detail": f"L{node.lineno}-L{end_ln}",
                        }
                    )

        unused = [k for k in imported if k not in used_names and not k.startswith("_")]
        if len(unused) >= 2:
            findings.append(
                {
                    "severity": "LOW",
                    "file": rel,
                    "title": f"Limpiar imports sin usar ({', '.join(unused[:4])}) en {rel}",
                    "detail": f"{len(unused)} imports no referenciados",
                }
            )
        if scanned >= 80:
            break

    if not TESTS_FILE.exists() and target.resolve() == ROOT.resolve():
        findings.append(
            {
                "severity": "MEDIUM",
                "file": "tests/test_regressions.py",
                "title": "Inicializar suite de tests de regresion para modulos core",
                "detail": "Falta tests/test_regressions.py",
            }
        )

    sev_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    findings.sort(key=lambda x: sev_rank.get(str(x["severity"]), 9))

    if not findings:
        return [], f"Curiosidad Tecnica (0 tok): {scanned} archivos auditados, 0 hallazgos criticos."

    lines = [f"Curiosidad Tecnica (0 tok · {scanned} archivos auditados · {len(findings)} oportunidades):"]
    for f in findings[:8]:
        lines.append(f"- [{f['severity']}] {f['title']} ({f['detail']})")
    return findings[:10], "\n".join(lines)


def generate_regression_test(error_text: str, fix_rule: str, stack: str = "python") -> tuple[bool, str]:
    if (stack or "python").lower() not in {"python", "generic"}:
        return False, "Test de regresion Python omitido para stack no-Python."

    TESTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not TESTS_FILE.exists():
        base = (
            "from __future__ import annotations\n\n"
            "import unittest\n\n\n"
            "class TestMyrmexRegressions(unittest.TestCase):\n"
            "    def test_core_imports_alive(self) -> None:\n"
            "        import myrmex.core.canary_guard\n"
            "        import myrmex.core.context_compressor\n"
            "        import myrmex.core.playbook\n"
            "        self.assertTrue(callable(myrmex.core.canary_guard.compile_all_modules))\n"
            "        self.assertTrue(callable(myrmex.core.context_compressor.compress_prompt_payload))\n"
            "        self.assertTrue(callable(myrmex.core.playbook.record_model_outcome))\n\n\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        )
        TESTS_FILE.write_text(base, encoding="utf-8")

    slug = "_".join(re.findall(r"[a-z0-9]+", (error_text or "lesson").lower())[:5]) or "lesson"
    fn_name = f"test_regression_{slug}"
    cur = TESTS_FILE.read_text(encoding="utf-8")
    if f"def {fn_name}(" in cur:
        return True, f"Test {fn_name} ya existe en tests/test_regressions.py."

    safe_rule = (fix_rule or "").replace('"', "'").replace("\n", " ")[:140]
    new_method = (
        f"\n    def {fn_name}(self) -> None:\n"
        f"        from myrmex.core.canary_guard import compile_all_modules\n"
        f"        ok_c, msg_c = compile_all_modules()\n"
        f"        self.assertTrue(ok_c, msg_c + ' | {safe_rule}')\n"
    )
    anchor = "\n\nif __name__ == '__main__':"
    if anchor in cur:
        updated = cur.replace(anchor, new_method + anchor, 1)
    else:
        updated = cur + new_method

    TESTS_FILE.write_text(updated, encoding="utf-8")
    try:
        py_compile.compile(str(TESTS_FILE), doraise=True)
        return True, f"Test de regresion '{fn_name}' generado en tests/test_regressions.py."
    except Exception as exc:
        TESTS_FILE.write_text(cur, encoding="utf-8")
        return False, f"No se pudo validar test generado: {exc}"


def synthesize_custom_skill(skill_name: str, description: str, python_code: str) -> tuple[bool, str]:
    clean = "".join(ch for ch in (skill_name or "").strip().lower() if ch.isalnum() or ch == "_")
    if len(clean) < 3:
        return False, "Nombre de skill invalido (minimo 3 caracteres alfanumericos)."
    dest = ROOT / "skills" / f"custom_{clean}.py"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(python_code, encoding="utf-8")
    try:
        py_compile.compile(str(dest), doraise=True)
    except Exception as exc:
        dest.unlink(missing_ok=True)
        return False, f"Skill sintetizada fallo compilacion: {exc}"

    CUSTOM_SKILLS_INDEX.parent.mkdir(parents=True, exist_ok=True)
    registry = {}
    if CUSTOM_SKILLS_INDEX.exists():
        try:
            registry = json.loads(CUSTOM_SKILLS_INDEX.read_text(encoding="utf-8"))
        except Exception:
            registry = {}
    registry[clean] = {
        "file": f"myrmex/skills/custom_{clean}.py",
        "description": (description or "").strip()[:180],
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    }
    CUSTOM_SKILLS_INDEX.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")
    return True, f"Skill reutilizable sintetizada: /{clean} ({dest.name})."


def calibrate_prompts_from_elo(mem: AgentMemory | None = None, force: bool = False) -> tuple[bool, str]:
    m = mem or AgentMemory()
    rows = list_elo_ranking()
    total_runs = sum(int(r.get("wins", 0)) + int(r.get("losses", 0)) for r in rows)
    last_cal = int(m.get_setting("last_calibration_runs", "0") or 0)
    if not force and (total_runs < 15 or (total_runs - last_cal) < 15):
        return False, f"Auto-calibracion en espera ({total_runs} ejecuciones registradas; se activa cada 15)."

    total_wins = sum(int(r.get("wins", 0)) for r in rows)
    win_rate = (total_wins / total_runs) if total_runs > 0 else 1.0
    cur_budget = int(m.get_setting("context_max_chars", "9500") or 9500)

    if win_rate >= 0.85 and cur_budget > 6800:
        new_budget = max(6800, cur_budget - 800)
        note = f"Tasa de exito alta ({win_rate * 100:.0f}%): recortando presupuesto de prompt a {new_budget} chars para ahorrar mas tokens."
    elif win_rate < 0.65 and cur_budget < 12000:
        new_budget = min(12000, cur_budget + 1000)
        note = f"Tasa de exito baja ({win_rate * 100:.0f}%): ampliando presupuesto de contexto a {new_budget} chars para mayor precision."
    else:
        new_budget = cur_budget
        note = f"Presupuesto optimo mantenido ({new_budget} chars, exito {win_rate * 100:.0f}%)."

    m.set_setting("context_max_chars", str(new_budget))
    m.set_setting("last_calibration_runs", str(total_runs))
    return True, f"Auto-Calibracion completada (0 tok): {note}"
