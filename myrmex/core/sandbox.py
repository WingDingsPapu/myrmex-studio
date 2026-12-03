from __future__ import annotations

import subprocess
from pathlib import Path


def _run_git(args: list[str], cwd: Path) -> tuple[int, str]:
    res = subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=True)
    return res.returncode, (res.stdout + "\n" + res.stderr).strip()


def prepare_workspace(repo_path: str) -> None:
    root = Path(repo_path)
    if not (root / ".git").exists():
        return
    if (root / ".git" / "rebase-merge").exists() or (root / ".git" / "rebase-apply").exists():
        _run_git(["rebase", "--abort"], root)
    rc, status = _run_git(["status", "--porcelain"], root)
    if rc == 0 and not status:
        rc_b, branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], root)
        if rc_b == 0 and branch:
            _run_git(["pull", "--rebase", "origin", branch], root)


def create_checkpoint(repo_path: str) -> str:
    root = Path(repo_path)
    if not (root / ".git").exists():
        return ""
    rc, sha = _run_git(["rev-parse", "HEAD"], root)
    return sha.strip() if rc == 0 else ""


def rollback_uncommitted(repo_path: str) -> None:
    root = Path(repo_path)
    if not (root / ".git").exists():
        return
    _run_git(["reset", "--hard", "HEAD"], root)
    _run_git(["clean", "-fd"], root)


def commit_and_push(repo_path: str, message: str) -> tuple[bool, str]:
    root = Path(repo_path)
    if not (root / ".git").exists():
        return True, "Carpeta sin Git; cambios guardados localmente."
    rc_s, status = _run_git(["status", "--porcelain"], root)
    if rc_s == 0 and not status:
        return True, "Sin cambios nuevos para commitear."

    _run_git(["add", "-A"], root)
    rc_c, out_c = _run_git(["commit", "-m", message], root)
    if rc_c != 0:
        return False, f"Fallo git commit: {out_c[-200:]}"

    rc_b, branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], root)
    branch_name = branch.strip() if rc_b == 0 and branch.strip() else "main"
    rc_p, out_p = _run_git(["push", "origin", branch_name], root)
    rc_h, short_sha = _run_git(["rev-parse", "--short", "HEAD"], root)
    if rc_p == 0:
        return True, f"Commit {short_sha.strip()} subido a origin/{branch_name}."
    return True, f"Commit local {short_sha.strip()} guardado (push remoto pendiente: {out_p[-120:]})."