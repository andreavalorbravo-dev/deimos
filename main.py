import sys
import argparse
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import core.memory as memory
from config import CLI_NAME, CLI_VERSION


def main():
    parser = argparse.ArgumentParser(
        prog=CLI_NAME,
        description=f"{CLI_NAME} v{CLI_VERSION} - Asistente personal local",
    )
    parser.add_argument(
        "--web", "-w",
        action="store_true",
        help="Lanzar la interfaz web (dashboard)",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Lanzar la interfaz de terminal (por defecto)",
    )
    parser.add_argument(
        "--version", "-v",
        action="version",
        version=f"{CLI_NAME} v{CLI_VERSION}",
    )
    args = parser.parse_args()

    memory.init()

    if args.web:
        from interfaces.web.server import run
        run()
    else:
        from interfaces.cli import main as cli_main
        cli_main()


if __name__ == "__main__":
    main()
