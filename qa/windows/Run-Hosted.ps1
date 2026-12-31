# Entirely synthetic. Only for GitHub-hosted, disposable Windows x64.
[CmdletBinding()]
param(
    [ValidateSet('clean','370','371','pair','custom')][string]$Scenario,
    [Parameter(Mandatory=$true)][string]$KitZip,
    [Parameter(Mandatory=$true)][string]$Baseline,
    [Parameter(Mandatory=$true)][string]$Original372
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
if ($env:HOSTED -ne 'github-hosted' -or $env:GITHUB_ACTIONS -ne 'true' -or
    $env:RUNNER_OS -ne 'Windows' -or -not [Environment]::Is64BitProcess) { throw 'Disposable hosted Windows required.' }
$root = Join-Path $env:GITHUB_WORKSPACE ('QA-' + $Scenario)
if (Test-Path -LiteralPath $root) { throw 'A fresh test directory is required.' }
[void][IO.Directory]::CreateDirectory($root)
Set-Location -LiteralPath $root
$views = Join-Path $root 'Views'
$art = Join-Path $root 'Art'
$extract = $root
if ($Scenario -eq 'custom') {
    $letters = -join ([char[]](0x622,0x632,0x645,0x648,0x646))
    $deep = 'Downloads\Fast Viewshed Studio Ultra 3.7.3 Windows x64\' + $letters + ' Owner workspace\Offline kit'
    $extract = Join-Path $root $deep
    [void][IO.Directory]::CreateDirectory($extract)
}
$kit = Join-Path $extract 'FVS-Studio'
$source = Join-Path $kit 'Source'
$builder = Join-Path $kit 'Build.exe'
$report = Join-Path $root 'Evidence.json'
$test = Join-Path $source 'qa\windows\Test-Windows.ps1'
$arguments = @{DisposableProfile=$true; Evidence=$report}
$public = Join-Path $art 'public_key.json'
$setupName = 'FastViewshed-Setup.exe'
$deps = Join-Path $Baseline 'Dependencies'
$null = New-Item -Path $art,$views -ItemType Directory
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::ExtractToDirectory($KitZip,$extract)
Add-Type -AssemblyName System.Drawing
function Assert-Test([bool]$ok,[string]$text) { if (-not $ok) { throw $text } }
function Invoke-Tool([string[]]$argv) {
    & python -I -B @argv
    if ($LASTEXITCODE -ne 0) { throw ('Failed test: ' + (Split-Path $argv[0] -Leaf)) }
}
function Invoke-Builder([string]$Cli,[int]$Expected=0) {
    $trace = Join-Path $root ('stage-' + [Guid]::NewGuid().ToString('N') + '.txt')
    $proc = Start-Process -FilePath $builder -ArgumentList $Cli -WorkingDirectory $root -Wait -PassThru -RedirectStandardError $trace
    if ($proc.ExitCode -ne $Expected) {
        foreach ($line in [IO.File]::ReadAllLines($trace)) {
            if ($line -cmatch '^FVS-(STAGE [0-9]{1,3}|ERROR [A-Za-z]+ [0-9A-F]{8})$') { Write-Output $line }
        }
        throw ('Unexpected Build.exe status ' + $proc.ExitCode)
    }
}
function New-TestPublic([string]$path) {
    $temporary = [Security.Cryptography.RSACng]::new(3072)
    try { $data = $temporary.ExportParameters($false) } finally { $temporary.Dispose() }
    $synthetic = [ordered]@{version=1;product='FastViewshed';algorithm='RSA3072-SHA256';
          modulus=[Convert]::ToBase64String($data.Modulus);exponent=[Convert]::ToBase64String($data.Exponent)}
    [IO.File]::WriteAllText($path,($synthetic | ConvertTo-Json -Compress),[Text.Encoding]::ASCII)
}
function New-TestArt([string]$shape,[int]$width,[int]$height) {
    $image = [Drawing.Bitmap]::new(2200,1860)
    $g = [Drawing.Graphics]::FromImage($image)
    $gold = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#feb43f'))
    $purple = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml('#5833ac'))
    try {
        if ($width -gt 0) {
            $g.FillRectangle($gold,917,327,$width,$height)
            $g.FillRectangle($purple,926,336,($width-18),($height-18))
            $g.FillEllipse([Drawing.Brushes]::White,(917+[int]($width*.25)),(327+[int]($height*.24)),[int]($width*.5),[int]($height*.52))
            $g.FillEllipse($purple,(917+[int]($width*.32)),(327+[int]($height*.32)),[int]($width*.36),[int]($height*.36))
        }
        $image.Save((Join-Path $art ($shape + '.png')),[Drawing.Imaging.ImageFormat]::Png)
    } finally { $g.Dispose(); $gold.Dispose(); $purple.Dispose(); $image.Dispose() }
}
function Get-OutputSetups {
    return @(Get-ChildItem -Path (Join-Path $kit ('Output\Build-*\' + $setupName)) | Sort-Object FullName)
}
function Assert-Setup([string]$path) {
    $hash = (Get-FileHash -LiteralPath $path).Hash.ToLowerInvariant()
    Assert-Test ((Get-Content -LiteralPath ($path+'.sha256') -Raw).Trim() -ceq ($hash+'  '+$setupName)) 'Setup digest mismatch.'
    Assert-Test (@(Get-ChildItem -LiteralPath (Split-Path $path)).Count -eq 2) 'Unexpected customer files.'
    Assert-Test (@(Get-ChildItem -LiteralPath $kit -Filter '.session-*' -Force).Count -eq 0) 'Stale build session.'
}
New-TestPublic $public
New-TestArt 'square' 300 300
New-TestArt 'wide' 580 174
New-TestArt 'empty' 0 0
$square = Join-Path $art 'square.png'
$wide = Join-Path $art 'wide.png'
$empty = Join-Path $art 'empty.png'
$spec = Join-Path $source 'tools\index.py'
Invoke-Tool @($spec)
Invoke-Tool @((Join-Path $source 'qa\scope.py'),(Join-Path $Original372 'Source'))
# Only a synthetic GitHub-hosted Windows profile. Observe the real EXE without arguments.
function Assert-EntryWindow([string]$File,[string]$Kind) {
    Assert-Test ((Split-Path $File) -ne $root) 'Use a foreign working directory.'
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $File
    $info.WorkingDirectory = $root
    $info.UseShellExecute = $false
    $proc = [Diagnostics.Process]::Start($info)
    try {
        $found = $false
        $wait = [Diagnostics.Stopwatch]::StartNew()
        while (!$proc.HasExited -and $wait.Elapsed.TotalSeconds -lt 75) {
            Start-Sleep -Milliseconds 200
            $proc.Refresh()
            if ($proc.MainWindowHandle -eq [IntPtr]::Zero -or !$proc.Responding) { continue }
            $title = $proc.MainWindowTitle
            if ($Kind -eq 'old') {
                $found = $title -ceq 'Fast Viewshed Studio Ultra' -and [StudioDialogProbe]::HasHint($proc.MainWindowHandle)
            } elseif ($Kind -eq 'owner') {
                $found = $title.StartsWith('Fast Viewshed Studio Ultra   ') -and $title.Contains([char]0x2022)
            } else {
                $found = ($title.EndsWith(' Fast Viewshed Studio Ultra') -or $title -ceq 'Fast Viewshed Studio Ultra Setup')
            }
            if ($found) {break}
        }
        Assert-Test $found ('Unexpected real entry window: ' + $Kind)
        Assert-Test ($proc.CloseMainWindow() -and $proc.WaitForExit(30000)) ('Entry did not close: ' + $Kind)
        $expected = @{old=1;owner=0;setup=2}
        Assert-Test ($proc.ExitCode -eq $expected[$Kind]) ('Unexpected response: ' + $Kind)
    } finally {
        if (!$proc.HasExited) { [void]$proc.CloseMainWindow() }
        $proc.Dispose()
    }
}
if ($Scenario -eq 'custom') {
    Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class StudioDialogProbe {
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    static extern IntPtr FindWindowEx(IntPtr parent,IntPtr after,string cls,string name);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    static extern IntPtr SendMessageTimeout(IntPtr window,int msg,IntPtr size,StringBuilder text,int flags,int timeout,out IntPtr count);
    public static bool HasHint(IntPtr form) {
        var item=IntPtr.Zero;
        while((item=FindWindowEx(form,item,"Static",null))!=IntPtr.Zero) {
            var text=new StringBuilder(512);
            IntPtr count;
            if(SendMessageTimeout(item,13,(IntPtr)512,text,2,1500,out count)!=IntPtr.Zero &&
                    text.ToString().Contains(@"C:\FVS-Studio"))return true;
        }
        return false;
    }
}
'@
    Assert-Test ($kit.Length -gt 100 -and $kit.Length -lt 158 -and $kit -match '[\u0600-\u06ff]' -and $kit.Contains(' ')) 'Missing long Unicode fixture.'
    Assert-Test (([IO.Path]::GetPathRoot($kit)).TrimEnd('\') -ne $env:SystemDrive) 'Expected hosted non-system work drive.'
    $previousPath = Join-Path $extract 'Old372'
    [IO.Directory]::Move($Original372,$previousPath)
    Assert-EntryWindow (Join-Path $previousPath 'Build.exe') 'old'
    Write-Output 'PASS original 3.7.2 reproduced the C-drive hint on a deep extraction before showing the owner form'
    Assert-EntryWindow $builder 'owner'
    Write-Output ('PASS freshly extracted 3.7.3 owner GUI on non-system workspace drive, foreign CWD and Persian path of length ' + $kit.Length)
}
$scenarioName = 'old-' + $Scenario
if ($Scenario -eq 'clean') {
    Invoke-Tool @((Join-Path $source 'qa\appearance.py'),(Join-Path $views 'Wizard'))
    Invoke-Builder '--prepare'
    Assert-Test (-not (Test-Path -LiteralPath (Join-Path $kit 'Output'))) 'Verification created a customer build.'
    $sourceFile = Join-Path $source 'README.md'
    $data = [IO.File]::ReadAllBytes($sourceFile)
    try {
        [IO.File]::AppendAllText($sourceFile,'QA temporary change')
        Invoke-Builder '--prepare' 1
    } finally { [IO.File]::WriteAllBytes($sourceFile,$data) }
    $bad = Join-Path $root 'public_key.json'
    [IO.File]::WriteAllText($bad,'{}')
    Invoke-Builder ('--setup "'+$bad+'" "'+$square+'"') 1
    Invoke-Builder ('--setup "'+$public+'" "'+$empty+'"') 1
    Invoke-Builder '--invalid' 2
    $busy = [Threading.Mutex]::new($false,'FastViewshed.StudioUltra.OwnerBuild')
    try { Invoke-Builder '--prepare' 1 } finally { $busy.Dispose() }
    Assert-Test (-not (Test-Path -LiteralPath (Join-Path $kit 'Output'))) 'Rejected operation wrote customer files.'
    Assert-Test (@(Get-ChildItem -LiteralPath $kit -Filter '.session-*' -Force).Count -eq 0) 'Rejected operation left files.'
    Write-Output 'PASS concurrent owner build blocked, no incomplete customer output'
    Write-Output 'PASS released CLI preparation and changed source, malformed verifier, invisible PNG, argument rejection'
    Invoke-Tool @((Join-Path $source 'qa\owner.py'),$builder,$public,$square,(Join-Path $views 'Owner'))
} else {
    Invoke-Builder ('--setup "'+$public+'" "'+$square+'"')
}
$outputs = @(Get-OutputSetups)
Assert-Test ($outputs.Count -eq 1) 'Expected one setup.'
$setup = $outputs[0].FullName
$hash = (Get-FileHash -LiteralPath $setup).Hash.ToLowerInvariant()
Assert-Setup $setup
if ($Scenario -eq 'custom') {
    # Mimic a customer opening the two delivered files, independent of the kit.
    $drop = Join-Path (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) ($letters+' Delivery')) 'Ready'
    Assert-Test (!(Test-Path -LiteralPath $drop)) 'Fresh delivery folder required.'
    [void][IO.Directory]::CreateDirectory($drop)
    $delivered=Join-Path $drop $setupName
    [IO.File]::Copy($setup,$delivered)
    [IO.File]::Copy($setup+'.sha256',$delivered+'.sha256')
    Assert-Setup $delivered
    Assert-EntryWindow $delivered 'setup'
    Write-Output 'PASS actual desktop customer installer launch from a separate Persian path, unrelated CWD, cancel before install'
    $setup=$delivered
}
$arguments.Setup = $setup
if ($Scenario -eq 'clean') {
    Invoke-Builder ('--setup "'+$public+'" "'+$wide+'"')
    $outputs = @(Get-OutputSetups)
    Assert-Test ($outputs.Count -eq 2) 'The second output was not isolated.'
    $variant = $outputs[1].FullName
    Assert-Setup $variant
    $variantHash = (Get-FileHash -LiteralPath $variant).Hash.ToLowerInvariant()
    Assert-Test ($variantHash -ne $hash -and (Get-FileHash -LiteralPath $setup).Hash -eq $hash) 'First output overwritten.'
    New-TestPublic $bad
    Invoke-Builder ('--setup "'+$bad+'" "'+$wide+'"')
    $outputs = @(Get-OutputSetups)
    Assert-Test ($outputs.Count -eq 3) 'Missing other test issuer.'
    $other = $outputs[2].FullName
    Assert-Setup $other
    $arguments.NextSetup = $variant
    $arguments.WrongIssuer = $other
    $arguments.Views = $views
    $arguments.Art = $art
    $arguments.Entry = $builder
    Invoke-Tool @((Join-Path $source 'qa\desktop.py'),'--setup',$setup,'--sha256',$hash,'--other-setup',$variant,'--other-sha256',$variantHash,'--scratch',$root)
    Invoke-Tool @((Join-Path $source 'qa\check.py'),'--windows','--baseline',(Join-Path $Baseline 'Source'),'--setup',$setup,'--sha256',$hash,'--scratch',$root)
} elseif ($Scenario -in @('371','pair')) {
    & (Join-Path $Baseline 'Build_Offline.bat') --setup $public $square
    if ($LASTEXITCODE) { throw 'Previous offline BAT failed.' }
    $previous = @(Get-ChildItem -Path (Join-Path $Baseline 'Builds\Build-*\Customer\*Setup.exe'))
    Assert-Test ($previous.Count -eq 1) 'Missing synthetic 3.7.1 predecessor.'
    $arguments.Legacy = $previous[0].FullName
}
if ($Scenario -in @('370','pair')) {
    $old = Join-Path $root 'Archive'
    $commit = 'aa94f803fd2932bc19485198f922dc7c3cef0407'
    & git -c core.autocrlf=false clone --quiet --no-tags --single-branch --depth=1 --branch source/fast-viewshed-3.7.0 https://github.com/davidkordmir-source/AD.git $old
    if ($LASTEXITCODE -ne 0 -or (& git -C $old rev-parse HEAD) -ne $commit) { throw 'Wrong predecessor source revision.' }
    Assert-Test ((Get-FileHash -LiteralPath (Join-Path $old 'MANIFEST.json')).Hash -eq 'f5bbc90f37f50a1d9acb9ea84079ce85846021b1a600c10b3fd1696a74aaa42e') 'Wrong 3.7.0 manifest.'
    # Only two public historical assets are missing from the 3.7.1 dependency set.
    # Use a disposable cache and verify the historical hashes before use.
    $legacyDeps = Join-Path $root 'PreviousDeps'
    [IO.Directory]::CreateDirectory($legacyDeps) | Out-Null
    $lock = Get-Content -LiteralPath (Join-Path $old 'dependencies\windows-x64.json') -Raw | ConvertFrom-Json
    foreach ($file in $lock.files.PSObject.Properties) {
        $relative = $file.Name
        $item = Join-Path $legacyDeps $relative
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($item)) | Out-Null
        if ($relative -in @('assets/aircraft.ico','assets/aircraft.png')) {
            $url = 'https://raw.githubusercontent.com/davidkordmir-source/AD/e3ee332924988c79afe63830274ef054de5b2b66/FastViewshed_GUI_Windows/' + $relative
            & curl.exe --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 3 --output $item $url
            if ($LASTEXITCODE) { throw 'Historical public artwork failed.' }
        } else { [IO.File]::Copy((Join-Path $deps $relative),$item) }
        Assert-Test ((Get-FileHash -LiteralPath $item).Hash -eq $file.Value.sha256) 'Historical dependency mismatch.'
    }
    $work = Join-Path $root $scenarioName
    Invoke-Tool @((Join-Path $old 'tools\build.py'),'setup','--dependencies',$legacyDeps,'--public-key',$public,'--logo',$square,'--out',$work)
    $oldSetup = Join-Path $work 'Customer\FastViewshed-Studio-Ultra-3.7.0-Windows-x64-Setup.exe'
    if ($Scenario -eq 'pair') { $arguments.FirstLegacy = $oldSetup } else { $arguments.Legacy = $oldSetup }
}
if ($Scenario -in @('clean','custom')) {
    $arguments.UiDriver = Join-Path $root 'SetupUiTests.exe'
    $csc = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    & $csc /nologo /optimize+ /warnaserror+ /codepage:65001 /target:exe /platform:x64 /reference:System.Windows.Forms.dll ("/out:" + $arguments.UiDriver) (Join-Path $source 'qa\windows\SetupUiTests.cs')
    if ($LASTEXITCODE) { throw 'Failed to compile the test driver.' }
    if ($Scenario -eq 'custom') {
        $letters = -join ([char[]](0x622,0x632,0x645,0x648,0x646))
        $arguments.CustomParent = Join-Path $root ($letters + ' Studio')
        [void][IO.Directory]::CreateDirectory($arguments.CustomParent)
    }
}
try {
    & $test @arguments
} finally {
    if (Test-Path -LiteralPath $report) {
        $result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
        Write-Output ('FVS-QA ' + ($result | ConvertTo-Json -Compress))
    }
}
if ($result.status -ne 'passed') { throw 'Clean Windows verification did not complete.' }
if ($Scenario -in @('clean','custom')) { Assert-Test $result.live_activation_window 'Desktop launch did not run.' }
if ($Scenario -eq 'clean') {
    Assert-Test ($result.settings_and_account_ui -and $result.same_issuer_only -and $result.repaired_and_backed_up -and $result.restored) 'Required clean-machine checks did not run.'
} elseif ($Scenario -eq 'custom') {
    Assert-Test ($result.non_latin_path -and $result.repaired_and_backed_up -and $result.restored) 'Path round trip failed.'
} else {
    Assert-Test $result.upgrade_and_return 'Previous-version restore not verified.'
    if ($Scenario -eq 'pair') { Assert-Test $result.consolidated_two_versions 'Multiple predecessor test failed.' }
}
Write-Output ('PASS scenario ' + $Scenario)
