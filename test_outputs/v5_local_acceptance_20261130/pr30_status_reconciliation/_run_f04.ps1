$ErrorActionPreference = 'Continue'
$wt  = 'E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr30'
$ev  = 'E:\Zinc_batters_datas\Figure_digitization\test_outputs\v5_local_acceptance_20261130\pr30_status_reconciliation'
$img = 'E:\Zinc_batters_datas\Figure_digitization\test_outputs\v2.1_real_paper_10.1002_adfm.75805_direct_root\curve_extraction_pilot_v1\panels\F04-P01\01_original.png'
$out = Join-Path $ev 'f04_run'
$py  = 'D:\Software\Anacoda\python.exe'
Set-Location $wt
$env:PYTHONPATH = (Join-Path (Get-Location) 'src')
$env:SFD_META_PATH = (Join-Path $ev 'f04_run_meta.json')

if (Test-Path $out) { throw "REFUSING to overwrite existing output dir: $out" }

$sha = (Get-FileHash -Algorithm SHA256 $img).Hash.ToLower()
$argvDisplay = "python _runner.py trace-image `"$img`" --plot-box 85 51 457 327 --out `"$out`""

$sw = [System.Diagnostics.Stopwatch]::StartNew()
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString() + '.log')
& $py (Join-Path $ev '_runner.py') 'trace-image' $img '--plot-box' '85' '51' '457' '327' '--out' $out *> $tmp
$code = $LASTEXITCODE
$sw.Stop()
$raw = ''
if (Test-Path $tmp) { $raw = Get-Content -Raw $tmp; Remove-Item $tmp -Force }

# stdout log: header + merged output + footer
$stdoutHeader = @(
  '==================== F04 REAL IMAGE RUN: stdout+stderr ===================='
  "argv            : $argvDisplay"
  "cwd             : $wt"
  "PYTHONPATH      : $env:PYTHONPATH"
  "python_exe      : $py"
  "started_utc     : $((Get-Date).ToUniversalTime().ToString('o'))"
  "duration_ms     : $($sw.ElapsedMilliseconds)"
  "exit_code       : $code"
  '----- BEGIN stdout+stderr (merged) -----'
) -join "`r`n"
$stdoutFooter = "`r`n----- END stdout+stderr (merged) -----`r`nexit_code: $code`r`nduration_ms: $($sw.ElapsedMilliseconds)`r`n"
[System.IO.File]::WriteAllText((Join-Path $ev 'f04_run_stdout.log'), $stdoutHeader + "`r`n" + $raw + $stdoutFooter)

# meta log: run metadata + actual module paths + exit/duration
$metaJson = ''
$metaFile = Join-Path $ev 'f04_run_meta.json'
if (Test-Path $metaFile) { $metaJson = Get-Content -Raw $metaFile }
$metaHeader = @(
  '==================== F04 REAL IMAGE RUN: environment/metadata ===================='
  "argv            : $argvDisplay"
  "image           : $img"
  "image_sha256    : $sha"
  "out_dir         : $out"
  "cwd             : $wt"
  "PYTHONPATH      : $env:PYTHONPATH"
  "python_exe      : $py"
  "duration_ms     : $($sw.ElapsedMilliseconds)"
  "exit_code       : $code"
  '----- BEGIN module-path metadata (JSON written by runner at import time) -----'
) -join "`r`n"
$metaFooter = "`r`n----- END module-path metadata -----`r`nexit_code: $code`r`nduration_ms: $($sw.ElapsedMilliseconds)`r`n"
[System.IO.File]::WriteAllText((Join-Path $ev 'f04_run_meta.log'), $metaHeader + "`r`n" + $metaJson + $metaFooter)

Write-Output "EXIT=$code DURATION_MS=$($sw.ElapsedMilliseconds) OUT=$out"
