from __future__ import annotations

import csv
import html
import json
import re
import sqlite3
import statistics
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def _resolve_input(workspace_path: str, target: str) -> Path:
    p = Path(target.strip().strip('"').strip("'"))
    if p.is_absolute():
        return p
    return (Path(workspace_path) / p).resolve()


def _extract_docx_stdlib(path: Path) -> str:
    with zipfile.ZipFile(path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    ns = {"w": "http:" + chr(47) * 2 + "schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paras: list[str] = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        if texts:
            paras.append("".join(texts))
    return "\n\n".join(paras)


def _extract_xlsx_stdlib(path: Path) -> list[list[str]]:
    rows: list[list[str]] = []
    with zipfile.ZipFile(path, "r") as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot:
                parts = [el.text for el in si.iter() if el.tag.endswith("}t") and el.text]
                shared.append("".join(parts))
        sheet_names = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not sheet_names:
            return rows
        wroot = ET.fromstring(zf.read(sheet_names[0]))
        for row_el in wroot.iter():
            if not row_el.tag.endswith("}row"):
                continue
            cur_row: list[str] = []
            for c_el in row_el:
                if not c_el.tag.endswith("}c"):
                    continue
                ctype = c_el.attrib.get("t", "")
                val = ""
                for child in c_el:
                    if child.tag.endswith("}v") and child.text is not None:
                        val = child.text
                        break
                    if child.tag.endswith("}is"):
                        val = "".join(t.text for t in child.iter() if t.tag.endswith("}t") and t.text)
                if ctype == "s" and val.isdigit() and int(val) < len(shared):
                    val = shared[int(val)]
                cur_row.append(val)
            if any(x.strip() for x in cur_row):
                rows.append(cur_row)
    return rows


def _rows_to_markdown(rows: list[list[str]], max_rows: int = 200) -> str:
    if not rows:
        return "_Sin filas detectadas._"
    header = [str(c).replace("|", "-") for c in rows[0]]
    width = len(header)
    out = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(":---" for _ in range(width)) + " |",
    ]
    for r in rows[1 : max_rows + 1]:
        padded = [str(r[i]).replace("|", "-") if i < len(r) else "" for i in range(width)]
        out.append("| " + " | ".join(padded) + " |")
    return "\n".join(out)


def convert_to_markdown(workspace_path: str, target_arg: str) -> tuple[bool, str]:
    src = _resolve_input(workspace_path, target_arg)
    if not src.exists() or not src.is_file():
        return False, f"Archivo no encontrado: {src}"

    out_dir = Path(workspace_path) / ".agent_cache" / "office"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{src.stem}.md"
    ext = src.suffix.lower()
    engine = "stdlib"
    md_text = ""

    try:
        from markitdown import MarkItDown

        md_converter = MarkItDown()
        res = md_converter.convert(str(src))
        md_text = str(getattr(res, "text_content", "") or "")
        engine = "MarkItDown"
    except Exception:
        md_text = ""

    if not md_text:
        try:
            if ext == ".docx":
                md_text = _extract_docx_stdlib(src)
            elif ext == ".xlsx":
                md_text = _rows_to_markdown(_extract_xlsx_stdlib(src))
            elif ext in {".csv", ".tsv"}:
                delim = "\t" if ext == ".tsv" else ","
                with src.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
                    rows = list(csv.reader(fh, delimiter=delim))
                md_text = _rows_to_markdown(rows)
            elif ext == ".json":
                obj = json.loads(src.read_text(encoding="utf-8", errors="ignore"))
                md_text = "```json\n" + json.dumps(obj, indent=2, ensure_ascii=False)[:12000] + "\n```"
            elif ext in {".txt", ".md", ".log", ".py", ".rs", ".js", ".ts", ".html"}:
                md_text = src.read_text(encoding="utf-8", errors="ignore")
            else:
                return False, f"Formato '{ext}' requiere MarkItDown instalado (ejecuta: uv pip install markitdown)."
        except Exception as exc:
            return False, f"Error convirtiendo {src.name}: {exc}"

    out_file.write_text(md_text, encoding="utf-8")
    return True, f"Convertido con {engine} -> .agent_cache/office/{out_file.name} ({len(md_text):,} chars, 0 tokens)."


def inspect_data_file(workspace_path: str, target_arg: str) -> tuple[bool, str]:
    src = _resolve_input(workspace_path, target_arg)
    if not src.exists() or not src.is_file():
        return False, f"Archivo no encontrado: {src}"

    ext = src.suffix.lower()
    if ext in {".db", ".sqlite", ".sqlite3"}:
        try:
            conn = sqlite3.connect(str(src))
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            summary_parts = []
            for t in tables[:10]:
                cnt = conn.execute(f"SELECT COUNT(*) FROM \"{t}\"").fetchone()[0]
                summary_parts.append(f"{t}({cnt} filas)")
            conn.close()
            return True, f"SQLite {src.name}: {', '.join(summary_parts) or 'sin tablas'} (0 tokens)."
        except Exception as exc:
            return False, f"Error leyendo SQLite: {exc}"

    rows: list[list[str]] = []
    try:
        if ext in {".csv", ".tsv"}:
            delim = "\t" if ext == ".tsv" else ","
            with src.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
                rows = list(csv.reader(fh, delimiter=delim))
        elif ext == ".xlsx":
            try:
                import openpyxl

                wb = openpyxl.load_workbook(str(src), read_only=True, data_only=True)
                ws = wb.active
                for r in ws.iter_rows(values_only=True):
                    rows.append(["" if v is None else str(v) for v in r])
                wb.close()
            except Exception:
                rows = _extract_xlsx_stdlib(src)
        elif ext == ".json":
            obj = json.loads(src.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(obj, list) and obj and isinstance(obj[0], dict):
                keys = list(obj[0].keys())
                rows.append(keys)
                for item in obj:
                    rows.append([str(item.get(k, "")) for k in keys])
            else:
                return True, f"JSON {src.name}: tipo {type(obj).__name__}, {len(obj) if hasattr(obj, '__len__') else 1} elementos."
        else:
            return False, f"Usa inspect con .csv, .tsv, .xlsx, .json o .db (recibido: {ext})."
    except Exception as exc:
        return False, f"Error inspeccionando {src.name}: {exc}"

    if not rows:
        return False, f"{src.name} no contiene filas legibles."

    headers = rows[0]
    data_rows = rows[1:]
    num_summaries: list[str] = []
    for col_idx, col_name in enumerate(headers[:8]):
        vals: list[float] = []
        for r in data_rows:
            if col_idx < len(r):
                raw_v = r[col_idx].strip().replace(",", "")
                try:
                    vals.append(float(raw_v))
                except ValueError:
                    pass
        if len(vals) >= max(2, len(data_rows) // 2):
            avg = statistics.mean(vals)
            num_summaries.append(f"{col_name}[min={min(vals):.2f}, med={avg:.2f}, max={max(vals):.2f}]")

    out_dir = Path(workspace_path) / ".agent_cache" / "office"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"perfil_{src.stem}.md"
    md_lines = [
        f"# Perfil de Datos: {src.name}",
        "",
        f"- Filas de datos: {len(data_rows)}",
        f"- Columnas ({len(headers)}): {', '.join(headers)}",
        f"- Metricas numericas: {'; '.join(num_summaries) if num_summaries else 'sin columnas numericas dominantes'}",
        "",
        "## Vista Previa (Primeras 15 filas)",
        "",
        _rows_to_markdown(rows[:16], 15),
    ]
    report.write_text("\n".join(md_lines), encoding="utf-8")
    stat_txt = " | ".join(num_summaries[:3]) if num_summaries else f"Cols: {', '.join(headers[:6])}"
    return True, f"{src.name}: {len(data_rows)} filas, {len(headers)} cols. {stat_txt} -> .agent_cache/office/{report.name}"


def export_csv_to_xlsx(workspace_path: str, target_arg: str) -> tuple[bool, str]:
    src = _resolve_input(workspace_path, target_arg)
    if not src.exists():
        return False, f"Archivo no encontrado: {src}"
    try:
        import openpyxl
        from openpyxl.styles import Font
    except Exception:
        return False, "Falta openpyxl. Instala con: uv pip install openpyxl"

    out_dir = Path(workspace_path) / ".agent_cache" / "office"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_xlsx = out_dir / f"{src.stem}.xlsx"

    delim = "\t" if src.suffix.lower() == ".tsv" else ","
    with src.open("r", encoding="utf-8", errors="ignore", newline="") as fh:
        rows = list(csv.reader(fh, delimiter=delim))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = src.stem[:28] or "Datos"
    for r_idx, row in enumerate(rows, 1):
        ws.append(row)
        if r_idx == 1:
            for c_idx in range(1, len(row) + 1):
                ws.cell(row=1, column=c_idx).font = Font(bold=True)
    wb.save(str(out_xlsx))
    return True, f"Excel generado: .agent_cache/office/{out_xlsx.name} ({len(rows)} filas, 0 tokens)."


def _write_minimal_docx(out_path: Path, title: str, paragraphs: list[str]) -> None:
    ns_w = "http:" + chr(47) * 2 + "schemas.openxmlformats.org/wordprocessingml/2006/main"
    ns_ct = "http:" + chr(47) * 2 + "schemas.openxmlformats.org/package/2006/content-types"
    ns_rel = "http:" + chr(47) * 2 + "schemas.openxmlformats.org/package/2006/relationships"
    ns_doc = "http:" + chr(47) * 2 + "schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"

    content_types = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Types xmlns="{ns_ct}">'
        f'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        f"</Types>"
    )
    rels = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{ns_rel}">'
        f'<Relationship Id="rId1" Type="{ns_doc}" Target="word/document.xml"/>'
        f"</Relationships>"
    )
    p_xml = [f"<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>{html.escape(title)}</w:t></w:r></w:p>"]
    for para in paragraphs:
        clean = para.strip()
        if clean:
            p_xml.append(f"<w:p><w:r><w:t>{html.escape(clean)}</w:t></w:r></w:p>")
    doc_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{ns_w}"><w:body>{"".join(p_xml)}</w:body></w:document>'
    )
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)


def build_docx_report(workspace_path: str, raw_spec: str) -> tuple[bool, str]:
    out_dir = Path(workspace_path) / ".agent_cache" / "office"
    out_dir.mkdir(parents=True, exist_ok=True)
    spec = raw_spec.strip()
    if not spec:
        return False, "Uso: /office docx <archivo.md> | /office docx <Titulo> | <Contenido>"

    maybe_file = _resolve_input(workspace_path, spec)
    if maybe_file.exists() and maybe_file.is_file():
        title = maybe_file.stem.replace("_", " ").title()
        lines = [ln.lstrip("#").strip() for ln in maybe_file.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", maybe_file.stem).strip("_")[:40] or "documento"
    elif "|" in spec:
        t_part, c_part = spec.split("|", 1)
        title = t_part.strip() or "Reporte Myrmex"
        lines = [ln.strip() for ln in c_part.strip().splitlines() if ln.strip()]
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", title.lower()).strip("_")[:40] or "reporte"
    else:
        title = spec[:80]
        lines = [f"Documento generado localmente por Myrmex CLI ({datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')})."]
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", title.lower()).strip("_")[:40] or "reporte"

    out_docx = out_dir / f"{slug}.docx"
    engine = "stdlib-OOXML"
    try:
        from docx import Document

        doc = Document()
        doc.add_heading(title, level=1)
        for para in lines:
            doc.add_paragraph(para)
        doc.save(str(out_docx))
        engine = "python-docx"
    except Exception:
        _write_minimal_docx(out_docx, title, lines)

    return True, f"Word generado ({engine}): .agent_cache/office/{out_docx.name} (0 tokens)."


def run_office(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    trimmed = raw_args.strip()
    if not trimmed:
        return False, "Uso: /office convert <archivo> | /office inspect <csv/xlsx/json/db> | /office xlsx <csv> | /office docx <md o titulo|texto> | /office list"

    parts = trimmed.split(None, 1)
    sub = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""

    if sub == "list":
        out_dir = Path(workspace_path) / ".agent_cache" / "office"
        files = sorted(out_dir.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
        if not files:
            return True, "No hay archivos generados en .agent_cache/office."
        return True, f"Archivos ofimaticos ({len(files)}): " + ", ".join(f.name for f in files[:10])
    if sub == "convert" and rest:
        return convert_to_markdown(workspace_path, rest)
    if sub == "inspect" and rest:
        return inspect_data_file(workspace_path, rest)
    if sub == "xlsx" and rest:
        return export_csv_to_xlsx(workspace_path, rest)
    if sub == "docx" and rest:
        return build_docx_report(workspace_path, rest)
    return False, "Subcomando invalido. Usa: convert, inspect, xlsx, docx o list."