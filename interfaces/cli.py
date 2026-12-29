import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich import box
from rich.columns import Columns

import core.brain as brain
import core.memory as memory
from core.memory import save_message, get_history, clear_history, get_preference, set_preference
from core.personality import NOT_DONE, action_hint, get_system_prompt
from core.command_router import extract_action, execute_action
from modules import project_context
from modules.automation import check_reminders, list_reminders
from config import CLI_NAME, CLI_VERSION, OLLAMA_MODEL, PROJECTS_DIR, USER_NAME


console = Console()


def print_banner():
    banner = f"""[bold cyan]
    ██████╗ ███████╗██╗███╗   ███╗ ██████╗ ███████╗
    ██╔══██╗██╔════╝██║████╗ ████║██╔═══██╗██╔════╝
    ██║  ██║█████╗  ██║██╔████╔██║██║   ██║███████╗
    ██║  ██║██╔══╝  ██║██║╚██╔╝██║██║   ██║╚════██║
    ██████╔╝███████╗██║██║ ╚═╝ ██║╚██████╔╝███████║
    ╚═════╝ ╚══════╝╚═╝╚═╝     ╚═╝ ╚═════╝ ╚══════╝
    [/bold cyan]"""
    console.print(banner)
    console.print(Panel(
        f"[bold green]{CLI_NAME}[/bold green] v{CLI_VERSION} - Tu asistente personal local\n"
        f"[dim]Motor:[/dim] [yellow]{OLLAMA_MODEL}[/yellow]  "
        f"[dim]Proyectos:[/dim] [cyan]{len(project_context.scan_projects())}[/cyan]\n"
        f"[dim]Escribe[/dim] [bold]/ayuda[/bold] [dim]para ver comandos[/dim]",
        box=box.DOUBLE,
        border_style="cyan",
        expand=False,
    ))


def print_help():
    help_lines = [
        "[bold cyan]/ayuda[/bold cyan] - Muestra esta ayuda",
        "[bold cyan]/limpiar[/bold cyan] - Borra el historial de conversación",
        "[bold cyan]/proyectos[/bold cyan] - Lista tus proyectos",
        "[bold cyan]/proyecto [nombre][/bold cyan] - Detalle de un proyecto",
        "[bold cyan]/recordatorios[/bold cyan] - Muestra tus recordatorios",
        "[bold cyan]/info[/bold cyan] - Información del sistema",
        "[bold cyan]/modelo[/bold cyan] - Muestra el modelo en uso",
        "[bold cyan]/voz[/bold cyan] - Activa/desactiva que Deimos te HABLE",
        "[bold cyan]/manoslibres[/bold cyan] - Modo manos libres: te escucha y responde solo",
        "[bold cyan]/escuchar[/bold cyan] - Deimos te ESCUCHA una vez por el micrófono",
        "[bold cyan]/micros[/bold cyan] - Lista los micrófonos detectados",
        "[bold cyan]/salir[/bold cyan] - Cierra Deimos",
        "",
        "[dim]En manos libres di 'salir' o 'parar' para desactivarlo.[/dim]",
        "",
        "[dim]También puedes hablar naturalmente (escrito):[/dim]",
        "  'abre visual studio code'",
        "  '¿cuánta memoria tengo disponible?'",
        "  'busca archivos .py en mis proyectos'",
        "  'recuérdame revisar el deploy mañana a las 9'",
        "  '¿qué proyectos tengo?'",
    ]
    console.print(Panel("\n".join(help_lines), title="[bold]Comandos Deimos[/bold]", border_style="cyan"))


def handle_slash_command(command: str) -> bool:
    cmd = command.lower().strip()

    if cmd == "/ayuda" or cmd == "/help":
        print_help()
        return True
    elif cmd == "/limpiar":
        clear_history()
        console.print("[yellow]Historial de conversación borrado.[/yellow]")
        return True
    elif cmd == "/proyectos":
        console.print(Markdown(project_context.get_projects_summary()))
        return True
    elif cmd.startswith("/proyecto "):
        name = cmd[len("/proyecto "):].strip()
        console.print(Markdown(project_context.get_project_detail(name)))
        return True
    elif cmd == "/recordatorios":
        console.print(Markdown(list_reminders()))
        return True
    elif cmd == "/info":
        from modules.pc_control import system_info
        console.print(Markdown(system_info()))
        return True
    elif cmd == "/modelo":
        console.print(f"[bold]Modelo en uso:[/bold] [yellow]{OLLAMA_MODEL}[/yellow]")
        try:
            models = brain.list_models()
            console.print(f"[dim]Modelos disponibles:[/dim] {', '.join(models)}")
        except Exception:
            console.print("[red]No se pudo conectar a Ollama. ¿Está el servidor corriendo?[/red]")
        return True
    elif cmd == "/salir":
        console.print(f"[bold cyan]¡Hasta pronto, {USER_NAME}! Deimos se despide. 👋[/bold cyan]")
        sys.exit(0)
    elif cmd == "/voz" or cmd == "/taas":
        toggle = not (get_preference("tts") == "on")
        set_preference("tts", "on" if toggle else "off")
        console.print(f"[bold]Texto a voz {'activado' if toggle else 'desactivado'}.[/bold]")
        if toggle:
            speak(f"Texto a voz activado. Hola, {USER_NAME}.")
        return True
    elif cmd == "/escuchar" or cmd == "/mic":
        from modules.voice import listen_once, get_input_device, get_model_ready
        if get_input_device() is None:
            console.print("[red]No se detectó ningún micrófono de entrada.[/red]")
            return True
        if not get_model_ready():
            console.print("[dim]Cargando modelo de voz (primera vez toma unos segundos)...[/dim]")
        console.print("[bold cyan]🎤 Escuchando... habla ahora (offline).[/bold cyan]")
        try:
            text = listen_once()
        except FileNotFoundError as e:
            console.print(f"[red]{e}[/red]")
            return True
        except Exception as e:
            console.print(f"[red]Error escuchando: {e}[/red]")
            return True
        if not text:
            console.print("[yellow]No te entendí. Inténtalo de nuevo o escribe el mensaje.[/yellow]")
            return True
        console.print(f"[dim]Reconocido:[/dim] [green]{text}[/green]")
        run_conversation_turn(text)
        return True
    elif cmd == "/manoslibres" or cmd == "/manos_libres":
        hands_free_mode()
        return True
    elif cmd == "/micros" or cmd == "/microfonos":
        from modules.voice import list_microphones
        console.print(Markdown(list_microphones()))
        return True

    return False


def _clean_for_speech(text: str) -> str:
    import re
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"[_*`>|]", "", text)
    text = re.sub(r"\s{2,}", " ", text)
    text = text.replace("{", "").replace("}", "").replace('"', "")
    return text.strip()


_speak_threads = []


def speak(text: str):
    if get_preference("tts") != "on":
        return
    import threading
    clean = _clean_for_speech(text)
    if not clean:
        return
    # capar longitud para no hablar párrafos eternos
    if len(clean) > 300:
        clean = clean[:300] + "..."
    thread = threading.Thread(target=_speak_thread, args=(clean,), daemon=True)
    _speak_threads.append(thread)
    thread.start()


def wait_for_speech(timeout: float = 15.0):
    """Espera a que termine la voz en cola (para no escuchar el eco de Deimos)."""
    for t in list(_speak_threads):
        if t.is_alive():
            t.join(timeout)
    _speak_threads.clear()


def speech_busy() -> bool:
    import threading
    return any(t.is_alive() for t in list(_speak_threads))


def _speak_thread(text: str):
    try:
        import re
        text = re.sub(r"[\[\]()#*>`]", "", text)
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", 165)
        voices = engine.getProperty("voices")
        if len(voices) > 1:
            engine.setProperty("voice", voices[1].id)
        engine.say(text)
        engine.runAndWait()
    except Exception:
        pass


def run_conversation_turn(user_input: str):
    save_message("user", user_input)

    console.print("[dim]Deimos está pensando...[/dim]")

    project_summary = project_context.get_projects_summary()
    system_prompt = get_system_prompt(project_summary)

    history = get_history()
    messages = [{"role": "system", "content": system_prompt}]
    for msg in history:
        messages.append({"role": msg["role"], "content": msg["content"]})
    hint = action_hint(user_input)
    messages += hint

    full_response = []
    with console.status("[bold cyan]", spinner="dots"):
        try:
            for chunk in brain.chat_stream(messages, only_action=bool(hint)):
                full_response.append(chunk)
        except Exception as e:
            console.print(f"[red]Error al conectar con Ollama: {e}[/red]")
            console.print("[yellow]Asegúrate de que el servidor Ollama esté corriendo y el modelo esté descargado.[/yellow]")
            return

    response_text = "".join(full_response).strip()

    action = extract_action(response_text)
    if action:
        action_name, params = action
        result = execute_action(action_name, params)
        console.print(Panel(
            f"[bold cyan]Deimos ({action_name}):[/bold cyan]\n{result}",
            border_style="cyan",
            box=box.ROUNDED,
        ))
        save_message("assistant", response_text)
        speak(result.split("\n")[0])
    else:
        if response_text:
            console.print(Panel(
                Markdown(response_text),
                border_style="green",
                box=box.ROUNDED,
                title="[bold]Deimos[/bold]",
            ))
            save_message("assistant", response_text)
            speak(response_text)
        else:
            console.print("[red]Deimos no respondió. Intenta de nuevo.[/red]")

    for reminder in check_reminders():
        console.print(f"[bold yellow]⏰ {reminder}[/bold yellow]")
        speak(reminder)


HANDS_FREE_STOP_WORDS = {
    "salir", "para", "parar", "detente", "detener",
    "deja de escuchar", "termina", "terminar", "finalizar",
    "salir del modo manos libres",
}


def hands_free_mode():
    """Bucle manos libres: escucha, procesa, responde y vuelve a escuchar."""
    from modules.voice import listen_once, get_input_device, get_model_ready

    if get_input_device() is None:
        console.print("[red]No se detectó ningún micrófono de entrada.[/red]")
        return

    if not get_model_ready():
        from modules.voice import find_model_dir, preload, MODEL_HELP
        if find_model_dir() is None:
            console.print(f"[yellow]{MODEL_HELP}[/yellow]")
            return
        preload()
        console.print("[dim]Cargando modelo de voz (puede tardar unos segundos)...[/dim]")
        import time
        while not get_model_ready():
            time.sleep(0.5)

    console.print(Panel(
        f"[bold green]🤖 Modo manos libres activado.[/bold green]\n"
        f"[dim]Deimos te escuchará y responderá solo. Di 'salir' o 'parar' para desactivarlo, "
        f"o pulsa Ctrl+C.[/dim]",
        border_style="green",
    ))

    while True:
        wait_for_speech()  # esperar a que Deimos termine de hablar (para no escuchar su eco)

        console.print("[bold cyan]🎤 Escuchando... (habla ahora o escribe 'salir')[/bold cyan]")
        try:
            text = listen_once()
        except FileNotFoundError as e:
            console.print(f"[red]{e}[/red]")
            continue
        except Exception as e:
            console.print(f"[red]Error escuchando: {e}[/red]")
            continue

        if not text:
            console.print("[dim]No te entendí. Intento de nuevo...[/dim]")
            continue

        console.print(f"[dim]Reconocido:[/dim] [green]{text}[/green]")

        normalized = text.lower().replace(".", "").replace(",", "").replace("!", "").replace("?", "").strip()
        if normalized in HANDS_FREE_STOP_WORDS:
            console.print("[bold yellow]🛑 Manos libres desactivado.[/bold yellow]")
            return

        try:
            run_conversation_turn(text)
        except KeyboardInterrupt:
            console.print("\n[bold yellow]🛑 Manos libres desactivado.[/bold yellow]")
            return


def main():
    sys.path.insert(0, str(BASE_DIR))
    memory.init()
    print_banner()

    # Precargar modelo de voz (Vosk) en segundo plano
    try:
        from modules.voice import preload
        preload()
    except Exception:
        pass

    if not brain.is_available():
        console.print("[bold red]⚠️  No se detectó Ollama en el sistema.[/bold red]")
        console.print("Para que Deimos funcione, necesitas instalar Ollama:\n")
        console.print("  1. Descarga desde [cyan]https://ollama.com/download[/cyan] (Windows)")
        console.print("  2. Instala y corre 'ollama serve'")
        console.print(f"  3. Descarga el modelo: [green]ollama pull {OLLAMA_MODEL}[/green]")
        console.print("  4. Vuelve a ejecutar este asistente.\n")
        answer = Prompt.ask("¿Continuar de todos modos? (s/n)", choices=["s", "n"], default="s")
        if answer.lower() != "s":
            return

    project_summary = project_context.get_projects_summary()
    system_prompt = get_system_prompt(project_summary)

    try:
        greeting = brain.chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Saluda de forma breve y personal a {USER_NAME}. Dile que estás listo."},
        ])
    except Exception:
        greeting = f"Hola, {USER_NAME}. Ollama no responde, así que de momento solo funcionan los comandos con /."
    console.print(Panel(Markdown(greeting), title="[bold]Deimos[/bold]", border_style="green"))

    while True:
        try:
            user_input = Prompt.ask("\n[bold cyan]Tú[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            console.print(f"\n[bold cyan]¡Hasta pronto, {USER_NAME}! 👋[/bold cyan]")
            break

        if not user_input.strip():
            continue

        if user_input.startswith("/"):
            handle_slash_command(user_input)
            continue

        run_conversation_turn(user_input)


if __name__ == "__main__":
    main()
