#!/usr/bin/env python3
"""Allow inbound Windows OpenCode server (TCP 4097) only from the EasyTier subnet.

The EasyTier subnet is detected at runtime from the active ``et_*`` adapter.
Windows Defender Firewall requires elevation to modify rules: when bootstrap
runs unelevated this script re-launches the PowerShell rule update with a UAC
prompt and forwards its status. Idempotent: an existing matching rule is kept.
"""

import ctypes
import ipaddress
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RULE_NAME = "OpenCode 4097 EasyTier"
PORT = 4097

DETECT_SCRIPT = """
$ErrorActionPreference = 'Stop'
$adapters = @(Get-NetAdapter | Where-Object {
    $_.Status -eq 'Up' -and
    ($_.Name -match '^et_' -or $_.InterfaceDescription -match '^et_')
} | Sort-Object ifIndex)
if ($adapters.Count -eq 0) {
    Write-Error 'No active EasyTier adapter (et_*) found'
    exit 1
}
$adapter = $adapters[0]
$address = @(Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 `
    -ErrorAction Stop | Where-Object { $_.IPAddress -notlike '169.254.*' })[0]
if (-not $address) {
    Write-Error "EasyTier adapter '$($adapter.Name)' has no usable IPv4 address"
    exit 1
}
[pscustomobject]@{
    Address = $address.IPAddress
    PrefixLength = [int]$address.PrefixLength
    Adapter = $adapter.Name
} | ConvertTo-Json -Compress
"""


def _check_script(subnet: ipaddress.IPv4Network) -> str:
    return f"""$ErrorActionPreference = 'Stop'
$name = '{RULE_NAME}'
$port = '{PORT}'
$remoteAddresses = @('{subnet}', '{subnet.network_address}/{subnet.netmask}')

$existing = @(Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue)
$upToDate = $false
if ($existing.Count -eq 1) {{
    $rule = $existing[0]
    $portFilter = Get-NetFirewallPortFilter -AssociatedNetFirewallRule $rule
    $addressFilter = Get-NetFirewallAddressFilter -AssociatedNetFirewallRule $rule
    $remote = @($addressFilter.RemoteAddress)
    $upToDate = (
        "$($rule.Enabled)" -eq 'True' -and
        "$($rule.Direction)" -eq 'Inbound' -and
        "$($rule.Action)" -eq 'Allow' -and
        "$($rule.Profile)" -eq 'Any' -and
        "$($portFilter.Protocol)" -eq 'TCP' -and
        @($portFilter.LocalPort).Count -eq 1 -and
        @($portFilter.LocalPort)[0] -eq $port -and
        @($addressFilter.LocalAddress).Count -eq 1 -and
        @($addressFilter.LocalAddress)[0] -eq 'Any' -and
        $remote.Count -eq 1 -and
        $remoteAddresses -contains $remote[0]
    )
}}
Write-Output $upToDate
"""


def _ps_script(subnet: ipaddress.IPv4Network) -> str:
    return f"""param([string]$StatusFile = "")

$ErrorActionPreference = 'Stop'
$name = '{RULE_NAME}'
$port = '{PORT}'
$remoteAddresses = @('{subnet}', '{subnet.network_address}/{subnet.netmask}')

$existing = @(Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue)

$upToDate = $false
if ($existing.Count -eq 1) {{
    $rule = $existing[0]
    $portFilter = Get-NetFirewallPortFilter -AssociatedNetFirewallRule $rule
    $addressFilter = Get-NetFirewallAddressFilter -AssociatedNetFirewallRule $rule
    $remote = @($addressFilter.RemoteAddress)
    $upToDate = (
        "$($rule.Enabled)" -eq 'True' -and
        "$($rule.Direction)" -eq 'Inbound' -and
        "$($rule.Action)" -eq 'Allow' -and
        "$($rule.Profile)" -eq 'Any' -and
        "$($portFilter.Protocol)" -eq 'TCP' -and
        @($portFilter.LocalPort).Count -eq 1 -and
        @($portFilter.LocalPort)[0] -eq $port -and
        @($addressFilter.LocalAddress).Count -eq 1 -and
        @($addressFilter.LocalAddress)[0] -eq 'Any' -and
        $remote.Count -eq 1 -and
        $remoteAddresses -contains $remote[0]
    )
}}

if ($upToDate) {{
    $status = 'already-configured'
}} else {{
    foreach ($rule in $existing) {{
        Remove-NetFirewallRule -Name $rule.Name
    }}
    New-NetFirewallRule `
        -DisplayName $name `
        -Profile Any `
        -Direction Inbound `
        -Action Allow `
        -Protocol TCP `
        -LocalPort $port `
        -RemoteAddress ($remoteAddresses[0]) `
        -Enabled True | Out-Null
    $status = 'configured'
}}

if ($StatusFile) {{
    Set-Content -Path $StatusFile -Value $status -Encoding ASCII
}} else {{
    Write-Output $status
}}
"""


def is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def detect_easytier_subnet() -> ipaddress.IPv4Network:
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", DETECT_SCRIPT],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or "EasyTier subnet detection failed")
    try:
        payload = json.loads(result.stdout)
        interface = ipaddress.ip_interface(
            f"{payload['Address']}/{payload['PrefixLength']}"
        )
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        raise RuntimeError(f"unexpected EasyTier detection output: {result.stdout.strip()}") from e
    if not isinstance(interface, ipaddress.IPv4Interface):
        raise RuntimeError(f"detected non-IPv4 EasyTier address: {interface}")
    return interface.network


def rule_is_up_to_date(subnet: ipaddress.IPv4Network) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "check-opencode-easytier-firewall.ps1"
        script.write_text(_check_script(subnet), encoding="utf-8")
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script)],
            capture_output=True, text=True, check=False,
        )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()
                           or "firewall rule check failed")
    return result.stdout.strip().lower() == "true"


def ensure_firewall_rule(subnet: ipaddress.IPv4Network) -> str:
    if rule_is_up_to_date(subnet):
        return "already-configured"
    script_text = _ps_script(subnet)
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "ensure-opencode-easytier-firewall.ps1"
        script.write_text(script_text, encoding="utf-8")
        if is_admin():
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(script)],
                capture_output=True, text=True, check=False,
            )
            if result.returncode != 0:
                raise RuntimeError((result.stderr or result.stdout).strip()
                                   or "firewall rule update failed")
            return result.stdout.strip()

        status_file = Path(tmp) / "status.txt"
        arguments = (
            f'-NoProfile -ExecutionPolicy Bypass -File "{script}" '
            f'-StatusFile "{status_file}"'
        )
        command = (
            f"$p = Start-Process powershell.exe -Verb RunAs -Wait -PassThru "
            f"-ArgumentList {_ps_quote(arguments)}; exit $p.ExitCode"
        )
        print("Requesting administrator privileges to update Windows Firewall "
              "(click Yes on the UAC prompt)...")
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-Command", command],
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise RuntimeError((result.stderr or result.stdout).strip()
                               or "elevated firewall rule update failed")
        if not status_file.is_file():
            raise RuntimeError("elevated firewall script produced no status")
        return status_file.read_text(encoding="utf-8").strip()


def main() -> int:
    try:
        subnet = detect_easytier_subnet()
        status = ensure_firewall_rule(subnet)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if status not in ("configured", "already-configured"):
        print(f"error: unexpected firewall status: {status}", file=sys.stderr)
        return 1
    if status == "configured":
        print(f"Configured firewall rule '{RULE_NAME}': TCP {PORT} from {subnet} (Any)")
    else:
        print(f"Firewall rule '{RULE_NAME}' already configured: TCP {PORT} from {subnet} (Any)")
    print(f"BOOTSTRAP_STATUS={status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
