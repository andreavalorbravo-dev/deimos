# Deimos

![Logo de Deimos](deimos_logo.png)

Asistente personal para Windows de [Andorm Devs](https://andormdevs.com). La IA funciona en tu propio PC con [Ollama](https://ollama.com): tus conversaciones no salen de él.

## Qué hace

- Conversa contigo en español, por texto o por voz.
- Abre programas, carpetas y webs, y coloca ventanas.
- Busca y lee archivos, y muestra el estado del PC.
- Guarda recordatorios y notas en un calendario.
- Reproduce tu música y tus vídeos, y enseña las fotos de las carpetas que elijas.
- Lista tus proyectos de programación y recuerda en qué estabas.

Se usa desde un panel web o desde la terminal.

## Qué necesita

- Windows 10 u 11 de 64 bits
- Python 3.10 o posterior
- Ollama con un modelo, por defecto `llama3.2` (unos 2 GB)
- 8 GB de memoria como mínimo y unos 8 GB libres en el disco

## Instalar

1. Descomprime la carpeta en un sitio fijo, por ejemplo `Documentos\Deimos`.
2. Abre `Instalar.bat`. Pregunta antes de instalar Python, Ollama y el modelo si faltan.
3. Usa los accesos directos **Deimos Web** y **Deimos CLI** del escritorio.

La primera respuesta puede tardar un minuto, mientras se carga la IA. Las siguientes van más rápido.

El panel web sigue funcionando en segundo plano al cerrar el navegador. Para pararlo, abre `Detener-Deimos-Web.bat`.

## Voz

Deimos habla sin instalar nada más. Para que te escuche, descarga `vosk-model-small-es-0.42` (unos 40 MB) de [alphacephei.com/vosk/models](https://alphacephei.com/vosk/models) y descomprímelo dentro de `data`.

## Comandos de la terminal

| Comando | Qué hace |
|---|---|
| `/ayuda` | Muestra todos los comandos |
| `/proyectos` | Lista tus proyectos |
| `/recordatorios` | Muestra los recordatorios pendientes |
| `/info` | Estado del PC |
| `/voz` | Activa o desactiva que Deimos hable |
| `/manoslibres` | Escucha y responde sin tocar nada |
| `/limpiar` | Borra la conversación |
| `/salir` | Cierra Deimos |

## Ajustes

Están en `config.py`: tu nombre, la carpeta de proyectos (`Proyectos`, en tu carpeta de usuario), el modelo y el micrófono.

## Privacidad y seguridad

- Todo lo tuyo se guarda en la carpeta `data`. Bórrala para empezar de cero y no la compartas.
- Solo usa internet si le pides una búsqueda, que se hace en Google, o al instalar.
- El panel solo se abre desde tu PC.
- La IA puede equivocarse. Por eso no puede ejecutar comandos, forzar el cierre de programas ni reorganizar archivos, salvo que actives `ALLOW_ADVANCED` en `config.py`.

## Cómo está hecho

- **IA:** Ollama, con respuestas en tiempo real. El modelo elige una acción y `core/command_router.py` decide si puede ejecutarla.
- **Panel web:** FastAPI y WebSockets, con HTML, CSS y JavaScript sin compilar.
- **Terminal:** Rich.
- **Datos:** SQLite, en la carpeta `data`.
- **Voz:** Vosk para escuchar y las voces de Windows para hablar.

```
core/         IA, memoria, personalidad y permisos de las acciones
modules/      control del PC, archivos, multimedia, proyectos y voz
interfaces/   terminal y panel web
```

## Uso

Puedes usarlo gratis. No está permitido venderlo ni presentarlo como propio. Se ofrece tal como está, sin garantía. Ollama, el modelo de IA y los demás componentes tienen sus propias licencias.
