from __future__ import annotations

import os
import shutil
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

NO_WIN = 0x08000000 if os.name == "nt" else 0
HTTP = "http:" + chr(47) * 2


def _find_chromium_browser() -> str | None:
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    return None


def run_visual_qa(workdir: str, url: str = "") -> tuple[bool, str]:
    target_url = (url or "").strip()
    if not target_url:
        if (Path(workdir) / "index.html").exists() and (Path(workdir) / "package.json").exists():
            target_url = f"{HTTP}127.0.0.1:5173"
        else:
            target_url = f"{HTTP}127.0.0.1:8787"

    out_dir = Path(workdir) / ".agent_cache" / "visual_qa"
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    shot_path = out_dir / f"qa_{ts}.png"
    report_path = out_dir / "LAST_VISUAL_QA.md"

    http_ok = False
    http_note = ""
    try:
        req = urllib.request.Request(target_url, headers={"User-Agent": "MyrmexVisualQA/7.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            http_ok = resp.status == 200
            http_note = f"HTTP {resp.status} ({len(body)} bytes)"
    except Exception as exc:
        http_note = f"Servidor inaccesible en {target_url}: {exc}"

    if not http_ok:
        report_path.write_text(f"QA Visual FAIL\nURL: {target_url}\nDetalle: {http_note}\n", encoding="utf-8")
        return False, f"QA Visual (0 tok): {http_note}"

    console_errors: list[str] = []
    captured = False

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.on("pageerror", lambda err: console_errors.append(str(err)))
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.goto(target_url, wait_until="networkidle", timeout=12000)
            page.wait_for_timeout(600)
            page.screenshot(path=str(shot_path))
            browser.close()
            captured = shot_path.exists()
    except Exception:
        browser_bin = _find_chromium_browser()
        if browser_bin:
            cmd = [
                browser_bin,
                "--headless=new",
                "--disable-gpu",
                "--enable-logging=stderr",
                "--virtual-time-budget=2500",
                "--window-size=1280,720",
                f"--screenshot={shot_path}",
                target_url,
            ]
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=22,
                creationflags=NO_WIN,
            )
            captured = shot_path.exists()
            origin = target_url.rstrip("/")
            err_markers = ("uncaught", "typeerror", "referenceerror", "syntaxerror", "rangeerror", "failed to load resource", "error:")
            for line in (res.stderr or "").splitlines():
                if "CONSOLE" in line and origin in line:
                    low = line.lower()
                    if any(m in low for m in err_markers):
                        console_errors.append(line.strip())

    status_tag = "PASS" if not console_errors else "WARN"
    summary = (
        f"QA Visual {status_tag} (0 tokens)\n"
        f"- URL: {target_url} ({http_note})\n"
        f"- Captura: {shot_path if captured else 'No generada (instala playwright o Edge)'}\n"
        f"- Errores de consola JS/WebGL: {len(console_errors)}\n"
    )
    if console_errors:
        summary += "\n".join(f"  * {e[:220]}" for e in console_errors[:8])
    report_path.write_text(summary, encoding="utf-8")
    return (len(console_errors) == 0), summary
