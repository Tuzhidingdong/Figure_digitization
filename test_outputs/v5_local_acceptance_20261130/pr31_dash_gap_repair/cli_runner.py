"""Acceptance runner: invoke scientific_figure_data.cli:main directly (no PATH install)."""
from __future__ import annotations

import sys

from scientific_figure_data.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
