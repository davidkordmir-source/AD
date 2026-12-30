# Machine-independent fixtures for StudioTests.py only. No parameters, machine IDs,
# private export, issuer files or customer output. Pipe directly to the test on the isolated runner.
$ErrorActionPreference = 'Stop'
$utf = [Text.Encoding]::UTF8
$algo = [Security.Cryptography.SHA256]::Create()
$qa = [Security.Cryptography.RSACng]::new(3072)
try {
    $public = $qa.ExportParameters($false)
    $n = [Convert]::ToBase64String($public.Modulus)
    $e = [Convert]::ToBase64String($public.Exponent)
    $keyId = [BitConverter]::ToString($algo.ComputeHash($utf.GetBytes($n + ':' + $e))).Replace('-','').ToLowerInvariant()
    $tests = @{public = @{modulus=$n; exponent=$e}}
    $i = 0
    foreach ($item in @('term','unlimited','other','clash','mac')) {
        ++$i
        $record = @{
            product='FastViewshed'; version=2; key_id=$keyId; customer='QA <only>'
            activation_mode='first_activation'; license_id=$i.ToString('x32')
            device_id='QA-NONDEVICE-ONLY'; duration_days=2; mac_ids=@()
        }
        if ($item -eq 'unlimited') { $record.duration_days = $null }
        if ($item -eq 'other') { $record.device_id = 'QA-INVALID-FIXTURE' }
        if ($item -eq 'clash') { $record.license_id = (1).ToString('x32'); $record.duration_days = 99 }
        if ($item -eq 'mac') { $record.mac_ids = @(('a' * 64)) }
        $bytes = $utf.GetBytes(($record | ConvertTo-Json -Compress -Depth 4))
        $proof = $qa.SignData($bytes,[Security.Cryptography.HashAlgorithmName]::SHA256,[Security.Cryptography.RSASignaturePadding]::Pkcs1)
        $tests[$item] = @{payload = [Convert]::ToBase64String($bytes); signature = [Convert]::ToBase64String($proof)}
    }
} finally {
    $qa.Dispose()
    $algo.Dispose()
}
if (-not [Console]::IsOutputRedirected) { throw 'Run via the test harness only.' }
[Console]::Out.WriteLine(($tests | ConvertTo-Json -Compress -Depth 5))
