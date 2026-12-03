from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from myrmex.core.paths import get_profile_db_path

DB_PATH: Path | None = None


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class _AutoCloseConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            return super().__exit__(exc_type, exc_val, exc_tb)
        finally:
            self.close()


class AgentMemory:
    def __init__(self, db_path: Path | None = None, profile_id: str | None = None) -> None:
        if db_path is not None:
            self.db_path = Path(db_path)
        elif DB_PATH is not None and profile_id is None:
            self.db_path = Path(DB_PATH)
        else:
            self.db_path = get_profile_db_path(profile_id)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, factory=_AutoCloseConnection)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS workspaces (
                    name TEXT PRIMARY KEY,
                    path TEXT NOT NULL,
                    stack TEXT NOT NULL DEFAULT 'generic',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 50,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    assigned_agent TEXT DEFAULT '',
                    last_error TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS waves (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace TEXT NOT NULL,
                    task_id INTEGER,
                    agent_used TEXT NOT NULL,
                    status TEXT NOT NULL,
                    duration_sec REAL NOT NULL,
                    summary TEXT NOT NULL,
                    tokens_saved INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS gate_findings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace TEXT NOT NULL,
                    wave_id INTEGER,
                    rule TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    resolved INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace TEXT NOT NULL,
                    session_id INTEGER NOT NULL DEFAULT 0,
                    kind TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS provider_health (
                    name TEXT PRIMARY KEY,
                    cooldown_until REAL NOT NULL DEFAULT 0,
                    last_error TEXT DEFAULT '',
                    success_count INTEGER NOT NULL DEFAULT 0,
                    fail_count INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS tool_metrics (
                    name TEXT PRIMARY KEY,
                    count INTEGER NOT NULL DEFAULT 0,
                    last_detail TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            wave_cols = [r["name"] for r in conn.execute("PRAGMA table_info(waves)").fetchall()]
            if "tokens_saved" not in wave_cols:
                conn.execute("ALTER TABLE waves ADD COLUMN tokens_saved INTEGER NOT NULL DEFAULT 0")
            ev_cols = [r["name"] for r in conn.execute("PRAGMA table_info(events)").fetchall()]
            if "session_id" not in ev_cols:
                conn.execute("ALTER TABLE events ADD COLUMN session_id INTEGER NOT NULL DEFAULT 0")
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('routing_mode', 'auto')")
            conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('colony_mode', 'map')")
            now = utc_now()
            for tname in ("AST_SCAN", "PATCH_EDIT", "STRICT_GATE", "GIT_SYNC"):
                conn.execute(
                    "INSERT OR IGNORE INTO tool_metrics (name, count, last_detail, updated_at) VALUES (?, 0, '', ?)",
                    (tname, now),
                )

    def record_tool_use(self, name: str, detail: str = "", inc: int = 1) -> None:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tool_metrics (name, count, last_detail, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    count = tool_metrics.count + excluded.count,
                    last_detail = excluded.last_detail,
                    updated_at = excluded.updated_at
                """,
                (name, inc, detail[:140], now),
            )

    def get_tool_metrics(self) -> dict[str, dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM tool_metrics").fetchall()
            return {str(r["name"]): dict(r) for r in rows}

    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def ensure_active_session(self, workspace: str) -> dict:
        key = f"active_session_{workspace}"
        sid_str = self.get_setting(key, "")
        if sid_str.isdigit():
            existing = self.get_session(int(sid_str))
            if existing and existing["workspace"] == workspace:
                return existing
        sessions = self.list_sessions(workspace)
        if sessions:
            self.set_setting(key, str(sessions[0]["id"]))
            return sessions[0]
        return self.create_session(workspace, "Conversacion principal")

    def create_session(self, workspace: str, title: str) -> dict:
        now = utc_now()
        clean_title = title.strip()[:60] or "Nueva conversacion"
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO sessions (workspace, title, summary, created_at, updated_at)
                VALUES (?, ?, '', ?, ?)
                """,
                (workspace, clean_title, now, now),
            )
            sid = int(cur.lastrowid)
        self.set_setting(f"active_session_{workspace}", str(sid))
        return self.get_session(sid) or {"id": sid, "workspace": workspace, "title": clean_title, "summary": ""}

    def list_sessions(self, workspace: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*,
                       (SELECT COUNT(*) FROM events e WHERE e.session_id = s.id) AS msg_count
                FROM sessions s
                WHERE s.workspace = ?
                ORDER BY s.updated_at DESC, s.id DESC
                """,
                (workspace,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_session(self, session_id: int) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
            return dict(row) if row else None

    def rename_session(self, session_id: int, new_title: str) -> bool:
        clean = new_title.strip()[:60]
        if not clean:
            return False
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                (clean, utc_now(), session_id),
            )
            return cur.rowcount > 0

    def delete_session(self, session_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM events WHERE session_id = ?", (session_id,))
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            return cur.rowcount > 0

    def update_session_summary(self, session_id: int, summary: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET summary = ?, updated_at = ? WHERE id = ?",
                (summary[:1200], utc_now(), session_id),
            )

    def emit_event(self, workspace: str, kind: str, message: str, session_id: int = 0) -> int:
        now = utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO events (workspace, session_id, kind, message, created_at) VALUES (?, ?, ?, ?, ?)",
                (workspace, session_id, kind, message[:3000], now),
            )
            if session_id > 0:
                conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
            return int(cur.lastrowid)

    def recent_events(self, workspace: str, limit: int = 40, session_id: int = 0) -> list[dict]:
        with self._connect() as conn:
            if session_id > 0:
                rows = conn.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM events
                        WHERE workspace = ? AND (session_id = ? OR session_id = 0)
                        ORDER BY id DESC LIMIT ?
                    ) sub ORDER BY id ASC
                    """,
                    (workspace, session_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM events WHERE workspace = ? ORDER BY id DESC LIMIT ?
                    ) sub ORDER BY id ASC
                    """,
                    (workspace, limit),
                ).fetchall()
            return [dict(r) for r in rows]

    def last_event(self, workspace: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM events WHERE workspace = ? ORDER BY id DESC LIMIT 1",
                (workspace,),
            ).fetchone()
            return dict(row) if row else None

    def clear_events(self, workspace: str, session_id: int = 0) -> int:
        with self._connect() as conn:
            if session_id > 0:
                cur = conn.execute(
                    "DELETE FROM events WHERE workspace = ? AND (session_id = ? OR session_id = 0)",
                    (workspace, session_id),
                )
            else:
                cur = conn.execute("DELETE FROM events WHERE workspace = ?", (workspace,))
            return int(cur.rowcount)

    def compact_events(self, workspace: str, keep_last: int = 4, session_id: int = 0) -> int:
        with self._connect() as conn:
            if session_id > 0:
                rows = conn.execute(
                    "SELECT id FROM events WHERE workspace = ? AND session_id = ? ORDER BY id DESC LIMIT ?",
                    (workspace, session_id, keep_last),
                ).fetchall()
                if not rows:
                    return 0
                min_keep_id = min(int(r["id"]) for r in rows)
                cur = conn.execute(
                    "DELETE FROM events WHERE workspace = ? AND session_id = ? AND id < ?",
                    (workspace, session_id, min_keep_id),
                )
            else:
                rows = conn.execute(
                    "SELECT id FROM events WHERE workspace = ? ORDER BY id DESC LIMIT ?",
                    (workspace, keep_last),
                ).fetchall()
                if not rows:
                    return 0
                min_keep_id = min(int(r["id"]) for r in rows)
                cur = conn.execute(
                    "DELETE FROM events WHERE workspace = ? AND id < ?",
                    (workspace, min_keep_id),
                )
            return int(cur.rowcount)

    def get_provider_cooldown(self, name: str) -> float:
        with self._connect() as conn:
            row = conn.execute("SELECT cooldown_until FROM provider_health WHERE name = ?", (name,)).fetchone()
            return float(row["cooldown_until"]) if row else 0.0

    def set_provider_cooldown(self, name: str, until_ts: float, error: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO provider_health (name, cooldown_until, last_error, success_count, fail_count)
                VALUES (?, ?, ?, 0, 1)
                ON CONFLICT(name) DO UPDATE SET
                    cooldown_until = excluded.cooldown_until,
                    last_error = excluded.last_error,
                    fail_count = provider_health.fail_count + 1
                """,
                (name, until_ts, error[:300]),
            )

    def record_provider_success(self, name: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO provider_health (name, cooldown_until, last_error, success_count, fail_count)
                VALUES (?, 0, '', 1, 0)
                ON CONFLICT(name) DO UPDATE SET
                    cooldown_until = 0,
                    last_error = '',
                    success_count = provider_health.success_count + 1
                """,
                (name,),
            )

    def clear_all_cooldowns(self) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE provider_health SET cooldown_until = 0, last_error = ''")

    def provider_stats(self) -> dict[str, dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM provider_health").fetchall()
            return {str(r["name"]): dict(r) for r in rows}

    def register_workspace(self, name: str, path: str, stack: str = "generic") -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workspaces (name, path, stack, active, created_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(name) DO UPDATE SET
                    path = excluded.path,
                    stack = excluded.stack,
                    active = 1
                """,
                (name, path, stack, utc_now()),
            )
        if not self.get_setting("active_workspace"):
            self.set_setting("active_workspace", name)
        self.ensure_active_session(name)

    def remove_workspace(self, name: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM workspaces WHERE name = ?", (name,))
            conn.execute("DELETE FROM tasks WHERE workspace = ?", (name,))
            conn.execute("DELETE FROM waves WHERE workspace = ?", (name,))
            conn.execute("DELETE FROM gate_findings WHERE workspace = ?", (name,))
            conn.execute("DELETE FROM events WHERE workspace = ?", (name,))
            conn.execute("DELETE FROM sessions WHERE workspace = ?", (name,))
            return cur.rowcount > 0

    def list_workspaces(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM workspaces WHERE active = 1 ORDER BY name").fetchall()
            return [dict(r) for r in rows]

    def get_workspace(self, name: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM workspaces WHERE name = ?", (name,)).fetchone()
            return dict(row) if row else None

    def add_task(self, workspace: str, title: str, description: str, priority: int = 50) -> int:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM tasks WHERE workspace = ? AND title = ? AND status != 'done'",
                (workspace, title),
            ).fetchone()
            if existing:
                return int(existing["id"])
            cur = conn.execute(
                """
                INSERT INTO tasks (workspace, title, description, priority, status, updated_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
                """,
                (workspace, title, description, priority, utc_now()),
            )
            return int(cur.lastrowid)

    def list_tasks(self, workspace: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE workspace = ?
                ORDER BY CASE status WHEN 'in_progress' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,
                         priority ASC,
                         id ASC
                """,
                (workspace,),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_task(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0

    def clear_tasks(self, workspace: str, only_done: bool = False) -> int:
        with self._connect() as conn:
            if only_done:
                cur = conn.execute("DELETE FROM tasks WHERE workspace = ? AND status = 'done'", (workspace,))
            else:
                cur = conn.execute("DELETE FROM tasks WHERE workspace = ?", (workspace,))
            return int(cur.rowcount)

    def next_pending_task(self, workspace: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM tasks
                WHERE workspace = ? AND status IN ('pending', 'in_progress') AND attempts < 5
                ORDER BY priority ASC, id ASC
                LIMIT 1
                """,
                (workspace,),
            ).fetchone()
            return dict(row) if row else None

    def update_task_status(self, task_id: int, status: str, agent: str = "", error: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tasks
                SET status = ?,
                    attempts = attempts + 1,
                    assigned_agent = ?,
                    last_error = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (status, agent, error[:800], utc_now(), task_id),
            )

    def count_tasks(self, workspace: str) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM tasks WHERE workspace = ? GROUP BY status",
                (workspace,),
            ).fetchall()
            counts = {"pending": 0, "in_progress": 0, "done": 0, "blocked": 0}
            for r in rows:
                counts[r["status"]] = int(r["cnt"])
            return counts

    def record_wave(
        self,
        workspace: str,
        task_id: int | None,
        agent_used: str,
        status: str,
        duration_sec: float,
        summary: str,
        tokens_saved: int = 0,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO waves (workspace, task_id, agent_used, status, duration_sec, summary, tokens_saved, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (workspace, task_id, agent_used, status, round(duration_sec, 2), summary[:1000], tokens_saved, utc_now()),
            )
            return int(cur.lastrowid)

    def total_tokens_saved(self, workspace: str | None = None) -> int:
        with self._connect() as conn:
            if workspace:
                row = conn.execute(
                    "SELECT COALESCE(SUM(tokens_saved), 0) AS total FROM waves WHERE workspace = ?",
                    (workspace,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COALESCE(SUM(tokens_saved), 0) AS total FROM waves").fetchone()
            return int(row["total"]) if row else 0

    def replace_findings(self, workspace: str, wave_id: int, findings: list[tuple[str, str]]) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE gate_findings SET resolved = 1 WHERE workspace = ? AND resolved = 0", (workspace,))
            for rule, detail in findings:
                conn.execute(
                    """
                    INSERT INTO gate_findings (workspace, wave_id, rule, detail, resolved, created_at)
                    VALUES (?, ?, ?, ?, 0, ?)
                    """,
                    (workspace, wave_id, rule, detail[:500], utc_now()),
                )

    def get_open_findings(self, workspace: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM gate_findings WHERE workspace = ? AND resolved = 0 ORDER BY id ASC",
                (workspace,),
            ).fetchall()
            return [dict(r) for r in rows]

    def recent_waves(self, limit: int = 6) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM waves ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]