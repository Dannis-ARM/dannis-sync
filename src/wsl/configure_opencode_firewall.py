#!/usr/bin/env python3
"""Allow inbound WSL OpenCode server (TCP 4096) from LAN and EasyTier.

Creates two firewall rules: one for the physical LAN subnet (Public profile)
and one for the EasyTier virtual subnet (Any profile). Subnet detection runs
in a single PowerShell invocation, while existing rules are inspected in the
Windows Firewall registry. UAC is requested only when a rule is missing or out
of date, and a single elevation updates all pending rules.
"""

import ctypes
import ipaddress
import json
import subprocess
import sys
import tempfile
import winreg
from pathlib import Path

PORT = 4096
LAN_RULE_NAME = "OpenCode 4096 Public LAN"
EASYTIER_RULE_NAME = "OpenCode 4096 EasyTier"
FIREWALL_RULES_REG = (
    r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\FirewallRules"
)

DETECT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'

function Get-LanPayload {
    $routes = @(Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
        Where-Object { $_.NextHop -and $_.NextHop -ne '0.0.0.0' })
    $routeIndexes = @($routes | ForEach-Object { [int]$_.ifIndex })
    $adapters = @(Get-NetAdapter -ErrorAction Stop | Where-Object {
        $_.Status -eq 'Up' -and
        $_.HardwareInterface -and
        $routeIndexes -contains [int]$_.ifIndex
    } | Sort-Object ifIndex)
    if ($adapters.Count -eq 0) {
        Write-Error 'No active physical adapter with an IPv4 default gateway found'
        exit 1
    }
    $adapter = $adapters[0]
    $address = @(Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 `
        -ErrorAction Stop | Where-Object { $_.IPAddress -notlike '169.254.*' })[0]
    if (-not $address) {
        Write-Error "Adapter '$($adapter.Name)' has no usable IPv4 address"
        exit 1
    }
    [pscustomobject]@{
        Address = $address.IPAddress
        PrefixLength = [int]$address.PrefixLength
    }
}

function Get-EasyTierPayload {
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
    }
}

function Get-SubnetStrings {
    param($Payload)
    $bytes = ([System.Net.IPAddress]::Parse($Payload.Address)).GetAddressBytes()
    $prefix = [int]$Payload.PrefixLength
    $maskBytes = New-Object byte[] 4
    $remaining = $prefix
    for ($i = 0; $i -lt 4; $i++) {
        if ($remaining -ge 8) {
            $maskBytes[$i] = 255
            $remaining -= 8
        } elseif ($remaining -gt 0) {
            $maskBytes[$i] = [byte](256 - [math]::Pow(2, 8 - $remaining))
            $remaining = 0
        } else {
            $maskBytes[$i] = 0
        }
    }
    $networkBytes = New-Object byte[] 4
    for ($i = 0; $i -lt 4; $i++) {
        $networkBytes[$i] = [byte]($bytes[$i] -band $maskBytes[$i])
    }
    $network = [System.Net.IPAddress]::new([byte[]]$networkBytes).ToString()
    $mask = [System.Net.IPAddress]::new([byte[]]$maskBytes).ToString()
    [pscustomobject]@{
        Cidr = "$network/$prefix"
        Netmask = "$network/$mask"
    }
}

$lan = Get-SubnetStrings (Get-LanPayload)
$easytier = Get-SubnetStrings (Get-EasyTierPayload)
[pscustomobject]@{
    lan = [pscustomobject]@{
        cidr = $lan.Cidr
        netmask = $lan.Netmask
    }
    easytier = [pscustomobject]@{
        cidr = $easytier.Cidr
        netmask = $easytier.Netmask
    }
} | ConvertTo-Json -Depth 4 -Compress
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


def _run_detect_script() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "detect-opencode-subnets.ps1"
        script.write_text(DETECT_SCRIPT, encoding="utf-8")
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script)],
            capture_output=True, text=True, check=False,
        )
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()
                           or "firewall subnet detection failed")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"unexpected firewall detection output: {result.stdout.strip()}"
        ) from e
    if not isinstance(payload, dict):
        raise RuntimeError(f"unexpected firewall detection output: {result.stdout.strip()}")
    return payload


def _parse_subnet(payload: dict, key: str) -> ipaddress.IPv4Network:
    entry = payload.get(key)
    if not isinstance(entry, dict):
        raise RuntimeError(f"missing {key} subnet in detection output")
    try:
        subnet = ipaddress.IPv4Network(entry["cidr"], strict=False)
    except (KeyError, TypeError, ValueError) as e:
        raise RuntimeError(f"invalid {key} subnet: {entry}") from e
    return subnet


def _iter_firewall_rules() -> list[dict[str, str]]:
    rules = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, FIREWALL_RULES_REG) as key:
            index = 0
            while True:
                try:
                    _name, value, _typ = winreg.EnumValue(key, index)
                except OSError:
                    break
                index += 1
                if not isinstance(value, str):
                    continue
                fields = {}
                for part in value.split("|"):
                    if "=" in part:
                        field, field_value = part.split("=", 1)
                        fields[field] = field_value
                rules.append(fields)
    except OSError as e:
        raise RuntimeError(f"cannot read Windows Firewall rules: {e}") from e
    return rules


def rule_is_up_to_date(
    rule_name: str, subnet: ipaddress.IPv4Network, profile: str
) -> bool:
    matches = [rule for rule in _iter_firewall_rules()
               if rule.get("Name") == rule_name]
    if len(matches) != 1:
        return False
    fields = matches[0]
    if fields.get("Action") != "Allow":
        return False
    if fields.get("Active", "").upper() != "TRUE":
        return False
    if fields.get("Dir") != "In":
        return False
    if fields.get("Protocol") != "6":
        return False
    if fields.get("LPort") != str(PORT):
        return False
    if fields.get("Profile", "Any") != profile:
        return False
    for key in ("LA4", "LA6", "LocalAddress"):
        if fields.get(key) not in (None, "", "Any", "*"):
            return False
    remote_keys = [key for key in fields if key.startswith("RA")]
    if len(remote_keys) != 1:
        return False
    try:
        actual_subnet = ipaddress.IPv4Network(fields[remote_keys[0]], strict=False)
    except ValueError:
        return False
    return actual_subnet == subnet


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
        status = _run_detect_script()
        lan_subnet = _parse_subnet(status, "lan")
        easytier_subnet = _parse_subnet(status, "easytier")
        rules = [
            (LAN_RULE_NAME, lan_subnet, "Public"),
            (EASYTIER_RULE_NAME, easytier_subnet, "Any"),
        ]
        pending = [rule for rule in rules if not rule_is_up_to_date(*rule)]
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
