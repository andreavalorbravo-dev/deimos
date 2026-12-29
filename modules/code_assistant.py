import subprocess
import sys
from pathlib import Path


def run_tests(project_path: str | None = None) -> str:
    test_path = Path(project_path) if project_path else Path.cwd()
    if not test_path.exists():
        return f"La ruta '{project_path}' no existe."

    for cmd in [
        [sys.executable, "-m", "pytest", "-q"],
        ["npm", "test", "--", "--runInBand"],
    ]:
        try:
            result = subprocess.run(
                cmd,
                cwd=str(test_path),
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.returncode == 0 or "pytest" in str(cmd):
                output = result.stdout or result.stderr
                return f"**Resultado de tests en {test_path.name}:**\n```\n{output[:1500]}\n```"
        except FileNotFoundError:
            continue
        except subprocess.TimeoutExpired:
            return f"Los tests en '{test_path}' tardaron demasiado (>120s)."

    return f"No se pudieron ejecutar tests en '{test_path.name}'."


def lint_code(project_path: str | None = None) -> str:
    lint_path = Path(project_path) if project_path else Path.cwd()
    if not lint_path.exists():
        return f"La ruta '{project_path}' no existe."

    tools = [
        ([sys.executable, "-m", "ruff", "check", "."], "Ruff"),
        ([sys.executable, "-m", "flake8", "."], "Flake8"),
        (["npx", "eslint", "."], "ESLint"),
    ]
    for cmd, name in tools:
        try:
            result = subprocess.run(
                cmd,
                cwd=str(lint_path),
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0:
                return f"**Lint ({name}):** Sin errores 😊"
            output = (result.stdout or result.stderr or "").strip()
            if output:
                return f"**Lint ({name}):**\n```\n{output[:1500]}\n```"
        except FileNotFoundError:
            continue
        except subprocess.TimeoutExpired:
            continue

    return f"No se encontró una herramienta de lint disponible en '{lint_path.name}'."


def suggest_project_refactor(project_name: str, path: str | None = None) -> str:
    return (
        f"Para refactorizar '{project_name}', te recomiendo:\n"
        f"1. Analizar primero qué está haciendo (usa /proyecto {project_name})\n"
        f"2. Identificar los módulos más grandes o acoplados\n"
        f"3. Pregúntame 'explica la estructura de {project_name}' y te daré un desglose\n"
        f"4. Hacemos pequeños cambios incrementales con tests"
    )


def read_project_readme(project_name: str) -> str:
    from config import PROJECTS_DIR
    project_path = PROJECTS_DIR / project_name
    if not project_path.exists():
        return f"No encontré el proyecto '{project_name}'."

    readme = project_path / "README.md"
    if not readme.exists():
        return f"El proyecto '{project_name}' no tiene README.md."

    try:
        content = readme.read_text(encoding="utf-8", errors="replace")
        lines = content.split("\n")
        if len(lines) > 100:
            return "\n".join(lines[:100]) + f"\n\n... ({len(lines) - 100} líneas más)"
        return content
    except Exception as e:
        return f"Error leyendo README: {e}"
