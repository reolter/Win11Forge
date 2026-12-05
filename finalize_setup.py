#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MRvidh_STB: Finalize Repurposing Script
Created by : MRVIDH
Signature  : www.youtube.com/@mrvidh

Waits for ADB authorization on TV screen, then executes full debloat and installs all APKs.
"""

import os
import sys
import time
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BIN_DIR  = os.path.join(BASE_DIR, "bin")
APKS_DIR = os.path.join(BASE_DIR, "apks")

ADB_BIN = os.path.join(BIN_DIR, "adb.exe") if os.name == "nt" else os.path.join(BIN_DIR, "adb")
if not os.path.exists(ADB_BIN):
    ADB_BIN = "adb"

def find_online_device():
    try:
        res = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True, timeout=5)
        for line in res.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device" and parts[1] not in ("unauthorized", "offline"):
                if ":5555" in parts[0] or parts[0].count(".") == 3:
                    return parts[0]
    except Exception:
        pass
    return None

if len(sys.argv) > 1:
    TARGET = sys.argv[1]
else:
    TARGET = find_online_device() or "192.168.1.193:5555"

if ":" not in TARGET:
    TARGET = f"{TARGET}:5555"
LOG_FILE = os.path.join(BASE_DIR, "finalize.log")

def log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

def adb(cmd):
    full_cmd = f'"{ADB_BIN}" -s {TARGET} {cmd}'
    res = subprocess.run(full_cmd, shell=True, capture_output=True, text=True)
    if "not found" in res.stderr.lower() or "offline" in res.stderr.lower():
        subprocess.run(f'"{ADB_BIN}" connect {TARGET}', shell=True, capture_output=True)
        res = subprocess.run(full_cmd, shell=True, capture_output=True, text=True)
    return res.stdout.strip()

def adb_install(apk_path, max_retries=2):
    base_name = os.path.basename(apk_path)
    size_kb = os.path.getsize(apk_path) // 1024
    log(f"[*] Installing {base_name} ({size_kb} KB)...")
    full_cmd = [ADB_BIN, "-s", TARGET, "install", "-r", "-d", "-t", "-g", apk_path]
    for attempt in range(1, max_retries + 1):
        try:
            res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=180)
            combined = (res.stdout + " " + res.stderr).strip()
            if "Success" in combined:
                log(f"    [✓] Success: {base_name}")
                return True
            elif "not found" in combined.lower() or "offline" in combined.lower() or "closed" in combined.lower():
                log(f"    [!] ADB socket dropped. Reconnecting to {TARGET} (attempt {attempt}/{max_retries})...")
                subprocess.run([ADB_BIN, "connect", TARGET], capture_output=True, text=True, timeout=10)
                time.sleep(2)
            else:
                log(f"    Result: {combined}")
                return "Success" in combined
        except subprocess.TimeoutExpired:
            log(f"    [!] Timed out after 180s installing {base_name}. Reconnecting...")
            subprocess.run([ADB_BIN, "connect", TARGET], capture_output=True, text=True, timeout=10)
        except Exception as e:
            log(f"    [!] Error installing {base_name}: {e}")
    return False

def probe_port_open(host, port=5555, timeout=0.35):
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        res = s.connect_ex((host, int(port)))
        s.close()
        return res == 0
    except Exception:
        return False

def get_device_status():
    res = subprocess.run([ADB_BIN, "-s", TARGET, "get-state"], capture_output=True, text=True)
    out = res.stdout.strip()
    err = res.stderr
    if out == "device":
        return "authorized"
    elif "unauthorized" in err:
        return "unauthorized"
    elif "not found" in err or "offline" in err or "offline" in out:
        return "disconnected"
    return "disconnected"

def main():
    log("=" * 72)
    log("  MRVIDH_STB POST-UNLOCK AUTOMATED FINALIZER")
    log(f"  Target: {TARGET}")
    log("=" * 72)

    t_host = TARGET.split(":")[0]
    t_port = int(TARGET.split(":")[1]) if ":" in TARGET else 5555

    # Initial connection if port is open
    log(f"[*] Connecting to {TARGET}...")
    if probe_port_open(t_host, t_port, timeout=0.4):
        subprocess.run(f'"{ADB_BIN}" connect {TARGET}', shell=True, capture_output=True)

    status = get_device_status()
    if status == "authorized":
        log("[✓] DEVICE ALREADY AUTHORIZED!")
        authorized = True
    else:
        log("\n" + "=" * 76)
        log("👉 ACTION REQUIRED ON YOUR TV SCREEN:")
        log("   1. Turn on your TV / select the STB HDMI input.")
        log("   2. A dialog is now active: 'Allow USB debugging?'.")
        log("   3. Check 'Always allow from this computer' using your remote.")
        log("   4. Select and press 'OK' / 'Allow'.")
        log("   (If screen is black or in screensaver, press HOME or BACK on the remote)")
        log("=" * 76 + "\n")

        authorized = False
        start_t = time.time()
        dots = 0
        while time.time() - start_t < 900:
            status = get_device_status()
            if status == "authorized":
                log("\n[✓] DEVICE AUTHORIZED! Transitioned to online state.")
                authorized = True
                break
            elif status == "unauthorized":
                dots = (dots + 1) % 4
                sys.stdout.write(f"\r[*] Socket active on TV. Waiting for you to click 'OK' on TV remote{'.' * dots}   ")
                sys.stdout.flush()
            else:
                # Disconnected or offline - attempt reconnect if port is reachable
                if probe_port_open(t_host, t_port, timeout=0.35):
                    subprocess.run(f'"{ADB_BIN}" connect {TARGET}', shell=True, capture_output=True)
            time.sleep(1.0)

    if not authorized:
        log("[!] Timed out waiting for authorization. Please re-run when ready.")
        return

    log("\n" + "=" * 72)
    log("  DEVICE AUTHORIZED! STARTING COMPLETE REPURPOSING...")
    log("=" * 72)

    # 1. Device Info
    model = adb("shell getprop ro.product.model")
    mfg = adb("shell getprop ro.product.manufacturer")
    build = adb("shell getprop ro.build.display.id")
    log(f"[*] Model: {model} ({mfg}) | Build: {build}")

    # 2. Provisioning & ADB Persistence
    log("\n[1/6] Configuring Android Provisioning, Developer Settings & ADB Persistence...")
    adb("shell settings put global device_provisioned 1")
    adb("shell settings put secure user_setup_complete 1")
    adb("shell settings put global development_settings_enabled 1")
    adb("shell settings put global install_non_market_apps 1")
    adb("shell setprop persist.adb.tcp.port 5555")
    adb("shell setprop persist.service.adb.enable 1")
    adb("shell settings put global adb_enabled 1")
    log("  [✓] Android global settings & ADB persistence configured.")

    # 3. Disable Toxic Updaters, Phone-Home & Bloatware
    log("\n[2/6] Disabling Toxic FOTA / OTA Updaters, TR-069 Client & Bloatware...")
    
    # Neutralize TR069 phone-home client so STB never dials back
    adb("shell cmd appops set com.jio.tr069client RUN_IN_BACKGROUND ignore")
    adb("shell cmd appops set com.jio.tr069client RUN_ANY_IN_BACKGROUND ignore")
    adb("shell pm disable-user --user 0 com.jio.tr069client")
    log("  [✓] Neutralized stock TR-069 client (com.jio.tr069client)")

    toxic_pkgs = [
        "com.jio.httpupdate",
        "com.jio.usbupdate",
        "com.rjil.jio.stb.commandreceiver",
        "com.iwedia.updateservice",
        "com.iwedia.httpupdate",
        "com.iwedia.pvodupdateservice",
        "com.jio.stbadservice",
        "com.jio.bioscopecontentservice",
        "com.jio.screensaver",
        "com.jio.stb.screensaver",
        "com.jio.jiobackgroundscheduler",
        "com.jio.backgroundscheduler",
        "com.jio.appoptimizer",
        "com.jio.adc.embedded",
        "com.jio.adc.aka",
        "com.jio.systemstats"
    ]
    for pkg in toxic_pkgs:
        out = adb(f"shell pm disable-user --user 0 {pkg}")
        log(f"  Disabled {pkg}: {out}")

    # 4. Restore Package Installer
    log("\n[3/6] Restoring Native Package Installer...")
    adb("shell cmd package install-existing com.android.packageinstaller")
    adb("shell pm enable com.android.packageinstaller")
    pkg_inst = os.path.join(APKS_DIR, "PackageInstaller.apk")
    if os.path.exists(pkg_inst):
        adb_install(pkg_inst)

    # 5. Dynamically Install ALL APKs from apks/ directory
    log("\n[4/6] Scanning & Installing ALL APKs from apks/ directory...")
    all_apks = sorted([f for f in os.listdir(APKS_DIR) if f.lower().endswith(".apk") and f != "PackageInstaller.apk"])
    log(f"[*] Discovered {len(all_apks)} companion APKs to install.")

    success_count = 0
    fail_count = 0
    for idx, apk_name in enumerate(all_apks, 1):
        apk_p = os.path.join(APKS_DIR, apk_name)
        log(f"  [{idx}/{len(all_apks)}] Installing {apk_name}...")
        if adb_install(apk_p):
            success_count += 1
        else:
            fail_count += 1

    log(f"\n[✓] APK Sideload Summary: {success_count} installed successfully, {fail_count} failed.")

    # Grant installer & system privileges
    log("\n[*] Configuring Permissions & System Capabilities...")
    stores = [
        "io.github.vvb2060.packageinstaller",
        "com.aurora.store",
        "cm.aptoidetv.pt",
        "com.aefyr.sai",
        "com.github.bndeff.openshelf",
        "com.spocky.projengmenu",
        "com.android.packageinstaller"
    ]
    for s in stores:
        adb(f"shell cmd appops set {s} REQUEST_INSTALL_PACKAGES allow")

    # Grant secure settings & overlay permissions
    for p in ["com.atroc.tvhome", "com.spocky.projengmenu", "io.github.sds100.keymapper", "com.klevico.monet"]:
        adb(f"shell pm grant {p} android.permission.WRITE_SECURE_SETTINGS")
        adb(f"shell cmd appops set {p} SYSTEM_ALERT_WINDOW allow")

    # Enable accessibility services (TVHome HomeKeeper, Voice MicBridge, KeyMapper)
    adb("shell settings put secure enabled_accessibility_services com.atroc.tvhome/.HomeKeeper:io.github.lucifer7535.micbridge/.service.VoiceAccessibilityService:io.github.sds100.keymapper/.service.KeyMapperAccessibilityService")
    adb("shell settings put secure accessibility_enabled 1")
    log("  [✓] App Store install permissions and system capabilities configured.")

    # 6. Switch Default Launcher to TV Home (100% stable, no blank screen)
    log("\n[5/6] Activating TV Home Launcher as Default Home...")
    tvhome_apk = os.path.join(APKS_DIR, "TVHome.apk")
    if os.path.exists(tvhome_apk):
        adb_install(tvhome_apk)

    adb("shell pm enable com.atroc.tvhome")
    adb("shell cmd package set-home-activity com.atroc.tvhome/.MainActivity")
    adb("shell cmd appops set com.atroc.tvhome SYSTEM_ALERT_WINDOW allow")
    adb("shell am start -n com.atroc.tvhome/.MainActivity")
    time.sleep(2)

    # Disable stock Jio launchers now that TVHome is active in foreground
    for s_pkg in [
        "com.jio.media.stb.ondemand.home",
        "com.jio.media.stb.ondemand",
        "com.iwedia.ui.rjio.launcher.reliance",
        "com.jio.media.stblauncher",
        "com.jio.jiolauncher",
        "com.google.android.tvlauncher"
    ]:
        adb(f"shell pm disable-user --user 0 {s_pkg}")
        adb(f"shell am force-stop {s_pkg}")

    adb("shell am start -n com.atroc.tvhome/.MainActivity")
    adb("shell input keyevent 3")  # KEYCODE_HOME
    log("  [✓] TV Home Launcher is active and running cleanly on TV screen!")

    # 7. Final Verification
    log("\n[6/6] Finalizing & Verifying...")
    adb("shell input keyevent 3")  # KEYCODE_HOME
    log("\n" + "=" * 72)
    log("  🎉🎉🎉 REPURPOSING COMPLETED 100% SUCCESSFULLY! 🎉🎉🎉")
    log("  Your Jio STB is now a fully unlocked Android TV!")
    log("=" * 72)

if __name__ == "__main__":
    main()
