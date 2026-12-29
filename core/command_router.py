import json
import re
from pathlib import Path

from config import ALLOW_ADVANCED
from modules import pc_control, file_manager, web_info, automation
from core.memory import (
    get_active_project_context, set_active_project_task,
    add_project_decision, set_project_notes, get_context_summary_for_llm
)


ACTION_MAP = {
    "open_app": pc_control.open_app,
    "close_app": pc_control.close_app,
    "force_close_app": pc_control.force_close_app,
    "list_running_apps": pc_control.list_running_apps,
    "focus_app": pc_control.focus_app,
    "move_window": pc_control.move_window,
    "snap_window": pc_control.snap_window,
    "minimize_all": pc_control.minimize_all,
    "run_command": pc_control.run_command,
    "open_terminal": pc_control.open_terminal,
    "open_url": pc_control.open_url,
    "open_urls": pc_control.open_urls,
    "list_workspace_presets": pc_control.list_workspace_presets,
    "apply_workspace_preset": pc_control.apply_workspace_preset,
    "setup_project_environment": pc_control.setup_project_environment,
    "system_info": pc_control.system_info,
    "screenshot": pc_control.screenshot,
    "kill_process": pc_control.kill_process,
    "list_processes": pc_control.list_processes,
    "open_folder": pc_control.open_folder,
    "open_file": pc_control.open_file,
    "search_files": file_manager.search_files,
    "read_file": file_manager.read_file,
    "organize_files": file_manager.organize_files,
    "file_info": file_manager.file_info,
    "list_directory": file_manager.list_directory,
    "web_search": web_info.web_search,
    "get_time": web_info.get_time,
    "calculate": web_info.calculate,
    "reminder": automation.add_reminder_action,
    "list_reminders": automation.list_reminders,
    "complete_reminder": automation.complete_reminder_action,
    # Project context actions
    "get_active_project": get_active_project_context,
    "set_project_task": set_active_project_task,
    "add_project_decision": add_project_decision,
    "set_project_notes": set_project_notes,
    "get_context_summary": get_context_summary_for_llm,
}


# Acciones que solo funcionan con ALLOW_ADVANCED (config.py)
ADVANCED_ACTIONS = {"run_command", "kill_process", "force_close_app", "organize_files"}
RUNNABLE = {".exe", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".js", ".msi", ".scr", ".lnk", ".reg", ".hta", ".wsf", ".py", ".pyw"}


def blocked_reason(action_name: str, params: dict) -> str | None:
    """Sin el modo avanzado, la IA no puede ejecutar nada fuera de lo previsto."""
    if ALLOW_ADVANCED:
        return None
    blocked = action_name in ADVANCED_ACTIONS
    if action_name == "open_app":
        app = str(params.get("app", "")).lower().strip()
        blocked = app not in pc_control.APP_ALIASES or bool(params.get("args"))
    elif action_name == "open_file":
        blocked = Path(str(params.get("path", ""))).suffix.lower() in RUNNABLE
    elif action_name in ("open_url", "open_urls"):
        urls = params.get("urls") or [params.get("url", "")]
        blocked = any(str(u).lower().startswith("file:") for u in urls)
    if blocked:
        return "Por seguridad, esta acción está desactivada. Se activa con ALLOW_ADVANCED en config.py."
    return None


def extract_action(text: str) -> tuple[str, dict] | None:
    pattern = r'\{[^{}]*"action"\s*:\s*"([^"]+)"[^{}]*"params"\s*:\s*(\{[^{}]*\})[^{}]*\}'
    match = re.search(pattern, text, re.DOTALL)
    if match:
        action_name = match.group(1)
        try:
            params = json.loads(match.group(2))
        except json.JSONDecodeError:
            return None
        return (action_name, params)

    pattern_simple = r'\{[^{}]*"action"\s*:\s*"([^"]+)"[^{}]*\}'
    match = re.search(pattern_simple, text, re.DOTALL)
    if match:
        action_name = match.group(1)
        return (action_name, {})
    return None


def execute_action(action_name: str, params: dict) -> str:
    from modules import project_context
    if action_name == "list_projects":
        return project_context.get_projects_summary()

    reason = blocked_reason(action_name, params)
    if reason:
        return reason

    handler = ACTION_MAP.get(action_name)
    if handler:
        try:
            result = handler(**params) if params else handler()
            return str(result) if result else f"Acción '{action_name}' ejecutada correctamente."
        except Exception as e:
            return f"Error ejecutando '{action_name}': {e}"
    return f"Acción desconocida: {action_name}"
