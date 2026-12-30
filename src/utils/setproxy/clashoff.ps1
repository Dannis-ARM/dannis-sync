# clashoff.ps1 - Turn off proxy (current process only)
$names = "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
         "http_proxy", "https_proxy", "all_proxy",
         "NO_PROXY", "no_proxy"
foreach ($name in $names) {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}

if ([string]::IsNullOrEmpty($env:HTTP_PROXY)) {
    Write-Host "Proxy Status: OFF"
} else {
    Write-Host "Proxy Status: ON -> $env:HTTP_PROXY"
}
