# Disposable GitHub-hosted Windows x64 only. Both kit archives must already
# have been verified and extracted fresh beneath GITHUB_WORKSPACE.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$OldKit,
    [Parameter(Mandatory=$true)][string]$NewKit,
    [ValidateSet('3.7.2','3.7.3','3.7.4')][string]$OldVersion = '3.7.4'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
if ($env:HOSTED -ne 'github-hosted' -or $env:GITHUB_ACTIONS -ne 'true' -or
    $env:RUNNER_OS -ne 'Windows' -or $env:OS -ne 'Windows_NT' -or
    -not [Environment]::Is64BitProcess -or -not $env:GITHUB_WORKSPACE) {
    throw 'Disposable hosted Windows x64 runner required.'
}
$workspace = (Resolve-Path -LiteralPath $env:GITHUB_WORKSPACE).ProviderPath
$OldKit = (Resolve-Path -LiteralPath $OldKit).ProviderPath
$NewKit = (Resolve-Path -LiteralPath $NewKit).ProviderPath
if ($OldKit -eq $NewKit) { throw 'Expected independent release directories.' }
foreach ($dir in @($OldKit,$NewKit)) {
    if (-not $dir.StartsWith(($workspace + '\'),[StringComparison]::OrdinalIgnoreCase) -or
        $dir.Length -gt 70 -or (Test-Path -LiteralPath (Join-Path $dir 'Output'))) {
        throw 'Expected a fresh, short workspace kit directory.'
    }
}
$base = Join-Path $env:LOCALAPPDATA 'Programs\FVSStudio'
if ($base.Length -gt 54) { $base = Join-Path $env:LOCALAPPDATA 'FVSStudio' }
$app = Join-Path $base 'App'
$exe = Join-Path $app 'FastViewshed.exe'
$backups = Join-Path $base 'Backups'
$name = 'Fast Viewshed Studio Ultra'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra'
$menu = [Environment]::GetFolderPath('Programs')
$desk = [Environment]::GetFolderPath('DesktopDirectory')
$desktop = Join-Path $desk ($name + '.exe')
$start = Join-Path $menu ($name + '.lnk')
$settings = Join-Path $env:APPDATA 'FastViewshedStudio\Current'
$NewVersion = '3.7.5'
$scenario = $OldVersion.Replace('.','')
$root = Join-Path $workspace ('QA-' + $scenario)
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
foreach ($existing in @($base,$settings,$root,$reg,($reg+'370'),($reg+'371'),
    (Join-Path $env:LOCALAPPDATA 'Programs\FastViewshed'),
    (Join-Path $env:LOCALAPPDATA 'FastViewshed\Licensing'),'HKCU:\Software\FastViewshed\Licensing')) {
    if (Test-Path -LiteralPath $existing) { throw 'Existing data detected. Fresh Windows profile required.' }
}
foreach ($dir in @($menu,$desk)) {
    if (Test-Path -Path (Join-Path $dir ($name+'*'))) { throw 'Existing shell entry detected.' }
}
[void](New-Item -ItemType Directory -Path $root)
$public = Join-Path $root 'public_key.json'
$png = Join-Path $root 'sample.png'
$report = Join-Path $root 'Evidence.json'
$protected = Join-Path $settings 'QA-preserve.txt'
$canary = Join-Path $app 'QA-initial-install.txt'
$checks = [ordered]@{
    version = $NewVersion
    source_version = $OldVersion
    windows_build = [Environment]::OSVersion.Version.Build
    status = 'running'
    activation_tested = $false
    analysis_ran = $false
    installation = $false
    single_identity = $false
    icon_resources_verified = $false
    restored = $false
    upgraded_again = $false
    uninstall = $false
    user_data_preserved = $false
    failure_stage = 'fixture'
}
function Assert-State([bool]$Result,[string]$Message) {
    if (-not $Result) { throw $Message }
}
function Invoke-Isolated([string]$File,[string]$Arguments) {
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $File
    $info.Arguments = $Arguments
    $info.WorkingDirectory = $root
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $proc = [Diagnostics.Process]::Start($info)
    try {
        if (-not $proc.WaitForExit(1200000)) { throw 'Windows integration step timed out.' }
        if ($proc.ExitCode -ne 0) { throw ('Unexpected exit code ' + $proc.ExitCode) }
    } finally { $proc.Dispose() }
}
function New-Setup([string]$Kit,[string]$Version) {
    $builder = Join-Path $Kit 'Build.exe'
    Assert-State ([Diagnostics.FileVersionInfo]::GetVersionInfo($builder).FileVersion -eq ($Version+'.0')) 'Unexpected builder version.'
    Invoke-Isolated $builder ('--setup "' + $public + '" "' + $png + '"')
    $items = @(Get-ChildItem -Path (Join-Path $Kit 'Output\Build-*\FastViewshed-Setup.exe') -File)
    Assert-State ($items.Length -eq 1) 'Expected one verified output.'
    $file = $items[0].FullName
    $hash = (Get-FileHash -LiteralPath $file).Hash.ToLowerInvariant()
    Assert-State ([IO.File]::ReadAllText($file+'.sha256').Trim() -ceq ($hash+'  FastViewshed-Setup.exe')) 'Setup digest mismatch.'
    Assert-State ([Diagnostics.FileVersionInfo]::GetVersionInfo($file).FileVersion -eq ($Version+'.0')) 'Wrong setup version.'
    Assert-State (@(Get-ChildItem -LiteralPath $items[0].DirectoryName -Force).Length -eq 2) 'Unexpected customer files.'
    return $file
}
function Assert-Version([string]$Version) {
    $record = Get-ItemProperty -LiteralPath $reg
    Assert-State ($record.DisplayVersion -ceq $Version -and $record.DisplayName -ceq $name -and
        $record.InstallLocation -eq $app -and $record.DisplayIcon -eq $exe) 'Incorrect Installed apps metadata.'
    Assert-State ([IO.File]::ReadAllText((Join-Path $app 'VERSION.txt')).Trim() -ceq $Version) 'Wrong app version.'
    $marker = [IO.File]::ReadAllText((Join-Path $app 'runtime_offline\.offline-ready.json')) | ConvertFrom-Json
    Assert-State ($marker.version -ceq $Version -and $marker.path -eq (Join-Path $app 'runtime_offline')) 'Runtime registration mismatch.'
    $digest = (Get-FileHash -LiteralPath $exe).Hash
    Assert-State ((Get-FileHash -LiteralPath $desktop).Hash -eq $digest -and
        $record.DesktopFileSHA256 -eq $digest) 'Desktop EXE differs from the registered application.'
    $meta = [Diagnostics.FileVersionInfo]::GetVersionInfo($desktop)
    Assert-State ($meta.FileVersion -ceq ($Version+'.0') -and
        $meta.FileBuildPart -eq [Version]::Parse($Version).Build -and $meta.ProductName -ceq $name) 'Wrong PE version.'
    Assert-State (@(Get-ChildItem -Path (Join-Path $menu ($name+'*'))).Length -eq 1 -and
        @(Get-ChildItem -Path (Join-Path $desk ($name+'*'))).Length -eq 1) 'Expected only one shell identity.'
    $shell = New-Object -ComObject Shell.Application
    $shortcut = $shell.Namespace($menu).ParseName([IO.Path]::GetFileName($start)).GetLink
    Assert-State ($shortcut.Path -eq $exe -and -not $shortcut.Arguments) 'Wrong Start target.'
}
function Assert-Artwork([string]$Kit,[string]$SetupFile) {
    # Compare all icon sizes with that release's own published art. A file
    # digest alone would also change for a version bump with a stale icon.
    $probe = Join-Path $Kit 'Source\qa\icons.py'
    $builder = Join-Path $Kit 'Build.exe'
    $maintenance = Join-Path $app 'Maintenance.exe'
    & python -I -B $probe --launcher $exe --program $desktop --program $builder --program $SetupFile --program $maintenance
    if ($LASTEXITCODE -ne 0) { throw 'The installed icon differs from the corresponding release.' }
}
function Assert-Backup([string]$Hash) {
    $versions = @(Get-ChildItem -LiteralPath $backups -Directory -Filter 'FVSStudio-*' | Sort-Object Name -Descending)
    Assert-State ($versions.Length -gt 0) 'Missing previous installation.'
    $held = Join-Path $versions[0].FullName 'FastViewshed.exe'
    Assert-State ((Get-FileHash -LiteralPath $held).Hash -eq $Hash) 'Previous program bytes changed.'
}
try {
    # Only an ephemeral synthetic public verifier, no retained signing material.
    $temporary = [Security.Cryptography.RSACng]::new(3072)
    try { $parts = $temporary.ExportParameters($false) } finally { $temporary.Dispose() }
    $fields = [ordered]@{version=1;product='FastViewshed';algorithm='RSA3072-SHA256'
        modulus=[Convert]::ToBase64String($parts.Modulus);exponent=[Convert]::ToBase64String($parts.Exponent)}
    [IO.File]::WriteAllText($public,($fields | ConvertTo-Json -Compress),[Text.Encoding]::ASCII)
    Add-Type -AssemblyName System.Drawing
    $bitmap = [Drawing.Bitmap]::new(640,480)
    $graphics = [Drawing.Graphics]::FromImage($bitmap)
    try {
        $graphics.FillRectangle([Drawing.Brushes]::Teal,87,35,224,224)
        $bitmap.Save($png,[Drawing.Imaging.ImageFormat]::Png)
    } finally { $graphics.Dispose(); $bitmap.Dispose() }

    $checks.failure_stage = 'build-predecessor'
    $previous = New-Setup $OldKit $OldVersion
    $checks.failure_stage = 'build-current'
    $current = New-Setup $NewKit $NewVersion
    Write-Output 'PASS both setups built with the same disposable public verifier'
    $checks.failure_stage = 'install-predecessor'
    Invoke-Isolated $previous '--quiet'
    Assert-Version $OldVersion
    Assert-Artwork $OldKit $previous
    $first = (Get-FileHash -LiteralPath $desktop).Hash
    $checks.installation = $true
    [void][IO.Directory]::CreateDirectory($settings)
    [IO.File]::WriteAllText($protected,'QA settings')
    [IO.File]::WriteAllText($canary,'QA preserve')
    $checks.failure_stage = 'upgrade'
    Invoke-Isolated $current '--quiet'
    Assert-Version $NewVersion
    Assert-Artwork $NewKit $current
    Assert-Backup $first
    $next = (Get-FileHash -LiteralPath $desktop).Hash
    Assert-State ($next -ne $first -and -not (Test-Path -LiteralPath $canary)) 'Did not replace the application safely.'
    $checks.single_identity = $true
    Write-Output ("PASS same-directory upgrade $OldVersion to $NewVersion, one desktop EXE, Start and Installed apps")
    $checks.failure_stage = 'restore'
    $manager = '-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $app + '\Manage.ps1" -Action '
    Invoke-Isolated $ps ($manager+'Restore -Quiet')
    Assert-Version $OldVersion
    Assert-Artwork $OldKit $previous
    Assert-Backup $next
    Assert-State ((Get-FileHash -LiteralPath $desktop).Hash -eq $first -and
        [IO.File]::ReadAllText($canary) -ceq 'QA preserve') 'Original installation not restored intact.'
    $checks.restored = $true
    Write-Output 'PASS rollback restored original EXE, registration version, runtime marker and user file'
    $checks.failure_stage = 'repeat'
    Invoke-Isolated $current '--quiet'
    Assert-Version $NewVersion
    Assert-Artwork $NewKit $current
    Assert-Backup $first
    Assert-State ((Get-FileHash -LiteralPath $desktop).Hash -eq $next) 'Unexpected desktop content after second upgrade.'
    $checks.upgraded_again = $true
    $checks.icon_resources_verified = $true
    $checks.failure_stage = 'uninstall'
    $remove = (Get-ItemProperty -LiteralPath $reg).QuietUninstallString
    Assert-State ($remove -eq ('"'+$ps+'" '+$manager+'Uninstall -Quiet')) 'Unexpected uninstall action.'
    Invoke-Isolated $ps ($manager+'Uninstall -Quiet')
    foreach ($path in @($reg,$start,$desktop,$exe)) {
        Assert-State (-not (Test-Path -LiteralPath $path)) 'Uninstall left a registered entry.'
    }
    $checks.uninstall = $true
    Assert-Backup $first
    Assert-State ([IO.File]::ReadAllText($protected) -ceq 'QA settings') 'User data was not preserved.'
    $checks.user_data_preserved = $true
    $checks.failure_stage = $null
    $checks.status = 'passed'
    Write-Output 'PASS second upgrade, clean uninstall and retained profile data'
} finally {
    if ($checks.status -ne 'passed') { $checks.status = 'failed' }
    $json = $checks | ConvertTo-Json -Compress
    [IO.File]::WriteAllText($report,$json,[Text.Encoding]::ASCII)
    Write-Output ('FVS-QA ' + $json)
}
Write-Output ('PASS scenario ' + $scenario)
