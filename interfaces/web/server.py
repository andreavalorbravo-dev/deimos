import os
import sys
import asyncio
from pathlib import Path

from starlette.concurrency import iterate_in_threadpool

BASE_DIR = Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
import json

import core.brain as brain
import core.memory as memory
from core.memory import save_message, get_history
from core.personality import NOT_DONE, action_hint, get_system_prompt
from core.command_router import extract_action, execute_action
from modules import project_context
from modules import project_detector
from modules import project_manager
from modules import gallery
from modules.pc_control import system_info, available_shortcuts, launch_shortcut
from modules import media
from config import CLI_NAME, WEB_HOST, WEB_PORT

memory.init()
media.init_table()
gallery.init_table()
project_detector.init_detection_db()

app = FastAPI(title=f"{CLI_NAME} Dashboard", version="1.0.0")

STATIC_DIR = Path(__file__).parent / "static"

# El panel puede leer archivos y abrir programas, así que solo atiende a su propia
# página abierta en este PC. Bloquea a otras webs que intenten llamarlo desde el navegador.
ALLOWED_HOSTS = {f"localhost:{WEB_PORT}", f"127.0.0.1:{WEB_PORT}"}


def _is_trusted(conn) -> bool:
    host = conn.headers.get("host", "")
    origin = conn.headers.get("origin")
    site = conn.headers.get("sec-fetch-site", "none")
    if host not in ALLOWED_HOSTS:
        return False
    if origin and origin != f"http://{host}":
        return False
    # Entrar desde un enlace solo vale para la portada
    return site in ("same-origin", "none") or conn.url.path == "/"


@app.middleware("http")
async def only_this_page(request: Request, call_next):
    if not _is_trusted(request):
        return HTMLResponse("Acceso no permitido", status_code=403)
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        # Tras actualizar Deimos, el navegador no debe usar el panel antiguo
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.on_event("startup")
async def startup():
    """Precarga el modelo de voz (Vosk) en segundo plano."""
    try:
        from modules.voice import preload
        preload()
    except Exception:
        pass


@app.get("/", response_class=HTMLResponse)
async def index():
    index_file = STATIC_DIR / "index.html"
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


@app.get("/api/models")
async def get_models():
    try:
        return {"models": brain.list_models()}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/projects")
async def get_projects():
    return {"projects": project_context.scan_projects()}


@app.get("/api/project-manager")
async def project_manager_list():
    return project_manager.list_projects()


@app.post("/api/project-manager/folder")
async def project_manager_folder_add(request: dict):
    name = (request or {}).get("name", "")
    return await run_in_threadpool(project_manager.add_folder, name)


@app.post("/api/project-manager/folder/delete")
async def project_manager_folder_delete(request: dict):
    folder_id = (request or {}).get("id", "")
    return await run_in_threadpool(project_manager.delete_folder, folder_id)


@app.post("/api/project-manager/project/add")
async def project_manager_project_add(request: dict):
    path = (request or {}).get("path", "")
    return await run_in_threadpool(project_manager.add_project, path)


@app.post("/api/project-manager/project/move")
async def project_manager_project_move(request: dict):
    path = (request or {}).get("path", "")
    folder_id = (request or {}).get("folder", "") or ""
    return await run_in_threadpool(project_manager.move_project, path, folder_id)


@app.post("/api/project-manager/project/hide")
async def project_manager_project_hide(request: dict):
    path = (request or {}).get("path", "")
    return await run_in_threadpool(project_manager.hide_project, path)


@app.post("/api/project-manager/project/restore")
async def project_manager_project_restore(request: dict):
    path = (request or {}).get("path", "")
    return await run_in_threadpool(project_manager.restore_project, path)


@app.get("/api/system")
async def get_system():
    try:
        return {"info": system_info()}
    except Exception:
        info = """Información no disponible"""
        return {"info": info}


@app.get("/api/shortcuts")
async def get_shortcuts():
    return {"shortcuts": available_shortcuts()}


@app.post("/api/shortcuts/launch")
async def post_launch(request: dict):
    key = (request or {}).get("key", "")
    ok, msg = launch_shortcut(key)
    return {"ok": ok, "message": msg}


@app.get("/api/media/music")
async def media_music():
    files = await run_in_threadpool(media.scan_audio_files)
    return {"files": files}


# ============ Galería de fotos y vídeos ============

@app.get("/api/gallery/roots")
async def gallery_roots():
    return {"roots": gallery.get_roots()}


@app.post("/api/gallery/roots")
async def gallery_root_add(request: dict):
    path = (request or {}).get("path", "")
    return await run_in_threadpool(gallery.add_root, path)


@app.post("/api/gallery/roots/delete")
async def gallery_root_delete(request: dict):
    path = (request or {}).get("path", "")
    deleted = await run_in_threadpool(gallery.delete_root, path)
    return {"ok": deleted}


@app.get("/api/gallery/browse")
async def gallery_browse(path: str = ""):
    return await run_in_threadpool(gallery.browse, path)


@app.get("/api/gallery/thumb")
async def gallery_thumb(path: str):
    thumb = await run_in_threadpool(gallery.thumb_file, path)
    if not thumb:
        return HTMLResponse("No encontrado", status_code=404)
    ext = thumb.suffix.lower()
    mime = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".avif": "image/avif",
        ".heic": "image/heic",
        ".svg": "image/svg+xml",
    }.get(ext, "application/octet-stream")
    return FileResponse(str(thumb), media_type=mime)


@app.post("/api/media/browse")
async def media_browse(request: dict):
    path = (request or {}).get("path", "")
    result = await run_in_threadpool(media.scan_folder, path)
    return result


@app.post("/api/media/open")
async def media_open(request: dict):
    path = (request or {}).get("path", "")
    if not path:
        return {"ok": False, "error": "Falta la ruta."}
    result = await run_in_threadpool(media.open_media_player, path)
    return result


@app.get("/media/frame")
async def media_video_frame(path: str, t: float = 5.0):
    """Sirve un fotograma del vídeo en el timestamp dado (o su portada personalizada)."""
    frame = await run_in_threadpool(media.get_video_frame_file, path, t)
    if not frame:
        return HTMLResponse("Sin fotograma", status_code=404)
    return FileResponse(str(frame))


@app.get("/media/frame/extract")
async def media_video_frame_extract(path: str, t: float):
    """Extrae y sirve un fotograma en un timestamp específico (para selector de frames)."""
    frame = await run_in_threadpool(media.extract_video_frame_at, path, t)
    if not frame:
        return HTMLResponse("No se pudo extraer frame", status_code=404)
    return FileResponse(str(frame))


@app.post("/api/media/video/name")
async def media_video_name(request: dict):
    path = (request or {}).get("path", "")
    short_name = (request or {}).get("name", "")
    result = await run_in_threadpool(media.set_video_name, path, short_name)
    return result


@app.post("/api/media/video/delete")
async def media_video_delete(request: dict):
    path = (request or {}).get("path", "")
    if not path:
        return {"ok": False, "error": "Falta la ruta"}
    result = await run_in_threadpool(media.delete_video_entry, path)
    return result


@app.get("/api/media/videos")
async def media_videos():
    collections = await run_in_threadpool(media.get_video_collections)
    return {"collections": collections, "ffmpeg": media.ffmpeg_available()}


@app.post("/api/media/collections")
async def media_collection_save(request: dict):
    name = (request or {}).get("name", "")
    path = (request or {}).get("path", "")
    kind = (request or {}).get("kind", "peliculas")
    result = await run_in_threadpool(media.save_video_collection, name, path, kind)
    return result


@app.post("/api/media/collections/delete")
async def media_collection_delete(request: dict):
    cid = (request or {}).get("id", "")
    deleted = await run_in_threadpool(media.delete_video_collection, cid)
    return {"ok": deleted}


@app.get("/media/stream")
async def media_stream(path: str, t: int = 0):
    """Transcodifica y sirve un vídeo local en MP4 para reproducirlo en web."""
    if not media.ffmpeg_available():
        return HTMLResponse(
            "El servidor no dispone de ffmpeg para convertir este vídeo.",
            status_code=501,
        )
    return StreamingResponse(
        media.transcode_stream(path, t),
        media_type="video/mp4",
        headers={"Accept-Ranges": "none", "Cache-Control": "no-store"},
    )


@app.get("/api/media/playlists")
async def media_playlists():
    return {"playlists": media.get_playlists()}


@app.post("/api/media/playlists")
async def media_playlist_save(request: dict):
    name = (request or {}).get("name", "")
    items = (request or {}).get("items", [])
    result = media.save_playlist(name, items)
    return result


@app.post("/api/media/playlists/delete")
async def media_playlist_delete(request: dict):
    name = (request or {}).get("name", "")
    deleted = media.delete_playlist(name)
    return {"ok": deleted}


@app.post("/api/media/playlists/rename")
async def media_playlist_rename(request: dict):
    old = (request or {}).get("old", "")
    new = (request or {}).get("new", "")
    result = media.rename_playlist(old, new)
    return result


@app.post("/api/media/playlists/reorder")
async def media_playlist_reorder(request: dict):
    names = (request or {}).get("names", [])
    result = media.reorder_playlists(names)
    return result


@app.get("/media/file")
async def media_file(path: str):
    """Sirve un archivo multimedia local con soporte de Range (seek)."""
    file_path = Path(path)
    if not file_path.is_file():
        return HTMLResponse("Archivo no encontrado", status_code=404)
    return FileResponse(str(file_path), filename=file_path.name)


@app.post("/api/media/cover")
async def media_cover_set(request: dict):
    path = (request or {}).get("path", "")
    data = (request or {}).get("data", "")
    result = await run_in_threadpool(media.set_cover, path, data)
    return result


@app.post("/api/media/cover/delete")
async def media_cover_delete(request: dict):
    path = (request or {}).get("path", "")
    result = await run_in_threadpool(media.delete_cover, path)
    return result


@app.get("/media/cover")
async def media_cover_get(path: str):
    cover = media.get_cover_file(path)
    if not cover:
        return HTMLResponse("Sin portada", status_code=404)
    ext = cover.suffix.lower()
    mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(ext, "application/octet-stream")
    return FileResponse(str(cover), media_type=mime)


@app.get("/api/voice/status")
async def voice_status():
    """Estado del motor de voz offline (Vosk) y micrófono."""
    try:
        from modules.voice import get_model_ready, get_input_device
        return {
            "model_ready": get_model_ready(),
            "device_id": get_input_device(),
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/project/active")
async def project_active():
    """Get currently active project context."""
    from core.memory import get_active_project_context
    return get_active_project_context()


@app.get("/api/project/recent")
async def project_recent():
    """Get recent projects."""
    return {"projects": project_detector.get_recent_projects(10)}


@app.post("/api/project/detect")
async def project_detect():
    """Run detection cycle manually."""
    project_detector.run_detection_cycle()
    return {"ok": True, "active": project_detector.get_active_project()}


@app.post("/api/project/task")
async def project_set_task(request: dict):
    """Set current task for active project."""
    from core.memory import set_active_project_task
    task = (request or {}).get("task", "")
    if task:
        set_active_project_task(task)
        return {"ok": True}
    return {"ok": False, "error": "Task required"}


@app.post("/api/project/decision")
async def project_add_decision(request: dict):
    """Add decision to active project."""
    from core.memory import add_project_decision
    decision = (request or {}).get("decision", "")
    if decision:
        add_project_decision(decision)
        return {"ok": True}
    return {"ok": False, "error": "Decision required"}


@app.post("/api/project/notes")
async def project_set_notes(request: dict):
    """Set notes for active project."""
    from core.memory import set_project_notes
    notes = (request or {}).get("notes", "")
    if notes:
        set_project_notes(notes)
        return {"ok": True}
    return {"ok": False, "error": "Notes required"}


@app.get("/api/project/context")
async def project_context_summary():
    """Get context summary for LLM."""
    from core.memory import get_context_summary_for_llm
    return {"summary": get_context_summary_for_llm()}


@app.post("/api/voice/listen")
async def voice_listen():
    """Escucha el micrófono con Vosk (100% offline) y devuelve el texto."""
    from modules.voice import listen_once, get_model_ready, find_model_dir, MODEL_HELP
    if find_model_dir() is None:
        return {"error": MODEL_HELP}
    if not get_model_ready():
        from modules.voice import preload
        preload()
        # esperar carga del modelo (hasta ~60s)
        import time
        for _ in range(120):
            if get_model_ready():
                break
            await asyncio.sleep(0.5)
    try:
        text = await run_in_threadpool(listen_once)
        return {"text": text or ""}
    except Exception as e:
        return {"error": str(e)}


@app.websocket("/ws/chat")
async def websocket_endpoint(websocket: WebSocket):
    if not _is_trusted(websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            user_message = data.get("message", "").strip()
            if not user_message:
                continue

            save_message("user", user_message)

            project_summary = project_context.get_projects_summary()
            system_prompt = get_system_prompt(project_summary)
            history = get_history()
            messages = [{"role": "system", "content": system_prompt}]
            for msg in history:
                messages.append({"role": msg["role"], "content": msg["content"]})
            hint = action_hint(user_message)
            messages += hint

            full_response = []
            try:
                # En otro hilo: el panel sigue respondiendo mientras la IA escribe
                async for chunk in iterate_in_threadpool(brain.chat_stream(messages, only_action=bool(hint))):
                    full_response.append(chunk)
                    await websocket.send_json({"type": "token", "content": chunk})
            except WebSocketDisconnect:
                raise
            except Exception as e:
                await websocket.send_json({"type": "error", "content": str(e)})
                continue

            response_text = "".join(full_response).strip()

            action = extract_action(response_text)
            if action:
                action_name, params = action
                result = execute_action(action_name, params)
                await websocket.send_json({"type": "action", "action": action_name, "content": result})
                save_message("assistant", response_text)
            elif hint:
                await websocket.send_json({"type": "action", "action": "ninguna", "content": NOT_DONE})
                save_message("assistant", NOT_DONE)
            else:
                save_message("assistant", response_text)

            await websocket.send_json({"type": "done"})

    except WebSocketDisconnect:
        pass
    except Exception:
        pass


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def run():
    # Sin consola (pythonw) no hay salida y uvicorn falla al usarla
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    # Evita UnicodeEncodeError al imprimir textos con emojis en consolas o
    # redirecciones de Windows (cp1252).
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    import uvicorn
    print(f"\n🚀 {CLI_NAME} Dashboard arrancando en: http://localhost:{WEB_PORT}")
    print("Pulsa Ctrl+C para detener.\n")
    uvicorn.run(app, host=WEB_HOST, port=WEB_PORT, log_level="warning")


if __name__ == "__main__":
    run()
