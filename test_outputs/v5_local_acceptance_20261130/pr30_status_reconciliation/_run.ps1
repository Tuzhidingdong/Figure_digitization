param(
  [Parameter(Mandatory=$true)][string]$LogPath,
  [Parameter(Mandatory=$true)][string[]]$Argv,
  [string]$WorkDir = 'E:\Zinc_batters_datas\_worktrees\v5_acceptance_20261130\pr30'
)
$ErrorActionPreference = 'Continue'
Set-Location $WorkDir
$env:PYTHONPATH = (Join-Path $WorkDir 'src')
$py = 'D:\Software\Anacoda\python.exe'
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString() + '.log')
& $py @Argv *> $tmp
$code = $LASTEXITCODE
$sw.Stop()
$raw = ''
if (Test-Path $tmp) { $raw = Get-Content -Raw $tmp; Remove-Item $tmp -Force }
$argvStr = ($Argv | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
$header = @(
  '==================== COMMAND LOG ===================='
  "argv            : python $argvStr"
  "cwd             : $WorkDir"
  "PYTHONPATH      : $env:PYTHONPATH"
  "python_exe      : $py"
  "started_utc     : $((Get-Date).ToUniversalTime().ToString('o'))"
  "duration_ms     : $($sw.ElapsedMilliseconds)"
  "exit_code       : $code"
  '----- BEGIN stdout+stderr (merged) -----'
) -join "`r`n"
$footer = "`r`n----- END stdout+stderr (merged) -----`r`nexit_code: $code`r`nduration_ms: $($sw.ElapsedMilliseconds)`r`n"
[System.IO.File]::WriteAllText($LogPath, $header + "`r`n" + $raw + $footer)
Write-Output "EXIT=$code DURATION_MS=$($sw.ElapsedMilliseconds) LOG=$LogPath"
