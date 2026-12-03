from __future__ import annotations

import re
from pathlib import Path

FILE_BLOCK_RX = re.compile(
    r"<<<FILE:\s*([^\n>]+?)\s*>>>\n(.*?)<<<END_FILE>>>",
    re.DOTALL,
)


def apply_structured_file_blocks(workdir: str, response_text: str) -> list[str]:
    if not workdir or "<<<FILE:" not in (response_text or ""):
        return []
    root = Path(workdir).resolve()
    written: list[str] = []
    for match in FILE_BLOCK_RX.finditer(response_text):
        rel = match.group(1).strip().strip('"').strip("'").lstrip("/\\")
        body = match.group(2)
        if not rel or ".." in Path(rel).parts:
            continue
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except Exception:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        written.append(rel.replace("\\", "/"))
    return written
