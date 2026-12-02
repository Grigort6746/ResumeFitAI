param([string]$Address = '', [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not $Address) {
    $adapter = [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object { $_.Name -like '*Radmin*' } | Select-Object -First 1
    if ($adapter) {
        $Address = ($adapter.GetIPProperties().UnicastAddresses | Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' } | Select-Object -First 1).Address.IPAddressToString
    }
}
if (-not $Address) { throw 'Radmin VPN address not found. Run: .\start-radmin.ps1 -Address YOUR_RADMIN_IP' }
& .\.venv\Scripts\python.exe scripts/share.py --ip $Address --port $Port
exit $LASTEXITCODE
