from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core.paths import APP_ROOT, get_profile_db_path

ROOT = APP_ROOT
DB_PATH: Path | None = None
BASE_ELO = 1200.0


def _conn() -> sqlite3.Connection:
    target = Path(DB_PATH) if DB_PATH is not None else get_profile_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(target), timeout=10)
    con.row_factory = sqlite3.Row
    return con


def ensure_tables() -> None:
    con = _conn()
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS model_elo ("
            "model_id TEXT NOT NULL, "
            "stack TEXT NOT NULL, "
            "elo REAL NOT NULL DEFAULT 1200.0, "
            "wins INTEGER NOT NULL DEFAULT 0, "
            "losses INTEGER NOT NULL DEFAULT 0, "
            "avg_sec REAL NOT NULL DEFAULT 0.0, "
            "updated_at TEXT NOT NULL, "
            "PRIMARY KEY (model_id, stack))"
        )
        con.execute(
            "CREATE TABLE IF NOT EXISTS error_playbook ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "signature TEXT NOT NULL UNIQUE, "
            "stack TEXT NOT NULL, "
            "root_cause TEXT NOT NULL, "
            "fix_rule TEXT NOT NULL, "
            "hits INTEGER NOT NULL DEFAULT 1, "
            "created_at TEXT NOT NULL)"
        )
        con.commit()
    finally:
        con.close()


def record_model_outcome(model_id: str, stack: str, success: bool, elapsed_sec: float = 0.0) -> float:
    ensure_tables()
    st = (stack or "generic").strip().lower()
    mid = (model_id or "gemini-neon").strip().lower()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    con = _conn()
    try:
        row = con.execute("SELECT elo, wins, losses, avg_sec FROM model_elo WHERE model_id=? AND stack=?", (mid, st)).fetchone()
        if row:
            elo = float(row["elo"])
            wins = int(row["wins"])
            losses = int(row["losses"])
            avg_s = float(row["avg_sec"])
        else:
            elo, wins, losses, avg_s = BASE_ELO, 0, 0, 0.0

        total_prev = wins + losses
        expected = 1.0 / (1.0 + 10.0 ** ((BASE_ELO - elo) / 400.0))
        score = 1.0 if success else 0.0
        k_factor = 28.0 if total_prev < 12 else 16.0
        speed_bonus = 2.0 if (success and elapsed_sec > 0 and elapsed_sec < 25.0) else 0.0
        new_elo = max(800.0, min(2000.0, elo + k_factor * (score - expected) + speed_bonus))
        if success:
            wins += 1
        else:
            losses += 1
        new_avg = ((avg_s * total_prev) + max(0.1, elapsed_sec)) / max(1, total_prev + 1)

        con.execute(
            "INSERT INTO model_elo (model_id, stack, elo, wins, losses, avg_sec, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(model_id, stack) DO UPDATE SET "
            "elo=excluded.elo, wins=excluded.wins, losses=excluded.losses, avg_sec=excluded.avg_sec, updated_at=excluded.updated_at",
            (mid, st, round(new_elo, 1), wins, losses, round(new_avg, 2), now),
        )
        con.commit()
        return round(new_elo, 1)
    finally:
        con.close()


def list_elo_ranking(stack: str = "") -> list[dict]:
    ensure_tables()
    con = _conn()
    try:
        if stack:
            rows = con.execute(
                "SELECT model_id, stack, elo, wins, losses, avg_sec FROM model_elo WHERE stack=? ORDER BY elo DESC",
                (stack.strip().lower(),),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT model_id, stack, elo, wins, losses, avg_sec FROM model_elo ORDER BY elo DESC LIMIT 20"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def rerank_models_by_elo(stack: str, candidates: list[str]) -> list[str]:
    if len(candidates) <= 1:
        return candidates
    ensure_tables()
    st = (stack or "generic").strip().lower()
    con = _conn()
    scores: dict[str, tuple[float, int]] = {}
    try:
        rows = con.execute(
            "SELECT model_id, elo, (wins + losses) AS n FROM model_elo WHERE stack=?",
            (st,),
        ).fetchall()
        for r in rows:
            scores[str(r["model_id"])] = (float(r["elo"]), int(r["n"]))
    finally:
        con.close()

    if not any(scores.get(m, (BASE_ELO, 0))[1] >= 2 for m in candidates):
        return candidates

    def _sort_key(item: tuple[int, str]) -> tuple[float, int]:
        idx, mid = item
        elo, count = scores.get(mid, (BASE_ELO, 0))
        effective = elo if count >= 2 else (BASE_ELO - idx * 4.0)
        return (-effective, idx)

    ordered = sorted(enumerate(candidates), key=_sort_key)
    return [mid for _, mid in ordered]


def _normalize_signature(text: str) -> str:
    clean = re.sub(r"[0-9]+", "N", (text or "").lower())
    clean = re.sub(r"[^a-z_\s]", " ", clean)
    tokens = [w for w in clean.split() if len(w) > 3]
    return " ".join(tokens[:12])


def record_error_lesson(error_text: str, fix_rule: str, stack: str = "generic") -> bool:
    ensure_tables()
    sig = _normalize_signature(error_text)
    if len(sig) < 8 or len((fix_rule or "").strip()) < 8:
        return False
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    con = _conn()
    try:
        con.execute(
            "INSERT INTO error_playbook (signature, stack, root_cause, fix_rule, hits, created_at) "
            "VALUES (?, ?, ?, ?, 1, ?) "
            "ON CONFLICT(signature) DO UPDATE SET hits = hits + 1, fix_rule = excluded.fix_rule",
            (sig, (stack or "generic").lower(), (error_text or "")[:180], fix_rule.strip()[:220], now),
        )
        con.commit()
        try:
            from myrmex.core.curiosity_engine import generate_regression_test
            generate_regression_test(error_text, fix_rule, stack)
        except Exception:
            pass
        return True
    finally:
        con.close()


def lookup_playbook_hints(context_text: str, stack: str = "generic", limit: int = 3) -> list[str]:
    ensure_tables()
    low = (context_text or "").lower()
    st = (stack or "generic").lower()
    con = _conn()
    try:
        rows = con.execute(
            "SELECT signature, stack, root_cause, fix_rule, hits FROM error_playbook "
            "WHERE stack=? OR stack='generic' ORDER BY hits DESC, id DESC LIMIT 40",
            (st,),
        ).fetchall()
    finally:
        con.close()

    if not rows:
        return []
    words = set(_normalize_signature(low).split())
    scored: list[tuple[int, str]] = []
    for r in rows:
        sig_words = set(str(r["signature"]).split())
        overlap = len(words & sig_words)
        if overlap >= 2 or (not words and int(r["hits"]) >= 2):
            scored.append((overlap * 10 + int(r["hits"]), f"- Evitar: {r['root_cause'][:90]} -> Regla: {r['fix_rule']}"))
    scored.sort(key=lambda x: -x[0])
    return [line for _, line in scored[:limit]]


def list_playbook_lessons(limit: int = 15) -> list[dict]:
    ensure_tables()
    con = _conn()
    try:
        rows = con.execute(
            "SELECT id, stack, root_cause, fix_rule, hits, created_at FROM error_playbook ORDER BY hits DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()
