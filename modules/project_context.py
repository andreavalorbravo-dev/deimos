from pathlib import Path
from config import PROJECTS_DIR, PROJECT_EXTENSIONS, IGNORE_DIRS


def scan_projects() -> list[dict]:
    projects = []
    if not PROJECTS_DIR.exists():
        return projects

    for item in sorted(PROJECTS_DIR.iterdir()):
        if not item.is_dir():
            continue
        if item.name.startswith(".") or item.name in IGNORE_DIRS:
            continue
        _scan_dir(item, projects, depth=0)
    return projects


def _looks_like_project(path: Path) -> bool:
    """Heurística: una carpeta es un proyecto (no un contenedor) si tiene
    archivos propios en su raíz (README, .git, código, iconos, etc.).
    Las carpetas sin archivos () solo con subcarpetas son contenedores."""
    for f in path.iterdir():
        if f.is_file() and not f.name.startswith("."):
            return True
    if (path / ".git").exists():
        return True
    return False


def _scan_dir(path: Path, projects: list, depth: int = 0, max_depth: int = 2):
    """Recorre directorios: añade proyectos reales y entra en carpetas contenedoras."""
    if _looks_like_project(path):
        projects.append(analyze_project(path))
        return
    if depth >= max_depth:
        projects.append(analyze_project(path))
        return
    for child in sorted(path.iterdir()):
        if not child.is_dir():
            continue
        if child.name.startswith(".") or child.name in IGNORE_DIRS:
            continue
        _scan_dir(child, projects, depth + 1, max_depth)


def analyze_project(path: Path) -> dict:
    info = {
        "name": path.name,
        "path": str(path),
        "files": 0,
        "languages": {},
        "has_readme": False,
        "has_git": False,
        "has_package_json": False,
        "has_requirements": False,
        "has_main_entry": False,
        "description": "",
        "total_size": 0,
    }

    ext_count = {}
    try:
        for f in path.rglob("*"):
            if any(d in f.parts for d in IGNORE_DIRS):
                continue
            if f.is_file():
                info["files"] += 1
                ext = f.suffix.lower()
                if ext:
                    ext_count[ext] = ext_count.get(ext, 0) + 1
                info["total_size"] += f.stat().st_size
    except PermissionError:
        pass

    info["has_readme"] = (path / "README.md").exists() or (path / "readme.md").exists()
    info["has_git"] = (path / ".git").exists()
    info["has_package_json"] = (path / "package.json").exists()
    info["has_requirements"] = (path / "requirements.txt").exists() or (path / "pyproject.toml").exists()

    main_files = ["main.py", "app.py", "index.js", "index.ts", "index.html", "server.py"]
    info["has_main_entry"] = any((path / f).exists() for f in main_files)

    lang_map = {}
    for lang, exts in PROJECT_EXTENSIONS.items():
        for ext in exts:
            if ext in ext_count:
                lang_map[lang] = lang_map.get(lang, 0) + ext_count[ext]
    info["languages"] = lang_map

    if info["has_readme"]:
        try:
            readme = path / "README.md"
            if not readme.exists():
                readme = path / "readme.md"
            if readme.exists():
                content = readme.read_text(encoding="utf-8", errors="replace")
                lines = [l.strip() for l in content.split("\n") if l.strip()]
                for line in lines:
                    if line.startswith("#"):
                        continue
                    if len(line) > 10:
                        info["description"] = line[:200]
                        break
        except Exception:
            pass

    if not info["description"]:
        info["description"] = f"Proyecto con {info['files']} archivos"

    return info


def get_projects_summary() -> str:
    projects = scan_projects()
    if not projects:
        return "No se encontraron proyectos en el directorio de trabajo."

    lines = ["**Tus proyectos activos:**\n"]
    for p in projects:
        langs = ", ".join(p["languages"].keys()) if p["languages"] else "N/A"
        size = format_size(p["total_size"])
        entry = "Si" if p["has_main_entry"] else "No"
        git = "Si" if p["has_git"] else "No"
        lines.append(
            f"### {p['name']}\n"
            f"  {p['description']}\n"
            f"  Lenguajes: {langs} | Archivos: {p['files']} | Tamaño: {size}\n"
            f"  Git: {git} | Entry point: {entry}\n"
        )
    return "\n".join(lines)


def get_project_detail(name: str) -> str:
    projects = scan_projects()
    for p in projects:
        if p["name"].lower() == name.lower():
            lines = [
                f"**{p['name']}:**\n",
                f"Ruta: {p['path']}",
                f"Descripción: {p['description']}",
                f"Lenguajes: {', '.join(p['languages'].keys()) or 'N/A'}",
                f"Archivos: {p['files']}",
                f"Tamaño: {format_size(p['total_size'])}",
                f"Git: {'Sí' if p['has_git'] else 'No'}",
                f"README: {'Sí' if p['has_readme'] else 'No'}",
                f"Entry point: {'Sí' if p['has_main_entry'] else 'No'}",
            ]
            return "\n".join(lines)

    available = [pr["name"] for pr in projects]
    return f"No encontré un proyecto llamado '{name}'. Proyectos disponibles: {', '.join(available)}"


def format_size(size_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}TB"
