from __future__ import annotations

import json
import os
import py_compile
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from myrmex.core.paths import APP_ROOT

ROOT = APP_ROOT
CANARY_PORT = 8799
NO_WIN = 0x08000000 if os.name == "nt" else 0
HTTP = "http:" + chr(47) * 2


def _run_git(args: list[str], cwd: Path = ROOT) -> tuple[int, str]:
    try:
        res = subprocess.run(
            ["git"] + args,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=NO_WIN,
        )
        return res.returncode, (res.stdout or res.stderr or "").strip()
    except FileNotFoundError:
        return 1, "git no disponible"


def current_branch(cwd: Path = ROOT) -> str:
    rc, out = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd)
    return out.strip() if rc == 0 else "main"


def compile_all_modules(root: Path = ROOT) -> tuple[bool, str]:
    errors: list[str] = []
    for sub in ("myrmex/core", "myrmex/ui", "myrmex/skills", "myrmex/gates"):
        d = root / sub
        if not d.exists():
            continue
        for pyf in sorted(d.glob("*.py")):
            try:
                py_compile.compile(str(pyf), doraise=True)
            except Exception as exc:
                errors.append(f"{sub}/{pyf.name}: {exc}")
    if errors:
        return False, "\n".join(errors)
    return True, "Todos los modulos de myrmex/ compilan sin errores."


def _probe_canary_server(port: int) -> tuple[bool, str]:
    json_endpoints = (
        "/api/desktop/bootstrap",
        "/api/state",
        "/api/bootstrap",
    )
    last_err = "Sin respuesta HTTP"
    for ep in json_endpoints:
        url = f"{HTTP}127.0.0.1:{port}{ep}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MyrmexCanary/7.1"})
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                if resp.status == 200:
                    raw = resp.read().decode("utf-8", errors="ignore").strip()
                    if raw.startswith("{"):
                        payload = json.loads(raw)
                        if isinstance(payload, dict):
                            return True, f"HTTP 200 + JSON valido en {ep}"
        except Exception as exc:
            last_err = f"{ep}: {exc}"

    root_url = f"{HTTP}127.0.0.1:{port}/"
    try:
        req = urllib.request.Request(root_url, headers={"User-Agent": "MyrmexCanary/7.1"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            if resp.status == 200:
                body = resp.read().decode("utf-8", errors="ignore")
                if len(body) > 120 and ("myrmex" in body.lower() or "<!doctype html" in body.lower() or "<html" in body.lower()):
                    return True, "HTTP 200 + interfaz HTML valida en /"
    except Exception as exc:
        last_err = f"/: {exc}"

    return False, last_err


def run_canary_boot_test(auto_rollback: bool = False) -> tuple[bool, str]:
    ok_c, msg_c = compile_all_modules(ROOT)
    if not ok_c:
        if auto_rollback:
            rollback_self_evolution()
        return False, f"Canary fallo en compilacion:\n{msg_c}"

    env = os.environ.copy()
    env["MYRMEX_PORT"] = str(CANARY_PORT)
    env["MYRMEX_CANARY"] = "1"

    with tempfile.NamedTemporaryFile(mode="w+", encoding="utf-8", delete=False) as ferr:
        err_path = Path(ferr.name)

    proc = None
    try:
        with err_path.open("w", encoding="utf-8", errors="ignore") as e_fh:
            proc = subprocess.Popen(
                [sys.executable, "-m", "myrmex.ui.anthill_web"],
                cwd=str(ROOT),
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=e_fh,
                creationflags=NO_WIN,
            )

            deadline = time.time() + 10.0
            last_err = ""
            passed = False
            pass_detail = ""

            while time.time() < deadline:
                if proc.poll() is not None:
                    last_err = f"El servidor Canary cerro prematuramente (rc={proc.returncode})."
                    break
                ok_p, detail_p = _probe_canary_server(CANARY_PORT)
                if ok_p:
                    passed = True
                    pass_detail = detail_p
                    break
                last_err = detail_p
                time.sleep(0.35)

        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()

        trace = err_path.read_text(encoding="utf-8", errors="ignore").strip()[-800:]
        if passed:
            return True, f"Canary Boot PASS ({pass_detail} en puerto {CANARY_PORT} a 0 tokens)."

        if auto_rollback:
            rb_msg = rollback_self_evolution()
            return False, f"Canary Boot FAIL: {last_err}\n{trace}\n{rb_msg}"
        return False, f"Canary Boot FAIL: {last_err}\n{trace}"
    finally:
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        err_path.unlink(missing_ok=True)


def rollback_self_evolution() -> str:
    br = current_branch(ROOT)
    if br != "dev/auto-mejora":
        return f"Rollback omitido: rama actual '{br}' no es dev/auto-mejora."
    _run_git(["reset", "--hard", "HEAD"], ROOT)
    _run_git(["clean", "-fd", "myrmex"], ROOT)
    return "Auto-Rollback ejecutado limpiamente sobre dev/auto-mejora."


def get_evolution_diff() -> dict:
    br = current_branch(ROOT)
    rc_s, stat_out = _run_git(["diff", "--stat", "main..dev/auto-mejora"], ROOT)
    rc_w, wt_stat = _run_git(["status", "-s", "myrmex"], ROOT)
    rc_d, diff_txt = _run_git(["diff", "main", "--", "myrmex"], ROOT)
    has_changes = bool((stat_out or "").strip() or (wt_stat or "").strip())
    return {
        "branch": br,
        "has_changes": has_changes,
        "stat": stat_out if rc_s == 0 else "",
        "working_tree": wt_stat if rc_w == 0 else "",
        "diff": (diff_txt or "")[:12000] if rc_d == 0 else "",
    }


def approve_and_merge_evolution() -> tuple[bool, str]:
    ok_can, msg_can = run_canary_boot_test(auto_rollback=False)
    if not ok_can:
        return False, f"Merge bloqueado por Canary Guard: {msg_can}"

    _run_git(["checkout", "dev/auto-mejora"], ROOT)
    _run_git(["add", "myrmex", "VERSION.json"], ROOT)
    _run_git(["commit", "-m", "Auto-evolucion aprobada desde Myrmex Studio"], ROOT)
    rc_c, out_c = _run_git(["checkout", "main"], ROOT)
    if rc_c != 0:
        return False, f"No se pudo cambiar a main: {out_c}"
    rc_m, out_m = _run_git(["merge", "--no-ff", "dev/auto-mejora", "-m", "Merge dev/auto-mejora verificado por Canary"], ROOT)
    if rc_m != 0:
        _run_git(["merge", "--abort"], ROOT)
        _run_git(["checkout", "dev/auto-mejora"], ROOT)
        return False, f"Conflicto al fusionar en main: {out_m}"
    _run_git(["checkout", "-B", "dev/auto-mejora"], ROOT)
    return True, "Cambios verificados por Canary y fusionados en main con exito. Rama dev/auto-mejora resincronizada."


def discard_evolution() -> tuple[bool, str]:
    _run_git(["reset", "--hard", "HEAD"], ROOT)
    rc, out = _run_git(["checkout", "-B", "dev/auto-mejora", "main"], ROOT)
    if rc != 0:
        return False, f"Error descartando cambios: {out}"
    _run_git(["clean", "-fd", "myrmex"], ROOT)
    return True, "Experimento descartado: dev/auto-mejora restaurada al estado exacto de main."
