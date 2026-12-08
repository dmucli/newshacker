"""Shortcut so you can type `python run.py` from the project folder."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from newshacker.__main__ import main  # noqa: E402

sys.exit(main())
