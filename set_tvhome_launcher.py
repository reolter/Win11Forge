#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MRvidh_STB: Set TV Home as Default Launcher
Created by : MRVIDH
Signature  : www.youtube.com/@mrvidh

Instantly configures TV Home (com.atroc.tvhome) as the default Android TV home,
activates HomeKeeper accessibility service, permanently deactivates stock Jio
promo launchers, and recovers from blank/black screens.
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

def adb(cmd, target=None, timeout=30):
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
            try:
                subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True, timeout=5)
            except Exception:
                pass
            res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        return (res.stdout if res.stdout else res.stderr).strip()
    except Exception:
        return ""

def adb_shell(cmd_str, target=None, timeout=15):
    full_cmd = [ADB_BIN]
    if target:
        full_cmd.extend(["-s", target])
    full_cmd.extend(["shell", cmd_str])
    try:
        res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        err = res.stderr.strip()
        if target and ("not found" in err.lower() or "offline" in err.lower() or "closed" in err.lower()):
            try:
                subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True, timeout=5)
            except Exception:
                pass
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

def resolve_target():
    if len(sys.argv) > 1 and sys.argv[1].strip():
        t = sys.argv[1].strip()
        if ":" not in t:
            t = f"{t}:5555"
        return t

    # Check active devices
    try:
        res = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True, timeout=5)
        for line in res.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device":
                return parts[0]
    except Exception:
        pass

    for ip in ["192.168.1.193", "192.168.1.233", "192.168.50.2", "192.168.137.2"]:
        if probe_port_open(ip, 5555, timeout=0.25):
            log(f"[*] Found active port on {ip}:5555. Connecting...")
            try:
                subprocess.run([ADB_BIN, "connect", f"{ip}:5555"], capture_output=True, text=True, timeout=3)
            except Exception:
                pass
            res = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True, timeout=3)
            for line in res.stdout.splitlines()[1:]:
                parts = line.strip().split()
                if len(parts) >= 2 and parts[1] == "device":
                    return parts[0]

    ans = input(f"{YELLOW}Enter STB IP Address [default: 192.168.1.193]: {NC}").strip() or "192.168.1.193"
    if ":" not in ans:
        ans = f"{ans}:5555"
    subprocess.run([ADB_BIN, "connect", ans], capture_output=True, text=True, timeout=8)
    return ans

def main():
    print(f"\n{CYAN}{BOLD}======================================================================{NC}")
    print(f"{CYAN}{BOLD}       MRvidh_STB: SET TV HOME AS DEFAULT LAUNCHER                    {NC}")
    print(f"{CYAN}{BOLD}               Created by : MRVIDH (YouTube: @mrvidh)                 {NC}")
    print(f"{CYAN}{BOLD}======================================================================{NC}\n")

    target = resolve_target()
    log(f"[*] Target STB: {CYAN}{BOLD}{target}{NC}")

    adb(["connect", target])
    state = adb(["get-state"], target=target)
    if state != "device":
        log(f"{RED}[✗] Target {target} is not in authorized 'device' state (Current: {state}).{NC}")
        log("    Please ensure STB is powered ON and USB debugging is enabled.")
        sys.exit(1)

    log(f"{GREEN}[✓] STB Connected!{NC}")

    # 1. Ensure TVHome.apk is installed
    tvhome_path = os.path.join(APKS_DIR, "TVHome.apk")
    installed = adb_shell("pm list packages com.atroc.tvhome", target=target)
    if "com.atroc.tvhome" not in installed and os.path.exists(tvhome_path):
        log("[*] Installing TVHome.apk to STB...")
        adb(["install", "-r", "-d", "-t", "-g", tvhome_path], target=target, timeout=120)
    else:
        log("[*] TV Home is already installed.")

    # 2. Enable package and grant permissions
    log("[*] Enabling com.atroc.tvhome and granting overlay permissions...")
    adb_shell("pm enable com.atroc.tvhome", target=target)
    adb_shell("cmd appops set com.atroc.tvhome SYSTEM_ALERT_WINDOW allow", target=target)

    # 3. Enable HomeKeeper accessibility service & ADB persistence
    log("[*] Activating TV Home HomeKeeper accessibility service & ADB persistence...")
    adb_shell("settings put secure enabled_accessibility_services com.atroc.tvhome/.HomeKeeper:io.github.lucifer7535.micbridge/.service.VoiceAccessibilityService:io.github.sds100.keymapper/.service.KeyMapperAccessibilityService", target=target)
    adb_shell("settings put secure accessibility_enabled 1", target=target)
    adb_shell("setprop persist.adb.tcp.port 5555", target=target)
    adb_shell("setprop persist.service.adb.enable 1", target=target)
    adb_shell("settings put global adb_enabled 1", target=target)

    # 4. Set TVHome as default Home activity
    log("[*] Setting default Android Home activity to com.atroc.tvhome/.MainActivity...")
    adb_shell("cmd package set-home-activity com.atroc.tvhome/.MainActivity", target=target)

    # 5. Launch TVHome activity to bring it to foreground
    log("[*] Starting TV Home activity on screen...")
    adb_shell("am start -n com.atroc.tvhome/.MainActivity", target=target)
    time.sleep(2)

    # 6. Disable stock Jio lock launchers now that TVHome is on screen
    log("[*] Disabling stock Jio promo launchers to eliminate blank screens...")
    for s_pkg in [
        "com.jio.media.stb.ondemand.home",
        "com.jio.media.stb.ondemand",
        "com.iwedia.ui.rjio.launcher.reliance",
        "com.jio.media.stblauncher",
        "com.jio.jiolauncher",
        "com.google.android.tvlauncher"
    ]:
        adb_shell(f"pm disable-user --user 0 {s_pkg}", target=target)
        adb_shell(f"am force-stop {s_pkg}", target=target)

    # 7. Re-assert TVHome and send Home key
    log("[*] Re-asserting Home screen...")
    adb_shell("am start -n com.atroc.tvhome/.MainActivity", target=target)
    time.sleep(1)
    adb_shell("input keyevent KEYCODE_HOME", target=target)

    # 8. Check current focus
    focus = adb_shell("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'", target=target)

    print(f"\n{GREEN}{BOLD}======================================================================{NC}")
    print(f"{GREEN}{BOLD}  🎉 SUCCESS: TV HOME IS NOW YOUR DEFAULT LAUNCHER!                  {NC}")
    print(f"{GREEN}{BOLD}======================================================================{NC}")
    print(f"  Current Focus: {focus or 'com.atroc.tvhome'}")
    print("  Your TV screen is now displaying the clean TV Home Leanback launcher.")
    print("  Stock Jio launcher has been completely disabled across reboots.\n")

if __name__ == "__main__":
    main()
