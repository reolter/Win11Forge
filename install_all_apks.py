#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MRvidh_STB All-in-One: Universal APK Batch Installer
Created by : MRVIDH (www.youtube.com/@mrvidh)

Dynamically scans the 'apks/' directory and installs ALL APK files
to the connected Jio STB with automatic reconnection resilience and
full permission provisioning (Package Installer, Aurora Store, Aptoide TV,
KeyMapper, MicBridge, Projectivy).
"""

import os
import sys
import time
import subprocess
import shlex

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BIN_DIR  = os.path.join(BASE_DIR, "bin")
APKS_DIR = os.path.join(BASE_DIR, "apks")

ADB_BIN = os.path.join(BIN_DIR, "adb.exe") if os.name == "nt" else os.path.join(BIN_DIR, "adb")
if not os.path.exists(ADB_BIN):
    ADB_BIN = "adb"

GREEN = "\033[92m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
RED = "\033[91m"
BOLD = "\033[1m"
NC = "\033[0m"

if os.name == "nt":
    os.system("color")

def log(msg):
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)

def adb(cmd, target=None, timeout=None):
    if timeout is None:
        cmd_str = " ".join(cmd) if isinstance(cmd, list) else str(cmd)
        timeout = 180 if "install" in cmd_str.lower() else 15
    full_cmd = [ADB_BIN]
    if target:
        full_cmd.extend(["-s", target])
    if isinstance(cmd, list):
        full_cmd.extend(cmd)
    else:
        try:
            full_cmd.extend(shlex.split(cmd))
        except Exception:
            full_cmd.extend(cmd.split())
    try:
        res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        combined = (res.stdout + " " + res.stderr).strip()
        if target and ("not found" in combined.lower() or "offline" in combined.lower() or "closed" in combined.lower()):
            log(f"[*] Reconnecting ADB to {target}...")
            try:
                subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True, timeout=5)
            except Exception:
                pass
            res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        return (res.stdout if res.stdout else res.stderr).strip()
    except subprocess.TimeoutExpired:
        if target:
            try:
                subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True, timeout=5)
            except Exception:
                pass
        return "TIMEOUT"
    except Exception as e:
        return str(e)

def adb_shell(cmd_str, target=None, timeout=15):
    full_cmd = [ADB_BIN]
    if target:
        full_cmd.extend(["-s", target])
    full_cmd.extend(["shell", cmd_str])
    try:
        res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        err = res.stderr.strip()
        if target and ("not found" in err.lower() or "offline" in err.lower() or "closed" in err.lower()):
            subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True, timeout=10)
            res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        return res.stdout.strip()
    except Exception:
        return ""

def probe_port_open(host, port=5555, timeout=0.25):
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        res = s.connect_ex((host, int(port)))
        s.close()
        return res == 0
    except Exception:
        return False

def get_connected_devices():
    devices = []
    try:
        res = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True, timeout=5)
        for line in res.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device":
                devices.append(parts[0])
    except Exception:
        pass
    return devices

def resolve_target():
    if len(sys.argv) > 1 and sys.argv[1].strip():
        t = sys.argv[1].strip()
        if ":" not in t:
            t = f"{t}:5555"
        return t

    # Check active devices
    devs = get_connected_devices()
    if devs:
        return devs[0]

    # Try common STB IPs
    probe_ips = ["192.168.1.193", "192.168.1.233", "192.168.50.2", "192.168.137.2"]
    for ip in probe_ips:
        if probe_port_open(ip, 5555, timeout=0.25):
            log(f"[*] Found active port on {ip}:5555. Connecting...")
            subprocess.run([ADB_BIN, "connect", f"{ip}:5555"], capture_output=True, text=True, timeout=5)
            time.sleep(0.5)
            devs = get_connected_devices()
            if devs:
                return devs[0]

    # Prompt if nothing connected
    ans = input(f"{YELLOW}Enter STB IP Address [default: 192.168.1.193]: {NC}").strip() or "192.168.1.193"
    if ":" not in ans:
        ans = f"{ans}:5555"
    subprocess.run([ADB_BIN, "connect", ans], capture_output=True, text=True, timeout=10)
    return ans

def main():
    print(f"{CYAN}{BOLD}======================================================================{NC}")
    print(f"{CYAN}{BOLD}       MRvidh_STB UNIVERSAL APK BATCH INSTALLER                       {NC}")
    print(f"{CYAN}{BOLD}               Created by : MRVIDH                                    {NC}")
    print(f"{CYAN}{BOLD}       YouTube : www.youtube.com/@mrvidh                             {NC}")
    print(f"{CYAN}{BOLD}======================================================================{NC}\n")

    target = resolve_target()
    log(f"[*] Connecting to Target STB: {CYAN}{BOLD}{target}{NC}...")
    adb(["connect", target])
    time.sleep(1)

    # Verify device state
    state = adb(["get-state"], target=target)
    if state != "device":
        log(f"{RED}[✗] Target {target} is not in authorized 'device' state (Current: {state}).{NC}")
        log("    Please ensure STB is powered ON and USB debugging is enabled.")
        sys.exit(1)

    # Query device info
    model = adb_shell("getprop ro.product.model", target=target)
    build = adb_shell("getprop ro.build.display.id", target=target)
    log(f"{GREEN}[✓] STB Connected! Model: {model} | Build: {build}{NC}\n")

    if not os.path.exists(APKS_DIR):
        log(f"{RED}[✗] Directory not found: {APKS_DIR}{NC}")
        sys.exit(1)

    # 1. Restore native package installer service
    log("[*] Restoring com.android.packageinstaller framework...")
    adb_shell("cmd package install-existing com.android.packageinstaller", target=target)
    adb_shell("pm enable com.android.packageinstaller", target=target)

    # 2. Gather all APKs
    all_apks = sorted([f for f in os.listdir(APKS_DIR) if f.lower().endswith(".apk")])
    if not all_apks:
        log(f"{YELLOW}[!] No .apk files found in {APKS_DIR}.{NC}")
        sys.exit(0)

    # Prioritize PackageInstaller.apk first if present
    if "PackageInstaller.apk" in all_apks:
        all_apks.remove("PackageInstaller.apk")
        all_apks.insert(0, "PackageInstaller.apk")

    log(f"[*] Found {len(all_apks)} APK files in 'apks/' directory:")
    for i, a in enumerate(all_apks, 1):
        sz = os.path.getsize(os.path.join(APKS_DIR, a)) // 1024
        print(f"    {i:2d}. {a:<32} ({sz:5d} KB)")

    print(f"\n{CYAN}[*] Starting batch installation...{NC}\n")

    success_list = []
    fail_list = []

    for idx, apk_name in enumerate(all_apks, 1):
        apk_path = os.path.join(APKS_DIR, apk_name)
        sz_kb = os.path.getsize(apk_path) // 1024
        log(f"[{idx}/{len(all_apks)}] Installing {apk_name} ({sz_kb} KB)...")

        # install with replace (-r), downgrade (-d), test-allowed (-t), grant runtime permissions (-g)
        res = adb(["install", "-r", "-d", "-t", "-g", apk_path], target=target, timeout=180)
        if "success" in res.lower():
            log(f"    {GREEN}[✓] Success: {apk_name}{NC}")
            success_list.append(apk_name)
        else:
            log(f"    {YELLOW}[i] Result: {res.strip()}{NC}")
            # Check if package is actually present
            fail_list.append((apk_name, res.strip()))

    # 3. Post-install permissions and configurations
    log("\n[*] Provisioning Permissions & Android TV Capabilities...")

    # Package installer permissions for app stores
    store_pkgs = [
        "io.github.vvb2060.packageinstaller",
        "com.aurora.store",
        "cm.aptoidetv.pt",
        "com.aefyr.sai",
        "com.github.bndeff.openshelf",
        "com.spocky.projengmenu",
        "com.android.packageinstaller"
    ]
    for spkg in store_pkgs:
        adb_shell(f"cmd appops set {spkg} REQUEST_INSTALL_PACKAGES allow", target=target)

    # Secure settings & overlay permissions
    for p_pkg in ["com.atroc.tvhome", "com.spocky.projengmenu", "io.github.sds100.keymapper", "com.klevico.monet"]:
        adb_shell(f"pm grant {p_pkg} android.permission.WRITE_SECURE_SETTINGS", target=target)
        adb_shell(f"cmd appops set {p_pkg} SYSTEM_ALERT_WINDOW allow", target=target)

    # Preserve and merge all essential accessibility services safely
    services_to_enable = [
        "com.atroc.tvhome/.HomeKeeper",
        "io.github.lucifer7535.micbridge/.service.VoiceAccessibilityService",
        "io.github.sds100.keymapper/.service.KeyMapperAccessibilityService",
        "com.spocky.projengmenu/.services.ProjectivyAccessibilityService"
    ]
    cur_acc = adb_shell("settings get secure enabled_accessibility_services", target=target).strip()
    acc_set = set(s for s in cur_acc.split(":") if s and s != "null")
    for s in services_to_enable:
        acc_set.add(s)
    adb_shell(f"settings put secure enabled_accessibility_services {':'.join(sorted(acc_set))}", target=target)
    adb_shell("settings put secure accessibility_enabled 1", target=target)

    # 4. Summary & Verification
    print(f"\n{GREEN}{BOLD}======================================================================{NC}")
    print(f"{GREEN}{BOLD}  🎉 BATCH INSTALLATION COMPLETE!                                     {NC}")
    print(f"{GREEN}{BOLD}======================================================================{NC}")
    print(f"  Total APKs:       {len(all_apks)}")
    print(f"  Successfully set: {GREEN}{len(success_list)}{NC}")
    if fail_list:
        print(f"  Failed / Notice:  {YELLOW}{len(fail_list)}{NC}")
        for fn, err in fail_list:
            print(f"    - {fn}: {err}")
    print(f"{GREEN}{BOLD}======================================================================{NC}\n")

    # List 3rd party installed packages on STB
    installed_3rd = adb_shell("pm list packages -3", target=target)
    print(f"[*] Verified 3rd-Party Packages on STB:")
    for line in installed_3rd.splitlines():
        if line.startswith("package:"):
            print(f"    - {line.replace('package:', '').strip()}")
    print()

if __name__ == "__main__":
    main()
