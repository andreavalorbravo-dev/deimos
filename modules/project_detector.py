import json
import os
import psutil
import sqlite3
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from config import DB_PATH, PROJECTS_DIR


DETECTION_DB = DB_PATH.parent / "project_detection.db"


def init_detection_db():
    conn = sqlite3.connect(str(DETECTION_DB))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS project_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT NOT NULL,
            project_path TEXT NOT NULL,
            detected_at TEXT NOT NULL DEFAULT (datetime('now')),
            last_seen TEXT NOT NULL DEFAULT (datetime('now')),
            source TEXT NOT NULL,  -- 'vscode', 'terminal', 'browser', 'manual'
            confidence REAL DEFAULT 1.0,
            metadata TEXT  -- JSON with extra info
        );

        CREATE TABLE IF NOT EXISTS project_context (
            project_path TEXT PRIMARY KEY,
            current_task TEXT,
            decisions TEXT,  -- JSON array
            notes TEXT,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_path TEXT,
            action TEXT NOT NULL,
            details TEXT,
            timestamp TEXT NOT NULL DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()


def get_detection_conn():
    conn = sqlite3.connect(str(DETECTION_DB))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def log_activity(project_path: str, action: str, details: str = ""):
    conn = get_detection_conn()
    conn.execute(
        "INSERT INTO activity_log (project_path, action, details) VALUES (?, ?, ?)",
        (project_path, action, details),
    )
    conn.commit()
    conn.close()


def update_project_session(project_name: str, project_path: str, source: str, confidence: float = 1.0, metadata: dict = None):
    conn = get_detection_conn()
    now = datetime.now().isoformat()
    meta_json = json.dumps(metadata or {})
    conn.execute("""
        INSERT INTO project_sessions (project_name, project_path, detected_at, last_seen, source, confidence, metadata)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(project_path) DO UPDATE SET
            last_seen = excluded.last_seen,
            source = excluded.source,
            confidence = excluded.confidence,
            metadata = excluded.metadata
    """, (project_name, project_path, now, now, source, confidence, meta_json))
    conn.commit()
    conn.close()


def get_active_project() -> Optional[dict]:
    """Get the most recently active project with high confidence."""
    conn = get_detection_conn()
    row = conn.execute("""
        SELECT * FROM project_sessions
        WHERE confidence >= 0.7
        ORDER BY last_seen DESC
        LIMIT 1
    """).fetchone()
    conn.close()
    return dict(row) if row else None


def get_recent_projects(limit: int = 5) -> list[dict]:
    conn = get_detection_conn()
    rows = conn.execute("""
        SELECT * FROM project_sessions
        ORDER BY last_seen DESC
        LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def set_project_context(project_path: str, current_task: str = None, decisions: list = None, notes: str = None):
    conn = get_detection_conn()
    now = datetime.now().isoformat()
    decisions_json = json.dumps(decisions or [])
    conn.execute("""
        INSERT INTO project_context (project_path, current_task, decisions, notes, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(project_path) DO UPDATE SET
            current_task = COALESCE(?, current_task),
            decisions = COALESCE(?, decisions),
            notes = COALESCE(?, notes),
            updated_at = ?
    """, (project_path, current_task, decisions_json, notes, now,
          current_task, decisions_json, notes, now))
    conn.commit()
    conn.close()


def get_project_context(project_path: str) -> Optional[dict]:
    conn = get_detection_conn()
    row = conn.execute("SELECT * FROM project_context WHERE project_path = ?", (project_path,)).fetchone()
    conn.close()
    if row:
        d = dict(row)
        d["decisions"] = json.loads(d["decisions"]) if d["decisions"] else []
        return d
    return None


# ============ VS Code Detection ============

def detect_vscode_workspace() -> Optional[dict]:
    """Detect active VS Code workspace by inspecting processes."""
    try:
        for proc in psutil.process_iter(["pid", "name", "cmdline", "cwd"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if "code" not in name and "vscode" not in name:
                    continue
                cmdline = proc.info.get("cmdline") or []
                cwd = proc.info.get("cwd")
                
                # Look for workspace folder in args
                for arg in cmdline:
                    if arg and not arg.startswith("-") and os.path.isdir(arg):
                        path = Path(arg).resolve()
                        if _looks_like_project_root(path):
                            return {
                                "name": path.name,
                                "path": str(path),
                                "source": "vscode",
                                "confidence": 0.9,
                                "metadata": {"pid": proc.info["pid"], "cwd": cwd}
                            }
                
                # Fallback to process cwd
                if cwd:
                    path = Path(cwd).resolve()
                    if _looks_like_project_root(path):
                        return {
                            "name": path.name,
                            "path": str(path),
                            "source": "vscode",
                            "confidence": 0.7,
                            "metadata": {"pid": proc.info["pid"], "cwd": cwd}
                        }
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception:
        pass
    return None


def _looks_like_project_root(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    # Check for project markers
    markers = [".git", "package.json", "requirements.txt", "pyproject.toml", "Cargo.toml", "go.mod", "pom.xml", "build.gradle", ".sln", ".csproj", "README.md", "readme.md"]
    for m in markers:
        if (path / m).exists():
            return True
    # Check if it's under known projects dir
    try:
        path.relative_to(PROJECTS_DIR.resolve())
        return True
    except ValueError:
        pass
    return False


# ============ Terminal Detection ============

def detect_terminal_cwd() -> Optional[dict]:
    """Detect project from terminal working directories."""
    try:
        terminals = ["wt.exe", "windows terminal", "cmd.exe", "powershell.exe", "pwsh.exe", "bash.exe", "zsh.exe", "fish.exe"]
        for proc in psutil.process_iter(["pid", "name", "cmdline", "cwd"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if not any(t in name for t in terminals):
                    continue
                cwd = proc.info.get("cwd")
                if not cwd:
                    continue
                path = Path(cwd).resolve()
                if _looks_like_project_root(path):
                    return {
                        "name": path.name,
                        "path": str(path),
                        "source": "terminal",
                        "confidence": 0.8,
                        "metadata": {"pid": proc.info["pid"], "shell": name}
                    }
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception:
        pass
    return None


# ============ Browser Detection ============

def detect_browser_tabs() -> list[dict]:
    """Detect project-related browser tabs (Chrome/Edge debug protocol)."""
    results = []
    try:
        # Try Chrome/Edge debug port (need --remote-debugging-port=9222)
        import urllib.request
        for port in [9222, 9223, 9224]:
            try:
                url = f"http://localhost:{port}/json/list"
                with urllib.request.urlopen(url, timeout=1) as resp:
                    tabs = json.load(resp)
                    for tab in tabs:
                        tab_url = tab.get("url", "")
                        title = tab.get("title", "")
                        project = _extract_project_from_url(tab_url, title)
                        if project:
                            results.append({
                                "name": project["name"],
                                "path": project["path"],
                                "source": "browser",
                                "confidence": 0.6,
                                "metadata": {"url": tab_url, "title": title, "port": port}
                            })
            except Exception:
                continue
    except Exception:
        pass
    return results


def _extract_project_from_url(url: str, title: str) -> Optional[dict]:
    """Extract project info from GitHub, GitLab, docs URLs."""
    url_lower = url.lower()
    # GitHub
    if "github.com" in url_lower:
        parts = url.split("/")
        if len(parts) >= 5:
            repo = parts[4].replace(".git", "")
            # Try to find local clone
            for proj_dir in PROJECTS_DIR.rglob(repo):
                if proj_dir.is_dir() and _looks_like_project_root(proj_dir):
                    return {"name": proj_dir.name, "path": str(proj_dir)}
    # Local file:// URLs
    if url.startswith("file://"):
        path = Path(url[7:]).resolve()
        if _looks_like_project_root(path):
            return {"name": path.name, "path": str(path)}
    return None


# ============ Main Detection Loop ============

def run_detection_cycle():
    """Run one detection cycle and update active project."""
    init_detection_db()
    
    # Try each detector
    detectors = [
        detect_vscode_workspace,
        detect_terminal_cwd,
    ]
    
    for detector in detectors:
        try:
            result = detector()
            if result:
                update_project_session(
                    result["name"], result["path"], result["source"],
                    result["confidence"], result["metadata"],
                )
        except Exception:
            pass
    
    # Browser tabs (multiple possible)
    try:
        for result in detect_browser_tabs():
            update_project_session(
                    result["name"], result["path"], result["source"],
                    result["confidence"], result["metadata"],
                )
    except Exception:
        pass


def get_context_summary() -> str:
    """Get a summary for the LLM context."""
    active = get_active_project()
    recent = get_recent_projects(3)
    
    lines = []
    if active:
        ctx = get_project_context(active["project_path"])
        lines.append(f"**Proyecto activo:** {active['project_name']} ({active['project_path']})")
        lines.append(f"  Fuente: {active['source']} | Confianza: {active['confidence']:.0%}")
        if ctx:
            if ctx.get("current_task"):
                lines.append(f"  Tarea actual: {ctx['current_task']}")
            if ctx.get("decisions"):
                lines.append(f"  Decisiones: {len(ctx['decisions'])} registradas")
            if ctx.get("notes"):
                lines.append(f"  Notas: {ctx['notes'][:100]}")
    
    if recent:
        lines.append("\n**Proyectos recientes:**")
        for p in recent[1:]:  # skip active
            lines.append(f"  - {p['project_name']} ({p['source']}, {p['confidence']:.0%})")
    
    return "\n".join(lines) if lines else "No se detectó proyecto activo."


if __name__ == "__main__":
    init_detection_db()
    run_detection_cycle()
    print(get_context_summary())