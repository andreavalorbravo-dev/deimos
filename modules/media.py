import asyncio
import base64
import hashlib
import json
import os
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from config import DB_PATH, DATA_DIR

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".opus", ".wma"}
VIDEO_EXTENSIONS = {
    ".mp4", ".m4v", ".mkv", ".webm", ".mov", ".qt", ".avi", ".wmv", ".asf", ".asx",
    ".flv", ".f4v", ".mpg", ".mpeg", ".mpe", ".m1v", ".m2v", ".ts", ".m2ts", ".mts",
    ".m2t", ".3gp", ".3g2", ".divx", ".dv", ".vob", ".ogv", ".ogm", ".rm", ".rmvb",
    ".swf", ".mxf", ".nsv", ".nut", ".amv", ".gifv", ".mng", ".y4m", ".hevc", ".h265",
    ".h264", ".mjpeg", ".mjpg", ".mjp", ".avchd", ".gxf", ".lxf", ".drc", ".vro", ".svi",
    ".avs", ".xf", ".mv", ".mx", ".wtv",
}
WEB_VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".m4v"}
IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".jfif", ".pjpeg", ".pjp", ".png", ".apng", ".gif", ".bmp", ".dib",
    ".webp", ".jxl", ".avif", ".heic", ".heif", ".tiff", ".tif", ".ico", ".cur", ".svg",
    ".svgz", ".tga", ".pcx", ".pbm", ".pgm", ".ppm", ".pnm", ".pam", ".xbm", ".xpm",
    ".wbmp", ".jp2", ".j2k", ".jpx", ".exr", ".hdr", ".psd", ".psb", ".qoi", ".flif",
    ".dpx", ".sgi", ".viff", ".ras",
    ".cr2", ".cr3", ".nef", ".nrw", ".arw", ".sr2", ".srf", ".dng", ".orf", ".rw2",
    ".raw", ".raf", ".pef", ".srw", ".erf", ".kdc", ".dcr", ".mrw", ".x3f", ".3fr",
    ".iiq", ".mos", ".fff",
}

MUSIC_DIRS = [
    Path.home() / "Music",
    Path.home() / "Desktop",
    Path.home() / "Downloads",
]

# Colecciones fijas opcionales. Lo normal es añadirlas desde el panel, en Vídeo.
VIDEO_COLLECTIONS = []


def scan_audio_files(dirs: list[Path] | None = None) -> list[dict]:
    """Escanea carpetas de música en busca de archivos de audio.

    Solo Music y subcarpetas se rastrean en profundidad; Desktop/Downloads se
    escanean a nivel superior (evita entrar en carpetas gigantes).
    """
    dirs = dirs or MUSIC_DIRS
    results = []
    seen = set()
    for d in dirs:
        p = Path(d)
        if not p.is_dir():
            continue
        full_depth = p.name.lower() in ("music", "my music", "música")
        if full_depth:
            iterator = p.rglob("*")
        else:
            iterator = p.glob("*")
        for f in iterator:
            try:
                if f.is_file() and f.suffix.lower() in AUDIO_EXTENSIONS:
                    key = str(f).lower()
                    if key in seen:
                        continue
                    seen.add(key)
                    results.append(make_media_item(f))
            except (PermissionError, OSError):
                continue
    return results


def scan_folder(path: str) -> dict:
    """Lista el contenido de una carpeta (subcarpetas y archivos de audio/vídeo)."""
    p = Path(path)
    if not p.is_dir():
        return {"ok": False, "error": f"No existe la carpeta: {path}"}
    folders, audio, video = [], [], []
    for item in sorted(p.iterdir()):
        try:
            if item.is_dir():
                folders.append({"name": item.name, "path": str(item)})
            elif item.is_file():
                ext = item.suffix.lower()
                entry = make_media_item(item)
                if ext in AUDIO_EXTENSIONS:
                    audio.append(entry)
                elif ext in VIDEO_EXTENSIONS:
                    video.append(entry)
        except (PermissionError, OSError):
            continue
    parent = str(p.parent) if p.parent != p else None
    return {
        "ok": True,
        "path": str(p),
        "parent": parent,
        "folders": folders,
        "audio": audio,
        "video": video,
    }


def open_media_player(path: str) -> dict:
    """Abre un vídeo con un reproductor del PC, preferiblemente uno conocido y en primer plano."""
    p = Path(path)
    if not p.is_file():
        return {"ok": False, "error": f"No existe el archivo: {path}"}
    name, exe = _find_media_player()
    try:
        if exe:
            subprocess.Popen([exe, str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"ok": True, "player": name, "message": f"Abriendo {p.name} con {name}..."}
        os.startfile(p)
        return {"ok": True, "player": "sistema", "message": f"Abriendo {p.name} con el reproductor del sistema..."}
    except Exception as e:
        return {"ok": False, "error": str(e)}


_PLAYER_CANDIDATES = [
    ("VLC", [r"C:\Program Files\VideoLAN\VLC\vlc.exe",
             r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"]),
    ("MPC-HC", [r"C:\Program Files (x86)\K-Lite Codec Pack\MPC-HC\mpc-hc.exe",
                r"C:\Program Files\K-Lite Codec Pack\MPC-HC\mpc-hc.exe"]),
    ("MPC-BE", [r"C:\Program Files\MPC-BE\mpc-be.exe"]),
    ("mpv", [r"C:\Program Files\mpv\mpv.exe",
             r"C:\Program Files (x86)\mpv\mpv.exe"]),
    ("Windows Media Player", [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "wmplayer.exe")]),
]


def _find_media_player():
    """Devuelve (nombre, ruta) del primer reproductor conocido instalado."""
    for name, candidates in _PLAYER_CANDIDATES:
        for c in candidates:
            if os.path.isfile(c):
                return name, c
    return None, None


def make_media_item(path: Path) -> dict:
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return {
        "name": path.name,
        "path": str(path),
        "ext": path.suffix.lower(),
        "size": size,
        "playable_web": path.suffix.lower() in WEB_VIDEO_EXTENSIONS or path.suffix.lower() in AUDIO_EXTENSIONS,
    }


def _scan_collection_folder(col_path: Path) -> list[dict]:
    """Escanea en profundidad una carpeta buscando vídeos."""
    items = []
    seen = set()
    for f in col_path.rglob("*"):
        try:
            if f.is_file() and f.suffix.lower() in VIDEO_EXTENSIONS:
                key = str(f).lower()
                if key in seen:
                    continue
                seen.add(key)
                items.append(make_media_item(f))
        except (PermissionError, OSError):
            continue
    # aplicar nombres personalizados (abreviados) del usuario
    names = get_video_names()
    for it in items:
        it["short_name"] = names.get(it["path"]) or _abbreviate_name(it["name"])
        it["short_name"] = it["short_name"].strip() or _abbreviate_name(it["name"])
    items.sort(key=lambda x: x["name"])
    return items


def _abbreviate_name(filename: str) -> str:
    """Nombre abreviado por defecto: sin extensión y sin palabras largas."""
    base = Path(filename).stem
    if len(base) <= 30:
        return base
    parts = base.split()
    short = ""
    for p in parts:
        if len(short) + len(p) + 1 > 28:
            break
        short += (" " + p) if short else p
    return short if short else base[:28]


def get_video_names() -> dict[str, str]:
    """Devuelve {ruta: nombre_abreviado} elegidos por el usuario."""
    conn = get_connection()
    rows = conn.execute("SELECT path, short_name FROM video_names").fetchall()
    conn.close()
    return {r["path"]: r["short_name"] for r in rows}


def set_video_name(path: str, short_name: str) -> dict:
    """Guarda un nombre abreviado personalizado para un vídeo."""
    path = path.strip()
    short_name = short_name.strip()[:40]
    if not path or not short_name:
        return {"ok": False, "error": "Faltan ruta o nombre."}
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO video_names (path, short_name, updated_at)
        VALUES (?, ?, datetime('now'))
        ON CONFLICT(path) DO UPDATE SET short_name = excluded.short_name, updated_at = datetime('now')
        """,
        (path, short_name),
    )
    conn.commit()
    conn.close()
    return {"ok": True, "short_name": short_name}


def delete_video_entry(path: str) -> dict:
    """Elimina la entrada de vídeo (nombre personalizado y portada)."""
    path = path.strip()
    if not path:
        return {"ok": False, "error": "Falta la ruta."}
    conn = get_connection()
    # Delete custom name
    conn.execute("DELETE FROM video_names WHERE path = ?", (path,))
    # Delete cover
    cover = get_cover_file(path)
    if cover:
        try:
            cover.unlink(missing_ok=True)
        except OSError:
            pass
    conn.commit()
    conn.close()
    return {"ok": True}


VIDEO_FRAMES_DIR = DATA_DIR / "video_frames"


def get_video_frame_file(path: str, seek_sec: float = 5.0) -> Path | None:
    """Devuelve un fotograma JPG del vídeo (extraído con ffmpeg y cacheado).

    Reutiliza la portada personalizada si el usuario puso una; si no,
    extrae un frame del propio vídeo.
    """
    custom = get_cover_file(path)
    if custom:
        return custom
    exe = _ffmpeg_exe()
    if not exe or not os.path.isfile(path):
        return None
    h = hashlib.md5(f"{path.lower()}_{seek_sec:.2f}".encode("utf-8")).hexdigest()
    target = VIDEO_FRAMES_DIR / f"{h}.jpg"
    if target.is_file():
        return target
    VIDEO_FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{h}.tmp.jpg")
    cmd = [
        exe, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{seek_sec:.2f}",
        "-i", path,
        "-frames:v", "1", "-q:v", "4",
        str(tmp),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=30)
        if tmp.is_file() and tmp.stat().st_size > 0:
            tmp.replace(target)
            return target if target.is_file() else None
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return None


def extract_video_frame_at(path: str, seek_sec: float) -> Path | None:
    """Extrae un fotograma en un timestamp específico (sin cache permanente)."""
    exe = _ffmpeg_exe()
    if not exe or not os.path.isfile(path):
        return None
    h = hashlib.md5(f"{path.lower()}_{seek_sec:.2f}".encode("utf-8")).hexdigest()
    target = VIDEO_FRAMES_DIR / f"{h}.jpg"
    if target.is_file():
        return target
    VIDEO_FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{h}.tmp.jpg")
    cmd = [
        exe, "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{seek_sec:.2f}",
        "-i", path,
        "-frames:v", "1", "-q:v", "4",
        str(tmp),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=30)
        if tmp.is_file() and tmp.stat().st_size > 0:
            tmp.replace(target)
            return target if target.is_file() else None
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return None


def playlist_cover_key(name: str) -> str:
    return f"playlist:{name}"


def get_video_collections() -> list[dict]:
    """Colecciones: las fijas del código más las guardadas por el usuario."""
    out = []
    for col in VIDEO_COLLECTIONS:
        p = Path(col["path"])
        out.append({
            "id": col["id"],
            "name": col["name"],
            "kind": col["kind"],
            "path": str(p),
            "saved": False,
            "exists": p.is_dir(),
            "items": _scan_collection_folder(p) if p.is_dir() else [],
        })
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, name, path, kind FROM video_collections ORDER BY created_at ASC"
    ).fetchall()
    conn.close()
    for r in rows:
        p = Path(r["path"])
        out.append({
            "id": r["id"],
            "name": r["name"],
            "kind": r["kind"],
            "path": str(p),
            "saved": True,
            "exists": p.is_dir(),
            "items": _scan_collection_folder(p) if p.is_dir() else [],
        })
    return out


def save_video_collection(name: str, path: str, kind: str = "peliculas") -> dict:
    """Guarda una nueva colección de vídeos apuntando a una carpeta del PC."""
    name = name.strip()[:60]
    if not name:
        return {"ok": False, "error": "La colección necesita un nombre."}
    p = Path(path).expanduser()
    if not p.is_dir():
        return {"ok": False, "error": f"No existe la carpeta: {path}"}
    if kind not in ("peliculas", "series"):
        kind = "peliculas"
    cid = hashlib.md5(str(p).lower().encode("utf-8")).hexdigest()[:16]
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO video_collections (id, name, path, kind, created_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        ON CONFLICT(id) DO UPDATE SET name = excluded.name, kind = excluded.kind
        """,
        (cid, name, str(p), kind),
    )
    conn.commit()
    conn.close()
    return {"ok": True, "id": cid}


def delete_video_collection(cid: str) -> bool:
    conn = get_connection()
    cur = conn.execute("DELETE FROM video_collections WHERE id = ?", (cid,))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted


# ============ Transcodificación (ffmpeg) ============

def _ffmpeg_exe():
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:
        return None


def ffmpeg_available() -> bool:
    exe = _ffmpeg_exe()
    return bool(exe and os.path.isfile(exe))


async def transcode_stream(path: str, start_ms: int = 0):
    """Transcodifica un vídeo a MP4 en streaming (fragmentado, sin seek).

    Genera datos MP4 fragmentados aptos para el navegador. Cada petición
    empieza desde `start_ms` (no hay saltos). Usa el ffmpeg embebido de
    imageio-ffmpeg.
    """
    exe = _ffmpeg_exe()
    if not exe or not os.path.isfile(path):
        return
    cmd = [
        exe,
        "-hide_banner",
        "-loglevel", "error",
        "-ss", f"{max(0, start_ms) / 1000:.3f}",
        "-i", path,
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "26",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "frag_keyframe+empty_moov+default_base_moof",
        "-fflags", "genpts",
        "-f", "mp4",
        "pipe:1",
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        while True:
            chunk = await proc.stdout.read(65536)
            if not chunk:
                break
            yield chunk
    finally:
        try:
            proc.kill()
        except Exception:
            pass
        await proc.wait()


# ============ Playlists (SQLite) ============

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_table():
    conn = get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS media_playlists (
            name TEXT PRIMARY KEY,
            items TEXT NOT NULL,
            sort_order INTEGER DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS video_collections (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            path TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'peliculas',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS video_names (
            path TEXT PRIMARY KEY,
            short_name TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    # Migración: añadir columna sort_order si no existe
    cols = [r[1] for r in conn.execute("PRAGMA table_info(media_playlists)").fetchall()]
    if "sort_order" not in cols:
        conn.execute("ALTER TABLE media_playlists ADD COLUMN sort_order INTEGER DEFAULT 0")
    conn.commit()
    conn.close()


def save_playlist(name: str, items: list[dict]) -> dict:
    name = name.strip()[:50]
    if not name:
        return {"ok": False, "error": "La playlist necesita un nombre."}
    clean = [
        {"name": i.get("name", ""), "path": i.get("path", "")}
        for i in items if i.get("path")
    ]
    conn = get_connection()
    row = conn.execute("SELECT sort_order FROM media_playlists WHERE name = ?", (name,)).fetchone()
    sort_order = row["sort_order"] if row else (conn.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM media_playlists").fetchone()["n"] if row is None else 0)
    if row is None:
        conn.execute(
            "INSERT INTO media_playlists (name, items, sort_order, created_at) VALUES (?, ?, ?, datetime('now'))",
            (name, json.dumps(clean, ensure_ascii=False), sort_order),
        )
    else:
        conn.execute(
            "UPDATE media_playlists SET items = ?, created_at = datetime('now') WHERE name = ?",
            (json.dumps(clean, ensure_ascii=False), name),
        )
    conn.commit()
    conn.close()
    return {"ok": True, "name": name, "count": len(clean)}


def rename_playlist(old_name: str, new_name: str) -> dict:
    old_name = old_name.strip()[:50]
    new_name = new_name.strip()[:50]
    if not new_name:
        return {"ok": False, "error": "El nuevo nombre no puede estar vacío."}
    conn = get_connection()
    row = conn.execute("SELECT name FROM media_playlists WHERE name = ?", (new_name,)).fetchone()
    if row:
        conn.close()
        return {"ok": False, "error": f"Ya existe una playlist llamada '{new_name}'."}
    cur = conn.execute("UPDATE media_playlists SET name = ? WHERE name = ?", (new_name, old_name))
    conn.commit()
    renamed = cur.rowcount > 0
    conn.close()
    if not renamed:
        return {"ok": False, "error": f"No encontré la playlist '{old_name}'."}
    return {"ok": True, "name": new_name}


def get_playlists() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT name, items, sort_order, created_at FROM media_playlists ORDER BY sort_order ASC, name ASC").fetchall()
    conn.close()
    out = []
    for r in rows:
        try:
            items = json.loads(r["items"])
        except json.JSONDecodeError:
            items = []
        out.append({
            "name": r["name"],
            "items": items,
            "count": len(items),
            "created_at": r["created_at"],
            "sort_order": r["sort_order"],
            "has_cover": get_cover_file(playlist_cover_key(r["name"])) is not None,
        })
    return out


def reorder_playlists(names: list[str]) -> dict:
    """Reordena las playlists según la lista de nombres recibida."""
    names = [n.strip()[:50] for n in names if n.strip()]
    conn = get_connection()
    cur = conn.execute("SELECT name FROM media_playlists").fetchall()
    all_names = {r["name"] for r in cur}
    for i, name in enumerate(names):
        if name in all_names:
            conn.execute("UPDATE media_playlists SET sort_order = ? WHERE name = ?", (i, name))
    conn.commit()
    conn.close()
    return {"ok": True}


def delete_playlist(name: str) -> bool:
    conn = get_connection()
    cur = conn.execute("DELETE FROM media_playlists WHERE name = ?", (name,))
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted


# ============ Portadas de canciones ============
COVERS_DIR = DATA_DIR / "covers"


def _cover_path_for(track_path: str) -> Path:
    h = hashlib.md5(track_path.lower().encode("utf-8")).hexdigest()
    return COVERS_DIR / f"{h}.img"


def set_cover(track_path: str, data_base64: str) -> dict:
    """Guarda una imagen (base64) como portada de una canción."""
    if not track_path or not data_base64:
        return {"ok": False, "error": "Faltan ruta o imagen."}
    try:
        if "," in data_base64:
            data_base64 = data_base64.split(",", 1)[1]
        raw = base64.b64decode(data_base64)
    except Exception as e:
        return {"ok": False, "error": f"Imagen inválida: {e}"}
    if len(raw) < 8:
        return {"ok": False, "error": "Imagen demasiado pequeña."}

    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    h = _cover_hash(track_path)
    # Elimina versiones anteriores (incluido el antiguo formato .img) para
    # que el cambio de portada siempre muestre la imagen nueva.
    for old_ext in (".png", ".jpg", ".gif", ".webp", ".img"):
        Path(COVERS_DIR / f"{h}{old_ext}").unlink(missing_ok=True)
    ext = ".png"
    if raw[:3] == b"\xff\xd8\xff":
        ext = ".jpg"
    elif raw[:4] == b"GIF8":
        ext = ".gif"
    elif raw[:4] == b"RIFF":
        ext = ".webp"

    dest = COVERS_DIR / f"{h}{ext}"
    dest.write_bytes(raw)
    return {"ok": True, "cover": cover_url(track_path)}


def _cover_hash(track_path: str) -> str:
    return hashlib.md5(track_path.lower().encode("utf-8")).hexdigest()


def get_cover_file(track_path: str) -> Path | None:
    """Devuelve la ruta de la portada de la canción (si existe)."""
    base = COVERS_DIR / _cover_hash(track_path)
    candidates = [
        Path(str(base) + ext) for ext in (".png", ".jpg", ".gif", ".webp")
    ]
    for c in candidates:
        if c.is_file():
            return c
    return None


def delete_cover(track_path: str) -> dict:
    """Elimina la portada guardada de una canción/vídeo (todas las versiones)."""
    if not track_path:
        return {"ok": False, "error": "Falta la ruta."}
    h = _cover_hash(track_path)
    removed = False
    for ext in (".png", ".jpg", ".gif", ".webp", ".img"):
        p = COVERS_DIR / f"{h}{ext}"
        if p.is_file():
            p.unlink(missing_ok=True)
            removed = True
    return {"ok": True, "removed": removed}


def cover_url(track_path: str) -> str:
    """Devuelve la URL de la portada de la canción o vacío si no tiene."""
    return f"/media/cover?path={track_path}" if get_cover_file(track_path) else ""