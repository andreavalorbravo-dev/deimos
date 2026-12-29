import getpass
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "deimos.db"

# Todo se puede cambiar aquí o con variables de entorno.
PROJECTS_DIR = Path(os.getenv("DEIMOS_PROJECTS") or Path.home() / "Proyectos")
USER_NAME = os.getenv("DEIMOS_USER") or getpass.getuser()

OLLAMA_MODEL = os.getenv("DEIMOS_MODEL", "llama3.2")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# Micrófono preferido: parte de su nombre. Vacío = el predeterminado de Windows.
MIC_NAME = os.getenv("DEIMOS_MIC", "")

# El panel solo se abre desde este PC. No lo cambies a 0.0.0.0: da acceso a tus archivos.
WEB_HOST = "127.0.0.1"
WEB_PORT = 8000

# Permite que la IA ejecute comandos, fuerce el cierre de programas y mueva archivos.
# Un modelo puede equivocarse: actívalo solo si aceptas ese riesgo.
ALLOW_ADVANCED = os.getenv("DEIMOS_AVANZADO") == "1"

CLI_NAME = "Deimos"
CLI_VERSION = "1.0.0"

PROJECT_EXTENSIONS = {
    "python": [".py", ".pyw"],
    "javascript": [".js", ".jsx", ".mjs"],
    "typescript": [".ts", ".tsx"],
    "web": [".html", ".css", ".scss"],
    "data": [".json", ".yaml", ".yml", ".toml"],
    "docs": [".md", ".txt", ".rst"],
    "config": [".env", ".gitignore", "Dockerfile", "docker-compose.yml"],
}

IGNORE_DIRS = {
    "node_modules", "__pycache__", ".git", ".venv", "venv",
    "env", ".env", "dist", "build", ".next", ".nuxt",
    "coverage", ".cache", "tmp", ".opencode",
}

MAX_MEMORY_MESSAGES = 50
SYSTEM_PROMPT_MAX_CONTEXT = 4000
