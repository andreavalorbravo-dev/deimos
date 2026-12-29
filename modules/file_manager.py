import os
import shutil
from pathlib import Path
from datetime import datetime


def search_files(pattern: str, path: str | None = None) -> str:
    search_path = Path(path) if path else Path.cwd()
    if not search_path.exists():
        return f"La ruta '{search_path}' no existe."

    results = []
    try:
        for match in search_path.rglob(pattern):
            if match.is_file():
                size = match.stat().st_size
                modified = datetime.fromtimestamp(match.stat().st_mtime)
                results.append(
                    f"- {match} ({format_size(size)}, {modified.strftime('%Y-%m-%d %H:%M')})"
                )
    except PermissionError:
        return f"Sin permisos para acceder a '{search_path}'."

    if not results:
        return f"No encontré archivos con el patrón '{pattern}' en {search_path}."

    header = f"**{len(results)} archivo(s) encontrado(s):**\n"
    if len(results) > 20:
        header += f"(Mostrando primeros 20 de {len(results)})\n\n"
        results = results[:20]
    return header + "\n".join(results)


def read_file(path: str) -> str:
    filepath = Path(path)
    if not filepath.exists():
        return f"El archivo '{path}' no existe."
    if not filepath.is_file():
        return f"'{path}' no es un archivo."

    size = filepath.stat().st_size
    if size > 1_000_000:
        return f"El archivo '{path}' es muy grande ({format_size(size)}). No lo leo completo."

    try:
        content = filepath.read_text(encoding="utf-8", errors="replace")
        lines = content.split("\n")
        if len(lines) > 200:
            preview = "\n".join(lines[:200])
            return f"{preview}\n\n... ({len(lines)} líneas totales, mostrando primeras 200)"
        return content
    except Exception as e:
        return f"Error leyendo '{path}': {e}"


def file_info(path: str) -> str:
    filepath = Path(path)
    if not filepath.exists():
        return f"El archivo '{path}' no existe."

    stat = filepath.stat()
    return (
        f"**{filepath.name}:**\n"
        f"- Ruta: {filepath.absolute()}\n"
        f"- Tamaño: {format_size(stat.st_size)}\n"
        f"- Modificado: {datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"- Creado: {datetime.fromtimestamp(stat.st_ctime).strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"- Tipo: {'Directorio' if filepath.is_dir() else 'Archivo'}"
    )


def organize_files(source: str, rules: dict | None = None) -> str:
    source_path = Path(source)
    if not source_path.exists():
        return f"La ruta '{source}' no existe."
    if not source_path.is_dir():
        return f"'{source}' no es un directorio."

    default_rules = {
        "Imágenes": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg"],
        "Documentos": [".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx"],
        "Videos": [".mp4", ".avi", ".mkv", ".mov", ".wmv"],
        "Música": [".mp3", ".wav", ".flac", ".aac", ".ogg"],
        "Código": [".py", ".js", ".ts", ".html", ".css", ".java", ".cpp"],
        "Archivos": [".zip", ".rar", ".7z", ".tar", ".gz"],
    }
    use_rules = rules or default_rules

    moved = 0
    for item in source_path.iterdir():
        if item.is_file():
            ext = item.suffix.lower()
            for folder, extensions in use_rules.items():
                if ext in extensions:
                    dest_dir = source_path / folder
                    dest_dir.mkdir(exist_ok=True)
                    shutil.move(str(item), str(dest_dir / item.name))
                    moved += 1
                    break

    return f"Organizados {moved} archivos en '{source}'."


def copy_file(source: str, destination: str) -> str:
    try:
        src = Path(source)
        if src.is_dir():
            shutil.copytree(str(src), destination)
        else:
            shutil.copy2(str(src), destination)
        return f"Copiado '{source}' a '{destination}'."
    except Exception as e:
        return f"Error copiando: {e}"


def move_file(source: str, destination: str) -> str:
    try:
        shutil.move(source, destination)
        return f"Movido '{source}' a '{destination}'."
    except Exception as e:
        return f"Error moviendo: {e}"


def delete_file(path: str) -> str:
    filepath = Path(path)
    if not filepath.exists():
        return f"El archivo '{path}' no existe."
    try:
        if filepath.is_dir():
            shutil.rmtree(str(filepath))
        else:
            filepath.unlink()
        return f"Eliminado: '{path}'."
    except Exception as e:
        return f"Error eliminando: {e}"


def list_directory(path: str | None = None) -> str:
    dir_path = Path(path) if path else Path.cwd()
    if not dir_path.exists():
        return f"La ruta '{path}' no existe."

    items = []
    for item in sorted(dir_path.iterdir()):
        icon = "[DIR]" if item.is_dir() else "    "
        size = format_size(item.stat().st_size) if item.is_file() else ""
        items.append(f"{icon} {item.name} {size}")

    if not items:
        return f"Directorio vacío: {dir_path}"
    return f"**Contenido de {dir_path}:**\n" + "\n".join(items)


def format_size(size_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}PB"
