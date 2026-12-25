"""Arranque silencioso del lanzador (pythonw / acceso directo)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bolsa_launcher.main import main

raise SystemExit(main())
