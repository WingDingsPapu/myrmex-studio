from __future__ import annotations

import re
import shutil
import os
import subprocess
import urllib.request
from html.parser import HTMLParser
from pathlib import Path


class _CleanHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript", "svg", "nav", "footer"}:
            self._skip += 1
        elif self._skip == 0 and t in {"h1", "h2", "h3", "p", "li", "pre", "code", "br", "tr"}:
            self.chunks.append("\n")
            if t in {"h1", "h2", "h3"}:
                self.chunks.append("#" * int(t[1]) + " ")
            elif t == "li":
                self.chunks.append("- ")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "svg", "nav", "footer"} and self._skip > 0:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if self._skip == 0:
            clean = re.sub(r"\s+", " ", data)
            if clean.strip():
                self.chunks.append(clean)


def run_search(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    pattern = raw_args.strip()
    if not pattern:
        return False, "Uso: /search <patron_o_simbolo>"
    root = Path(workspace_path)
    if not root.exists():
        return False, f"Workspace no encontrado: {workspace_path}"

    hits: list[str] = []
    rg = shutil.which("rg")
    if rg:
        res = subprocess.run(
            [rg, "-n", "--no-heading", "--max-count", "4", "-S", pattern, str(root)],
            capture_output=True,
            text=True,
            timeout=20,
         creationflags=(0x08000000 if os.name == 'nt' else 0))
        for ln in (res.stdout or "").splitlines()[:40]:
            rel_ln = ln.replace(str(root) + "\\", "").replace(str(root) + "/", "")
            hits.append(rel_ln[:180])
    else:
        rx = re.compile(pattern, re.IGNORECASE)
        skip = {".git", "node_modules", "target", ".agent_cache", "__pycache__", "dist", "build"}
        exts = {".py", ".rs", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".glsl", ".wgsl", ".json", ".toml", ".md", ".c", ".cpp", ".h"}
        for path in root.rglob("*"):
            if any(p in skip for p in path.parts):
                continue
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            if path.stat().st_size > 500_000:
                continue
            try:
                for lno, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                    if rx.search(line):
                        rel = str(path.relative_to(root)).replace("\\", "/")
                        hits.append(f"{rel}:{lno}: {line.strip()[:120]}")
                        if len(hits) >= 40:
                            break
            except Exception:
                continue
            if len(hits) >= 40:
                break

    if not hits:
        return True, f"Sin coincidencias para '{pattern}' (0 tokens)."

    out_dir = root / ".agent_cache" / "search"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "LAST_SEARCH.md"
    out_file.write_text(
        f"# Busqueda Quirurgica: `{pattern}`\n\n- Coincidencias: {len(hits)}\n\n```text\n" + "\n".join(hits) + "\n```\n",
        encoding="utf-8",
    )
    preview = " | ".join(hits[:3])
    return True, f"{len(hits)} coincidencias -> .agent_cache/search/LAST_SEARCH.md (0 tokens). Top: {preview}"


def run_web_fetch(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    url = raw_args.strip()
    if not url or not (url.startswith("http:") or url.startswith("https:")):
        return False, "Uso: /web <https://url-documentacion>"
    req = urllib.request.Request(url, headers={"User-Agent": "MyrmexCLI/3.6"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw_html = resp.read().decode("utf-8", errors="ignore")
    except Exception as exc:
        return False, f"Error descargando URL: {exc}"

    parser = _CleanHtmlParser()
    parser.feed(raw_html)
    md_body = re.sub(r"\n{3,}", "\n\n", "".join(parser.chunks)).strip()
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", url.split(":", 1)[-1]).strip("_")[:42] or "webdoc"

    out_dir = Path(workspace_path) / ".agent_cache" / "web"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{slug}.md"
    out_file.write_text(f"# Extracto Web Limpio\n\n- Fuente: {url}\n\n{md_body[:35000]}\n", encoding="utf-8")
    saved_pct = max(0, int((1.0 - (len(md_body) / max(1, len(raw_html)))) * 100))
    return True, f"Web -> Markdown ({saved_pct}% ruido HTML eliminado, {len(md_body):,} chars) en .agent_cache/web/{out_file.name} (0 tokens)."