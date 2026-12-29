import sqlite3
import json
from datetime import datetime
from pathlib import Path
from config import DB_PATH, MAX_MEMORY_MESSAGES

# Import project detector functions
from modules.project_detector import (
    init_detection_db, get_active_project, get_recent_projects,
    get_project_context, set_project_context, log_activity, get_context_summary
)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp TEXT NOT NULL DEFAULT (datetime('now')),
            session_id TEXT DEFAULT 'default'
        );

        CREATE TABLE IF NOT EXISTS project_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT NOT NULL,
            project_path TEXT NOT NULL,
            description TEXT,
            tech_stack TEXT,
            last_scan TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS user_preferences (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message TEXT NOT NULL,
            remind_at TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            completed INTEGER DEFAULT 0
        );
    """)
    conn.close()


def save_message(role: str, content: str, session_id: str = "default"):
    conn = get_connection()
    conn.execute(
        "INSERT INTO conversations (role, content, session_id) VALUES (?, ?, ?)",
        (role, content, session_id),
    )
    conn.commit()
    conn.close()


def get_history(session_id: str = "default", limit: int = MAX_MEMORY_MESSAGES) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT role, content, timestamp FROM conversations "
        "WHERE session_id = ? ORDER BY id DESC LIMIT ?",
        (session_id, limit),
    ).fetchall()
    conn.close()
    rows = list(reversed(rows))
    return [{"role": r["role"], "content": r["content"], "timestamp": r["timestamp"]} for r in rows]


def clear_history(session_id: str = "default"):
    conn = get_connection()
    conn.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()


def save_project_snapshot(name: str, path: str, description: str = "", tech_stack: str = ""):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO project_snapshots (project_name, project_path, description, tech_stack) "
        "VALUES (?, ?, ?, ?)",
        (name, path, description, tech_stack),
    )
    conn.commit()
    conn.close()


def get_project_snapshots() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM project_snapshots ORDER BY last_scan DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def set_preference(key: str, value: str):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO user_preferences (key, value) VALUES (?, ?)",
        (key, value),
    )
    conn.commit()
    conn.close()


def get_preference(key: str, default: str = "") -> str:
    conn = get_connection()
    row = conn.execute(
        "SELECT value FROM user_preferences WHERE key = ?", (key,)
    ).fetchone()
    conn.close()
    return row["value"] if row else default


def add_reminder(message: str, remind_at: str):
    conn = get_connection()
    conn.execute(
        "INSERT INTO reminders (message, remind_at) VALUES (?, ?)",
        (message, remind_at),
    )
    conn.commit()
    conn.close()


def get_pending_reminders() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM reminders WHERE completed = 0 ORDER BY remind_at ASC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def complete_reminder(reminder_id: int):
    conn = get_connection()
    conn.execute("UPDATE reminders SET completed = 1 WHERE id = ?", (reminder_id,))
    conn.commit()
    conn.close()


# ============ Project Context (delegates to project_detector) ============

def get_active_project_context() -> dict:
    """Get full context for the currently active project."""
    active = get_active_project()
    if not active:
        return {"active": False}
    
    ctx = get_project_context(active["project_path"])
    return {
        "active": True,
        "project_name": active["project_name"],
        "project_path": active["project_path"],
        "source": active["source"],
        "confidence": active["confidence"],
        "current_task": ctx.get("current_task") if ctx else None,
        "decisions": ctx.get("decisions") if ctx else [],
        "notes": ctx.get("notes") if ctx else None,
    }


def set_active_project_task(task: str):
    """Set current task for active project."""
    active = get_active_project()
    if active:
        ctx = get_project_context(active["project_path"]) or {}
        ctx["current_task"] = task
        set_project_context(active["project_path"], **ctx)
        log_activity(active["project_path"], "task_set", task)


def add_project_decision(decision: str):
    """Add a decision to active project."""
    active = get_active_project()
    if active:
        ctx = get_project_context(active["project_path"]) or {}
        decisions = ctx.get("decisions", [])
        decisions.append({"decision": decision, "timestamp": datetime.now().isoformat()})
        ctx["decisions"] = decisions[-20:]  # keep last 20
        set_project_context(active["project_path"], **ctx)
        log_activity(active["project_path"], "decision", decision)


def set_project_notes(notes: str):
    """Set notes for active project."""
    active = get_active_project()
    if active:
        ctx = get_project_context(active["project_path"]) or {}
        ctx["notes"] = notes
        set_project_context(active["project_path"], **ctx)
        log_activity(active["project_path"], "notes_updated", notes[:50])


def get_context_summary_for_llm() -> str:
    """Get formatted context summary for LLM system prompt."""
    return get_context_summary()


def init():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    init_db()
    init_detection_db()
