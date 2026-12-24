$ErrorActionPreference = 'Stop'
$player = "$PSScriptRoot\..\..\.venv\Scripts\gomusic.exe"
if (!(Test-Path $player)) { throw 'Run scripts/windows/install.ps1 first.' }
& $player @args
exit $LASTEXITCODE
