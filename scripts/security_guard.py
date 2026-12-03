from __future__ import annotations

import re
import subprocess
from pathlib import Path

BLOCKED_FILENAME_PATTERNS = (
    re.compile(r"(^|/)secrets\.(json|enc|txt)$", re.I),
    re.compile(r"\.(db|db-wal|db-shm|sqlite|sqlite3|key|pem|p12)$", re.I),
    re.compile(r"(^|/)\.env(\..+)?$", re.I),
    re.compile(r"(^|/)(runtime|\.agent_cache|reference)/", re.I),
    re.compile(r"(^|/)(PUBLICAR_|APLICAR_).*\.bat$", re.I),
)

ALLOWED_EXACT = {".env.example"}

SECRET_CONTENT_PATTERNS = (
    ("Google/Gemini API Key", re.compile(r"AIza[0-9A-Za-z\-_]{30,}")),
    ("OpenAI/Anthropic Key", re.compile(r"sk-(?:ant-|proj-)?[A-Za-z0-9\-_]{24,}")),
    ("Groq API Key", re.compile(r"gsk_[A-Za-z0-9]{24,}")),
    ("GitHub Token", re.compile(r"gh[pousr]_[A-Za-z0-9]{24,}")),
    ("OpenRouter Key", re.compile(r"sk-or-v1-[A-Za-z0-9]{24,}")),
    ("Personal Windows User Path", re.compile(r"Users[/\\]+Josue", re.I)),
    ("Hardcoded Legacy Root", re.compile(r"C:\\+agente-autonomo|C:/agente-autonomo", re.I)),
)


def scan_staged_files(repo_root: Path | None = None) -> tuple[bool, list[str]]:
    root = repo_root or Path.cwd()
    res = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        return True, []
    files = [f.strip().replace("\\", "/") for f in (res.stdout or "").splitlines() if f.strip()]
    return scan_file_list(root, files)


def scan_file_list(root: Path, rel_files: list[str]) -> tuple[bool, list[str]]:
    violations: list[str] = []
    for rel in rel_files:
        norm = rel.replace("\\", "/").lstrip("/")
        if Path(norm).name in ALLOWED_EXACT:
            continue
        if norm == "scripts/security_guard.py" or norm.startswith("tests/") or "__pycache__/" in norm:
            continue
        for pat in BLOCKED_FILENAME_PATTERNS:
            if pat.search(norm):
                violations.append(f"[ARCHIVO BLOQUEADO] {norm}")
                break
        fp = root / norm
        if not fp.exists() or not fp.is_file() or fp.stat().st_size > 2_000_000:
            continue
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for label, cpat in SECRET_CONTENT_PATTERNS:
            if cpat.search(text):
                violations.append(f"[SECRETO/RUTA PERSONAL: {label}] en {norm}")
    return len(violations) == 0, violations


def main() -> int:
    ok, issues = scan_staged_files()
    if ok:
        return 0
    print("\n[MYRMEX SECURITY GUARD] Commit bloqueado para proteger tu privacidad:")
    for item in issues:
        print(f"  - {item}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
