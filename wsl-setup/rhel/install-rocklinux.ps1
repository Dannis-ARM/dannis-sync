param(
    [string]$DistroName = "Rocky-9",
    [string]$InstallDir = "$env:LOCALAPPDATA\WSL\$DistroName",
    [string]$DownloadDir = "$env:LOCALAPPDATA\WSL",
    [string]$ImageUrl = "https://dl.rockylinux.org/pub/rocky/9/images/x86_64/Rocky-9-WSL-Base.latest.x86_64.wsl"
)

$ErrorActionPreference = "Stop"

function Get-WslDistroNames {
    $out = & wsl --list --quiet 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "wsl --list --quiet failed with exit code $LASTEXITCODE"
    }
    $text = ($out | Out-String) -replace "`0", ""
    return @($text -split "`r?`n" | ForEach-Object { $_.Trim().Trim([char]0xFEFF) } | Where-Object { $_ -ne "" })
}

function Get-WslVersionOf {
    param([string]$Name)
    $out = & wsl --list --verbose 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "wsl --list --verbose failed with exit code $LASTEXITCODE"
    }
    $text = ($out | Out-String) -replace "`0", ""
    foreach ($line in ($text -split "`r?`n")) {
        if ($line -match "^\*?\s*$([regex]::Escape($Name))\s+\S+\s+(\d+)\s*$") {
            return [int]$Matches[1]
        }
    }
    return $null
}

function Get-DistroOsRelease {
    param([string]$Name)
    $out = & wsl -d $Name -u root -- cat /etc/os-release 2>$null
    if ($LASTEXITCODE -ne 0) { return $null }
    return (($out | Out-String) -replace "`0", "")
}

function Assert-Rocky9 {
    param([string]$Name)
    $osRelease = Get-DistroOsRelease -Name $Name
    if (-not $osRelease) {
        throw "Could not read /etc/os-release from '$Name'"
    }
    $id = if ($osRelease -match '(?m)^ID="?([^"\r\n]+)"?') { $Matches[1] } else { "" }
    $ver = if ($osRelease -match '(?m)^VERSION_ID="?([^"\r\n]+)"?') { $Matches[1] } else { "" }
    if ($id -ne "rocky" -or -not $ver.StartsWith("9")) {
        throw "Distro '$Name' is not Rocky Linux 9 (ID=$id VERSION_ID=$ver)"
    }
    return $ver
}

function Get-ExpectedSha256 {
    param([string]$Url)
    $checksumUrl = (Split-Path -Parent $Url).TrimEnd('/') + "/CHECKSUM"
    $fileName = Split-Path -Leaf $Url
    try {
        $content = & curl.exe -fsSL --max-time 15 $checksumUrl 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $content) { return $null }
    } catch {
        return $null
    }
    foreach ($line in ($content -split "`r?`n")) {
        if ($line -match "^SHA256\s+\(([^)]+)\)\s*=\s*([0-9a-fA-F]{64})$" -and $Matches[1] -eq $fileName) {
            return $Matches[2].ToLowerInvariant()
        }
    }
    return $null
}

# Check existing distro before downloading anything
$existing = Get-WslDistroNames
if ($existing -contains $DistroName) {
    $version = Get-WslVersionOf -Name $DistroName
    if ($version -ne 2) {
        throw "Distro '$DistroName' exists but is not WSL 2 (version=$version)"
    }
    $rockyVersion = Assert-Rocky9 -Name $DistroName
    Write-Host "Distro '$DistroName' already exists (Rocky $rockyVersion, WSL 2)."
    exit 0
}

$imageName = Split-Path -Leaf $ImageUrl
$imagePath = Join-Path $DownloadDir $imageName

foreach ($dir in ($DownloadDir, $InstallDir)) {
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
}

if (-not (Test-Path -LiteralPath $imagePath)) {
    $partPath = "$imagePath.part"
    if (Test-Path -LiteralPath $partPath) { Remove-Item -LiteralPath $partPath -Force }

    Write-Host "Downloading $imageName..."
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        & curl.exe --fail --location --retry 3 --output $partPath $ImageUrl
        if ($LASTEXITCODE -ne 0) {
            if (Test-Path -LiteralPath $partPath) { Remove-Item -LiteralPath $partPath -Force }
            throw "Download failed with exit code $LASTEXITCODE"
        }
    } else {
        Invoke-WebRequest -Uri $ImageUrl -OutFile $partPath -UseBasicParsing
    }

    $expected = Get-ExpectedSha256 -Url $ImageUrl
    if ($expected) {
        $actual = (Get-FileHash -LiteralPath $partPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne $expected) {
            Remove-Item -LiteralPath $partPath -Force
            throw "Checksum mismatch for $imageName (expected $expected, got $actual)"
        }
        Write-Host "Checksum verified: $imageName"
    } else {
        Write-Warning "No CHECKSUM entry for $imageName; skipping verification"
    }

    Move-Item -LiteralPath $partPath -Destination $imagePath -Force
}

Write-Host "Importing $DistroName (WSL 2)..."
& wsl --import $DistroName $InstallDir $imagePath --version 2
if ($LASTEXITCODE -ne 0) {
    throw "Failed to import distro (exit code $LASTEXITCODE)"
}

try {
    $rockyVersion = Assert-Rocky9 -Name $DistroName
    $version = Get-WslVersionOf -Name $DistroName
    if ($version -ne 2) {
        throw "Imported distro is not WSL 2 (version=$version)"
    }
    Write-Host "Imported Rocky $rockyVersion as '$DistroName' (WSL 2)."
} catch {
    Write-Warning "Post-import verification failed: $($_.Exception.Message). .wsl image kept at $imagePath"
    throw
}

Remove-Item -LiteralPath $imagePath -Force
Write-Host "Removed cached image: $imagePath"
Write-Host "Next step: run .\rockylinux-init.py -d $DistroName"
& wsl --list --verbose
