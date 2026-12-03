from __future__ import annotations

import json
import math
import re
import sqlite3
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core.paths import APP_ROOT, get_profile_db_path

ROOT = APP_ROOT
DB_PATH: Path | None = None
HTTP = "http:" + chr(47) * 2
OLLAMA_EMBED_URL = f"{HTTP}127.0.0.1:11434/api/embeddings"


def _conn() -> sqlite3.Connection:
    target = Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(target), timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _has_fts5(con: sqlite3.Connection) -> bool:
    try:
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _fts5_probe USING fts5(x)")
        con.execute("DROP TABLE IF EXISTS _fts5_probe")
        return True
    except Exception:
        return False


def ensure_semantic_tables() -> bool:
    con = _conn()
    fts_ok = False
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS semantic_notes ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "workspace TEXT NOT NULL, "
            "topic TEXT NOT NULL, "
            "content TEXT NOT NULL, "
            "tags TEXT NOT NULL DEFAULT '', "
            "embedding TEXT NOT NULL DEFAULT '', "
            "created_at TEXT NOT NULL)"
        )
        fts_ok = _has_fts5(con)
        if fts_ok:
            con.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS semantic_notes_fts USING fts5("
                "workspace, topic, content, tags, content='semantic_notes', content_rowid='id')"
            )
            con.execute(
                "CREATE TRIGGER IF NOT EXISTS semantic_notes_ai AFTER INSERT ON semantic_notes BEGIN "
                "INSERT INTO semantic_notes_fts(rowid, workspace, topic, content, tags) "
                "VALUES (new.id, new.workspace, new.topic, new.content, new.tags); END;"
            )
            con.execute(
                "CREATE TRIGGER IF NOT EXISTS semantic_notes_ad AFTER DELETE ON semantic_notes BEGIN "
                "INSERT INTO semantic_notes_fts(semantic_notes_fts, rowid, workspace, topic, content, tags) "
                "VALUES ('delete', old.id, old.workspace, old.topic, old.content, old.tags); END;"
            )
        con.commit()
    finally:
        con.close()
    return fts_ok


def _try_ollama_embedding(text: str) -> list[float]:
    try:
        payload = json.dumps({"model": "nomic-embed-text", "prompt": text[:1500]}).encode("utf-8")
        req = urllib.request.Request(
            OLLAMA_EMBED_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            vec = data.get("embedding")
            if isinstance(vec, list) and len(vec) >= 16:
                return [float(x) for x in vec]
    except Exception:
        pass
    return []


def _cosine_sim(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def remember_note(workspace: str, topic: str, content: str, tags: str = "") -> tuple[bool, str]:
    ensure_semantic_tables()
    ws = (workspace or "global").strip()
    tp = (topic or "decision").strip()[:120]
    ct = (content or "").strip()[:1200]
    if len(ct) < 4:
        return False, "La nota debe tener al menos 4 caracteres."
    vec = _try_ollama_embedding(f"{tp} {ct}")
    vec_str = json.dumps(vec) if vec else ""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    con = _conn()
    try:
        con.execute(
            "INSERT INTO semantic_notes (workspace, topic, content, tags, embedding, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (ws, tp, ct, (tags or "").strip()[:160], vec_str, now),
        )
        con.commit()
    finally:
        con.close()
    mode = "FTS5 + Embedding Ollama" if vec else "FTS5 0-tok"
    return True, f"Memoria guardada ({mode}) en '{ws}': [{tp}]"


def recall_notes(workspace: str, query: str, limit: int = 4) -> list[dict]:
    fts_ok = ensure_semantic_tables()
    ws = (workspace or "global").strip()
    q_clean = " ".join(re.findall(r"[A-Za-z0-9_]{3,}", (query or "").lower())[:8])
    con = _conn()
    rows: list[dict] = []
    try:
        if fts_ok and q_clean:
            fts_expr = " OR ".join(q_clean.split())
            try:
                cur = con.execute(
                    "SELECT n.id, n.workspace, n.topic, n.content, n.tags, n.embedding, n.created_at "
                    "FROM semantic_notes_fts f JOIN semantic_notes n ON n.id = f.rowid "
                    "WHERE semantic_notes_fts MATCH ? AND (n.workspace = ? OR n.workspace = 'global') "
                    "ORDER BY bm25(semantic_notes_fts) LIMIT ?",
                    (fts_expr, ws, limit * 2),
                )
                rows = [dict(r) for r in cur.fetchall()]
            except Exception:
                rows = []

        if not rows:
            cur = con.execute(
                "SELECT id, workspace, topic, content, tags, embedding, created_at "
                "FROM semantic_notes WHERE workspace = ? OR workspace = 'global' "
                "ORDER BY id DESC LIMIT 30",
                (ws,),
            )
            all_rows = [dict(r) for r in cur.fetchall()]
            q_terms = set(q_clean.split())
            if q_terms:
                scored = []
                for r in all_rows:
                    hay = f"{r['topic']} {r['content']} {r['tags']}".lower()
                    hits = sum(1 for t in q_terms if t in hay)
                    if hits > 0:
                        scored.append((hits, r))
                scored.sort(key=lambda x: -x[0])
                rows = [r for _, r in scored[: limit * 2]]
            else:
                rows = all_rows[:limit]
    finally:
        con.close()

    if rows and any(r.get("embedding") for r in rows):
        q_vec = _try_ollama_embedding(query)
        if q_vec:
            def _score_row(r: dict) -> float:
                try:
                    rv = json.loads(r["embedding"]) if r.get("embedding") else []
                except Exception:
                    rv = []
                return _cosine_sim(q_vec, rv)
            rows.sort(key=_score_row, reverse=True)

    return [{k: v for k, v in r.items() if k != "embedding"} for r in rows[:limit]]


def count_semantic_notes(workspace: str = "") -> int:
    ensure_semantic_tables()
    con = _conn()
    try:
        if workspace:
            row = con.execute(
                "SELECT COUNT(*) AS c FROM semantic_notes WHERE workspace=? OR workspace='global'",
                (workspace,),
            ).fetchone()
        else:
            row = con.execute("SELECT COUNT(*) AS c FROM semantic_notes").fetchone()
        return int(row["c"]) if row else 0
    finally:
        con.close()
