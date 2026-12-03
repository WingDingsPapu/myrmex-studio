from __future__ import annotations

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from myrmex.core.paths import APP_ROOT, get_runtime_dir

ROOT = APP_ROOT
WORKTREES_BASE = get_runtime_dir() / "worktrees"
NO_WIN = 0x08000000 if os.name == "nt" else 0


def _git(repo_path: str, args: list[str]) -> tuple[int, str]:
    res = subprocess.run(
        ["git"] + args,
        cwd=repo_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        creationflags=NO_WIN,
    )
    return res.returncode, (res.stdout or res.stderr or "").strip()


def supports_worktrees(repo_path: str) -> bool:
    p = Path(repo_path)
    if not (p / ".git").exists():
        return False
    rc, _ = _git(repo_path, ["rev-parse", "--verify", "HEAD"])
    return rc == 0


def create_task_worktree(repo_path: str, workspace_name: str, task_id: int) -> tuple[str | None, str]:
    WORKTREES_BASE.mkdir(parents=True, exist_ok=True)
    wt_dir = WORKTREES_BASE / f"{workspace_name}_t{task_id}"
    branch_name = f"swarm/{workspace_name}-t{task_id}"
    if wt_dir.exists():
        _git(repo_path, ["worktree", "remove", "--force", str(wt_dir)])
    _git(repo_path, ["branch", "-D", branch_name])

    rc, out = _git(repo_path, ["worktree", "add", "-b", branch_name, str(wt_dir), "HEAD"])
    if rc != 0:
        return None, out
    return str(wt_dir), branch_name


def merge_and_cleanup_worktree(repo_path: str, wt_path: str, branch_name: str, task_id: int) -> tuple[bool, str]:
    _git(wt_path, ["add", "-A"])
    rc_diff, _ = _git(wt_path, ["diff", "--cached", "--quiet"])
    merged_msg = "Sin cambios de archivo."
    if rc_diff != 0:
        _git(wt_path, ["commit", "-m", f"Swarm worktree task {task_id}"])
        rc_m, out_m = _git(repo_path, ["merge", "--no-ff", branch_name, "-m", f"Merge swarm task {task_id}"])
        if rc_m != 0:
            _git(repo_path, ["merge", "--abort"])
            _git(repo_path, ["worktree", "remove", "--force", wt_path])
            _git(repo_path, ["branch", "-D", branch_name])
            return False, f"Conflicto de merge en worktree {branch_name}: {out_m}"
        merged_msg = f"Rama {branch_name} fusionada limpiamente."
    _git(repo_path, ["worktree", "remove", "--force", wt_path])
    _git(repo_path, ["branch", "-D", branch_name])
    return True, merged_msg


def run_parallel_batch(tasks: list, worker_fn, max_workers: int = 2) -> list[dict]:
    results: list[dict] = []
    workers = max(1, min(max_workers, len(tasks), 3))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        fut_map = {pool.submit(worker_fn, t): t for t in tasks}
        for fut in as_completed(fut_map):
            item = fut_map[fut]
            tid = 0
            if isinstance(item, dict):
                tid = int(item.get("id", 0))
            elif isinstance(item, tuple) and item and isinstance(item[0], dict):
                tid = int(item[0].get("id", 0))
            try:
                results.append(fut.result())
            except Exception as exc:
                results.append({"task_id": tid, "ok": False, "quota": "NONE", "out": str(exc)})
    return results
