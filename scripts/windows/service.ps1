param(
    [Parameter(Mandatory)][ValidateSet('install','start','stop','logs','update','uninstall','run')]
    [string]$Action,
    [string]$DataDir,
    [ValidateSet('127.0.0.1','0.0.0.0')][string]$Bind = '127.0.0.1',
    [ValidateRange(1,65535)][int]$Port = 5556
)
$ErrorActionPreference = 'Stop'
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$name = "GoMusic-$($user.User.Value)"
$log = Join-Path $env:LOCALAPPDATA 'GoMusic\server.log'
switch ($Action) {
    'install' {
        if (!$DataDir) { throw 'Specify -DataDir for an existing room.' }
        $room = (Resolve-Path -LiteralPath $DataDir).Path
        if (!(Test-Path -LiteralPath (Join-Path $room 'gomusic.db') -PathType Leaf)) {
            throw 'Finish first-run setup in this room before installing the login task.'
        }
        if (!(Test-Path -LiteralPath "$PSScriptRoot\..\..\.venv\Scripts\gomusic.exe")) {
            throw 'Run scripts\windows\install.ps1 first.'
        }
        $arguments = "-NoProfile -NonInteractive -WindowStyle Hidden -File `"$PSCommandPath`" run -DataDir `"$room`" -Bind $Bind -Port $Port"
        $command = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument $arguments
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user.Name
        $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName $name -Action $command -Trigger $trigger -Settings $settings -User $user.Name
    }
    'run' {
        if (!$DataDir -or !(Test-Path -LiteralPath (Join-Path $DataDir 'gomusic.db') -PathType Leaf)) {
            throw 'The configured room is unavailable.'
        }
        New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null
        $env:PYTHONUNBUFFERED = '1'
        $ErrorActionPreference = 'Continue'
        & "$PSScriptRoot\..\..\.venv\Scripts\gomusic.exe" --host $Bind --port $Port --data-dir $DataDir *>> $log
        exit $LASTEXITCODE
    }
    'start' { Start-ScheduledTask -TaskName $name }
    'stop' { Stop-ScheduledTask -TaskName $name }
    'logs' { Get-Content -LiteralPath $log -Tail 100 }
    'update' {
        Stop-ScheduledTask -TaskName $name
        & "$PSScriptRoot\install.ps1"
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
        Start-ScheduledTask -TaskName $name
    }
    'uninstall' {
        Stop-ScheduledTask -TaskName $name
        Unregister-ScheduledTask -TaskName $name
    }
}
