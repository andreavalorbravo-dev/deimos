"""Gestión manual de proyectos y carpetas en el menú lateral de la web."""

import hashlib
import json
import threading

from config import DATA_DIR
from modules import project_context

STATE_FILE = DATA_DIR / "user_projects.json"

# Bloquea el fichero para que los accesos concurrentes (web + CLI) no se pisen
# entre sí y borren carpetas o proyectos recién creados.
_LOCK = threading.RLock()


def _load_unlocked() -> dict:
    if not STATE_FILE.exists():
        return {"folders": [], "projects": []}
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return {
            "folders": state.get("folders", []),
            "projects": state.get("projects", []),
        }
    except Exception:
        return {"folders": [], "projects": []}


def _load() -> dict:
    with _LOCK:
        return _load_unlocked()


def _save_unlocked(state: dict):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _save(state: dict):
    with _LOCK:
        _save_unlocked(state)


def _norm(path: str) -> str:
    from pathlib import Path
    return str(Path(path).expanduser())


def list_projects() -> dict:
    """Mezcla proyectos detectados y añadidos a mano, con carpeta y ocultos."""
    with _LOCK:
        state = _load_unlocked()
        detected = project_context.scan_projects()
        by_path = {p["path"].lower(): p for p in detected}
        out = []
        entry_by_path = {e["path"].lower(): e for e in state["projects"]}
        for entry in state["projects"]:
            path = entry["path"]
            info = by_path.get(path.lower())
            if info is None:
                info = project_context.analyze_project(_norm(path))
            out.append({
                **info,
                "group": entry.get("folder") or None,
                "hidden": bool(entry.get("hidden", False)),
                "manual": True,
            })
        seen = set(e["path"].lower() for e in state["projects"])
        for info in detected:
            if info["path"].lower() in seen:
                continue
            entry = entry_by_path.get(info["path"].lower())
            out.append({
                **info,
                "group": (entry.get("folder") if entry else None),
                "hidden": bool(entry.get("hidden", False)) if entry else False,
                "manual": False,
            })
        out.sort(key=lambda p: p["name"].lower())
        return {"folders": state["folders"], "projects": out}


def add_folder(name: str) -> dict:
    name = (name or "").strip()[:40]
    if not name:
        return {"ok": False, "error": "La carpeta necesita un nombre."}
    with _LOCK:
        state = _load_unlocked()
        for f in state["folders"]:
            if f["name"].lower() == name.lower():
                return {"ok": False, "error": f"Ya existe una carpeta llamada '{name}'."}
        fid = hashlib.md5(name.lower().encode("utf-8")).hexdigest()[:10]
        state["folders"].append({"id": fid, "name": name})
        _save_unlocked(state)
        return {"ok": True, "id": fid}


def delete_folder(folder_id: str) -> dict:
    with _LOCK:
        state = _load_unlocked()
        state["folders"] = [f for f in state["folders"] if f["id"] != folder_id]
        for e in state["projects"]:
            if e.get("folder") == folder_id:
                e["folder"] = ""
        _save_unlocked(state)
        return {"ok": True}


def add_project(path: str) -> dict:
    path = _norm(path)
    from pathlib import Path
    p = Path(path)
    if not p.is_dir():
        return {"ok": False, "error": f"No existe la carpeta: {path}"}
    with _LOCK:
        state = _load_unlocked()
        lp = path.lower()
        for e in state["projects"]:
            if e["path"].lower() == lp:
                return {"ok": True, "message": "El proyecto ya estaba en el menú."}
        state["projects"].append({"path": path, "folder": "", "hidden": False})
        _save_unlocked(state)
        return {"ok": True}


def move_project(path: str, folder_id: str) -> dict:
    path = _norm(path)
    with _LOCK:
        state = _load_unlocked()
        entry = next((e for e in state["projects"] if e["path"].lower() == path.lower()), None)
        if entry is not None:
            entry["folder"] = folder_id or ""
            if entry.get("hidden"):
                entry["hidden"] = False
        else:
            state["projects"].append({"path": path, "folder": folder_id or "", "hidden": False})
        _save_unlocked(state)
        return {"ok": True}


def hide_project(path: str) -> dict:
    path = _norm(path)
    with _LOCK:
        state = _load_unlocked()
        entry = next((e for e in state["projects"] if e["path"].lower() == path.lower()), None)
        if entry is None:
            state["projects"].append({"path": path, "folder": "", "hidden": True})
        else:
            entry["hidden"] = True
        _save_unlocked(state)
        return {"ok": True}


def restore_project(path: str) -> dict:
    path = _norm(path)
    with _LOCK:
        state = _load_unlocked()
        for e in state["projects"]:
            if e["path"].lower() == path.lower():
                e["hidden"] = False
        _save_unlocked(state)
        return {"ok": True}