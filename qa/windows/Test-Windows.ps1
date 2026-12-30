# Windows PowerShell 5.1. Use a disposable x64 Windows user profile only.
# No installers are downloaded. Do not copy real license files into the test.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Setup,
    [switch]$DisposableProfile,
    [string]$Evidence
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
if (-not $DisposableProfile) { throw 'Use -DisposableProfile only on a fresh isolated Windows test account.' }
if ($env:OS -ne 'Windows_NT' -or -not [Environment]::Is64BitProcess) { throw 'Use 64-bit Windows PowerShell.' }
$Setup = (Resolve-Path -LiteralPath $Setup).ProviderPath
if (-not $Evidence) { $Evidence = Join-Path (Split-Path $Setup) ('Windows-3.7.0-' + [Guid]::NewGuid().ToString('N') + '.json') }
if (Test-Path -LiteralPath $Evidence) { throw 'Choose a new report name.' }
$shaFile = $Setup + '.sha256'
$expected = (Get-Content -LiteralPath $shaFile -Raw).Trim().Split(' ')[0]
$actual = (Get-FileHash -LiteralPath $Setup -Algorithm SHA256).Hash.ToLowerInvariant()
if ($expected -notmatch '^[a-f0-9]{64}$' -or $actual -cne $expected) { throw 'Setup SHA256 mismatch.' }
$folder = Join-Path $env:LOCALAPPDATA 'Programs\FVS370'
if ($folder.Length -gt 54) { $folder = Join-Path $env:LOCALAPPDATA 'FVS370' }
$app = Join-Path $folder 'App'
$program = Join-Path $app 'FastViewshed.exe'
$backup = Join-Path $folder 'Backups'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra370'
$name = 'Fast Viewshed Studio Ultra 3.7.0'
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($name + '.exe')
$desktopLink = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($name + '.lnk')
$start = Join-Path ([Environment]::GetFolderPath('Programs')) ($name + '.lnk')
$restore = Join-Path ([Environment]::GetFolderPath('Programs')) ($name + ' - Restore.lnk')
$settings = Join-Path $env:APPDATA 'FastViewshedStudio\3.7.0'
$prior = Join-Path $env:LOCALAPPDATA 'Programs\FastViewshed'
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
foreach ($existing in @($reg,$desktop,$desktopLink,$start,$restore,$folder,$settings,$prior,
        (Join-Path $env:LOCALAPPDATA 'FastViewshed\Licensing'),'HKCU:\Software\FastViewshed\Licensing')) {
    if (Test-Path -LiteralPath $existing) { throw 'Existing application data detected. Use a fresh disposable Windows profile.' }
}
$checks = [ordered]@{
    product = $name
    version = '3.7.0'
    host = 'Windows x64'
    windows_build = [Environment]::OSVersion.Version.Build
    setup_sha256 = $actual
    status = 'running'
    activation_tested = $false
    analysis_ran = $false
    installation = $false
    start_shortcut = $false
    desktop_executable = $false
    no_desktop_shortcut = $false
    license_gate = $false
    repaired_and_backed_up = $false
    restored = $false
    uninstall = $false
    user_data_preserved = $false
    failure_stage = $null
}
function Invoke-FvsProcess([string]$File, [string[]]$Arguments) {
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $File
    $startInfo.WorkingDirectory = [IO.Path]::GetDirectoryName($File)
    $startInfo.Arguments = $Arguments -join ' '
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $proc = [Diagnostics.Process]::Start($startInfo)
    try {
        if (-not $proc.WaitForExit(1800000)) { throw 'A Windows process did not finish in 30 minutes. Inspect the test VM before proceeding.' }
        if ($proc.ExitCode -ne 0) { throw ('Unexpected exit code ' + $proc.ExitCode) }
    } finally { $proc.Dispose() }
}
function Assert-Fvs([bool]$Result, [string]$Message) {
    if (-not $Result) { throw $Message }
}
function Invoke-FvsManagement([string]$Action) {
    Invoke-FvsProcess $ps @('-NoLogo','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',
        ('"' + (Join-Path $app 'Manage.ps1') + '"'),'-Action',$Action,'-Quiet')
}
function Get-FvsBackup {
    return @(Get-ChildItem -LiteralPath $backup -Directory | Where-Object { $_.Name -like 'FVS370-*' })
}
$stage = 'self-verification'
$work = Join-Path ([System.IO.Path]::GetTempPath()) ('fvs-test-' + [Guid]::NewGuid().ToString('N'))
[void][System.IO.Directory]::CreateDirectory($work)
try {
    Invoke-FvsProcess $Setup @('--verify')
    $stage = 'fresh-install'
    Invoke-FvsProcess $Setup @('--quiet')
    Assert-Fvs (Test-Path -LiteralPath $program) 'No installed launcher.'
    Assert-Fvs ([Diagnostics.FileVersionInfo]::GetVersionInfo($program).FileVersion -eq '3.7.0.0') 'Unexpected launcher version.'
    Assert-Fvs ([Diagnostics.FileVersionInfo]::GetVersionInfo($Setup).FileVersion -eq '3.7.0.0') 'Unexpected setup version.'
    Assert-Fvs ((Get-ItemProperty -LiteralPath $reg).DisplayVersion -eq '3.7.0') 'Unexpected uninstall version.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $app 'VERSION.txt') -Raw).Trim() -eq '3.7.0') 'Wrong app version.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $app 'RUNTIME_READY.json') -Raw | ConvertFrom-Json).status -eq 'passed') 'Runtime failed.'
    Assert-Fvs ((Get-FileHash -LiteralPath (Join-Path $app 'runtime_win64.zip')).Hash -eq '84a3990ce3075c79a257f829defda063a23338bc57ceca78641c53ad45f39b38') 'Wrong runtime.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $app 'licensing.py') -Raw) -match '(?m)^LICENSING_REQUIRED = True') 'Unlicensed output rejected.'
    $checks.installation = $true
    $stage = 'shortcuts'
    $shell = New-Object -ComObject WScript.Shell
    Assert-Fvs (Test-Path -LiteralPath $start) 'Missing Start entry.'
    Assert-Fvs ($shell.CreateShortcut($start).TargetPath -eq $program) 'Incorrect Start target.'
    Assert-Fvs ((Get-FileHash -LiteralPath $desktop).Hash -eq (Get-FileHash -LiteralPath $program).Hash) 'Wrong desktop application.'
    Assert-Fvs (-not (Test-Path -LiteralPath $desktopLink)) 'Unexpected desktop shortcut.'
    Assert-Fvs (Test-Path -LiteralPath $restore) 'Missing restore shortcut.'
    $checks.start_shortcut = $true
    $checks.desktop_executable = $true
    $checks.no_desktop_shortcut = $true
    $stage = 'launcher-and-activation-gate'
    $report = Join-Path $work 'startup.json'
    Invoke-FvsProcess $desktop @('--smoke-test',('"' + $report + '"'))
    $smoke = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
    Assert-Fvs ($smoke.status -eq 'license_required' -and -not $smoke.gui_visible -and $smoke.activation_required) 'Expected a blocked main UI before activation.'
    $checks.license_gate = $true
    $stage = 'repair'
    [void][System.IO.Directory]::CreateDirectory($settings)
    $keep = Join-Path $settings 'QA-sentinel.txt'
    [System.IO.File]::WriteAllText($keep,'preserve')
    $canary = Join-Path $app 'QA-user-file.txt'
    [System.IO.File]::WriteAllText($canary,'original')
    $before = (Get-FileHash -LiteralPath $program).Hash
    Invoke-FvsProcess $Setup @('--quiet')
    $copies = @(Get-FvsBackup)
    Assert-Fvs ($copies.Count -eq 1) 'Expected one previous installation backup.'
    Assert-Fvs ((Get-FileHash -LiteralPath (Join-Path $copies[0].FullName 'FastViewshed.exe')).Hash -eq $before) 'Previous launcher changed in backup.'
    Assert-Fvs (-not (Test-Path -LiteralPath $canary)) 'Unexpected file in fresh install.'
    $checks.repaired_and_backed_up = $true
    $stage = 'restore'
    Invoke-FvsManagement 'Restore'
    Assert-Fvs ((Get-Content -LiteralPath $canary -Raw) -eq 'original') 'Restore did not recover original user file.'
    Assert-Fvs ((Get-FileHash -LiteralPath $desktop).Hash -eq $before) 'Desktop binding was not restored.'
    Assert-Fvs (-not (Test-Path -LiteralPath $desktopLink)) 'Unexpected Desktop link after restore.'
    $checks.restored = $true
    $stage = 'uninstall'
    Invoke-FvsManagement 'Uninstall'
    foreach ($removed in @($desktop,$desktopLink,$start,$restore,$reg,$program)) {
        Assert-Fvs (-not (Test-Path -LiteralPath $removed)) 'Uninstall left a registration or managed launcher.'
    }
    $checks.uninstall = $true
    $copies = @(Get-ChildItem -LiteralPath $backup -Directory | Where-Object { $_.Name -like 'Removed-*' })
    Assert-Fvs ($copies.Count -eq 1) 'Missing preserved-file folder.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $copies[0].FullName 'QA-user-file.txt') -Raw) -eq 'original') 'Uninstall removed the test user file.'
    Assert-Fvs ((Get-Content -LiteralPath $keep -Raw) -eq 'preserve') 'Settings changed.'
    $checks.user_data_preserved = $true
    $checks.status = 'passed'
} catch {
    $checks.status = 'failed'
    $checks.failure_stage = $stage
    throw
} finally {
    # Never include paths, device information, license files, registry values or application logs.
    $checks | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $Evidence -Encoding UTF8
}
