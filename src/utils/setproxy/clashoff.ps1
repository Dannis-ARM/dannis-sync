# clashoff.ps1 - Turn off proxy
$env:HTTP_PROXY = ""
$env:HTTPS_PROXY = ""
$env:ALL_PROXY = ""
$env:http_proxy = ""
$env:https_proxy = ""
$env:all_proxy = ""
$env:NO_PROXY = ""
$env:no_proxy = ""

# Clear at Process environment level
[Environment]::SetEnvironmentVariable("HTTP_PROXY", $null, "Process")
[Environment]::SetEnvironmentVariable("HTTPS_PROXY", $null, "Process")
[Environment]::SetEnvironmentVariable("ALL_PROXY", $null, "Process")
[Environment]::SetEnvironmentVariable("http_proxy", $null, "Process")
[Environment]::SetEnvironmentVariable("https_proxy", $null, "Process")
[Environment]::SetEnvironmentVariable("all_proxy", $null, "Process")
[Environment]::SetEnvironmentVariable("NO_PROXY", $null, "Process")
[Environment]::SetEnvironmentVariable("no_proxy", $null, "Process")

if ([string]::IsNullOrEmpty($env:HTTP_PROXY)) {
    Write-Host "Proxy Status: OFF"
} else {
    Write-Host "Proxy Status: ON -> $env:HTTP_PROXY"
}
