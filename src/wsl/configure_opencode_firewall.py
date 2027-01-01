#!/usr/bin/env python3
"""Allow inbound WSL OpenCode server (TCP 4096) from LAN and EasyTier.

Creates two firewall rules: one for the physical LAN subnet (Public profile)
and one for the EasyTier virtual subnet (Any profile). Existing rules are
checked without elevation first; UAC is requested only when a rule is missing
or out of date, and a single elevation updates all pending rules.
"""

import ctypes
import ipaddress
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PORT = 4096
LAN_RULE_NAME = "OpenCode 4096 Public LAN"
EASYTIER_RULE_NAME = "OpenCode 4096 EasyTier"

DETECT_LAN_SCRIPT = """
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

DETECT_EASYTIER_SCRIPT = """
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
} | ConvertTo-Json -Compress
"""


def _check_script(rule_name: str, subnet: ipaddress.IPv4Network, profile: str) -> str:
    return f"""$ErrorActionPreference = 'Stop'
$name = '{rule_name}'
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
        "$($rule.Profile)" -eq '{profile}' -and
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


def _update_script(rules: list[tuple[str, ipaddress.IPv4Network, str]]) -> str:
    entries = ",\n".join(
        "    @{{ Name = '{name}'; Profile = '{profile}'; Port = '{port}'; "
        "Remote = @('{subnet}', '{netmask}') }}".format(
            name=name,
            profile=profile,
            port=PORT,
            subnet=subnet,
            netmask=f"{subnet.network_address}/{subnet.netmask}",
        )
        for name, subnet, profile in rules
    )
    return f"""param([string]$StatusFile = "")

$ErrorActionPreference = 'Stop'
$rules = @(
{entries}
)
foreach ($item in $rules) {{
    $existing = @(Get-NetFirewallRule -DisplayName $item.Name -ErrorAction SilentlyContinue)
    foreach ($rule in $existing) {{
        Remove-NetFirewallRule -Name $rule.Name
    }}
    New-NetFirewallRule `
        -DisplayName $item.Name `
        -Profile $item.Profile `
        -Direction Inbound `
        -Action Allow `
        -Protocol TCP `
        -LocalPort $item.Port `
        -RemoteAddress ($item.Remote[0]) `
        -Enabled True | Out-Null
}}

if ($StatusFile) {{
    Set-Content -Path $StatusFile -Value 'configured' -Encoding ASCII
}} else {{
    Write-Output 'configured'
}}
"""


def is_admin() -> bool:
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _detect_subnet(script: str, label: str) -> ipaddress.IPv4Network:
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or f"{label} subnet detection failed")
    try:
        payload = json.loads(result.stdout)
        interface = ipaddress.ip_interface(
            f"{payload['Address']}/{payload['PrefixLength']}"
        )
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        raise RuntimeError(f"unexpected {label} detection output: {result.stdout.strip()}") from e
    if not isinstance(interface, ipaddress.IPv4Interface):
        raise RuntimeError(f"detected non-IPv4 {label} address: {interface}")
    return interface.network


def detect_lan_subnet() -> ipaddress.IPv4Network:
    return _detect_subnet(DETECT_LAN_SCRIPT, "LAN")


def detect_easytier_subnet() -> ipaddress.IPv4Network:
    return _detect_subnet(DETECT_EASYTIER_SCRIPT, "EasyTier")


def rule_is_up_to_date(
    rule_name: str, subnet: ipaddress.IPv4Network, profile: str
) -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "check-opencode-firewall.ps1"
        script.write_text(_check_script(rule_name, subnet, profile), encoding="utf-8")
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script)],
            capture_output=True, text=True, check=False,
        )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()
                           or "firewall rule check failed")
    return result.stdout.strip().lower() == "true"


def apply_firewall_rules(
    rules: list[tuple[str, ipaddress.IPv4Network, str]]
) -> None:
    script_text = _update_script(rules)
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "ensure-opencode-firewall.ps1"
        script.write_text(script_text, encoding="utf-8")
        status_file = Path(tmp) / "status.txt"
        arguments = (
            f'-NoProfile -ExecutionPolicy Bypass -File "{script}" '
            f'-StatusFile "{status_file}"'
        )
        if is_admin():
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(script), "-StatusFile", str(status_file)],
                capture_output=True, text=True, check=False,
            )
        else:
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
                               or "firewall rule update failed")
        if not status_file.is_file():
            raise RuntimeError("firewall script produced no status")
        if status_file.read_text(encoding="utf-8").strip() != "configured":
            raise RuntimeError("unexpected firewall update status")


def main() -> int:
    try:
        lan_subnet = detect_lan_subnet()
        easytier_subnet = detect_easytier_subnet()
        rules = [
            (LAN_RULE_NAME, lan_subnet, "Public"),
            (EASYTIER_RULE_NAME, easytier_subnet, "Any"),
        ]
        pending = [
            rule for rule in rules
            if not rule_is_up_to_date(rule[0], rule[1], rule[2])
        ]
        if pending:
            apply_firewall_rules(pending)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    for rule_name, subnet, profile in rules:
        if (rule_name, subnet, profile) in pending:
            print(f"Configured firewall rule '{rule_name}': "
                  f"TCP {PORT} from {subnet} ({profile})")
        else:
            print(f"Firewall rule '{rule_name}' already configured: "
                  f"TCP {PORT} from {subnet} ({profile})")
    status = "configured" if pending else "already-configured"
    print(f"BOOTSTRAP_STATUS={status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
