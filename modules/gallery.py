"""Galería de fotos y vídeos estilo Google Fotos para la web.

Navega por carpetas y subcarpetas del PC, genera miniaturas cacheadas con
ffmpeg (imageio-ffmpeg) y expone los elementos para el visor con flechas.
"""

import hashlib
import sqlite3
import subprocess
from pathlib import Path

from config import DB_PATH, DATA_DIR
from modules import media

IMAGE_EXTENSIONS = media.IMAGE_EXTENSIONS
VIDEO_EXTENSIONS = media.VIDEO_EXTENSIONS
WEB_VIDEO_EXTENSIONS = media.WEB_VIDEO_EXTENSIONS
_MEDIA_EXT = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

THUMBS_DIR = DATA_DIR / "gallery_thumbs"

_QUOTE = __import__("urllib.parse", fromlist=["quote"]).quote


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_table():
    conn = _conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS gallery_roots (
            path TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    conn.commit()
    conn.close()


def get_roots() -> list[dict]:
    conn = _conn()
    rows = conn.execute("SELECT path, name FROM gallery_roots ORDER BY name ASC").fetchall()
    conn.close()
    return [{"path": r["path"], "name": r["name"], "saved": True} for r in rows]


def add_root(path: str) -> dict:
    p = Path(path or "").expanduser()
    if not p.is_dir():
        return {"ok": False, "error": f"No existe la carpeta: {p}"}
    conn = _conn()
    conn.execute(
        "INSERT OR IGNORE INTO gallery_roots (path, name) VALUES (?, ?)",
        (str(p), p.name),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


def delete_root(path: str) -> bool:
    conn = _conn()
    cur = conn.execute("DELETE FROM gallery_roots WHERE path = ?", (path,))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted


def _make_item(path: Path, kind: str) -> dict:
    try:
        st = path.stat()
        size, mtime = st.st_size, int(st.st_mtime)
    except OSError:
        size, mtime = 0, 0
    ext = path.suffix.lower()
    src = f"/media/file?path={_QUOTE(str(path))}"
    if kind == "video" and ext not in WEB_VIDEO_EXTENSIONS:
        src = f"/media/stream?path={_QUOTE(str(path))}"
    return {
        "type": kind,
        "name": path.name,
        "stem": path.stem,
        "path": str(path),
        "ext": ext,
        "size": size,
        "mtime": mtime,
        "thumb": f"/api/gallery/thumb?path={_QUOTE(str(path))}",
        "src": src,
    }


def _count_media(dir_path: Path) -> int:
    n = 0
    try:
        for e in dir_path.iterdir():
            if e.is_file() and e.suffix.lower() in _MEDIA_EXT:
                n += 1
                if n >= 999:
                    break
    except OSError:
        pass
    return n


def browse(path: str = "") -> dict:
    path = (path or "").strip()
    if not path or path in (".", "/"):
        return {
            "ok": True,
            "path": "",
            "name": "Galería",
            "parent": None,
            "folders": get_roots(),
            "items": [],
        }
    p = Path(path).expanduser()
    if not p.is_dir():
        return {"ok": False, "error": f"No existe la carpeta: {path}"}
    folders, items = [], []
    for entry in sorted(p.iterdir(), key=lambda x: x.name.lower()):
        try:
            if entry.is_dir():
                folders.append({
                    "type": "folder",
                    "name": entry.name,
                    "path": str(entry),
                    "count": _count_media(entry),
                })
            elif entry.is_file():
                ext = entry.suffix.lower()
                if ext in IMAGE_EXTENSIONS:
                    items.append(_make_item(entry, "image"))
                elif ext in VIDEO_EXTENSIONS:
                    items.append(_make_item(entry, "video"))
        except (PermissionError, OSError):
            continue
    parent = str(p.parent) if p.parent != p else None
    return {
        "ok": True,
        "path": str(p),
        "name": p.name,
        "parent": parent,
        "folders": folders,
        "items": items,
    }


def thumb_file(path: str) -> Path | None:
    """Miniatura JPG cacheadas de una foto o 1 frame de un vídeo."""
    p = Path(path or "").expanduser()
    if not p.is_file():
        return None
    ext = p.suffix.lower()
    h = hashlib.md5(str(p).lower().encode("utf-8")).hexdigest()
    target = THUMBS_DIR / f"{h}.jpg"
    if target.is_file():
        return target
    exe = media._ffmpeg_exe()
    if not exe:
        return p
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{h}.tmp.jpg")
    try:
        if ext in VIDEO_EXTENSIONS:
            cmd = [
                exe, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", "1.0", "-i", str(p),
                "-frames:v", "1",
                "-vf", "scale='min(480,iw)':-2", "-q:v", "6",
                str(tmp),
            ]
        else:
            cmd = [
                exe, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(p),
                "-vf", "scale='min(480,iw)':-2", "-q:v", "6",
                str(tmp),
            ]
        subprocess.run(cmd, capture_output=True, timeout=25)
        if tmp.is_file() and tmp.stat().st_size > 0:
            tmp.replace(target)
            return target if target.is_file() else p
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return p