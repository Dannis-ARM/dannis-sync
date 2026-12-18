# Proxy is injected by bootstrap/proxy.py via environment variables

# Check if scoop is already installed
if (-not (Get-Command scoop -ErrorAction SilentlyContinue)) {
    Write-Host "Scoop not found, starting installation..."
    irm get.scoop.sh -Proxy $env:HTTPS_PROXY | iex
    Write-Host "Scoop installed successfully!"
} else {
    Write-Host "Scoop is already installed, skipping installation."
}