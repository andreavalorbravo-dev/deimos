import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import core.memory as memory


def main():
    from interfaces.cli import main as cli_main
    memory.init()
    cli_main()


if __name__ == "__main__":
    main()
