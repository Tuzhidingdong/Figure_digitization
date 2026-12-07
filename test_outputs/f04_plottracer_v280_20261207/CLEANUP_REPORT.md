# Cleanup report — Owner-authorized, Issue #44 comment `2026-12-07T09:37:34Z`

All paths are Windows paths on the tester host. "Action" was taken only after read-only inventory and verification that the item was introduced by these digitization trials. No GUI, installer window, elevation, reboot, registry edit, Defender/SmartScreen change or service change was performed for cleanup.

## 1. Inventory and action

| # | Component | Exact path / registration | Evidence it was task-introduced | Action |
|---|---|---|---|---|
| A1 | Katalyst Nord PlotTracer v2.8.0 application | `D:\Software\Kuake\plottracer` (uninstall reg. `HKCU\...\Uninstall\0676893d-6dcd-5709-bf20-80937c3f6a38`) | Installer downloaded from the v2.8.0 release and run during this task; `DisplayVersion=2.8.0`, publisher `David Sandquist`; created 2026-12-07 | **Uninstalled** with the installer-published quiet string `"D:\Software\Kuake\plottracer\Uninstall plottracer.exe" /currentuser /S`. No GUI. |
| A2 | PlotTracer Electron userData / cache | `C:\Users\Administrator\AppData\Roaming\plottracer` | CreationTime `2026/12/7 17:25:23`, i.e. first launch in this task; contains Chromium Cache/Code Cache/Local Storage only | **Deleted** |
| A3 | PlotTracer updater cache (installer copy) | `C:\Users\Administrator\AppData\Local\plottracer-updater\installer.exe` (236,709,440 B) | CreationTime `2026/12/7 17:25:17`, identical size to the installer downloaded in this task | **Deleted** (directory removed) |
| A4 | Downloaded installer and manual | `...\Temp\opencode\issue44\software\plottracer_2.8.0_x64.exe`, `plottracer_manual.pdf` | Downloaded in this task; installer SHA256 matched official release | **Deleted** (SHA256 retained in provenance file) |
| A5 | Task-only GUI screenshots | `...\Temp\opencode\issue44\shots` | Created by this task; some frames included unrelated desktop content | **Deleted** (not committed, no unrelated personal data retained) |
| B1 | Plot Digitizer v1.1 isolated venv | `...\Temp\opencode\issue42\plotdigitizer\.venv` (`pyvenv.cfg`: `version=3.13.9`, `home=D:\Software\Anacoda`) | Created 2026-12-02 by Issue #42 trial; install logs in `issue42\install*.log` | **Deleted** with its disposable upstream clone |
| B2 | Plot Digitizer v1.1 upstream checkout | `...\Temp\opencode\issue42\plotdigitizer` (`origin=https://github.com/shashwotpaudel/plotdigitizer.git`) | Created 2026-12-02 solely for the Issue #42 trial; no worktree of the project repo | **Deleted** |
| C1 | Plot Digitizer evidence worktree | `...\Temp\opencode\issue42\wt_publish` on `report/f04-plotdigitizer-v11-20261202` | Issue #42 evidence | **Retained intentionally** — evidence/branch must not be deleted |
| C2 | Issue #43 audit worktree | `...\Temp\opencode\issue43\audit_wt` on `report/f04-plotdigitizer-v11-audit-20261202` | Issue #43 evidence | **Retained intentionally** |
| C3 | Issue #44 evidence worktree | `...\Temp\opencode\issue44\ev_wt` on `report/f04-plottracer-v280-20261207` | This task's evidence branch | **Retained intentionally** |
| C4 | Issue #42 logs/scripts, all user input images and exports | `...\Temp\opencode\issue42\*.log`, `*.py`, project `test_outputs/` | Audit evidence | **Retained intentionally** |
| C5 | Shared Python 3.13.9 (`D:\Software\Anacoda`), system runtimes, browsers, other apps | system paths | Not introduced by these trials | **Retained** — shared dependencies, no conclusive evidence of task-only provenance |

## 2. Auto-start / updater / process check (before and after)

- `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` and `HKLM\...\Run`: no PlotTracer entry before or after cleanup.
- Startup folder: no PlotTracer entry. Scheduled tasks: none matching PlotTracer.
- Win32_Process scan: 0 processes with a PlotTracer executable path before cleanup and after cleanup.
- No Windows security setting, notification setting, service or boot configuration was changed; no reboot.

## 3. Verification (performed after removal, not assumed)

| Check | Result |
|---|---|
| `D:\Software\Kuake\plottracer` exists | **False** |
| `plottracer.exe` exists | **False** |
| Uninstall registry entry count | **0** |
| `%APPDATA%\plottracer` exists | **False** |
| `%LOCALAPPDATA%\plottracer-updater` exists | **False** |
| Installer / manual downloads exist | **False** |
| Issue #42 venv / upstream clone exists | **False** |
| Task-owned PlotTracer processes | **0** |
| Issue #42 worktree | intact @ `33cd487` on `report/f04-plotdigitizer-v11-20261202` |
| Issue #43 worktree | intact @ `f2c3767` on `report/f04-plotdigitizer-v11-audit-20261202` |
| Issue #44 worktree | intact @ `1a2466f` on `report/f04-plottracer-v280-20261207` |
| Original workspace | unchanged: `feature/task-plan-v2.1` @ `7e8f98928461d27d6db681ff98acbfea8a395f51` |

## 4. Retained paths needing Owner approval for any further deletion

These were inventoried but **not** deleted because their attribution to the digitization trials is not conclusive:
- `...\Temp\opencode\bakeoff\digitize_paik\repo`, `...\bakeoff\scidigitizer\SciDigitizer`, `...\bakeoff\thu_digitizer\thu-digitizer` (upstream checkouts from earlier tool comparisons).
- `...\Temp\opencode\smaf-acceptance-venv`, `...\Temp\opencode\smaf-u1fix1-venv` (venvs from non-digitization tasks).

No further deletion was performed without explicit Owner approval.
