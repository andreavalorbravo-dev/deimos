import json
import os
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from config import DATA_DIR, MIC_NAME

SAMPLE_RATE = 16000
CHANNELS = 1

# Vale el modelo pequeño (unos 40 MB) o el completo (más preciso, 1,4 GB)
MODEL_NAMES = ("vosk-model-es-0.42", "vosk-model-small-es-0.42")
MODEL_HELP = (
    "Falta el modelo de voz. Descarga vosk-model-small-es-0.42 desde "
    "https://alphacephei.com/vosk/models y descomprímelo en la carpeta data."
)


def find_model_dir() -> Path | None:
    return next((DATA_DIR / n for n in MODEL_NAMES if (DATA_DIR / n).is_dir()), None)


# Límites de escucha
MAX_LISTEN_SECONDS = 10.0    # tiempo máximo total de escucha
SILENCE_END_SECONDS = 1.0    # silencio que detiene la escucha tras haber hablado
VOICE_START_TIMEOUT = 4.0    # si no se detecta voz en X segundos, aborta
ENERGY_THRESHOLD = 0.02      # umbral de energía (RMS) para detectar voz

_model = None
_model_lock = threading.Lock()


@contextmanager
def _silence_stderr():
    """Suprime la salida a stderr a nivel de file descriptor (para logs C de Vosk)."""
    try:
        devnull_fd = os.open(os.devnull, os.O_WRONLY)
        saved_fd = os.dup(2)
        os.dup2(devnull_fd, 2)
        yield
    finally:
        try:
            os.dup2(saved_fd, 2)
            os.close(saved_fd)
            os.close(devnull_fd)
        except Exception:
            pass


def _get_model():
    """Carga el modelo Vosk (singleton, thread-safe), silenciando sus logs."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                model_dir = find_model_dir()
                if model_dir is None:
                    raise FileNotFoundError(MODEL_HELP)
                import vosk
                vosk.SetLogLevel(0)
                from vosk import Model
                with _silence_stderr():
                    _model = Model(str(model_dir))
    return _model


def preload():
    """Precarga el modelo Vosk en un hilo en segundo plano (no bloquea)."""
    threading.Thread(target=_preload_worker, daemon=True).start()


def _preload_worker():
    try:
        _get_model()
    except Exception:
        pass


def get_model_ready() -> bool:
    """True si el modelo ya está cargado en memoria."""
    return _model is not None


def find_preferred_device():
    """Busca el micrófono indicado en MIC_NAME (config.py)."""
    if not MIC_NAME:
        return None
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        for i, dev in enumerate(devices):
            name = str(dev.get("name", "")).lower()
            if dev.get("max_input_channels", 0) > 0 and MIC_NAME.lower() in name:
                return i
    except Exception:
        pass
    return None


def get_input_device():
    """Devuelve el id del dispositivo de entrada a usar (el preferido o el predeterminado)."""
    preferred = find_preferred_device()
    if preferred is not None:
        return preferred
    try:
        import sounddevice as sd
        default_in = sd.default.device
        if isinstance(default_in, (list, tuple)):
            return int(default_in[0])
        return int(default_in)
    except Exception:
        return None


def list_microphones() -> str:
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        lines = ["**Micrófonos detectados:**"]
        default = sd.default.device
        default_in = default[0] if isinstance(default, (list, tuple)) else default
        for i, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) > 0:
                marker = " [predeterminado]" if i == default_in else ""
                lines.append(f"- [{i}] {dev.get('name', '?')}{marker}")
        preferred = find_preferred_device()
        if preferred is not None:
            lines.append(f"\n→ Deimos usará {MIC_NAME} (id {preferred}).")
        return "\n".join(lines)
    except Exception as e:
        return f"Error listando micrófonos: {e}"


def _rms(block_int16: np.ndarray) -> float:
    """RMS normalizado (0..1) de un bloque int16."""
    if block_int16.size == 0:
        return 0.0
    return float(np.sqrt((block_int16.astype(np.float32) ** 2).mean()) / 32768.0)


def listen_once(
    timeout: float = MAX_LISTEN_SECONDS,
    silence_end: float = SILENCE_END_SECONDS,
) -> str | None:
    """Escucha el micrófono con Vosk (offline) y devuelve el texto detectado.

    - Deja de escuchar cuando detecta silencio tras haber hablado.
    - Aborta si no se oye voz en los primeros segundos.
    - Recarga el modelo una sola vez (singleton).
    """
    device = get_input_device()
    if device is None:
        return None

    model = _get_model()
    from vosk import KaldiRecognizer

    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    recognizer.SetWords(False)

    block_frames = int(SAMPLE_RATE * 0.2)  # bloques de 200ms
    start = time.time()
    last_voice_at = None
    had_voice = False
    full_text = []

    import sounddevice as sd

    try:
        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=block_frames,
            channels=CHANNELS,
            dtype="int16",
            device=device,
        ) as stream:
            while True:
                data, overflowed = stream.read(block_frames)
                if overflowed:
                    continue

                samples = np.frombuffer(data, dtype=np.int16)
                rms = _rms(samples)
                now = time.time()

                # Alimentar a Vosk siempre (para contexto, aunque sea silencio)
                recognizer.AcceptWaveform(samples.tobytes())

                if rms >= ENERGY_THRESHOLD:
                    had_voice = True
                    last_voice_at = now

                elapsed = now - start

                # Abortar si no se detectó voz al inicio
                if not had_voice and elapsed > VOICE_START_TIMEOUT:
                    break

                # Detener si hubo voz y luego hubo silencio prolongado
                if had_voice and last_voice_at is not None:
                    if now - last_voice_at > silence_end:
                        break

                # Límite de seguridad total
                if elapsed > timeout:
                    break

        # Final (todo lo acumulado)
        final = json.loads(recognizer.FinalResult()).get("text", "")
        if final.strip():
            full_text.append(final.strip())

    except Exception:
        return None

    if not had_voice:
        return None

    text = " ".join(full_text).strip()
    return text if text else None


def listen_with_prompt(prompt: str = "🎤 Escuchando... habla ahora") -> str | None:
    """Muestra el prompt y escucha el micrófono (offline)."""
    mic = MIC_NAME if find_preferred_device() is not None else "micrófono predeterminado"

    def _display():
        try:
            from rich.console import Console
            console = Console()
            console.print(f"[bold cyan]{prompt}[/bold cyan] [dim]({mic}, offline)[/dim]")
        except Exception:
            pass

    _display()
    return listen_once()