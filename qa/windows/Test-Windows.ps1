# Windows PowerShell 5.1. Use a disposable x64 Windows user profile only.
# No installers are downloaded. Do not copy real license files into the test.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Setup,
    [switch]$DisposableProfile,
    [string]$Legacy,
    [string]$FirstLegacy,
    [string]$CustomParent,
    [string]$WrongIssuer,
    [string]$NextSetup,
    [string]$UiDriver,
    [string]$Evidence,
    [string]$Art,
    [string]$Views,
    [string]$Entry
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
if (-not $DisposableProfile) { throw 'Use -DisposableProfile only on a fresh isolated Windows test account.' }
if ($env:OS -ne 'Windows_NT' -or -not [Environment]::Is64BitProcess) { throw 'Use 64-bit Windows PowerShell.' }
$Setup = (Resolve-Path -LiteralPath $Setup).ProviderPath
if (-not $Evidence) { $Evidence = Join-Path (Split-Path $Setup) ('Windows-3.7.5-' + [Guid]::NewGuid().ToString('N') + '.json') }
if (Test-Path -LiteralPath $Evidence) { throw 'Choose a new report name.' }
$shaFile = $Setup + '.sha256'
$expected = (Get-Content -LiteralPath $shaFile -Raw).Trim().Split(' ')[0]
$actual = (Get-FileHash -LiteralPath $Setup -Algorithm SHA256).Hash.ToLowerInvariant()
if ($expected -notmatch '^[a-f0-9]{64}$' -or $actual -cne $expected) { throw 'Setup SHA256 mismatch.' }
$folder = Join-Path $env:LOCALAPPDATA 'Programs\FVSStudio'
if ($folder.Length -gt 54) { $folder = Join-Path $env:LOCALAPPDATA 'FVSStudio' }
if ($CustomParent) {
    $CustomParent = (Resolve-Path -LiteralPath $CustomParent).ProviderPath
    if (-not $UiDriver -or $env:HOSTED -ne 'github-hosted' -or
        (Split-Path $CustomParent) -ne (Join-Path $env:GITHUB_WORKSPACE 'QA-custom') -or
        $CustomParent -notmatch '[\u0600-\u06ff]' -or $CustomParent -notmatch ' ' -or
        (Test-Path -LiteralPath $folder)) { throw 'Expected a new synthetic path.' }
    $folder = Join-Path $CustomParent 'FVSStudio'
}
$app = Join-Path $folder 'App'
$program = Join-Path $app 'FastViewshed.exe'
$backup = Join-Path $folder 'Backups'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra'
$name = 'Fast Viewshed Studio Ultra'
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($name + '.exe')
$desktopLink = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($name + '.lnk')
$start = Join-Path ([Environment]::GetFolderPath('Programs')) ($name + '.lnk')
$restore = Join-Path ([Environment]::GetFolderPath('Programs')) ($name + ' - Restore.lnk')
$settings = Join-Path $env:APPDATA 'FastViewshedStudio\Current'
$prior = Join-Path $env:LOCALAPPDATA 'Programs\FastViewshed'
$ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
foreach ($existing in @($reg,$desktop,$desktopLink,$start,$restore,$folder,$settings,$prior,
        (Join-Path $env:LOCALAPPDATA 'FastViewshed\Licensing'),'HKCU:\Software\FastViewshed\Licensing')) {
    if (Test-Path -LiteralPath $existing) { throw 'Existing application data detected. Use a fresh disposable Windows profile.' }
}
$checks = [ordered]@{
    product = $name
    version = '3.7.5'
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
    live_activation_window = $false
    repaired_and_backed_up = $false
    restored = $false
    uninstall = $false
    user_data_preserved = $false
    source_version = 'fresh'
    upgrade_and_return = $false
    same_issuer_only = $false
    consolidated_two_versions = $false
    non_latin_path = $false
    single_identity = $false
    damaged_startup_refused = $false
    settings_and_account_ui = $false
    failure_stage = $null
}
function Invoke-FvsProcess([string]$File, [string[]]$Arguments, [int]$ExpectedCode=0) {
    $startInfo = New-Object System.Diagnostics.ProcessStartInfo
    $startInfo.FileName = $File
    $startInfo.WorkingDirectory = [IO.Path]::GetDirectoryName($File)
    if ($CustomParent -and ($File -eq $Setup -or $File -eq $desktop -or $File -eq $UiDriver)) {
        $startInfo.WorkingDirectory = $env:GITHUB_WORKSPACE
    }
    $startInfo.Arguments = $Arguments -join ' '
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = [bool]($UiDriver -and $File -eq $UiDriver)
    $proc = [Diagnostics.Process]::Start($startInfo)
    try {
        if (-not $proc.WaitForExit(1800000)) { throw 'A Windows process did not finish in 30 minutes. Inspect the test VM before proceeding.' }
        if ($startInfo.RedirectStandardOutput) {
            foreach ($line in ($proc.StandardOutput.ReadToEnd() -split '[\r\n]+')) {
                if ($line -cmatch '^(SETUP progress [0-9]+|FVS-UI-[A-Za-z0-9 -]{1,72}|PASS (real|actual) [A-Za-z ,]+)$') {
                    Write-Output $line
                }
            }
        }
        if ($proc.ExitCode -ne $ExpectedCode) { throw ('Unexpected exit code ' + $proc.ExitCode) }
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
    if (-not (Test-Path -LiteralPath $backup -PathType Container)) { return @() }
    return @(Get-ChildItem -LiteralPath $backup -Directory | Where-Object { $_.Name -like 'FVSStudio-*' })
}
$stage = 'self-verification'
$work = Join-Path ([System.IO.Path]::GetTempPath()) ('fvs-test-' + [Guid]::NewGuid().ToString('N'))
[void][System.IO.Directory]::CreateDirectory($work)
try {
    Invoke-FvsProcess $Setup @('--verify')
    foreach ($suffix in @('370','371')) {
        if ((Test-Path -LiteralPath ($reg + $suffix)) -or (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA ('Programs\FVS' + $suffix))) -or
            (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA ('FVS' + $suffix)))) { throw 'Existing legacy software. Fresh disposable account required.' }
    }
    if ($FirstLegacy) {
        $stage = 'install-earliest-predecessor'
        Assert-Fvs ($Legacy -and [Diagnostics.FileVersionInfo]::GetVersionInfo($Legacy).FileVersion -eq '3.7.1.0' -and
                    [Diagnostics.FileVersionInfo]::GetVersionInfo($FirstLegacy).FileVersion -eq '3.7.0.0') 'Expected both prior versions.'
        Assert-Fvs ((Get-Content -LiteralPath ($FirstLegacy + '.sha256') -Raw).Split(' ')[0] -eq (Get-FileHash -LiteralPath $FirstLegacy).Hash) 'Wrong first legacy fixture hash.'
        $earlierName = $name + ' 3.7.0'
        $earlierSettings = Join-Path $env:APPDATA 'FastViewshedStudio\3.7.0'
        $earlierDesktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($earlierName + '.exe')
        $entries = @(($reg+'370'),$earlierDesktop,
                     (Join-Path ([Environment]::GetFolderPath('Programs')) ($earlierName + '.lnk')),
                     (Join-Path ([Environment]::GetFolderPath('Programs')) ($earlierName + ' - Restore.lnk')))
        foreach ($path in ($entries + @($earlierSettings))) {
            Assert-Fvs (-not (Test-Path -LiteralPath $path)) 'Older program data exists.'
        }
        Invoke-FvsProcess $FirstLegacy @('--verify')
        Invoke-FvsProcess $FirstLegacy @('--quiet')
        $firstApp = (Get-ItemProperty -LiteralPath ($reg+'370')).InstallLocation
        $entries += $firstApp
        $firstHash = (Get-FileHash -LiteralPath $earlierDesktop).Hash
        [void][IO.Directory]::CreateDirectory($earlierSettings)
        [IO.File]::WriteAllText((Join-Path $earlierSettings 'keep.txt'),'first settings')
        [IO.File]::WriteAllText((Join-Path $firstApp 'keep.txt'),'first contents')
    }
    if ($Legacy) {
        $stage = 'legacy-install'
        $v = [Diagnostics.FileVersionInfo]::GetVersionInfo($Legacy).FileVersion
        Assert-Fvs ($v -in @('3.7.0.0','3.7.1.0')) 'Wrong upgrade fixture.'
        $version = $v.Substring(0,5)
        $oldKey = $reg + $version.Replace('.','')
        $oldName = $name + ' ' + $version
        $oldDesktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($oldName + '.exe')
        $oldStart = Join-Path ([Environment]::GetFolderPath('Programs')) ($oldName + '.lnk')
        $oldRestore = Join-Path ([Environment]::GetFolderPath('Programs')) ($oldName + ' - Restore.lnk')
        $oldSettings = Join-Path $env:APPDATA ('FastViewshedStudio\' + $version)
        foreach ($entryName in @($oldDesktop,$oldStart,$oldRestore,$oldSettings)) {
            if (Test-Path -LiteralPath $entryName) { throw 'Existing application data. Fresh account required.' }
        }
        Assert-Fvs ((Get-Content -LiteralPath ($Legacy + '.sha256') -Raw).Split(' ')[0] -eq (Get-FileHash -LiteralPath $Legacy).Hash) 'Wrong legacy fixture hash.'
        Invoke-FvsProcess $Legacy @('--verify')
        Invoke-FvsProcess $Legacy @('--quiet')
        $oldApp = (Get-ItemProperty -LiteralPath $oldKey).InstallLocation
        $oldDigest = (Get-FileHash -LiteralPath $oldDesktop).Hash
        $oldFile = Join-Path $oldApp 'QA-only.txt'
        [IO.File]::WriteAllText($oldFile,'synthetic predecessor')
        [void][IO.Directory]::CreateDirectory($oldSettings)
        $oldPrefs = Join-Path $oldSettings 'desktop_settings.json'
        [IO.File]::WriteAllText($oldPrefs,'{"ui":{"font_size":13}}')
        $priorHash = (Get-FileHash -LiteralPath $oldPrefs).Hash
        foreach ($old in @($oldStart,$oldRestore,$oldFile,$oldDesktop,$oldKey)) {
            Assert-Fvs (Test-Path -LiteralPath $old) 'Incomplete predecessor.'
        }
        $checks.source_version = $version
        if ($FirstLegacy) {
            foreach ($path in $entries) { Assert-Fvs (Test-Path -LiteralPath $path) 'Earlier product not present.' }
            $checks.source_version = '3.7.0+3.7.1'
            Write-Output 'PASS both old installations, both launchers and both shell registrations exist'
        }
        Write-Output ('PASS previously distributed version installed for migration: ' + $version)
    }
    $stage = 'foreign-file-collision'
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($desktop))
    [IO.File]::WriteAllText($desktop,'existing test sentinel')
    Invoke-FvsProcess $Setup @('--quiet') 1
    Assert-Fvs (([IO.File]::ReadAllText($desktop) -ceq 'existing test sentinel') -and -not (Test-Path -LiteralPath $reg) -and -not (Test-Path -LiteralPath $program)) 'Foreign desktop file overwritten.'
    [IO.File]::Move($desktop,(Join-Path ([IO.Path]::GetDirectoryName($desktop)) 'QA-kept-sentinel.txt'))
    Write-Output 'PASS desktop collision stops without creating a second application'
    $stage = 'actual-install'
    if ($UiDriver) {
        $uiArgs = @(('"' + $Setup + '"'),$actual,'--disposable-profile')
        if ($CustomParent) { $uiArgs += ('"' + $CustomParent + '"') }
        Invoke-FvsProcess $UiDriver $uiArgs
    } else { Invoke-FvsProcess $Setup @('--quiet') }
    if ($Legacy) {
        $stage = 'check-legacy-retirement'
        foreach ($old in @($oldStart,$oldRestore,$oldApp,$oldDesktop,$oldKey)) {
            Assert-Fvs (-not (Test-Path -LiteralPath $old)) 'Retired entry still active.'
        }
        Assert-Fvs ((Get-FileHash -LiteralPath $oldPrefs).Hash -eq $priorHash) 'Previous preferences overwritten.'
        if ($FirstLegacy) {
            foreach ($path in $entries) { Assert-Fvs (-not (Test-Path -LiteralPath $path)) 'Additional old product still active.' }
            $history = @(Get-ChildItem -Path (Join-Path (Split-Path $firstApp) 'Backups\U370-*') -Directory)
            Assert-Fvs ($history.Count -eq 1) 'Earliest backup missing.'
            $held = $history[0].FullName
            Assert-Fvs ((Get-FileHash -LiteralPath (Join-Path $held 'FastViewshed.exe')).Hash -eq $firstHash) 'First launcher not backed up.'
            Assert-Fvs ([IO.File]::ReadAllText((Join-Path $held 'keep.txt')) -ceq 'first contents') 'First user file lost.'
        }
        $stage = 'restore-predecessor'
        Invoke-FvsManagement 'Restore'
        foreach ($old in @($oldStart,$oldRestore,$oldFile,$oldDesktop,$oldKey)) {
            Assert-Fvs (Test-Path -LiteralPath $old) 'Predecessor not restored.'
        }
        Assert-Fvs ((Get-FileHash -LiteralPath $oldDesktop).Hash -eq $oldDigest -and [IO.File]::ReadAllText($oldFile) -ceq 'synthetic predecessor') 'Restore mismatch.'
        foreach ($retired in @($reg,$desktop,$program,$start)) {
            Assert-Fvs (-not (Test-Path -LiteralPath $retired)) 'Restore left a second program.'
        }
        if ($FirstLegacy) {
            foreach ($path in $entries) { Assert-Fvs (-not (Test-Path -LiteralPath $path)) 'Rollback revived two products.' }
        }
        $stage = 'upgrade-again'
        Invoke-FvsProcess $Setup @('--quiet')
        $checks.upgrade_and_return = $true
        Write-Output 'PASS upgrade, rollback to predecessor, byte-exact launcher, preferences, upgrade again'
    }
    Assert-Fvs (Test-Path -LiteralPath $program) 'No installed launcher.'
    Assert-Fvs ([Diagnostics.FileVersionInfo]::GetVersionInfo($program).FileVersion -eq '3.7.5.0') 'Unexpected launcher version.'
    Assert-Fvs ([Diagnostics.FileVersionInfo]::GetVersionInfo($Setup).FileVersion -eq '3.7.5.0') 'Unexpected setup version.'
    Assert-Fvs ((Get-ItemProperty -LiteralPath $reg).DisplayVersion -eq '3.7.5') 'Unexpected uninstall version.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $app 'VERSION.txt') -Raw).Trim() -eq '3.7.5') 'Wrong app version.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $app 'RUNTIME_READY.json') -Raw | ConvertFrom-Json).status -eq 'passed') 'Runtime failed.'
    Assert-Fvs ((Get-FileHash -LiteralPath (Join-Path $app 'runtime_win64.zip')).Hash -eq '84a3990ce3075c79a257f829defda063a23338bc57ceca78641c53ad45f39b38') 'Wrong runtime.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $app 'licensing.py') -Raw) -match '(?m)^LICENSING_REQUIRED = True') 'Unlicensed output rejected.'
    $checks.installation = $true
    $stage = 'shortcuts'
    Assert-Fvs (Test-Path -LiteralPath $start) 'Missing Start entry.'
    # Ask the Windows shell itself for a Unicode path. No target is executed.
    $shell = New-Object -ComObject Shell.Application
    $menuFolder = $shell.Namespace([IO.Path]::GetDirectoryName($start))
    $menuItem = $menuFolder.ParseName([IO.Path]::GetFileName($start))
    $shellLink = $menuItem.GetLink
    Assert-Fvs ($shellLink.Path -eq $program -and -not $shellLink.Arguments) 'Incorrect Start target.'
    if (-not $CustomParent) {
        $legacyShell = New-Object -ComObject WScript.Shell
        Assert-Fvs ($legacyShell.CreateShortcut($start).TargetPath -eq $program) 'Incorrect default target.'
    }
    Write-Output 'PASS Start target and arguments verified through Windows Shell.Application'
    Assert-Fvs ((Get-FileHash -LiteralPath $desktop).Hash -eq (Get-FileHash -LiteralPath $program).Hash) 'Wrong desktop application.'
    Assert-Fvs (-not (Test-Path -LiteralPath $desktopLink)) 'Unexpected desktop shortcut.'
    Assert-Fvs (-not (Test-Path -LiteralPath $restore)) 'Duplicate Start entry.'
    Assert-Fvs ((Get-ChildItem -Path (Join-Path ([Environment]::GetFolderPath('Programs')) ($name + '*.lnk')) | Measure-Object).Count -eq 1) 'Multiple Start entries.'
    Assert-Fvs ((Get-ChildItem -Path (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($name + '*.exe')) | Measure-Object).Count -eq 1) 'Multiple desktop launchers.'
    $record = Get-ItemProperty -LiteralPath $reg
    Assert-Fvs ($record.InstallLocation -eq $app -and $record.DisplayName -eq $name -and $record.DisplayIcon -eq $program -and $record.QuietUninstallString.EndsWith('-Quiet')) 'Broken Windows metadata.'
    $checks.single_identity = $true
    $checks.start_shortcut = $true
    $checks.desktop_executable = $true
    $checks.no_desktop_shortcut = $true
    $stage = 'launcher-and-activation-gate'
    $report = Join-Path $work 'startup.json'
    Invoke-FvsProcess $desktop @('--smoke-test',('"' + $report + '"'))
    $smoke = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
    Assert-Fvs ($smoke.status -eq 'license_required' -and -not $smoke.gui_visible -and $smoke.activation_required) 'Expected a blocked main UI before activation.'
    $checks.license_gate = $true
    if ($UiDriver -and $env:HOSTED -eq 'github-hosted' -and $env:GITHUB_ACTIONS -eq 'true' -and $env:RUNNER_OS -eq 'Windows') {
        # Also start it the way the end user does, with no flags and no test report.
        # Do not read window contents, account IDs, activation requests or profiles.
        $stage = 'desktop-interactive'
        $runtime = Join-Path $app 'runtime_offline\pythonw.exe'
        $title = -join ([char[]](0x641,0x639,0x627,0x644,0x200c,0x633,0x627,0x632,0x6cc))
        $exactTitle = $title + '  ' + [char]0x2022 + '  ' + $name
        $startFrom = if ($CustomParent) { $env:GITHUB_WORKSPACE } else { Split-Path $desktop }
        $active = Start-Process -FilePath $desktop -WorkingDirectory $startFrom -PassThru
        try {
            $watch = [Diagnostics.Stopwatch]::StartNew()
            $seen = $false
            while ($watch.Elapsed.TotalSeconds -lt 90 -and -not $active.HasExited) {
                Start-Sleep -Milliseconds 250
                $ui = @(Get-Process -Name pythonw -ErrorAction SilentlyContinue | Where-Object {
                    $_.Path -eq $runtime -and $_.MainWindowHandle -ne [IntPtr]::Zero -and
                    $_.MainWindowTitle -ceq $exactTitle -and $_.Responding
                })
                if ($ui.Count -eq 1) {
                    Invoke-FvsProcess $desktop @('--smoke-test',('"' + (Join-Path $work 'duplicate.json') + '"')) 3
                    Assert-Fvs (-not (Test-Path -LiteralPath (Join-Path $work 'duplicate.json'))) 'An extra process started.'
                    $seen = $ui[0].CloseMainWindow()
                    break
                }
            }
            Assert-Fvs ($seen -and $active.WaitForExit(45000) -and $active.ExitCode -eq 0) 'Unable to close a responsive unlicensed application normally.'
            $checks.live_activation_window = $true
            Write-Output 'PASS normal desktop launch, native activation window responds, duplicate blocked, cancel exits'
        } finally { $active.Dispose() }
    }
    $stage = 'bad-startup-file'
    foreach ($suspect in @('VERSION.txt','RUNTIME_READY.json','runtime_offline\.offline-ready.json')) {
        $file = Join-Path $app $suspect
        $bytes = [IO.File]::ReadAllBytes($file)
        try {
            [IO.File]::WriteAllText($file,'damage')
            $rejectedReport = Join-Path $work ([guid]::NewGuid().ToString('N') + '.json')
            Invoke-FvsProcess $desktop @('--smoke-test',('"' + $rejectedReport + '"')) 1
            Assert-Fvs (-not (Test-Path -LiteralPath $rejectedReport)) 'Damaged startup accepted.'
        } finally { [IO.File]::WriteAllBytes($file,$bytes) }
    }
    $running = [Threading.Mutex]::new($false,'FastViewshed.StudioUltra.Running')
    try {
        Invoke-FvsProcess $program @('--smoke-test',('"' + $report + '"')) 3
        Invoke-FvsProcess $Setup @('--quiet') 1
    } finally { $running.Dispose() }
    $checks.damaged_startup_refused = $true
    Write-Output 'PASS required license gate, damaged markers, single instance and no repair during active session'
    if ($WrongIssuer) {
        $stage = 'issuer-mismatch'
        $digest = (Get-FileHash -LiteralPath $desktop).Hash
        Invoke-FvsProcess $WrongIssuer @('--quiet') 1
        Assert-Fvs ((Get-FileHash -LiteralPath $desktop).Hash -eq $digest -and (Get-FileHash -LiteralPath $program).Hash -eq $digest -and @(Get-FvsBackup).Count -eq 0) 'Foreign verifier displaced existing software.'
        $checks.same_issuer_only = $true
        Write-Output 'PASS different issuer rejected without changing existing installation'
    }
    if ($Art -and $Views) {
        $stage = 'real-qt-controls'
        $qt = Join-Path $work 'QtFixture.cmd'
        $qa = $PSScriptRoot
        $python = Join-Path $app 'runtime_offline\python.exe'
        $commands = @('@echo off','setlocal DisableDelayedExpansion',('call "' + $app + '\_Activate_Offline.bat"'),
            'if errorlevel 1 exit /b 1','set "PYTHONDONTWRITEBYTECODE=1"','set "PROJ_NETWORK=OFF"')
        $commands += ('"' + $python + '" -B -s "' + $qa + '\BrandViews.py" "' + $Views + '\Opening" "' + $env:GITHUB_WORKSPACE + '\FVS-Studio\Source" "' + $app + '"')
        $commands += 'if errorlevel 1 exit /b 5'
        $commands += ('"' + $python + '" -B -s "' + $qa + '\MotionViews.py" "' + $Views + '\Motion" "' + $app + '"')
        $commands += 'if errorlevel 1 exit /b 8'
        $commands += ('"' + $python + '" -B -s "' + $qa + '\ThemeViews.py" "' + $Views + '\Themes" "' + $app + '"')
        $commands += 'if errorlevel 1 exit /b 7'
        $commands += ('"' + $python + '" -B -s "' + $qa + '\PanTests.py" "' + $app + '" "' + $Views + '\Pan"')
        $commands += 'if errorlevel 1 exit /b 6'
        $commands += ('"' + $python + '" -B -s "' + $qa + '\SplashTest.py" "' + $Views + '\Samples"')
        $commands += 'if errorlevel 1 exit /b 2'
        foreach ($scale in @('1','1.25','1.5','2')) {
            $commands += ('set "QT_SCALE_FACTOR=' + $scale + '"')
            $commands += ('"' + $python + '" -B -s "' + $qa + '\SplashTest.py" "' + $Views + '\Opening" --program "' + $app + '" --format square --art "' + $Art + '" --preview "' + $Views + '\Owner\Preview.png"')
            $commands += 'if errorlevel 1 exit /b 3'
            $commands += ('"' + $python + '" -B -s "' + $qa + '\StudioTests.py" "' + $Views + '\Account-' + $scale + '" --program "' + $app + '"')
            $commands += 'if errorlevel 1 exit /b 4'
        }
        $commands += 'exit /b 0'
        [IO.File]::WriteAllLines($qt,$commands,[Text.Encoding]::ASCII)
        & $qt
        if ($LASTEXITCODE -ne 0) { throw ('Qt fixture failed: ' + $LASTEXITCODE) }
        $checks.settings_and_account_ui = $true
        Write-Output 'PASS Windows Qt display and account UI, 4 DPIs, DPAPI in a disposable folder only'
    }
    $stage = 'repair'
    [void][System.IO.Directory]::CreateDirectory($settings)
    $keep = Join-Path $settings 'QA-sentinel.txt'
    [System.IO.File]::WriteAllText($keep,'preserve')
    $canary = Join-Path $app 'QA-user-file.txt'
    [System.IO.File]::WriteAllText($canary,'original')
    if (-not $Legacy) {
    $before = (Get-FileHash -LiteralPath $program).Hash
    if ($NextSetup) {
        Invoke-FvsProcess $NextSetup @('--quiet')
        Assert-Fvs ((Get-FileHash -LiteralPath $desktop).Hash -ne $before) 'New artwork did not update application.'
        $stage = 'compare-icons'
        $copyPath = (@(Get-FvsBackup)[0]).FullName
        & python -I -B (Join-Path (Split-Path $PSScriptRoot) 'icons.py') --launcher $program --launcher (Join-Path $copyPath 'FastViewshed.exe') --program $desktop --program $Entry --program $Setup --program $NextSetup --program (Join-Path $app 'Maintenance.exe')
        if ($LASTEXITCODE -ne 0) { throw 'Icon inconsistency.' }
        $stage = 'check-alternate-splash'
        $commands = @('@echo off','setlocal DisableDelayedExpansion',('call "' + $app + '\_Activate_Offline.bat"'),'if errorlevel 1 exit /b 1','set "QT_SCALE_FACTOR=1.25"')
        $commands += ('"' + $python + '" -B -s "' + $qa + '\SplashTest.py" "' + $Views + '\Opening" --program "' + $app + '" --format wide --art "' + $Art + '"')
        $commands += 'exit /b %ERRORLEVEL%'
        [IO.File]::WriteAllLines($qt,$commands,[Text.Encoding]::ASCII)
        & $qt
        if ($LASTEXITCODE -ne 0) { throw 'Alternate splash check failed.' }
    } else { Invoke-FvsProcess $Setup @('--quiet') }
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
    }
    $stage = 'uninstall'
    $standard = (Get-ItemProperty -LiteralPath $reg).QuietUninstallString
    $reference = '"' + $ps + '" -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $app + '\Manage.ps1" -Action Uninstall -Quiet'
    Assert-Fvs ($standard -eq $reference) 'Uninstall metadata mismatch.'
    Invoke-FvsProcess $ps @($standard.Substring($ps.Length+3))
    foreach ($removed in @($desktop,$desktopLink,$start,$restore,$reg,$program)) {
        Assert-Fvs (-not (Test-Path -LiteralPath $removed)) 'Uninstall left a registration or managed launcher.'
    }
    $checks.uninstall = $true
    $copies = @(Get-ChildItem -LiteralPath $backup -Directory | Where-Object { $_.Name -like 'Removed-*' })
    Assert-Fvs ($copies.Count -eq 1) 'Missing preserved-file folder.'
    Assert-Fvs ((Get-Content -LiteralPath (Join-Path $copies[0].FullName 'QA-user-file.txt') -Raw) -eq 'original') 'Uninstall removed the test user file.'
    Assert-Fvs ((Get-Content -LiteralPath $keep -Raw) -eq 'preserve') 'Settings changed.'
    if ($Legacy) {
        Assert-Fvs ((Get-FileHash -LiteralPath $oldPrefs).Hash -eq $priorHash) 'Historical preferences altered.'
    }
    Assert-Fvs ([IO.File]::ReadAllText((Join-Path ([IO.Path]::GetDirectoryName($desktop)) 'QA-kept-sentinel.txt')) -ceq 'existing test sentinel') 'Foreign file lost.'
    if ($FirstLegacy) {
        foreach ($path in $entries) { Assert-Fvs (-not (Test-Path -LiteralPath $path)) 'Old product restored after uninstall.' }
        Assert-Fvs ([IO.File]::ReadAllText((Join-Path $earlierSettings 'keep.txt')) -ceq 'first settings') 'Earlier settings changed.'
        Assert-Fvs ((Get-FileHash -LiteralPath (Join-Path $held 'FastViewshed.exe')).Hash -eq $firstHash) 'Backup modified.'
        $checks.consolidated_two_versions = $true
        Write-Output 'PASS merged two installed predecessors, restored only the newer one and retained both backups'
    }
    if ($CustomParent) {
        $checks.non_latin_path = $true
        Write-Output 'PASS custom folder, installed app, desktop entry, repair, restore and uninstall'
    }
    $checks.user_data_preserved = $true
    $checks.status = 'passed'
} catch {
    $checks.status = 'failed'
    $checks.failure_stage = $stage
    if ($stage -eq 'actual-install' -and $env:HOSTED -eq 'github-hosted' -and
        $env:RUNNER_OS -eq 'Windows' -and $env:GITHUB_ACTIONS -eq 'true') {
        # Classify setup in this throwaway directory. Never copy raw logs or paths.
        foreach ($log in @(Get-ChildItem -Path (Join-Path $backup 'Failed-*\OFFLINE_INSTALL.log') -ErrorAction SilentlyContinue)) {
            $text = [IO.File]::ReadAllText($log.FullName)
            foreach ($hint in @('Verifying bundled packages','Extracting the private','Activating private runtime',
                     'Updating local runtime paths','Checking native GIS','Runtime extraction failed',
                     'Runtime SHA','Offline installation verified','UnicodeEncodeError','FileNotFoundError','PermissionError',
                     'ImportError','RuntimeError','DLL load failed','UnicodeDecodeError','database is unavailable')) {
                if ($text.Contains($hint)) { Write-Output ('FVS-UI-CHECK ' + $hint) }
            }
        }
    }
    throw
} finally {
    # Never include paths, device information, license files, registry values or application logs.
    $checks | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $Evidence -Encoding UTF8
}
