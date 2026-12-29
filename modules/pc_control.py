import subprocess
import psutil
import os
import json
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

from config import PROJECTS_DIR


APP_ALIASES = {
    "vscode": "code",
    "visual studio code": "code",
    "code": "code",
    "unity": "unityhub",
    "unity hub": "unityhub",
    "notepad": "notepad.exe",
    "calc": "calc.exe",
    "calculadora": "calc.exe",
    "chrome": "chrome",
    "google chrome": "chrome",
    "firefox": "firefox",
    "edge": "msedge",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "paint": "mspaint",
    "calculator": "calc",
    "spotify": "spotify",
    "terminal": "wt",
    "windows terminal": "wt",
    "powershell": "powershell",
    "cmd": "cmd",
    "command prompt": "cmd",
    "task manager": "taskmgr",
    "discord": "discord",
    "steam": "steam",
    "gitkraken": "gitkraken",
    "sourcetree": "sourcetree",
    "postman": "postman",
    "insomnia": "insomnia",
    "docker": "docker desktop",
    "obsidian": "obsidian",
    "notion": "notion",
}


WORKSPACE_PRESETS = {
    "desarrollo": {
        "apps": ["vscode", "terminal"],
        "urls": [],
        "description": "Entorno de desarrollo (VS Code + Terminal)"
    },
    "unity": {
        "apps": ["unity", "vscode"],
        "urls": [],
        "description": "Unity + VS Code para scripts"
    },
    "web": {
        "apps": ["vscode", "chrome"],
        "urls": ["http://localhost:3000", "http://localhost:8000"],
        "description": "Desarrollo web (VS Code + Chrome + localhost)"
    },
    "fullstack": {
        "apps": ["vscode", "terminal", "chrome", "postman"],
        "urls": ["http://localhost:3000", "http://localhost:8000/docs"],
        "description": "Full stack (VS Code + Terminal + Chrome + Postman)"
    },
    "documentacion": {
        "apps": ["obsidian", "chrome"],
        "urls": [],
        "description": "Documentación (Obsidian + Navegador)"
    },
    "limpio": {
        "apps": [],
        "urls": [],
        "description": "Cerrar todo y empezar limpio"
    },
}


# ============ Atajos rápidos para la web ============
# Añade los tuyos: "folder" abre una carpeta y "exe" abre un programa o archivo.
SHORTCUTS = [
    {"key": "documentos", "label": "Documentos", "icon": "📄", "target": Path.home() / "Documents", "kind": "folder"},
    {"key": "descargas", "label": "Descargas", "icon": "📥", "target": Path.home() / "Downloads", "kind": "folder"},
]


def available_shortcuts() -> list[dict]:
    out = []
    for s in SHORTCUTS:
        target = s["target"]
        exists = os.path.exists(target)
        out.append({"key": s["key"], "label": s["label"], "icon": s["icon"], "exists": exists})
    return out


def launch_shortcut(key: str) -> tuple[bool, str]:
    entry = next((s for s in SHORTCUTS if s["key"] == key), None)
    if not entry:
        return False, f"No existe el atajo '{key}'."
    target = str(entry["target"])
    if not os.path.exists(target):
        return False, f"No se encontró el destino: {target}"
    try:
        if entry["kind"] == "folder":
            subprocess.Popen(["explorer.exe", target])
        else:
            os.startfile(target)
        return True, f"Abriendo {entry['label']}..."
    except Exception as e:
        return False, f"Error abriendo {entry['label']}: {e}"


# ============ App Control ============

def open_app(app: str, args: str = "") -> str:
    app_lower = app.lower().strip()
    command = APP_ALIASES.get(app_lower, app)
    try:
        if args:
            subprocess.Popen(f"{command} {args}", shell=True)
        else:
            subprocess.Popen(command, shell=True)
        return f"Abriendo {app}..."
    except FileNotFoundError:
        return f"No encontré la aplicación '{app}'. Intenta con otro nombre."
    except Exception as e:
        return f"Error abriendo {app}: {e}"


def close_app(app: str) -> str:
    """Cierra una aplicación por nombre."""
    closed = 0
    app_lower = app.lower().strip()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if proc.info["name"] and app_lower in proc.info["name"].lower():
                proc.terminate()
                closed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if closed > 0:
        return f"Cerrados {closed} proceso(s) de '{app}'."
    return f"No encontré procesos activos de '{app}'."


def force_close_app(app: str) -> str:
    """Fuerza el cierre de una aplicación."""
    killed = 0
    app_lower = app.lower().strip()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if proc.info["name"] and app_lower in proc.info["name"].lower():
                proc.kill()
                killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if killed > 0:
        return f"Terminados {killed} proceso(s) de '{app}' (forzado)."
    return f"No encontré procesos activos de '{app}'."


def list_running_apps() -> str:
    """Lista aplicaciones con ventana visible."""
    try:
        import pywinauto
        from pywinauto import Desktop
        desktop = Desktop(backend="uia")
        windows = desktop.windows()
        visible = []
        for w in windows:
            try:
                if w.is_visible() and w.window_text():
                    visible.append({
                        "title": w.window_text()[:80],
                        "class": w.class_name(),
                        "pid": w.process_id()
                    })
            except Exception:
                continue
        if not visible:
            return "No hay ventanas visibles detectadas."
        lines = ["**Ventanas visibles:**"]
        for v in visible[:20]:
            lines.append(f"- {v['title']} ({v['class']}, PID: {v['pid']})")
        return "\n".join(lines)
    except ImportError:
        return "pywinauto no instalado. Ejecuta: pip install pywinauto"
    except Exception as e:
        return f"Error listando ventanas: {e}"


def focus_app(app: str) -> str:
    """Trae una aplicación al frente."""
    try:
        import pywinauto
        from pywinauto import Desktop
        app_lower = app.lower().strip()
        desktop = Desktop(backend="uia")
        windows = desktop.windows()
        for w in windows:
            try:
                if w.is_visible() and app_lower in w.window_text().lower():
                    w.set_focus()
                    return f"Enfocado: {w.window_text()}"
            except Exception:
                continue
        return f"No encontré ventana visible para '{app}'"
    except ImportError:
        return "pywinauto no instalado. Ejecuta: pip install pywinauto"
    except Exception as e:
        return f"Error enfocando app: {e}"


# ============ Window Management ============

def move_window(title: str, x: int, y: int, width: int = None, height: int = None) -> str:
    """Mueve y redimensiona una ventana."""
    try:
        import pywinauto
        from pywinauto import Desktop
        desktop = Desktop(backend="uia")
        windows = desktop.windows()
        for w in windows:
            try:
                if w.is_visible() and title.lower() in w.window_text().lower():
                    rect = w.rectangle()
                    w.move_window(x, y, width or rect.width(), height or rect.height())
                    return f"Ventana movida a ({x}, {y})"
            except Exception:
                continue
        return f"No encontré ventana con título '{title}'"
    except ImportError:
        return "pywinauto no instalado. Ejecuta: pip install pywinauto"
    except Exception as e:
        return f"Error moviendo ventana: {e}"


def snap_window(title: str, position: str) -> str:
    """Ajusta ventana: left, right, top, bottom, maximize, minimize, restore."""
    try:
        import pywinauto
        from pywinauto import Desktop
        desktop = Desktop(backend="uia")
        windows = desktop.windows()
        for w in windows:
            try:
                if w.is_visible() and title.lower() in w.window_text().lower():
                    if position == "left":
                        w.move_window(0, 0, 960, 1040)
                    elif position == "right":
                        w.move_window(960, 0, 960, 1040)
                    elif position == "top":
                        w.move_window(0, 0, 1920, 520)
                    elif position == "bottom":
                        w.move_window(0, 520, 1920, 520)
                    elif position == "maximize":
                        w.maximize()
                    elif position == "minimize":
                        w.minimize()
                    elif position == "restore":
                        w.restore()
                    else:
                        return f"Posición desconocida: {position}. Usa: left, right, top, bottom, maximize, minimize, restore"
                    return f"Ventana ajustada: {position}"
            except Exception:
                continue
        return f"No encontré ventana con título '{title}'"
    except ImportError:
        return "pywinauto no instalado. Ejecuta: pip install pywinauto"
    except Exception as e:
        return f"Error ajustando ventana: {e}"


def minimize_all() -> str:
    """Minimiza todas las ventanas (Show Desktop)."""
    try:
        import pyautogui
        pyautogui.hotkey('win', 'd')
        return "Todas las ventanas minimizadas (Escritorio)."
    except Exception as e:
        return f"Error: {e}"


# ============ Terminal / Command Execution ============

def run_command(command: str, cwd: str = None, wait: bool = True, timeout: int = 30) -> str:
    """Ejecuta un comando en terminal."""
    try:
        if cwd and not os.path.isdir(cwd):
            return f"Directorio no existe: {cwd}"
        
        if wait:
            result = subprocess.run(
                command, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout
            )
            output = result.stdout.strip()
            if result.stderr:
                output += f"\n[stderr] {result.stderr.strip()}"
            if result.returncode != 0:
                output += f"\n[exit code: {result.returncode}]"
            return output or f"Comando ejecutado (código: {result.returncode})"
        else:
            subprocess.Popen(command, shell=True, cwd=cwd)
            return f"Comando iniciado en background: {command}"
    except subprocess.TimeoutExpired:
        return f"Timeout ({timeout}s) ejecutando: {command}"
    except Exception as e:
        return f"Error ejecutando comando: {e}"


def open_terminal(cwd: str = None, shell: str = "wt") -> str:
    """Abre terminal en directorio específico."""
    try:
        path = cwd or str(PROJECTS_DIR)
        path = str(Path(path).resolve())
        
        if shell == "wt":
            # Windows Terminal: use new-tab with directory
            cmd = f'wt -d "{path}"'
        elif shell == "powershell":
            cmd = f'powershell -NoExit -Command "Set-Location \'{path}\'"'
        elif shell == "cmd":
            cmd = f'cmd /k cd /d "{path}"'
        else:
            cmd = f'wt -d "{path}"'
        
        # Use creation flags to avoid inheriting wrong cwd
        subprocess.Popen(cmd, shell=True, cwd=path, creationflags=subprocess.CREATE_NEW_CONSOLE)
        return f"Terminal abierto en: {path}"
    except Exception as e:
        return f"Error abriendo terminal: {e}"


# ============ Browser Control ============

def open_url(url: str, browser: str = "default") -> str:
    """Abre URL en navegador."""
    try:
        if not url.startswith(("http://", "https://", "file://")):
            url = "https://" + url
        
        # Sin shell: la dirección no se puede colar como comando
        exe = {"chrome": "chrome", "firefox": "firefox", "edge": "msedge"}.get(browser)
        if exe and '"' not in url:
            os.startfile(exe, arguments=f'"{url}"')
        else:
            webbrowser.open(url)
        return f"Abriendo: {url}"
    except Exception as e:
        return f"Error abriendo URL: {e}"


def open_urls(urls: List[str], browser: str = "default") -> str:
    """Abre múltiples URLs."""
    results = []
    for url in urls:
        results.append(open_url(url, browser))
    return "\n".join(results)


# ============ Workspace Presets ============

def list_workspace_presets() -> str:
    lines = ["**Presets de espacio de trabajo:**"]
    for key, preset in WORKSPACE_PRESETS.items():
        apps = ", ".join(preset["apps"]) if preset["apps"] else "(ninguna)"
        urls = ", ".join(preset["urls"]) if preset["urls"] else "(ninguna)"
        lines.append(f"- **{key}**: {preset['description']}")
        lines.append(f"  Apps: {apps}")
        lines.append(f"  URLs: {urls}")
    return "\n".join(lines)


def apply_workspace_preset(preset: str) -> str:
    """Aplica un preset de espacio de trabajo."""
    preset_lower = preset.lower().strip()
    if preset_lower not in WORKSPACE_PRESETS:
        return f"Preset desconocido: {preset}. Usa: {', '.join(WORKSPACE_PRESETS.keys())}"
    
    p = WORKSPACE_PRESETS[preset_lower]
    results = []
    
    # Close existing apps if "limpio"
    if preset_lower == "limpio":
        for app in ["code", "chrome", "firefox", "msedge", "wt", "powershell", "cmd", "unityhub", "postman", "obsidian", "notion"]:
            close_app(app)
            time.sleep(0.2)
        return "Entorno limpiado. Todas las apps principales cerradas."
    
    # Open apps
    for app in p["apps"]:
        results.append(open_app(app))
        time.sleep(0.5)
    
    # Open URLs
    if p["urls"]:
        results.append(open_urls(p["urls"]))
    
    return "\n".join(results)


def setup_project_environment(project_path: str, preset: str = "desarrollo") -> str:
    """Configura el entorno para un proyecto específico."""
    path = Path(project_path).expanduser().resolve()
    if not path.exists():
        return f"Ruta no existe: {project_path}"
    
    results = []
    
    # Open VS Code in project
    results.append(open_app("vscode", str(path)))
    time.sleep(0.5)
    
    # Open terminal in project
    results.append(open_terminal(str(path)))
    time.sleep(0.5)
    
    # Apply preset for additional apps
    if preset != "desarrollo":
        preset_result = apply_workspace_preset(preset)
        results.append(preset_result)
    
    return "\n".join(results)


# ============ System Info ============

def system_info() -> str:
    cpu = psutil.cpu_percent(interval=0.5)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("C:\\")
    boot = datetime.fromtimestamp(psutil.boot_time())
    uptime = datetime.now() - boot

    hours, remainder = divmod(int(uptime.total_seconds()), 3600)
    minutes, _ = divmod(remainder, 60)

    return (
        f"**Sistema:**\n"
        f"- CPU: {cpu}%\n"
        f"- RAM: {mem.percent}% ({mem.used // (1024**3)}GB / {mem.total // (1024**3)}GB)\n"
        f"- Disco C:\\: {disk.percent}% ({disk.used // (1024**3)}GB / {disk.total // (1024**3)}GB)\n"
        f"- Uptime: {hours}h {minutes}m\n"
        f"- Procesos activos: {len(psutil.pids())}"
    )


def screenshot(filename: str | None = None) -> str:
    try:
        import pyautogui
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
        filepath = os.path.join(os.path.expanduser("~"), "Desktop", filename)
        pyautogui.screenshot(filepath)
        return f"Screenshot guardado en: {filepath}"
    except ImportError:
        return "pyautogui no instalado. Ejecuta: pip install pyautogui"
    except Exception as e:
        return f"Error tomando screenshot: {e}"


def kill_process(name: str) -> str:
    killed = 0
    for proc in psutil.process_iter(["name"]):
        try:
            if proc.info["name"] and name.lower() in proc.info["name"].lower():
                proc.kill()
                killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if killed > 0:
        return f"Terminados {killed} proceso(s) relacionados con '{name}'."
    return f"No encontré procesos activos con '{name}'."


def list_processes(top_n: int = 10) -> str:
    procs = []
    for proc in psutil.process_iter(["name", "cpu_percent", "memory_percent"]):
        try:
            procs.append(proc.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    procs.sort(key=lambda p: p.get("cpu_percent", 0) or 0, reverse=True)
    lines = [f"**Top {top_n} procesos por CPU:**"]
    for p in procs[:top_n]:
        name = p.get("name", "?")
        cpu = p.get("cpu_percent", 0) or 0
        mem = (p.get("memory_percent", 0) or 0)
        lines.append(f"- {name}: CPU {cpu}%, RAM {mem:.1f}%")
    return "\n".join(lines)


def get_volume_info() -> str:
    return "Para control de volumen necesito pywinauto o similar. Usa el icono de volumen del sistema."


def get_ip_info() -> str:
    import socket
    try:
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
        return f"Hostname: {hostname}\nIP local: {ip}"
    except Exception as e:
        return f"Error obteniendo info de red: {e}"


# ============ File/Explorer ============

def open_folder(path: str) -> str:
    """Abre carpeta en Explorador."""
    p = Path(path).expanduser().resolve()
    if not p.exists():
        return f"Ruta no existe: {path}"
    try:
        subprocess.Popen(["explorer.exe", str(p)])
        return f"Abriendo carpeta: {p}"
    except Exception as e:
        return f"Error abriendo carpeta: {e}"


def open_file(path: str) -> str:
    """Abre archivo con aplicación por defecto."""
    p = Path(path).expanduser().resolve()
    if not p.exists():
        return f"Archivo no existe: {path}"
    try:
        os.startfile(str(p))
        return f"Abriendo archivo: {p.name}"
    except Exception as e:
        return f"Error abriendo archivo: {e}"


# ============ Action Map for Command Router ============

PC_CONTROL_ACTIONS = {
    "open_app": open_app,
    "close_app": close_app,
    "force_close_app": force_close_app,
    "list_running_apps": list_running_apps,
    "focus_app": focus_app,
    "move_window": move_window,
    "snap_window": snap_window,
    "minimize_all": minimize_all,
    "run_command": run_command,
    "open_terminal": open_terminal,
    "open_url": open_url,
    "open_urls": open_urls,
    "list_workspace_presets": list_workspace_presets,
    "apply_workspace_preset": apply_workspace_preset,
    "setup_project_environment": setup_project_environment,
    "system_info": system_info,
    "screenshot": screenshot,
    "kill_process": kill_process,
    "list_processes": list_processes,
    "open_folder": open_folder,
    "open_file": open_file,
}


def execute_pc_action(action: str, params: dict) -> str:
    """Ejecuta una acción de control de PC."""
    handler = PC_CONTROL_ACTIONS.get(action)
    if handler:
        try:
            return handler(**params) if params else handler()
        except Exception as e:
            return f"Error en '{action}': {e}"
    return f"Acción de PC desconocida: {action}"


if __name__ == "__main__":
    print(list_workspace_presets())