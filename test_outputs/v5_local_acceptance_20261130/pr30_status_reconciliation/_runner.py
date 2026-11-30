"""Test harness runner: invoke scientific_figure_data.cli.main with explicit argv.

Records the actual imported module paths into the file named by SFD_META_PATH.
Writes nothing outside the evidence directory; makes no source/config changes.
"""
import hashlib
import json
import os
import platform
import sys
from pathlib import Path

import scientific_figure_data
from scientific_figure_data import cli, trajectory

meta_path = os.environ.get("SFD_META_PATH")
meta = {
    "python_executable": sys.executable,
    "python_version": platform.python_version(),
    "platform": platform.platform(),
    "cwd": str(Path.cwd()),
    "PYTHONPATH": os.environ.get("PYTHONPATH"),
    "argv_passed_to_main": sys.argv[1:],
    "module_paths": {
        "scientific_figure_data": str(scientific_figure_data.__file__),
        "scientific_figure_data.cli": str(cli.__file__),
        "scientific_figure_data.trajectory": str(trajectory.__file__),
    },
}

if meta_path:
    Path(meta_path).write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

_exit_code = cli.main(sys.argv[1:])
raise SystemExit(_exit_code)
