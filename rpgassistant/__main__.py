from __future__ import annotations

import runpy
from pathlib import Path

if __name__ == "__main__":
    raiz = Path(__file__).resolve().parent.parent
    runpy.run_path(str(raiz / "main.py"), run_name="__main__")
