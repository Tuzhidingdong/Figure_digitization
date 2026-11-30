# Exact commands, exit codes, durations (Issue #40 PlotTracer bake-off)

All shell commands ran in PowerShell 5.1 on `DESKTOP-CBKV341`. Web metadata retrieval used the
`webfetch` tool. "not measured" means no Stopwatch was wrapped around that command; sub-second
commands are effectively instantaneous. Nothing was installed; no system setting was changed.

## A. Setup

| # | Command | Exit | Duration | Log |
|---|---|---|---|---|
| A1 | `New-Item -ItemType Directory -Force -Path "E:\...\f04_tool_bakeoff_20261130\plottracer"` | 0 | <1 s | — |
| A2 | `New-Item -ItemType Directory -Force -Path "C:\Users\Administrator\AppData\Local\Temp\opencode\bakeoff\plottracer"` | 0 | <1 s | — |
| A3 | `New-Item -ItemType Directory -Force -Path "<evidence>\logs"` | 0 | <1 s | — |

## B. Environment / install check (timed, see `logs/preflight.log`)

| # | Command | Exit | Duration |
|---|---|---|---|
| B1 | `Get-Command plottracer -ErrorAction SilentlyContinue` → `NOT_FOUND_ON_PATH` | 0 | <1 s (not separately timed) |
| B2 | `Test-Path` over `%LOCALAPPDATA%\Programs\plottracer`, `%ProgramFiles%\plottracer`, `%ProgramFiles(x86)%\plottracer`, `%LOCALAPPDATA%\plottracer` (+ capitalised variants) → all absent | 0 | not measured |
| B3 | `Get-ChildItem -Recurse -Filter "*plottracer*"` under `%LOCALAPPDATA%\Programs`, Program Files, Desktop, Downloads → no hits | 0 | not measured |
| B4 | `Get-CimInstance Win32_OperatingSystem \| Select-Object Caption,Version,BuildNumber,OSArchitecture` | 0 | not measured |
| B5 | `$PSVersionTable` / `$PSVersionTable.PSVersion` | 0 | 0 ms (preflight) |
| B6 | `[Environment]::OSVersion.VersionString` | 0 | 0 ms (preflight) |
| B7 | `New-Object Security.Principal.WindowsPrincipal(...)` → `IsInRole(Administrator)` = True; `[Environment]::UserInteractive` = True | 0 | 21 ms (preflight) |
| B8 | `Get-Command node,npm,npx` → all present; `Get-Command 7z` → not found; `Get-Command tar` → `C:\Windows\system32\tar.exe` | 0 | not measured |

## C. Fixed input verification (gate)

| # | Command | Exit | Duration | Result |
|---|---|---|---|---|
| C1 | `Get-FileHash -Algorithm SHA256 -Path <image>` | 0 | 15 ms (preflight) | `11a5632b...127bd73` — MATCH |
| C2 | `(Get-Item <image>).Length` | 0 | <1 s | 55,016 bytes |
| C3 | `Add-Type -AssemblyName System.Drawing; [System.Drawing.Image]::FromFile(<image>)` → W=460 H=365 | 0 | 26 ms (preflight) | 460×365 — MATCH |
| C4 | `FileStream` read first 32 bytes, hex dump of PNG IHDR | 0 | not measured | `... 00 00 01 CC 00 00 01 6D ...` = 460×365 |

Note: an initial manual parse using PowerShell `-shl` on `[byte]` values returned 204×109 due to
byte truncation; corrected with int casts and confirmed by GDI+. Documented in `logs/input_verification.log`.

## D. Official metadata retrieval (`webfetch` tool, all HTTP 200)

| # | URL | Purpose |
|---|---|---|
| D1 | `https://api.github.com/repos/katalystnord/plottracer/releases/tags/v2.7.0` | Release metadata, assets, digests, release body/workflow |
| D2 | `https://github.com/katalystnord/plottracer/releases/tag/v2.7.0` | Human-readable release page, commit `70e67d4` |
| D3 | `https://raw.githubusercontent.com/katalystnord/plottracer/main/README.md` | 404 (no `main` branch) — recorded |
| D4 | `https://raw.githubusercontent.com/katalystnord/plottracer/master/README.md` | Full README: workflow, install, unsigned-build note, licence |
| D5 | `https://api.github.com/repos/katalystnord/plottracer` | Repo metadata: AGPL-3.0, default branch master, description |
| D6 | `https://raw.githubusercontent.com/katalystnord/plottracer/master/package.json` | v2.7.0, Electron entry, scripts, devDeps incl. `playwright-core` |
| D7 | `https://raw.githubusercontent.com/katalystnord/plottracer/master/build/electron-builder-ui.yml` | NSIS config: `oneClick:false`, `perMachine:false`, `allowToChangeInstallationDirectory:true`, no Windows signing |
| D8 | `https://api.github.com/repos/katalystnord/plottracer/contents/build` and `.../contents/ui` and `.../contents/ui/__tests__` | Source layout; e2e harness files |
| D9 | `https://raw.githubusercontent.com/katalystnord/plottracer/master/ui/electron-main.cjs` | No CLI/headless digitisation path |
| D10 | `https://raw.githubusercontent.com/katalystnord/plottracer/master/ui/electron-preload.cjs` | Renderer IPC surface (GUI-driven) |
| D11 | `https://raw.githubusercontent.com/katalystnord/plottracer/master/ui/electron-dev.cjs` | Dev-only entry, `WPD_E2E=1`, not shipped |

## E. GUI capability probe

| # | Command | Exit | Duration | Result |
|---|---|---|---|---|
| E1 | `[System.Windows.Forms.Screen]::PrimaryScreen.Bounds` | 0 | not measured | 1536×864 |
| E2 | `Graphics.CopyFromScreen(...)` → `logs/desktop_probe.png` | 0 | not measured | environment screenshot saved |
| E3 | `Add-Type -AssemblyName UIAutomationClient/UIAutomationTypes` | 0 | not measured | both available |

## F. Asset download

| # | Command | Exit | Duration | Outcome |
|---|---|---|---|---|
| F0 | `curl.exe -L -s -S --max-time 25 -r 0-2097151 -o <temp>\curl_speedtest.part <URL>` | 0 | 648 ms / 2,097,152 B | ranged speed test |
| F1 | `Invoke-WebRequest -Uri <URL> -OutFile <temp>\plottracer_2.7.0_x64.exe -UseBasicParsing -TimeoutSec 600` | terminated | >600 s (moved to background), stopped deliberately at ~21.9% | background shell exit `4294967295` (-1); partial file retained; `logs/download.log` |
| F2 | `curl.exe -L -f -s -S --retry 3 --retry-delay 2 -o <temp>\plottracer_2.7.0_x64_curl.exe -w "HTTP_CODE=%{http_code} ..." <URL>` | 18 | 2,540,557 ms | FAILED: `curl: (18) end of response with 89880529 bytes missing`; 146,800,640 B downloaded; SHA256 `88e1ea27...d48d4` (mismatch). `logs/download_curl.log` |
| F3 | `curl.exe -L -f -s -S -C - --retry 2 --retry-delay 2 --max-time 900 -o <temp>\plottracer_2.7.0_x64_curl.exe -w ... <URL>` | 0 | 16,974 ms | SUCCESS: HTTP 206, fetched remaining 89,880,529 B at 5,323,380 B/s; final 236,681,169 B; SHA256 `71a54b9e...ce7e` matches API. `logs/download_resume.log` |
| F4 | `Get-AuthenticodeSignature -FilePath <asset>` | 0 | <1 s | `NotSigned`, no signer/timestamp. `logs/asset_signature.log` |
| F5 | `[System.Diagnostics.FileVersionInfo]::GetVersionInfo(<asset>)` | 0 | <1 s | File/Product version 2.7.0, ProductName plottracer, CompanyName David Sandquist. `logs/asset_signature.log` |
| F6 | Bounded ASCII string scan + `tar.exe -tf <asset>` (no execution) | 0 / -1 | not measured | Embedded NSIS manifest (`Nullsoft.NSIS.exehead`, `Nullsoft Install System v3.04`, `asInvoker`); bsdtar cannot list NSIS. `logs/nsis_static_probe.log` |

Authoritative asset identity (from GitHub API, D1), confirmed locally by F3:
- URL: `https://github.com/katalystnord/plottracer/releases/download/v2.7.0/plottracer_2.7.0_x64.exe`
- Bytes: `236681169`
- SHA256: `71a54b9ea18ad33b64530e7f1a8b95eb29b7ef2beb54df2d9121f7d8a0bbce7e`

## G. Feasibility decision (no commands executed)

No installer execution, no portable launch, no `open → capture → calibrate → mark legend →
extract → correct → export` attempts, no export. Decision and blockers recorded in `README.md`
and `result.json`. Rationale derived from D7 (NSIS), D9 (no CLI), E1–E3 (no GUI automation tool),
and the protocol's prohibition on persistent system changes.
