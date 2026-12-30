param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Restore','Uninstall')][string]$Action,
    [switch]$Quiet
)
$ErrorActionPreference = 'Stop'
# The installed directory may be moved or removed. Execute only the small
# bundled maintenance helper from a unique local temporary directory.
$work = Join-Path ([System.IO.Path]::GetTempPath()) ('FVSStudio-' + [Guid]::NewGuid().ToString('N'))
[void][System.IO.Directory]::CreateDirectory($work)
$file = Join-Path $work 'Maintenance.exe'
$code = 1
try {
    [System.IO.File]::Copy((Join-Path $PSScriptRoot 'Maintenance.exe'),$file,$false)
    Set-Location -LiteralPath $work
    [Environment]::CurrentDirectory = $work
    $arguments = @('--' + $Action.ToLowerInvariant())
    if ($Quiet) { $arguments += '--quiet' }
    $process = Start-Process -FilePath $file -ArgumentList $arguments -WorkingDirectory $work -PassThru -Wait
    $code = $process.ExitCode
} finally {
    Set-Location -LiteralPath ([System.IO.Path]::GetTempPath())
    [Environment]::CurrentDirectory = [System.IO.Path]::GetTempPath()
    if ([System.IO.File]::Exists($file)) { [System.IO.File]::Delete($file) }
    [System.IO.Directory]::Delete($work,$false)
}
exit $code
