from datetime import datetime
import socket


def web_search(query: str, num_results: int = 5) -> str:
    try:
        from googlesearch import search
        results = list(search(query, num_results=num_results))
        if not results:
            return f"No encontré resultados para '{query}'."

        lines = [f"**Resultados para '{query}':**"]
        for i, url in enumerate(results, 1):
            lines.append(f"{i}. {url}")
        return "\n".join(lines)
    except ImportError:
        return "googlesearch-python no instalado. Ejecuta: pip install googlesearch-python"
    except Exception as e:
        return f"Error buscando: {e}"


def get_time(timezone: str | None = None) -> str:
    now = datetime.now()
    if timezone:
        return f"Hora actual ({timezone}): {now.strftime('%H:%M:%S')} - {now.strftime('%d/%m/%Y')}"
    return f"Hora actual: {now.strftime('%H:%M:%S')} - {now.strftime('%d/%m/%Y (%A)')}"


def get_date() -> str:
    now = datetime.now()
    return now.strftime("%A %d de %B de %Y")


def get_ip() -> str:
    try:
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
        return f"Tu IP local: {ip} (hostname: {hostname})"
    except Exception as e:
        return f"Error obteniendo IP: {e}"


def calculate(expression: str) -> str:
    import re
    allowed = re.compile(r'^[\d\s\+\-\*\/\.\(\)\%]+$')
    if "**" in expression or not allowed.match(expression):
        return "Expresión matemática no válida."
    try:
        result = eval(expression)
        return f"{expression} = {result}"
    except Exception as e:
        return f"Error calculando: {e}"
