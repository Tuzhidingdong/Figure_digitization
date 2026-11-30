"""Run the 5 acceptance commands with exact argv, full stdout/stderr, exit codes, durations."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

PR32 = Path(r"E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr32")
EV = Path(r"E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130"
          r"\pr32_fragment_association")
LOGS = EV / "logs"
EXE = r"D:\Software\Anacoda\python.exe"
COMMANDS = [
    ("cmd1_compileall", ["-m", "compileall", "-q", "src", "tests"]),
    ("cmd2_pytest_assoc", ["-m", "pytest", "-q", "tests/test_trajectory_association.py"]),
    ("cmd3_pytest_recon", ["-m", "pytest", "-q", "tests/test_trajectory_reconstruction.py"]),
    ("cmd4_ruff_assoc", ["-m", "ruff", "check",
                         "src/scientific_figure_data/trajectory_association.py",
                         "tests/test_trajectory_association.py"]),
    ("cmd5_ruff_broad", ["-m", "ruff", "check", "--select", "E4,E7,E9,F821", "src", "tests"]),
]

env = os.environ.copy()
env["PYTHONPATH"] = str(PR32 / "src")
meta = []

for name, argv in COMMANDS:
    t0 = time.perf_counter()
    proc = subprocess.run([EXE, *argv], cwd=PR32, env=env, capture_output=True, text=True)
    duration_ms = round((time.perf_counter() - t0) * 1000, 3)
    header = [
        f"=== COMMAND: {name} ===",
        f"ARGV: python {' '.join(argv)}",
        f"CWD: {PR32}",
        f"PYTHONPATH: {env['PYTHONPATH']}",
        f"EXIT_CODE: {proc.returncode}",
        f"DURATION_MS: {duration_ms}",
        "=== STDOUT BEGIN ===",
    ]
    stdout = proc.stdout if proc.stdout.endswith("\n") or not proc.stdout else proc.stdout + "\n"
    stderr = proc.stderr if proc.stderr.endswith("\n") or not proc.stderr else proc.stderr + "\n"
    text = "\n".join(header) + stdout + "=== STDOUT END ===\n=== STDERR BEGIN ===\n" + stderr + "=== STDERR END ===\n"
    (LOGS / f"{name}.log").write_text(text, encoding="utf-8")
    meta.append({
        "name": name,
        "argv": f"python {' '.join(argv)}",
        "exit_code": proc.returncode,
        "duration_ms": duration_ms,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    })
    print(f"[{name}] exit={proc.returncode} duration_ms={duration_ms}")
    print("  STDOUT:", repr(proc.stdout[-400:]))
    print("  STDERR:", repr(proc.stderr[-400:]))

(EV / "commands_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
