$ErrorActionPreference = 'Stop'
$root = Resolve-Path "$PSScriptRoot\..\.."
$python = "$root\.venv\Scripts\python.exe"
if (!(Test-Path $python)) {
    python -m venv "$root\.venv"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
& $python -m pip install --upgrade "$root[youtube]"
exit $LASTEXITCODE
