from __future__ import annotations

import re
from pathlib import Path

PATCH_BLOCK_RX = re.compile(
    r"<<<PATCH:\s*([^\r\n>]+?)\s*>>>\s*(.*?)\s*<<<END_PATCH>>>",
    re.DOTALL,
)
HUNK_RX = re.compile(
    r"<<<FIND>>>\r?\n(.*?)\r?\n<<<REPLACE>>>\r?\n(.*?)(?=\r?\n<<<FIND>>>|\Z)",
    re.DOTALL,
)


def _safe_target(workdir: str, rel_path: str) -> Path | None:
    root = Path(workdir).resolve()
    clean = rel_path.strip().replace("\\", "/").lstrip("/")
    if not clean or ".." in Path(clean).parts:
        return None
    target = (root / clean).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    return target


def _normalize_lines(text: str) -> list[str]:
    return [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]


def _replace_with_whitespace_tolerance(content: str, find_block: str, replace_block: str) -> tuple[bool, str]:
    norm_content = content.replace("\r\n", "\n")
    norm_find = find_block.replace("\r\n", "\n")
    norm_replace = replace_block.replace("\r\n", "\n")

    if norm_find in norm_content:
        return True, norm_content.replace(norm_find, norm_replace, 1)

    c_lines = norm_content.split("\n")
    f_lines = _normalize_lines(norm_find)
    if not f_lines:
        return False, norm_content

    window = len(f_lines)
    for idx in range(len(c_lines) - window + 1):
        slice_norm = [ln.rstrip() for ln in c_lines[idx : idx + window]]
        if slice_norm == f_lines:
            r_lines = norm_replace.split("\n")
            merged = c_lines[:idx] + r_lines + c_lines[idx + window :]
            return True, "\n".join(merged)

    return False, norm_content


def apply_surgical_patches(workdir: str, response_text: str) -> tuple[list[str], list[str]]:
    if not workdir or not response_text or "<<<PATCH:" not in response_text:
        return [], []

    patched_files: list[str] = []
    warnings: list[str] = []

    for match in PATCH_BLOCK_RX.finditer(response_text):
        rel_path = match.group(1).strip()
        body = match.group(2)
        target = _safe_target(workdir, rel_path)
        if not target:
            warnings.append(f"Ruta bloqueada por seguridad: {rel_path}")
            continue
        if not target.exists():
            warnings.append(f"Archivo no encontrado para parche quirurgico: {rel_path}")
            continue

        hunks = list(HUNK_RX.finditer(body))
        if not hunks:
            warnings.append(f"Sin bloques FIND/REPLACE validos en {rel_path}")
            continue

        original = target.read_text(encoding="utf-8", errors="ignore")
        updated = original
        applied_any = False

        for h_idx, hunk in enumerate(hunks, 1):
            f_txt = hunk.group(1)
            r_txt = hunk.group(2)
            ok_rep, next_txt = _replace_with_whitespace_tolerance(updated, f_txt, r_txt)
            if ok_rep:
                updated = next_txt
                applied_any = True
            else:
                warnings.append(f"Hunk {h_idx} no coincidio en {rel_path}")

        if applied_any and updated != original:
            target.write_text(updated, encoding="utf-8")
            patched_files.append(rel_path)

    return patched_files, warnings
