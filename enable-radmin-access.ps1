param([string]$Address = '', [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
if (-not $Address) {
    $adapter = [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object { $_.Name -like '*Radmin*' } | Select-Object -First 1
    if ($adapter) {
        $Address = ($adapter.GetIPProperties().UnicastAddresses | Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' } | Select-Object -First 1).Address.IPAddressToString
    }
}
if (-not $Address) { throw 'Radmin VPN address not found. Supply -Address YOUR_RADMIN_IP' }
$ruleName = "ResumeFitAI-Radmin-$Port"
if (Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue) { Write-Host 'Firewall rule already exists'; exit 0 }
New-NetFirewallRule -Name $ruleName -DisplayName "ResumeFit AI Radmin test ($Port)" -Direction Inbound -Action Allow -Protocol TCP -LocalAddress $Address -LocalPort $Port -RemoteAddress '26.0.0.0/8' -InterfaceAlias 'Radmin VPN' -Profile Any -Program (Join-Path $PSScriptRoot '.venv\Scripts\python.exe') -ErrorAction Stop | Out-Null
Write-Host 'Radmin test access enabled. To remove: Remove-NetFirewallRule -Name' $ruleName
