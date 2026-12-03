from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

HTTPS = "https:" + chr(47) * 2
HTTP = "http:" + chr(47) * 2
UA = "MyrmexCLI/3.2 (AcademicResearchAgent; mailto:myrmex@localhost)"


def _http_get(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, application/xml, text/xml"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _clean_text(text: str, limit: int = 240) -> str:
    compact = re.sub(r"\s+", " ", (text or "")).strip()
    return compact[:limit] + ("..." if len(compact) > limit else "")


def search_arxiv(query: str, limit: int = 4) -> list[dict]:
    q = urllib.parse.quote(query)
    url = f"{HTTPS}export.arxiv.org/api/query?search_query=all:{q}&start=0&max_results={limit}"
    results: list[dict] = []
    try:
        raw = _http_get(url, timeout=14)
        root = ET.fromstring(raw)
        ns = {"a": f"{HTTP}www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns):
            title = _clean_text(entry.findtext("a:title", "", ns), 180)
            summary = _clean_text(entry.findtext("a:summary", "", ns), 260)
            link = (entry.findtext("a:id", "", ns) or "").strip()
            pub = (entry.findtext("a:published", "", ns) or "")[:4]
            authors = [a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns)][:3]
            if title:
                results.append(
                    {
                        "source": "arXiv",
                        "title": title,
                        "year": pub or "N/A",
                        "authors": ", ".join(x for x in authors if x) or "N/A",
                        "citations": "-",
                        "url": link,
                        "abstract": summary,
                    }
                )
    except Exception:
        return results
    return results


def search_openalex(query: str, limit: int = 4) -> list[dict]:
    q = urllib.parse.quote(query)
    url = f"{HTTPS}api.openalex.org/works?search={q}&per-page={limit}"
    results: list[dict] = []
    try:
        data = json.loads(_http_get(url, timeout=12))
        for item in data.get("results") or []:
            title = _clean_text(item.get("display_name") or item.get("title") or "", 180)
            year = str(item.get("publication_year") or "N/A")
            cites = str(item.get("cited_by_count") or 0)
            doi = item.get("doi") or ""
            loc = item.get("primary_location") or {}
            link = doi or loc.get("landing_page_url") or item.get("id") or ""
            auths = []
            for au in (item.get("authorships") or [])[:3]:
                name = ((au.get("author") or {}).get("display_name") or "").strip()
                if name:
                    auths.append(name)
            if title:
                results.append(
                    {
                        "source": "OpenAlex",
                        "title": title,
                        "year": year,
                        "authors": ", ".join(auths) or "N/A",
                        "citations": cites,
                        "url": link,
                        "abstract": "",
                    }
                )
    except Exception:
        return results
    return results


def search_pubmed(query: str, limit: int = 4) -> list[dict]:
    q = urllib.parse.quote(query)
    esearch_url = f"{HTTPS}eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term={q}&retmax={limit}&retmode=json"
    results: list[dict] = []
    try:
        data = json.loads(_http_get(esearch_url, timeout=12))
        idlist = (data.get("esearchresult") or {}).get("idlist") or []
        if not idlist:
            return results
        ids = ",".join(idlist[:limit])
        esum_url = f"{HTTPS}eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id={ids}&retmode=json"
        sdata = json.loads(_http_get(esum_url, timeout=12))
        res_map = sdata.get("result") or {}
        for pmid in idlist[:limit]:
            rec = res_map.get(pmid) or {}
            title = _clean_text(rec.get("title") or "", 180)
            pubdate = str(rec.get("pubdate") or "")[:4] or "N/A"
            auths = [str(a.get("name") or "") for a in (rec.get("authors") or [])[:3] if a.get("name")]
            journal = str(rec.get("source") or "")
            if title:
                results.append(
                    {
                        "source": "PubMed",
                        "title": title,
                        "year": pubdate,
                        "authors": ", ".join(auths) or "N/A",
                        "citations": "-",
                        "url": f"{HTTPS}pubmed.ncbi.nlm.nih.gov/{pmid}/",
                        "abstract": f"Revista: {journal}" if journal else "",
                    }
                )
    except Exception:
        return results
    return results


def search_semantic_scholar(query: str, limit: int = 4) -> list[dict]:
    q = urllib.parse.quote(query)
    url = f"{HTTPS}api.semanticscholar.org/graph/v1/paper/search?query={q}&limit={limit}&fields=title,year,citationCount,authors,url,abstract"
    results: list[dict] = []
    try:
        data = json.loads(_http_get(url, timeout=10))
        for item in data.get("data") or []:
            title = _clean_text(item.get("title") or "", 180)
            year = str(item.get("year") or "N/A")
            cites = str(item.get("citationCount") or 0)
            auths = [str(a.get("name") or "") for a in (item.get("authors") or [])[:3] if a.get("name")]
            if title:
                results.append(
                    {
                        "source": "SemanticScholar",
                        "title": title,
                        "year": year,
                        "authors": ", ".join(auths) or "N/A",
                        "citations": cites,
                        "url": str(item.get("url") or ""),
                        "abstract": _clean_text(item.get("abstract") or "", 240),
                    }
                )
    except Exception:
        return results
    return results


def _slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return clean[:42] or "consulta"


def run_research(workspace_path: str, raw_args: str) -> tuple[bool, str]:
    out_dir = Path(workspace_path) / ".agent_cache" / "research"
    out_dir.mkdir(parents=True, exist_ok=True)
    trimmed = raw_args.strip()
    if not trimmed:
        return False, "Uso: /research <tema> | /research <arxiv|openalex|pubmed|s2> <tema> | /research list"

    if trimmed.lower() == "list":
        files = sorted(out_dir.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            return True, "No hay dossiers de investigacion guardados aun en .agent_cache/research."
        names = ", ".join(f.name for f in files[:8])
        return True, f"Dossiers ({len(files)}): {names}"

    parts = trimmed.split(None, 1)
    source_filter = parts[0].lower() if len(parts) == 2 and parts[0].lower() in {"arxiv", "openalex", "pubmed", "s2"} else "all"
    query = parts[1].strip() if source_filter != "all" else trimmed

    items: list[dict] = []
    if source_filter in {"all", "arxiv"}:
        items.extend(search_arxiv(query, 4 if source_filter == "all" else 8))
    if source_filter in {"all", "openalex"}:
        items.extend(search_openalex(query, 4 if source_filter == "all" else 8))
    if source_filter in {"all", "pubmed"}:
        items.extend(search_pubmed(query, 3 if source_filter == "all" else 8))
    if source_filter in {"all", "s2"}:
        items.extend(search_semantic_scholar(query, 3 if source_filter == "all" else 8))

    seen: set[str] = set()
    unique: list[dict] = []
    for it in items:
        key = re.sub(r"[^a-z0-9]", "", it["title"].lower())[:64]
        if key and key not in seen:
            seen.add(key)
            unique.append(it)

    if not unique:
        return False, f"Sin resultados academicos para '{query}' (verifica conexion a internet o prueba otra palabra clave)."

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    report_path = out_dir / f"{ts}_{_slugify(query)}.md"
    lines = [
        f"# Dossier Academico: {query}",
        "",
        f"- Fecha UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}",
        f"- Fuentes consultadas: {source_filter}",
        f"- Articulos unicos encontrados: {len(unique)}",
        "",
        "| # | Fuente | Ano | Citas | Titulo |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for idx, rec in enumerate(unique, 1):
        safe_title = rec["title"].replace("|", "-")
        lines.append(f"| {idx} | {rec['source']} | {rec['year']} | {rec['citations']} | {safe_title} |")

    lines.append("")
    for idx, rec in enumerate(unique, 1):
        lines.append(f"## {idx}. {rec['title']}")
        lines.append(f"- **Fuente:** {rec['source']} ({rec['year']}) · **Citas:** {rec['citations']}")
        lines.append(f"- **Autores:** {rec['authors']}")
        if rec["url"]:
            lines.append(f"- **Enlace:** {rec['url']}")
        if rec["abstract"]:
            lines.append(f"- **Resumen:** {rec['abstract']}")
        lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    top_preview = " | ".join(f"[{r['source']}] {r['title'][:52]} ({r['year']})" for r in unique[:3])
    rel = f".agent_cache/research/{report_path.name}"
    return True, f"{len(unique)} articulos guardados en {rel} (0 tokens). Top: {top_preview}"