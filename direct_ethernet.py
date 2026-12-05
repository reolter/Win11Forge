#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MRvidh_STB: Direct P2P Ethernet Lab Manager
Created by : MRVIDH
Signature  : www.youtube.com/@mrvidh

Automates adapter detection, UAC elevation, conflict de-allocation (VirtualBox/VMware),
IP static configuration (192.168.50.1 + Aliases), firewall rules, and cleanup.
"""

import os
import sys
import time
import json
import re
import subprocess
import ctypes

GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
RED = "\033[91m"
BOLD = "\033[1m"
NC = "\033[0m"

if os.name == "nt":
    os.system("color")

_disabled_adapters = []

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False

def elevate_admin():
    if is_admin():
        return True
    print(f"\n{YELLOW}{BOLD}[!] Administrator privileges are REQUIRED for Direct P2P Ethernet mode.{NC}")
    print("    Windows requires admin access to configure static IP 192.168.50.1 and firewall rules.")
    print(f"{CYAN}[*] Requesting Administrator Privileges (UAC Prompt)...{NC}\n")
    try:
        params = " ".join([f'"{a}"' for a in sys.argv])
        res = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
        if res > 32:
            sys.exit(0)
    except Exception as e:
        print(f"{RED}[✗] Failed to elevate: {e}{NC}")
    return False

def run_ps(cmd, timeout=15):
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=timeout
        )
        return res.stdout.strip()
    except Exception:
        return ""

def get_all_adapters():
    ps = "Get-NetAdapter | Select-Object Name, InterfaceDescription, Status, ifIndex, PhysicalMediaType, MediaType | ConvertTo-Json"
    out = run_ps(ps)
    if not out:
        return []
    try:
        data = json.loads(out)
        if isinstance(data, dict):
            return [data]
        return data
    except Exception:
        return []

def detect_physical_ethernet():
    adapters = get_all_adapters()
    virtual_re = re.compile(r"virtual|hyper-v|loopback|tap|vpn|host-only|bluetooth|wi-fi|wireless|direct|tunnel|tailscale", re.I)
    
    physical = []
    for a in adapters:
        name = a.get("Name", "")
        desc = a.get("InterfaceDescription", "")
        status = a.get("Status", "")
        
        if virtual_re.search(desc) or virtual_re.search(name):
            continue
        if status == "Disabled":
            continue
        physical.append(a)

    if not physical:
        return None

    # Priority 1: Status == 'Up' (Cable physically plugged into PC and STB)
    for p in physical:
        if p.get("Status") == "Up":
            return p

    # Priority 2: USB Ethernet / Dongle
    for p in physical:
        desc = p.get("InterfaceDescription", "")
        if re.search(r"USB|AX88|RTL815|ASIX|Dongle", desc, re.I):
            return p

    return physical[0]

def resolve_ip_conflicts(target_if_index):
    """Detects and disables any virtual adapter squatting on 192.168.50.x (e.g. VirtualBox)."""
    global _disabled_adapters
    ps = "Get-NetIPAddress -AddressFamily IPv4 | Select-Object InterfaceAlias, InterfaceIndex, IPAddress | ConvertTo-Json"
    out = run_ps(ps)
    if not out:
        return

    try:
        items = json.loads(out)
        if isinstance(items, dict):
            items = [items]
    except Exception:
        return

    for item in items:
        idx = item.get("InterfaceIndex")
        ip = item.get("IPAddress", "")
        alias = item.get("InterfaceAlias", "")

        if ip.startswith("192.168.50.") and idx != target_if_index:
            print(f"  {YELLOW}[!]{NC} IP Conflict Detected: Virtual Adapter '{alias}' (Index {idx}) holds {ip}!")
            print(f"      Temporarily disabling '{alias}' so 192.168.50.2 routes to the physical STB...")
            run_ps(f"Disable-NetAdapter -Name '{alias}' -Confirm:$false")
            _disabled_adapters.append(alias)
            time.sleep(1)

def setup_p2p_ethernet():
    """Configures the physical Ethernet adapter with 192.168.50.1 + Aliases and firewall."""
    if not is_admin():
        elevate_admin()
        return None

    print(f"\n{CYAN}{BOLD}[1/4] Detecting Physical Ethernet Adapter...{NC}")
    adapter = detect_physical_ethernet()
    if not adapter:
        print(f"  {RED}[✗] ERROR: No physical Ethernet adapter detected!{NC}")
        print("      Please connect your Ethernet cable / USB-to-Ethernet adapter and re-try.")
        return None

    name = adapter.get("Name", "Ethernet")
    desc = adapter.get("InterfaceDescription", "")
    idx = adapter.get("ifIndex")
    status = adapter.get("Status")

    print(f"  {GREEN}[✓]{NC} Selected Adapter: {BOLD}{name}{NC} ({desc}) [Index: {idx}]")
    if status != "Up":
        print(f"  {YELLOW}[!] Notice: Ethernet cable shows '{status}'. Please ensure RJ45 cable is plugged into STB!{NC}")

    # Check and eliminate conflicts
    print(f"\n{CYAN}{BOLD}[2/4] Checking Subnet & De-conflicting Virtual Adapters...{NC}")
    resolve_ip_conflicts(idx)

    # Stop port hoggers
    print(f"\n{CYAN}{BOLD}[3/4] Freeing Ports & Preparing Windows Services...{NC}")
    run_ps("Stop-Service -Name 'SharedAccess' -Force -ErrorAction SilentlyContinue")
    run_ps("Stop-Service -Name 'w32time' -Force -ErrorAction SilentlyContinue")
    run_ps("& netsh interface portproxy reset | Out-Null")

    # Configure Static IP and Aliases
    print(f"\n{CYAN}{BOLD}[4/4] Assigning 192.168.50.1 & TR-069 Spoof Aliases...{NC}")
    ps_config = f"""
    Set-NetIPInterface -InterfaceIndex {idx} -AddressFamily IPv4 -Forwarding Disabled -ErrorAction SilentlyContinue
    Set-NetIPInterface -InterfaceIndex {idx} -AddressFamily IPv6 -Forwarding Disabled -ErrorAction SilentlyContinue
    Get-NetRoute -InterfaceIndex {idx} -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue
    Get-NetIPAddress -InterfaceIndex {idx} -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {{ $_.IPAddress -ne '127.0.0.1' }} | Remove-NetIPAddress -Confirm:$false -ErrorAction SilentlyContinue
    Set-NetIPInterface -InterfaceIndex {idx} -AddressFamily IPv4 -Dhcp Disabled -ErrorAction SilentlyContinue

    New-NetIPAddress -InterfaceIndex {idx} -IPAddress '192.168.50.1' -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null
    New-NetIPAddress -InterfaceIndex {idx} -IPAddress '8.8.8.8' -PrefixLength 32 -ErrorAction SilentlyContinue | Out-Null
    New-NetIPAddress -InterfaceIndex {idx} -IPAddress '142.250.190.46' -PrefixLength 32 -ErrorAction SilentlyContinue | Out-Null
    New-NetIPAddress -InterfaceIndex {idx} -IPAddress '49.44.112.10' -PrefixLength 32 -ErrorAction SilentlyContinue | Out-Null
    """
    run_ps(ps_config)
    time.sleep(2)

    # Firewall rules
    ps_fw = """
    Get-NetFirewallRule -DisplayName 'MRvidh_P2P*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName 'MRvidh_P2P_Allow_UDP' -Group 'MRvidh_Lab' -Direction Inbound -Action Allow -Protocol UDP -LocalPort 53,67,123 -Profile Any | Out-Null
    New-NetFirewallRule -DisplayName 'MRvidh_P2P_Allow_TCP' -Group 'MRvidh_Lab' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 53,80,7443,7547,8080,8443,9443,5555 -Profile Any | Out-Null
    """
    run_ps(ps_fw)

    print(f"  {GREEN}[✓] Adapter '{name}' configured: 192.168.50.1/24 + (8.8.8.8, 142.250.190.46, 49.44.112.10){NC}")
    print(f"  {GREEN}[✓] Firewall configured for UDP (53, 67, 123) and TCP (80, 8443, 9443, 5555).{NC}")
    return name

def restore_ethernet_dhcp(adapter_name=None):
    """Restores physical adapter to DHCP and re-enables any disabled virtual adapters."""
    global _disabled_adapters
    if not adapter_name:
        adapter = detect_physical_ethernet()
        adapter_name = adapter.get("Name", "Ethernet") if adapter else "Ethernet"

    print(f"\n{CYAN}[*] Restoring '{adapter_name}' to Router DHCP...{NC}")
    run_ps(f"Set-NetIPInterface -InterfaceAlias '{adapter_name}' -AddressFamily IPv4 -Dhcp Enabled -ErrorAction SilentlyContinue")
    run_ps(f"& netsh.exe interface ipv4 set address '{adapter_name}' dhcp | Out-Null")
    run_ps(f"& netsh.exe interface ipv4 set dns '{adapter_name}' dhcp | Out-Null")
    run_ps("& netsh.exe interface portproxy reset | Out-Null")

    # Re-enable disabled virtual adapters
    for dis in _disabled_adapters:
        print(f"  Re-enabling virtual adapter '{dis}'...")
        run_ps(f"Enable-NetAdapter -Name '{dis}' -Confirm:$false -ErrorAction SilentlyContinue")
    _disabled_adapters.clear()

    # Clean up firewall rules
    run_ps("Get-NetFirewallRule -DisplayName 'MRvidh_P2P*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule")
    print(f"  {GREEN}[✓] Ethernet network adapter successfully restored to Router mode!{NC}")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--restore":
        restore_ethernet_dhcp()
    else:
        setup_p2p_ethernet()
