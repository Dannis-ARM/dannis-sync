#!/usr/bin/env python3
"""Allow inbound OpenCode server (TCP 4096) only from the current LAN subnet.

The LAN subnet is detected at runtime from the active physical adapter that has
an IPv4 default gateway. Windows Defender Firewall requires elevation to modify
rules: when bootstrap runs unelevated this script re-launches the PowerShell
rule update with a UAC prompt and forwards its status. Idempotent: an existing
matching rule is kept.
"""

import ctypes
import ipaddress
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RULE_NAME = "OpenCode 4096 Public LAN"
PORT = 4096

DETECT_SCRIPT = """
$ErrorActionPreference = 'Stop'
$connections = @(Get-NetIPConfiguration | Where-Object {
    $_.NetAdapter.Status -eq 'Up' -and
    $_.NetAdapter.HardwareInterface -and
    @($_.IPv4DefaultGateway | Where-Object { $_.NextHop }).Count -gt 0
} | Sort-Object { $_.NetAdapter.ifIndex })
if ($connections.Count -eq 0) {
    Write-Error 'No active physical adapter with an IPv4 default gateway found'
    exit 1
}
$connection = $connections[0]
$address = @($connection.IPv4Address | Where-Object {
    $_.IPAddress -notlike '169.254.*'
})[0]
if (-not $address) {
    Write-Error "Adapter '$($connection.InterfaceAlias)' has no usable IPv4 address"
    exit 1
}
[pscustomobject]@{
    Address = $address.IPAddress
    PrefixLength = [int]$address.PrefixLength
} | ConvertTo-Json -Compress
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
        "$($rule.Profile)" -eq 'Public' -and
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
        -Profile Public `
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


def detect_lan_subnet() -> ipaddress.IPv4Network:
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", DETECT_SCRIPT],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or "LAN subnet detection failed")
    try:
        payload = json.loads(result.stdout)
        interface = ipaddress.ip_interface(
            f"{payload['Address']}/{payload['PrefixLength']}"
        )
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        raise RuntimeError(f"unexpected LAN detection output: {result.stdout.strip()}") from e
    if not isinstance(interface, ipaddress.IPv4Interface):
        raise RuntimeError(f"detected non-IPv4 LAN address: {interface}")
    return interface.network


def ensure_firewall_rule(subnet: ipaddress.IPv4Network) -> str:
    script_text = _ps_script(subnet)
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "ensure-opencode-firewall.ps1"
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
        subnet = detect_lan_subnet()
        status = ensure_firewall_rule(subnet)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if status not in ("configured", "already-configured"):
        print(f"error: unexpected firewall status: {status}", file=sys.stderr)
        return 1
    if status == "configured":
        print(f"Configured firewall rule '{RULE_NAME}': TCP {PORT} from {subnet} (Public)")
    else:
        print(f"Firewall rule '{RULE_NAME}' already configured: TCP {PORT} from {subnet} (Public)")
    print(f"BOOTSTRAP_STATUS={status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
