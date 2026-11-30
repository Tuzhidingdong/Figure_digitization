# Issue #40 — PlotTracer 2.7.0 reuse bake-off (TESTER evidence)

**Verdict up front:** `AUTO = NOT_RUN / BLOCKED`, `GUIDED = NOT_RUN / BLOCKED`, **no export produced**.
Precise blockers: `INSTALL_REQUIRES_ADMIN_OR_PERSISTENT_SYSTEM_CHANGE` and `NO_GUI_AUTOMATION`.
This is a truthful BLOCKED result, not a forced PASS.

---

## 1. Tool identity / provenance

| Field | Value |
|---|---|
| Product | PlotTracer |
| Version | 2.7.0 |
| Git tag | `v2.7.0` |
| Commit at tag | `70e67d41909ff027997bc6ee87050657afeff8de` (release page shows `70e67d4`) |
| `target_commitish` | `master` (repo default branch is `master`) |
| Released by | `github-actions[bot]` |
| Published | 2026-11-09T13:04:13Z |
| Release page | https://github.com/katalystnord/plottracer/releases/tag/v2.7.0 |
| Release API | https://api.github.com/repos/katalystnord/plottracer/releases/tags/v2.7.0 |
| Repo | https://github.com/katalystnord/plottracer |
| Description (repo) | "Free, offline, cross-platform desktop app for extracting data from the figures in scientific papers. AGPL-3.0, based on WebPlotDigitizer." |
| Upstream | GitHub project `katalystnord/plottracer`, author David Sandquist <david@katalystnord.com>, Katalyst Nord AB, Stockholm |

### License
- **Primary: GNU Affero General Public License v3.0 (AGPL-3.0 / `AGPL-3.0` SPDX).** Inherited from WebPlotDigitizer, must be preserved in all distributions. Source: repo API `license` field + root `LICENSE` and README "License" section.
- Calibration engine is a TypeScript port of **WebPlotDigitizer** — Copyright 2010-2025 Ankit Rohatgi, AGPL-3.0.
- Several algorithms are clean-room reimplementations of ideas from **Engauge Digitizer** (GPL-2.0); no GPL C++ source is copied.
- Bundled third-party components (licence texts/notices ship inside the app resources):
  - **PaddleOCR / PP-OCRv6** — Apache-2.0 (text/OCR, offline ONNX models)
  - **ONNX Runtime** — MIT
  - **RF-DETR Nano** (Roboflow) — Apache-2.0 (chart-element detector, fine-tuned by the authors)
  - Icon set derived from **Ketcher** (EPAM Systems) — Apache-2.0
  - Reader for **StarryDigitizer** project files (MATO Tomoya) — MIT, format only

### Release asset (Windows x64 — the only official Windows asset)

| Field | Value |
|---|---|
| Name | `plottracer_2.7.0_x64.exe` |
| Asset id | `727515765` |
| `content_type` | `application/x-msdos-program` (NSIS `.exe`, see build config) |
| Bytes (authoritative, from GitHub API) | **236,681,169** |
| SHA256 (authoritative, from GitHub API `digest`) | **`71a54b9ea18ad33b64530e7f1a8b95eb29b7ef2beb54df2d9121f7d8a0bbce7e`** |
| `browser_download_url` | https://github.com/katalystnord/plottracer/releases/download/v2.7.0/plottracer_2.7.0_x64.exe |
| Uploader | `github-actions[bot]` |
| Download count at query time | 71 |

Other assets in the same release (not retrieved): `plottracer_2.7.0_amd64.deb`, `plottracer_2.7.0_arm64.dmg`, `plottracer_2.7.0_arm64.zip`, `plottracer_2.7.0_x86_64.AppImage`.

### Publisher / signature info
- README explicitly states: *"The mac and Windows builds are currently **unsigned** — on first launch macOS Gatekeeper needs a right-click → Open, and Windows SmartScreen a More info → Run anyway. Code-signing is a planned follow-up."*
- Build config `build/electron-builder-ui.yml`: `identity: null` for mac; Windows section has **no** `certificateFile`/`signingHashAlgorithms`/`azureSignTool` settings → produced unsigned.
- The asset was uploaded by `github-actions[bot]` from CI (`Build desktop binaries` workflow). There is no individual publisher certificate; the only "publisher" evidence is the GitHub release/API provenance above.
- `Get-AuthenticodeSignature -FilePath <asset>` → **`NotSigned`**, no signer certificate, no timestamp — confirms the upstream note. PE version info: `FileVersion=2.7.0`, `ProductVersion=2.7.0`, `ProductName=plottracer`, `CompanyName=David Sandquist`, `FileDescription="Offline scientific plot digitizer - calibration engine extracted from WebPlotDigitizer by Ankit Rohatgi (AGPL-3.0)"`, legal copyright matches the build config. Evidence: `logs/asset_signature.log`.
- Static probe of the downloaded binary found an embedded Win32 manifest declaring `Nullsoft.NSIS.exehead` / `Nullsoft Install System v3.04` and `requestedExecutionLevel="asInvoker"` → it is an NSIS installer that does **not** request elevation (consistent with `perMachine:false`). Evidence: `logs/nsis_static_probe.log`.

---

## 2. Fixed input (verification gate — PASSED)

- Path: `E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png`
- Required SHA256 `11a5632ba0e113c427a1dad617e1c0f136b062e907c2055967095e684127bd73`; measured identical → **MATCH**.
- Required 460×365; measured 460×365 via `System.Drawing.Image` and the PNG IHDR chunk (`00 00 01 CC` × `00 00 01 6D`) → **MATCH**.
- File size 55,016 bytes; PNG bit depth 8, colour type 2 (RGB).
- Plot box supplied to the assessment (not consumed by any tool): `(85, 51, 457, 327)`, half-open, top-left origin.
- Legend hints used **only** as identification hints and **never fed to any tool**: Modified Cu = red solid; Modified Cu with Zn = red dashed; Normal Cu = grey solid; Normal Cu with Zn = grey dashed.
- **No** prior V5 results, TR01–TR12 IDs, 996 points, candidate masks, overlays, old CSV/JSON, or expected coordinates were given to the tool or used anywhere in this assessment.

Full evidence: `logs/input_verification.log`, `logs/preflight.log`.

---

## 3. Environment / installation check

Collected on `DESKTOP-CBKV341`, Windows 11 (build 10.0.26200, x64), PowerShell 5.1.26100.9444, .NET CLR 4.0.30319.42000. Process token is **elevated (Administrator)** and `UserInteractive=True`, `SESSIONNAME=Console`, primary screen 1536×864. Node/npm/npx present; `7-Zip` **not** installed; Windows `bsdtar` present.

**Existing installation check — clean:**
- `Get-Command plottracer` → `NOT_FOUND_ON_PATH`.
- Checked `%LOCALAPPDATA%\Programs\plottracer`, `%ProgramFiles%\plottracer`, `%ProgramFiles(x86)%\plottracer`, `%LOCALAPPDATA%\plottracer` (plus capitalised variants) → all absent.
- Bounded recursive search for `*plottracer*` under `%LOCALAPPDATA%\Programs`, Program Files, Desktop, Downloads → no hits.

Per protocol, no installer was executed, no PATH/registry/default-app/security setting was changed, and no admin rights were used to install anything. Full evidence: `logs/environment.log`, `logs/preflight.log`.

---

## 4. Download status

- Directory: `C:\Users\Administrator\AppData\Local\Temp\opencode\bakeoff\plottracer\`
- Attempt 1 — `Invoke-WebRequest -Uri <URL> -OutFile plottracer_2.7.0_x64.exe -UseBasicParsing -TimeoutSec 600`. Very slow (~50 KB/s); stopped at ~21.9% to free bandwidth. Partial file retained. Log: `logs/download.log`. Exit code after deliberate stop: `-1` / `4294967295` (background shell terminated).
- Attempt 2 — `curl.exe -L -f -s -S --retry 3 --retry-delay 2 -o plottracer_2.7.0_x64_curl.exe -w ... <URL>`. A 2 MB ranged speed test returned in 648 ms, but sustained throughput was throttled (~57,787 B/s). It **failed**: `curl: (18) end of response with 89880529 bytes missing` after downloading 146,800,640 bytes in 2,540,557 ms; local SHA256 `88e1ea27...d48d4` did not match. Log: `logs/download_curl.log`.
- Attempt 3 (successful) — `curl.exe -L -f -s -S -C - --retry 2 --retry-delay 2 --max-time 900 -o plottracer_2.7.0_x64_curl.exe ... <URL>` resumed the partial file. HTTP 206; fetched the remaining 89,880,529 bytes at 5,323,380 B/s in 16,974 ms. Final local file: **236,681,169 bytes**, SHA256 **`71a54b9ea18ad33b64530e7f1a8b95eb29b7ef2beb54df2d9121f7d8a0bbce7e`** — exact match to the GitHub API `digest`. Log: `logs/download_resume.log`.
- Signature/PE verification: `logs/asset_signature.log` (`NotSigned`, version 2.7.0). Static NSIS confirmation: `logs/nsis_static_probe.log`.
- Exact URL, expected bytes and expected SHA256 are recorded above; all three were confirmed locally.

---

## 5. Installation / launch feasibility — precise blockers

### BLOCKER 1 — `INSTALL_REQUIRES_ADMIN_OR_PERSISTENT_SYSTEM_CHANGE`
- The **only** official Windows artifact is an **NSIS installer** (`.exe`), not a portable zip. `build/electron-builder-ui.yml` → `win.target: [nsis]`, `nsis.oneClick: false`, `nsis.perMachine: false`, `nsis.allowToChangeInstallationDirectory: true`, `appId: io.katalystnord.plottracer`.
- A normal NSIS install writes an installation directory, a Start Menu shortcut, and an uninstall entry under `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\...` (per-user because `perMachine:false`). An even silent `plottracer_2.7.0_x64.exe /S /D=<dir>` still registers an uninstall key and Start Menu entry.
- The embedded manifest declares `requestedExecutionLevel="asInvoker"`, so **admin elevation is not the issue** — the precise problem is the **persistent system change** (installed files, Start Menu entry, HKCU uninstall registry key) that the test protocol explicitly forbids. **The installer was NOT run.**
- Static alternatives considered but not relied upon: extracting the NSIS payload would require 7-Zip (not installed; `bsdtar` does not read NSIS), i.e. obtaining another external tool, and would still leave a GUI-only app to drive.

### BLOCKER 2 — `NO_GUI_AUTOMATION`
- The shipped app is a GUI-only Electron application. `ui/electron-main.cjs` has **no CLI argument handling** for importing an image, calibrating, extracting, or exporting; all functionality is reached through renderer UI and IPC (`openImage`, `saveFile`, `readText`, `classifyFigure`, `detectChartElements`, settings). There is no headless/batch/command-line digitisation mode in the released binary.
- The v2.7.0 documented workflow is inherently interactive: **open → capture → calibrate → mark legend → extract → correct → export**, with mouse clicks/drags on labelled axis ticks, a legend rectangle, data-area box, and correction tools.
- An interactive desktop exists and screenshots are possible (`logs/gui_capability_probe.log`, `logs/desktop_probe.png`), and `UIAutomationClient`/`UIAutomationTypes` are loadable, **but the tester toolset contains no screenshot/click/type GUI-automation tool or Electron driver**. Driving the workflow would require hand-written `SendInput` pixel-clicking with no reliable image→screen coordinate mapping and no way to verify calibration — not the documented workflow and not dependable.
- A Playwright e2e harness does exist **in the source tree** (`WPD_E2E=1`, `ui/electron-dev.cjs`, `ui/__tests__/*.e2e.test.ts`, `playwright-core` devDependency), but: (a) `electron-dev.cjs` and the tests are explicitly **not shipped** in the packaged app; (b) using them requires cloning + `npm install` + building from source, i.e. not the released 2.7.0 artifact; (c) it is a **test harness**, not a digitisation API — adapting it to this new figure would mean writing new automation code (out of scope for this bake-off). **Not used.**

### Secondary friction (not the primary blocker)
- The Windows build is **unsigned**, so first launch triggers SmartScreen "More info → Run anyway" — a GUI step that would also need automation.

**Conclusion on feasibility:** with the given constraints (no persistent system changes, no GUI automation tooling), neither AUTO nor GUIDED execution of the released app is feasible. No installer was executed and the app was not launched to perform digitisation.

---

## 6. Workflow attempts (honest status)

| Mode | Status | Reason |
|---|---|---|
| AUTO | **NOT_RUN / BLOCKED** | Blockers 1 + 2. No `open → capture → calibrate → mark legend → extract → correct → export` run was performed. |
| GUIDED | **NOT_RUN / BLOCKED** | Same blockers; manual actions cannot be performed through the available toolset. |

No series results, no coordinates, no export. `result.json` records this explicitly; `PIXEL_PROVENANCE_AUDIT.csv` is header-only plus a note; no digitisation overlay exists. `logs/desktop_probe.png` is an **environment screenshot only**, not an overlay or tool screenshot.

---

## 7. Recommendation

**Do not adopt PlotTracer 2.7.0 for direct reuse in this pipeline as-is; needs further validation.**
- It is a capable, offline, AGPL-3.0 GUI digitizer with a genuine automatic pathway (v2.7.0 added auto axis detection, auto legend, auto-extract-all), and it is auditable open source — attractive in principle.
- However, under this bake-off's constraints it cannot be exercised: Windows distribution is an NSIS installer (persistent system changes / registry) and the released app has no CLI/headless path, while GUI automation tooling is unavailable. Therefore **no result quality claim can be made** — accuracy, point provenance, and calibration correctness on F04-P01 remain **unvalidated**.
- If reuse is still desired, a follow-up would need one of: (a) an approved, isolated sandbox/VM where installing the NSIS app and driving the GUI is permitted, with human-in-the-loop execution recorded; or (b) a supported headless/CLI hook from the vendor; or (c) an explicit decision that invoking the upstream test harness from a source checkout is acceptable, with provenance clearly labelled as "tool test harness," not "released 2.7.0 binary." None of these were in scope here.

---

## 8. Evidence index

- `README.md` — this file
- `commands.md` — exact commands, exit codes, durations
- `result.json` — machine-readable AUTO/GUIDED status and series results
- `PIXEL_PROVENANCE_AUDIT.csv` — header-only (no points / no export)
- `logs/environment.log` — platform, install checks, capabilities
- `logs/preflight.log` — timed preflight commands
- `logs/input_verification.log` — SHA256/dimension gate
- `logs/gui_capability_probe.log` — GUI automation assessment
- `logs/desktop_probe.png` — environment screenshot (NOT an overlay)
- `logs/download.log` — attempt 1 (`Invoke-WebRequest`) transcript
- `logs/download_curl.log` — attempt 2 (`curl.exe`) transcript
- `logs/asset_signature.log` — Authenticode / PE version info (asset fully verified)
- `logs/download_resume.log` — successful `curl -C -` resume and hash confirmation
- `logs/nsis_static_probe.log` — embedded NSIS manifest / MZ header probe (no execution)
- `logs/install_feasibility.log` — NSIS/build-config findings
