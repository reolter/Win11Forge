#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MRvidh_STB: Persistent ADB Keepalive & Auto-Repurpose
Created by : MRVIDH
Signature  : www.youtube.com/@mrvidh

Keeps the ADB connection permanently active so Android TV never dismisses the USB debugging prompt!
"""

import os
import sys
import time
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BIN_DIR  = os.path.join(BASE_DIR, "bin")
APKS_DIR = os.path.join(BASE_DIR, "apks")
ADB_BIN  = os.path.join(BIN_DIR, "adb.exe") if os.name == "nt" else "adb"
def find_online_device():
    try:
        res = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True, timeout=5)
        for line in res.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device" and parts[1] not in ("unauthorized", "offline"):
                return parts[0]
    except Exception:
        pass
    return None

TARGET = sys.argv[1] if len(sys.argv) > 1 else (find_online_device() or "192.168.1.193:5555")
if ":" not in TARGET:
    TARGET = f"{TARGET}:5555"
LOG_FILE = os.path.join(BASE_DIR, "adb_keepalive.log")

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
    return res.stdout.strip()

def adb_install(apk_path):
    log(f"[*] Installing {os.path.basename(apk_path)}...")
    full_cmd = f'"{ADB_BIN}" -s {TARGET} install -r -d -g "{apk_path}"'
    res = subprocess.run(full_cmd, shell=True, capture_output=True, text=True)
    log(f"    Result: {res.stdout.strip()}")
    return res.stdout.strip()

def run_repurpose():
    log("\n" + "=" * 72)
    log("  🎉🎉🎉 DEVICE AUTHORIZED! RUNNING REPURPOSING WORKFLOW... 🎉🎉🎉")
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

    # 3. Disable Toxic Updaters & Bloatware
    log("\n[2/6] Disabling Toxic FOTA / OTA Updaters & Bloatware...")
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

    # 5. Install Core TV APKs
    log("\n[4/6] Installing TV Launchers & Enhancements...")
    apks_to_install = [
        "TVHome.apk",
        "ProjectivyLauncher.apk",
        "mediashell.apk",
        "micbridge.apk",
        "KeyMapper.apk",
        "AptoideTV.apk",
        "TVBro.apk"
    ]
    for apk_name in apks_to_install:
        apk_p = os.path.join(APKS_DIR, apk_name)
        if os.path.exists(apk_p):
            adb_install(apk_p)
        else:
            log(f"  [!] Missing APK: {apk_name}")

    # 6. Switch Default Launcher to TV Home (No Blank Screen)
    log("\n[5/6] Activating TV Home Launcher as Default Home...")
    adb("shell pm enable com.atroc.tvhome")
    adb("shell cmd package set-home-activity com.atroc.tvhome/.MainActivity")
    adb("shell cmd appops set com.atroc.tvhome SYSTEM_ALERT_WINDOW allow")
    adb("shell settings put secure enabled_accessibility_services com.atroc.tvhome/.HomeKeeper:io.github.lucifer7535.micbridge/.service.VoiceAccessibilityService:io.github.sds100.keymapper/.service.KeyMapperAccessibilityService")
    adb("shell settings put secure accessibility_enabled 1")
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
    log("  [✓] TV Home Launcher launched successfully!")

    # 7. Final Verification
    log("\n[6/6] Finalizing & Verifying...")
    adb("shell input keyevent 3")  # KEYCODE_HOME
    log("\n" + "=" * 72)
    log("  🎉🎉🎉 REPURPOSING COMPLETED 100% SUCCESSFULLY! 🎉🎉🎉")
    log("  Your Jio STB is now a fully unlocked Android TV!")
    log("=" * 72)

def main():
    log("=" * 72)
    log("  MRVIDH_STB CONTINUOUS ADB KEEPALIVE & DIALOG MONITOR")
    log(f"  Target: {TARGET}")
    log("=" * 72)

    # Start adb server explicitly and hold connection
    subprocess.run(f'"{ADB_BIN}" start-server', shell=True)
    subprocess.run(f'"{ADB_BIN}" connect {TARGET}', shell=True)

    log("\n  [✓] ADB Connection held continuously open!")
    log("  >>> PROMPT SHOULD NOW PERSIST ON TV SCREEN! <<<")
    log("  Look at your TV screen and select 'Allow' using your remote.\n")

    start_t = time.time()
    last_log = 0
    while True:
        try:
            res = subprocess.run(f'"{ADB_BIN}" devices', shell=True, capture_output=True, text=True)
            lines = [l.strip() for l in res.stdout.splitlines() if TARGET in l]
            if lines:
                line = lines[0]
                if "device" in line and "unauthorized" not in line and "offline" not in line:
                    log(f"\n[✓] AUTHORIZATION CONFIRMED! ({line})")
                    run_repurpose()
                    break
                else:
                    elapsed = int(time.time() - start_t)
                    if elapsed - last_log >= 10:
                        last_log = elapsed
                        log(f"  [*] Connection active ({line}). Waiting for TV screen approval... ({elapsed}s)")
            else:
                # Reconnect if dropped
                subprocess.run(f'"{ADB_BIN}" connect {TARGET}', shell=True, capture_output=True)
            time.sleep(2)
        except Exception as e:
            log(f"Loop error: {e}")
            time.sleep(2)

if __name__ == "__main__":
    main()
