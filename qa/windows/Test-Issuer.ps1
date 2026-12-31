# Disposable Windows only. No signed fixtures, keys, requests or customer data are artifacts.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$OldKit,[Parameter(Mandatory=$true)][string]$NewKit)
$ErrorActionPreference='Stop'
Set-StrictMode -Version 2
if ($env:HOSTED -ne 'github-hosted' -or $env:GITHUB_ACTIONS -ne 'true' -or
    $env:GITHUB_REPOSITORY -ne 'davidkordmir-source/AD' -or $env:RUNNER_OS -ne 'Windows' -or
    ![Environment]::Is64BitProcess) { throw 'Disposable GitHub-hosted Windows only.' }
$work = (Resolve-Path -LiteralPath $env:GITHUB_WORKSPACE).ProviderPath
$root = Join-Path $work 'QA-issuer'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\FastViewshedStudioUltra'
$vault = Join-Path $env:LOCALAPPDATA 'FastViewshedStudio\Issuer\License_OwnerData'
foreach ($path in @($root,$reg,$vault,(Join-Path $env:LOCALAPPDATA 'Programs\FVSStudio'),(Join-Path $env:LOCALAPPDATA 'FVSStudio'))) {
    if (Test-Path -LiteralPath $path) {throw 'Expected a new isolated profile.'}
}
foreach ($dir in @($OldKit,$NewKit)) {
    if (!(Resolve-Path -LiteralPath $dir).ProviderPath.StartsWith($work+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Unexpected fixture root.' }
}
Add-Type -AssemblyName System.Security
Add-Type -AssemblyName System.Drawing
$builder=Join-Path $NewKit 'Build.exe'
$qa=Join-Path $NewKit 'Source\qa\windows'
$driver=Join-Path $root 'TestOwner.exe'
$previous=Join-Path $OldKit 'Source\app'
$report=Join-Path $root 'Evidence.json'
[void][IO.Directory]::CreateDirectory($root)
foreach ($k in @('Legacy\License_OwnerData','Old','New','Invalid','OtherIdentity','Views')) {
    [void][IO.Directory]::CreateDirectory((Join-Path $root $k))
}
$checks=[ordered]@{version='3.7.5';status='started';windows_build=[Environment]::OSVersion.Version.Build;
    activation_tested=$false;analysis_ran=$false;synthetic_only=$true;consent_and_dpapi=$false;
    owner_to_build=$false;installation=$false;request_export=$false;issued_from_gui=$false;
    current_client=$false;previous_client=$false;uninstall=$false;failure_stage='setup'}
function Assert-Issuer([bool]$ok,[string]$label) {if (!$ok) {throw $label}}
function Invoke-TestDriver([string]$phase) {
    & $driver $builder $root $phase
    Assert-Issuer ($LASTEXITCODE -eq 0) 'Owner GUI test failed.'
}
function Invoke-Client([string]$modules,[string]$caseName,[string]$action) {
    $fixture=Join-Path $root $caseName
    $script=Join-Path $qa 'IssuerClient.py'
    $run=Join-Path $root 'client.cmd'
    $commands=@('@echo off','setlocal DisableDelayedExpansion',('call "'+$app+'\_Activate_Offline.bat"'),'if errorlevel 1 exit /b 1',
        ('"'+$app+'\runtime_offline\python.exe" -I -B "'+$script+'" "'+$modules+'" "'+$fixture+'" '+$action),'exit /b %ERRORLEVEL%')
    [IO.File]::WriteAllLines($run,$commands,[Text.Encoding]::ASCII)
    & $run
    Assert-Issuer ($LASTEXITCODE -eq 0) 'Client interop failed.'
}
try {
    $compile = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    & $compile /nologo /optimize+ /warnaserror+ /codepage:65001 /target:exe /platform:x64 /reference:System.Drawing.dll /reference:System.Windows.Forms.dll ("/out:"+$driver) (Join-Path $qa 'IssuerTests.cs')
    Assert-Issuer ($LASTEXITCODE -eq 0) 'GUI test driver compile failed.'
    $image=[Drawing.Bitmap]::new(1200,800)
    $canvas=[Drawing.Graphics]::FromImage($image)
    try {
        $canvas.FillEllipse([Drawing.Brushes]::Teal,480,216,250,140)
        $image.Save((Join-Path $root 'demo.png'),[Drawing.Imaging.ImageFormat]::Png)
    } finally {$canvas.Dispose();$image.Dispose()}
    $checks.failure_stage='owner-create-and-build'
    Invoke-TestDriver 'create'
    $checks.consent_and_dpapi=$true
    $setups=@(Get-ChildItem -Path (Join-Path $NewKit 'Output\Build-*\FastViewshed-Setup.exe') -File)
    Assert-Issuer ($setups.Count -eq 1) 'Missing customer build.'
    $setup=$setups[0].FullName
    Assert-Issuer ([IO.File]::ReadAllText($setup+'.sha256').Trim() -ceq ((Get-FileHash -LiteralPath $setup).Hash.ToLowerInvariant()+'  FastViewshed-Setup.exe')) 'Installer checksum.'
    $checks.failure_stage='install'
    $proc=Start-Process -FilePath $setup -ArgumentList '--quiet' -Wait -PassThru
    Assert-Issuer ($proc.ExitCode -eq 0) 'Install failed.'
    $record=Get-ItemProperty -LiteralPath $reg
    $app=$record.InstallLocation
    Assert-Issuer ($record.DisplayVersion -eq '3.7.5' -and $app.StartsWith($env:LOCALAPPDATA+'\') -and $app.EndsWith('\FVSStudio\App')) 'Unexpected installation.'
    $checks.installation=$true
    $checks.failure_stage='public-key-handoff'
    $public=Join-Path $root 'New\public_key.json'
    Assert-Issuer ($record.PublicVerifierHash -eq (Get-FileHash $public).Hash) 'Different embedded public verifier.'
    foreach ($item in @('Build.exe','License_OwnerData','Private_Key.dpapi','IssuerVault.cs','Source','IssuerView.cs')) {
        Assert-Issuer (!(Test-Path -LiteralPath (Join-Path $app $item))) 'Owner tools leaked into setup.'
    }
    $checks.owner_to_build=$true
    Write-Output 'PASS installed customer application uses exactly the selected public verifier'
    $checks.failure_stage='legacy-key-format'
    # Reproduce the historical DPAPI CurrentUser XML layout only with disposable data.
    $csp=New-Object Security.Cryptography.CspParameters
    $csp.ProviderType=24
    $csp.Flags=[Security.Cryptography.CspProviderFlags]::CreateEphemeralKey
    $temporary=[Security.Cryptography.RSACryptoServiceProvider]::new(3072,$csp)
    $temporary.PersistKeyInCsp=$false
    $bytes=$null
    try {
        $bytes=[Text.Encoding]::UTF8.GetBytes($temporary.ToXmlString($true))
        $protected=[Security.Cryptography.ProtectedData]::Protect($bytes,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
        $parts=$temporary.ExportParameters($false)
    } finally { if($bytes) {[array]::Clear($bytes,0,$bytes.Length)}; $temporary.Dispose() }
    $fields=[ordered]@{version=1;product='FastViewshed';algorithm='RSA3072-SHA256'
        modulus=[Convert]::ToBase64String($parts.Modulus);exponent=[Convert]::ToBase64String($parts.Exponent)}
    $legacy=Join-Path $root 'Legacy\License_OwnerData'
    [IO.File]::WriteAllBytes((Join-Path $legacy 'Private_Key.dpapi'),$protected)
    [IO.File]::WriteAllText((Join-Path $legacy 'public_key.json'),($fields|ConvertTo-Json),[Text.Encoding]::ASCII)
    [IO.File]::Copy((Join-Path $legacy 'public_key.json'),(Join-Path $root 'Old\public_key.json'))
    [IO.File]::WriteAllBytes((Join-Path $root 'OtherIdentity\Private_Key.dpapi'),$protected)
    [IO.File]::WriteAllBytes((Join-Path $root 'Invalid\Private_Key.dpapi'),[byte[]](1,2,3))
    [IO.File]::Copy($public,(Join-Path $root 'OtherIdentity\public_key.json'))
    [IO.File]::Copy($public,(Join-Path $root 'Invalid\public_key.json'))
    $checks.failure_stage='export-requests'
    Invoke-Client $previous 'Old' 'prepare'
    Invoke-Client $app 'New' 'prepare'
    $checks.request_export=$true
    $checks.failure_stage='issue'
    Invoke-TestDriver 'issue'
    $checks.issued_from_gui=$true
    foreach ($test in @('Old','New')) {
        $checks.failure_stage='verify-374-'+$test
        Invoke-Client $previous $test 'verify'
        $checks.failure_stage='verify-375-'+$test
        Invoke-Client $app $test 'verify'
    }
    $checks.previous_client=$true
    $checks.current_client=$true
    $checks.failure_stage='uninstall'
    $shell=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $proc=Start-Process -FilePath $shell -ArgumentList ('-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "'+$app+'\Manage.ps1" -Action Uninstall -Quiet') -Wait -PassThru
    Assert-Issuer ($proc.ExitCode -eq 0 -and !(Test-Path -LiteralPath $reg) -and (Test-Path -LiteralPath (Join-Path $vault 'public_key.json'))) 'Uninstall affected identity or retained registration.'
    $checks.uninstall=$true
    $checks.status='passed'
    $checks.failure_stage=$null
    Write-Output 'PASS scenario issuer'
} finally {
    $result=($checks|ConvertTo-Json -Compress)
    [IO.File]::WriteAllText($report,$result,[Text.Encoding]::ASCII)
    Write-Output ('FVS-QA '+$result)
}
