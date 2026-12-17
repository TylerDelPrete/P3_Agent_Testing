param(
    [ValidateSet('offline','check','smoke','guided','full')] [string]$Mode = 'offline',
    [ValidateSet('both','astra','fable')] [string]$Provider = 'both',
    [ValidateRange(1,16)] [int]$Workers = 1,
    [double]$LimitUSD = 5,
    [switch]$Preview
)
$ErrorActionPreference = 'Stop'
$temporary = $false
Push-Location $PSScriptRoot
try {
    $extra = @()
    if ($Preview) { $extra += '--preview' }
    if (-not $Preview -and $Mode -ne 'offline' -and -not $env:LLMPROXY_KEY) {
        $secret = Read-Host 'Paste proxy virtual key' -AsSecureString
        $temporary = $true
        $env:LLMPROXY_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
        $secret.Dispose()
    }
    python -B -u experiment.py --mode $Mode --provider $Provider --workers $Workers --limit-usd $LimitUSD @extra
    if ($LASTEXITCODE -ne 0) { throw 'Run stopped. Check the message above before resuming.' }
    Write-Host "Output: $PSScriptRoot\reruns\$Mode"
} finally {
    if ($temporary) { Remove-Item Env:LLMPROXY_KEY -ErrorAction SilentlyContinue }
    Pop-Location
}
