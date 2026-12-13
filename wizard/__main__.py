"""Run with python3 -m wizard or python3 wizard/__main__.py."""

import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from wizard.dev import main

raise SystemExit(main())
