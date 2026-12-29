import ollama
import json
from typing import Generator
from config import OLLAMA_MODEL, OLLAMA_HOST


_client = None

# Datos obligatorios de cada acción que se puede pedir hablando
_ACTIONS = {
    "reminder": ["message", "time"],
    "list_reminders": [],
    "calculate": ["expression"],
    "open_app": ["app"],
    "close_app": ["app"],
    "open_url": ["url"],
    "web_search": ["query"],
    "search_files": ["pattern"],
    "open_folder": ["path"],
    "open_file": ["path"],
    "minimize_all": [],
    "snap_window": ["title", "position"],
    "screenshot": [],
}
ACTION_SCHEMA = {
    "anyOf": [
        {
            "type": "object",
            "properties": {
                "action": {"type": "string", "const": name},
                "params": {
                    "type": "object",
                    "properties": {p: {"type": "string"} for p in params},
                    "required": params,
                    "additionalProperties": False,
                },
            },
            "required": ["action", "params"],
        }
        for name, params in _ACTIONS.items()
    ]
}


def get_client() -> ollama.Client:
    global _client
    if _client is None:
        _client = ollama.Client(host=OLLAMA_HOST)
    return _client


def chat(messages: list[dict], model: str | None = None) -> str:
    client = get_client()
    response = client.chat(
        model=model or OLLAMA_MODEL,
        messages=messages,
    )
    return response["message"]["content"]


def chat_stream(messages: list[dict], model: str | None = None, only_action: bool = False) -> Generator[str, None, None]:
    client = get_client()
    stream = client.chat(
        model=model or OLLAMA_MODEL,
        messages=messages,
        stream=True,
        # Las acciones se piden en JSON y sin variaciones, para que se cumplan siempre
        format=ACTION_SCHEMA if only_action else None,
        options={"num_predict": 256, "temperature": 0} if only_action else {"num_predict": 1024},
    )
    for chunk in stream:
        yield chunk["message"]["content"]


def list_models() -> list[str]:
    client = get_client()
    models = client.list()
    names = []
    for m in models.get("models", []):
        if isinstance(m, dict):
            names.append(m.get("name") or m.get("model") or "")
        elif hasattr(m, "model"):
            names.append(m.model)
        elif hasattr(m, "get"):
            name = m.get("name") or m.get("model")
            if name:
                names.append(name)
    return [n for n in names if n]


def pull_model(model: str) -> Generator[str, None, None]:
    client = get_client()
    for chunk in client.pull(model, stream=True):
        status = chunk.get("status", "")
        if "completed" in chunk:
            total = chunk.get("total", 0)
            completed = chunk.get("completed", 0)
            if total > 0:
                pct = int((completed / total) * 100)
                yield f"Descargando {model}... {pct}%"
        elif status:
            yield status


def is_available() -> bool:
    try:
        client = get_client()
        client.list()
        return True
    except Exception:
        return False
