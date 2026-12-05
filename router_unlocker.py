#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
==============================================================================
MRvidh_STB: Direct Router Unlocker for Jio STB
Created by : MRVIDH
Signature  : www.youtube.com/@mrvidh
High-Reliability Standalone Mock ACS Engine (Ports 8443, 9443, 80)
==============================================================================
"""

import os
import sys
import time
import socket
import ssl
import re
import uuid
import base64
import subprocess
import threading
import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TLS_DIR  = os.path.join(BASE_DIR, "tls")
BIN_DIR  = os.path.join(BASE_DIR, "bin")
APKS_DIR = os.path.join(BASE_DIR, "apks")
LOG_FILE = os.path.join(BASE_DIR, "router_unlock.log")

CERT_FILE = os.path.join(TLS_DIR, "acs_chain.pem")
if not os.path.exists(CERT_FILE):
    CERT_FILE = os.path.join(TLS_DIR, "forged_chain.pem")

ADB_BIN = os.path.join(BIN_DIR, "adb.exe") if os.name == "nt" else "adb"

def get_local_pc_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "192.168.1.112"

TARGET_STB_IP = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "192.168.1.193"
PC_IP         = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("-") else get_local_pc_ip()
PORTS         = [8443, 9443]

# --- Jio FTTH Netcheck AES Token Generator ---
NETCHECK_KEY = b"6bm2I7pTdBaeABX0"
PRECOMPUTED_NETCHECK = "UzLgdFHvJkBfRQiHnNQit+55dub3o1PbxIhuNZ7oJc8="

def log(msg):
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

def forge_netcheck():
    try:
        from Crypto.Cipher import AES
        iv = os.urandom(16)
        data = b"FTTH"
        pl = 16 - (len(data) % 16)
        data += bytes([pl]) * pl
        ct = AES.new(NETCHECK_KEY, AES.MODE_CBC, iv).encrypt(data)
        return base64.b64encode(iv + ct).decode()
    except Exception:
        return PRECOMPUTED_NETCHECK

# --- CWMP XML Builders ---
INFORM_RESP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<soap-env:Envelope xmlns:soap-enc="http://schemas.xmlsoap.org/soap/encoding/" xmlns:soap-env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:cwmp="urn:dslforum-org:cwmp-1-0">
<soap-env:Header><cwmp:ID soap-env:mustUnderstand="1">{ID}</cwmp:ID></soap-env:Header>
<soap-env:Body><cwmp:InformResponse><MaxEnvelopes>1</MaxEnvelopes></cwmp:InformResponse></soap-env:Body>
</soap-env:Envelope>"""

def make_set_params_xml(params, req_id):
    items = []
    for name, ptype, val in params:
        items.append(f"<ParameterValueStruct><Name>{name}</Name><Value xsi:type=\"{ptype}\">{val}</Value></ParameterValueStruct>")
    body = "\n".join(items)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<soap-env:Envelope xmlns:soap-enc="http://schemas.xmlsoap.org/soap/encoding/" xmlns:soap-env="http://schemas.xmlsoap.org/soap/envelope/" xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:cwmp="urn:dslforum-org:cwmp-1-0">
<soap-env:Header><cwmp:ID soap-env:mustUnderstand="1">{req_id}</cwmp:ID></soap-env:Header>
<soap-env:Body><cwmp:SetParameterValues>
<ParameterList soap-enc:arrayType="cwmp:ParameterValueStruct[{len(params)}]">
{body}
</ParameterList>
<ParameterKey></ParameterKey>
</cwmp:SetParameterValues></soap-env:Body>
</soap-env:Envelope>"""

def parse_cookie(headers):
    c = headers.get("cookie", "")
    m = re.search(r'session=([0-9a-fA-F]+)', c)
    return m.group(1) if m else None

def get_http_date():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")

def read_http(rf):
    line = rf.readline()
    if not line: return None
    reqline = line.decode("latin1", errors="ignore").rstrip("\r\n")
    headers = {}
    while True:
        h = rf.readline()
        if not h or h in (b"\r\n", b"\n"): break
        k, _, v = h.decode("latin1", errors="ignore").partition(":")
        headers[k.strip().lower()] = v.strip()
    
    clen = int(headers.get("content-length", 0))
    body = rf.read(clen) if clen else b""
    return reqline, headers, body

# Global Session Management (Cookie + IP Tracking)
SESSIONS = {}
SESSIONS_LOCK = threading.Lock()
unlocked_event = threading.Event()
_running = threading.Event()
_running.set()

def init_task_queue():
    return [
        {
            "desc": "Enable USBDebugging (Device.JioSTB)",
            "params": [("Device.JioSTB.USB.USBDebugging", "xsd:boolean", "true")],
            "is_adb": True,
        },
        {
            "desc": "Set DebugValidityDate (Device.JioSTB)",
            "params": [("Device.JioSTB.USB.DebugValidityDate", "xsd:dateTime", "2037-12-31T23:59:59.000Z")],
        },
        {
            "desc": "Enable USBDebugging (Device.JSTB)",
            "params": [("Device.JSTB.USB.USBDebugging", "xsd:boolean", "true")],
            "is_adb": True,
        },
        {
            "desc": "Set DebugValidityDate (Device.JSTB)",
            "params": [("Device.JSTB.USB.DebugValidityDate", "xsd:dateTime", "2037-12-31T23:59:59.000Z")],
        },
        {
            "desc": "Enable FOTA Downgrade",
            "params": [("Device.JioSTB.FOTA.DowngradeEnable", "xsd:boolean", "true")],
        },
        {
            "desc": "Set FOTA Downgrade Validity",
            "params": [("Device.JioSTB.FOTA.DowngradeValidityDate", "xsd:dateTime", "2037-12-31T23:59:59.000Z")],
        }
    ]

def send_next_task(s, cid, sess):
    tasks = sess.get("tasks", [])
    if not tasks:
        date_hdr = get_http_date().encode()
        resp = (
            b"HTTP/1.1 204 No Content\r\n"
            b"Server: GenieACS/1.2.13\r\n"
            b"Date: " + date_hdr + b"\r\n"
            b"Content-Length: 0\r\n"
            b"Connection: close\r\n\r\n"
        )
        s.sendall(resp)
        log(f"{cid} <<< 204 No Content (All tasks delivered)")
        return

    task = tasks.pop(0)
    sess["current"] = task
    cmd_id = "1" + uuid.uuid4().hex[:15]
    rpc_xml = make_set_params_xml(task["params"], cmd_id).encode("utf-8")
    date_hdr = get_http_date().encode()
    resp = (
        b"HTTP/1.1 200 OK\r\n"
        b"Server: GenieACS/1.2.13\r\n"
        b"Date: " + date_hdr + b"\r\n"
        b"Content-Type: text/xml; charset=utf-8\r\n"
        b"Content-Length: " + str(len(rpc_xml)).encode() + b"\r\n"
        b"Connection: keep-alive\r\n\r\n" + rpc_xml
    )
    s.sendall(resp)
    log(f"{cid} <<< INJECTED RPC: {task['desc']} (id={cmd_id})")

def handle_tls_client(conn, addr, port):
    global TARGET_STB_IP
    TARGET_STB_IP = addr[0]
    cid = f"{addr[0]}:{addr[1]}"
    log(f"TCP connection from {cid} on port :{port}")
    
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:
        ctx.load_cert_chain(CERT_FILE)
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
    except Exception as e:
        log(f"[CERT ERROR] {e}")

    try:
        s = ctx.wrap_socket(conn, server_side=True)
        log(f"[TLS OK] Handshake successful with {cid}")
    except Exception as e:
        log(f"[TLS FAIL] {cid} - {e}")
        try: conn.close()
        except: pass
        return

    rf = s.makefile("rb")
    try:
        while True:
            req = read_http(rf)
            if req is None:
                break
            reqline, headers, body = req
            body_str = body.decode("utf-8", errors="ignore")
            cookie = parse_cookie(headers)
            clen = len(body)
            log(f"{cid} >>> {reqline} (clen={clen}, cookie={cookie or 'NONE'})")

            # 1. Netcheck endpoint bypass
            if "network/check" in reqline or "network/check" in body_str:
                nb = ('{"Network":"%s"}' % forge_netcheck()).encode()
                date_hdr = get_http_date().encode()
                resp = (
                    b"HTTP/1.1 200 OK\r\n"
                    b"Server: nginx/1.30.1\r\n"
                    b"Date: " + date_hdr + b"\r\n"
                    b"Content-Type: application/json\r\n"
                    b"Content-Length: " + str(len(nb)).encode() + b"\r\n"
                    b"Connection: keep-alive\r\n\r\n" + nb
                )
                s.sendall(resp)
                log(f"{cid} <<< Sent 200 OK FTTH Netcheck Response")
                continue

            # 2. Account bootstrap bypass
            if "request_account" in reqline:
                body_resp = b'{"status":"SUCCESS","acsUrl":"https://acs.oss.jio.com:8443/ftacs-digest/ACS"}'
                date_hdr = get_http_date().encode()
                resp = (
                    b"HTTP/1.1 200 OK\r\n"
                    b"Server: nginx/1.30.1\r\n"
                    b"Date: " + date_hdr + b"\r\n"
                    b"Content-Type: application/json\r\n"
                    b"Content-Length: " + str(len(body_resp)).encode() + b"\r\n"
                    b"Connection: keep-alive\r\n\r\n" + body_resp
                )
                s.sendall(resp)
                log(f"{cid} <<< Sent 200 OK Bootstrap Account Response")
                continue

            # 3. CWMP: Inform -> Answer 200 OK InformResponse with session cookie
            if "cwmp:Inform" in body_str:
                m = re.search(r'<cwmp:ID[^>]*>([^<]+)</cwmp:ID>', body_str)
                req_id = m.group(1).strip() if m else "1"
                resp_xml = INFORM_RESP_XML.format(ID=req_id).encode("utf-8")
                session_id = uuid.uuid4().hex[:16]

                with SESSIONS_LOCK:
                    sess = {
                        "id": session_id,
                        "ip": addr[0],
                        "tasks": init_task_queue(),
                        "current": None,
                        "adb_unlocked": False
                    }
                    SESSIONS[session_id] = sess
                    SESSIONS[addr[0]] = sess

                date_hdr = get_http_date().encode()
                resp = (
                    b"HTTP/1.1 200 OK\r\n"
                    b"Server: GenieACS/1.2.13\r\n"
                    b"Date: " + date_hdr + b"\r\n"
                    b"Content-Type: text/xml; charset=utf-8\r\n"
                    b"Content-Length: " + str(len(resp_xml)).encode() + b"\r\n"
                    b"Set-Cookie: session=" + session_id.encode() + b"; path=/\r\n"
                    b"Connection: keep-alive\r\n\r\n" + resp_xml
                )
                s.sendall(resp)
                log(f"{cid} <<< Sent 200 OK InformResponse (session={session_id})")
                continue

            # 4. CWMP: Session & Task Execution
            sess = None
            with SESSIONS_LOCK:
                if cookie and cookie in SESSIONS:
                    sess = SESSIONS[cookie]
                elif addr[0] in SESSIONS:
                    sess = SESSIONS[addr[0]]

            if sess:
                # CPE Turn: Empty POST -> ACS injects next task
                if len(body) == 0:
                    log(f"{cid} [CPE TURN] Empty POST received -> Sending next task...")
                    send_next_task(s, cid, sess)
                    continue

                # CPE Turn: Response to previous SetParameterValues
                current = sess.get("current")
                if "SetParameterValuesResponse" in body_str:
                    task_name = current['desc'] if current else "Task"
                    log(f"\n{'='*72}\n  🎉🎉🎉 SUCCESS: JIO STB ACCEPTED {task_name}! 🎉🎉🎉\n  Target: {addr[0]}\n{'='*72}\n")
                    sess["adb_unlocked"] = True
                    if not addr[0].startswith("127."):
                        unlocked_event.set()

                elif "Fault" in body_str:
                    fc = re.search(r'<FaultCode[^>]*>([^<]+)</FaultCode>', body_str)
                    fs = re.search(r'<FaultString[^>]*>([^<]+)</FaultString>', body_str)
                    code = fc.group(1).strip() if fc else "Unknown"
                    msg = fs.group(1).strip() if fs else "Unknown"
                    log(f"{cid} [SOAP FAULT] Code={code}, Msg='{msg}'")

                    if current and current.get("fallback") and code == "9005":
                        fb = current["fallback"]
                        log(f"{cid} -> Queuing fallback: {fb['desc']}")
                        sess["tasks"].insert(0, fb)

                # Send next task or close session with 204 No Content
                send_next_task(s, cid, sess)
                continue

            # Fallback 204
            date_hdr = get_http_date().encode()
            resp = (
                b"HTTP/1.1 204 No Content\r\n"
                b"Server: GenieACS/1.2.13\r\n"
                b"Date: " + date_hdr + b"\r\n"
                b"Content-Length: 0\r\n"
                b"Connection: close\r\n\r\n"
            )
            s.sendall(resp)
            break
    except Exception as e:
        log(f"{cid} Handler error: {e}")
    finally:
        try: s.close()
        except: pass

def port_listener(port):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("0.0.0.0", port))
        srv.listen(32)
        srv.settimeout(1.0)
        log(f"[✓] Mock ACS HTTPS listening on 0.0.0.0:{port} (Cert: {os.path.basename(CERT_FILE)})")
        while _running.is_set():
            try:
                c, a = srv.accept()
                threading.Thread(target=handle_tls_client, args=(c, a, port), daemon=True).start()
            except socket.timeout:
                continue
            except Exception:
                break
    except Exception as e:
        log(f"[!] Failed to bind port {port}: {e}")
    finally:
        try: srv.close()
        except: pass

def http_portal_listener():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("0.0.0.0", 80))
        srv.listen(16)
        srv.settimeout(1.0)
        log("[✓] HTTP Netcheck & Captive Portal listening on 0.0.0.0:80")
        while _running.is_set():
            try:
                c, a = srv.accept()
                def _handle_http(conn, addr):
                    try:
                        data = conn.recv(1024)
                        if data:
                            reqline = data.decode("latin1", errors="ignore").split("\r\n")[0]
                            if "network/check" in reqline:
                                nb = ('{"Network":"%s"}' % forge_netcheck()).encode()
                                resp = (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                                        b"Content-Length: " + str(len(nb)).encode() + b"\r\n\r\n" + nb)
                                conn.sendall(resp)
                                log(f"{addr[0]} (Port 80) <<< Sent FTTH Netcheck")
                                return
                        conn.sendall(b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\n\r\n")
                    except Exception:
                        pass
                    finally:
                        try: conn.close()
                        except: pass
                threading.Thread(target=_handle_http, args=(c, a), daemon=True).start()
            except socket.timeout:
                continue
            except Exception:
                break
    except Exception as e:
        log(f"[!] Port 80 binding error: {e}")
    finally:
        try: srv.close()
        except: pass

def wait_for_authorization(target, timeout=900):
    log("\n" + "=" * 76)
    log("👉 ACTION REQUIRED ON YOUR TV SCREEN:")
    log("   1. Look at your TV screen - the dialog is now active: 'Allow USB debugging?'.")
    log("   2. Using your Jio remote, check 'Always allow from this computer'.")
    log("   3. Select and press 'OK' / 'Allow'.")
    log("   (If screen is black or in screensaver, press HOME or BACK on the remote)")
    log("=" * 76 + "\n")
    
    start_t = time.time()
    dots = 0
    while time.time() - start_t < timeout:
        res = subprocess.run([ADB_BIN, "-s", target, "get-state"], capture_output=True, text=True)
        if res.stdout.strip() == "device":
            log("\n[✓] DEVICE AUTHORIZED! User clicked Allow on TV remote.")
            return True
        elif "unauthorized" in res.stderr:
            dots = (dots + 1) % 4
            sys.stdout.write(f"\r[*] Socket holding open on TV. Waiting for you to click 'OK' on TV remote{'.' * dots}   ")
            sys.stdout.flush()
        else:
            # Reconnect if socket was dropped
            subprocess.run([ADB_BIN, "connect", target], capture_output=True)
        time.sleep(1.5)
    log("\n[!] Authorization timed out.")
    return False

def execute_adb_repurpose(target):
    if not wait_for_authorization(target):
        log("[!] Device was not authorized. Cannot proceed with debloat/install.")
        return

    log(f"\n{'='*72}\n  STARTING AUTOMATED 1-CLICK POST-UNLOCK REPURPOSING ON {target}\n{'='*72}")
    
    # Global settings
    log("[1/5] Enabling Android developer settings and provisioning...")
    subprocess.run([ADB_BIN, "-s", target, "shell", "settings put global device_provisioned 1"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "settings put secure user_setup_complete 1"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "settings put global development_settings_enabled 1"], capture_output=True)

    # Disable toxic updaters & trackers
    log("[2/5] Disabling FOTA background updaters & bloatware...")
    toxic_pkgs = [
        "com.jio.httpupdate", "com.jio.usbupdate", "com.rjil.jio.stb.commandreceiver",
        "com.iwedia.updateservice", "com.iwedia.httpupdate", "com.iwedia.pvodupdateservice",
        "com.jio.stbadservice", "com.jio.bioscopecontentservice", "com.jio.screensaver",
        "com.jio.stb.screensaver", "com.jio.jiobackgroundscheduler", "com.jio.backgroundscheduler",
        "com.jio.appoptimizer", "com.jio.adc.embedded", "com.jio.adc.aka", "com.jio.systemstats"
    ]
    for pkg in toxic_pkgs:
        subprocess.run([ADB_BIN, "-s", target, "shell", f"pm disable-user --user 0 {pkg}"], capture_output=True)

    # Install PackageInstaller if needed
    pkg_inst = os.path.join(APKS_DIR, "PackageInstaller.apk")
    if os.path.exists(pkg_inst):
        subprocess.run([ADB_BIN, "-s", target, "shell", "cmd package install-existing com.android.packageinstaller"], capture_output=True)
        subprocess.run([ADB_BIN, "-s", target, "install", "-r", "-d", "-g", pkg_inst], capture_output=True)

    # Install TV Home Launcher (Default, No Blank Screen)
    tvhome_apk = os.path.join(APKS_DIR, "TVHome.apk")
    if os.path.exists(tvhome_apk):
        log("[3/6] Installing TV Home Launcher...")
        res = subprocess.run([ADB_BIN, "-s", target, "install", "-r", "-d", "-g", tvhome_apk], capture_output=True, text=True)
        log(f"  TVHome install: {res.stdout.strip()}")

    # Install Projectivy Launcher
    proj_apk = os.path.join(APKS_DIR, "ProjectivyLauncher.apk")
    if os.path.exists(proj_apk):
        log("[4/6] Installing Projectivy TV Launcher...")
        subprocess.run([ADB_BIN, "-s", target, "install", "-r", "-g", proj_apk], capture_output=True, text=True)

    # Install Chromecast MediaShell
    media_apk = os.path.join(APKS_DIR, "mediashell.apk")
    if os.path.exists(media_apk):
        log("[5/6] Installing Chromecast MediaShell...")
        subprocess.run([ADB_BIN, "-s", target, "install", "-r", "-g", media_apk], capture_output=True, text=True)

    # Install MicBridge
    mic_apk = os.path.join(APKS_DIR, "micbridge.apk")
    if os.path.exists(mic_apk):
        log("[6/6] Installing MicBridge Voice Assistant...")
        subprocess.run([ADB_BIN, "-s", target, "install", "-r", "-g", mic_apk], capture_output=True, text=True)

    # Enable TV Home and HomeKeeper
    log("[*] Activating TV Home Launcher & HomeKeeper accessibility...")
    subprocess.run([ADB_BIN, "-s", target, "shell", "pm enable com.atroc.tvhome"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "cmd package set-home-activity com.atroc.tvhome/.MainActivity"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "cmd appops set com.atroc.tvhome SYSTEM_ALERT_WINDOW allow"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "settings put secure enabled_accessibility_services com.atroc.tvhome/.HomeKeeper:io.github.lucifer7535.micbridge/.service.VoiceAccessibilityService:io.github.sds100.keymapper/.service.KeyMapperAccessibilityService"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "settings put secure accessibility_enabled 1"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "setprop persist.adb.tcp.port 5555"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "setprop persist.service.adb.enable 1"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "settings put global adb_enabled 1"], capture_output=True)

    # Disable stock Jio launchers
    for s_pkg in [
        "com.jio.media.stb.ondemand.home",
        "com.jio.media.stb.ondemand",
        "com.iwedia.ui.rjio.launcher.reliance",
        "com.jio.media.stblauncher",
        "com.jio.jiolauncher",
        "com.google.android.tvlauncher"
    ]:
        subprocess.run([ADB_BIN, "-s", target, "shell", f"pm disable-user --user 0 {s_pkg}"], capture_output=True)
        subprocess.run([ADB_BIN, "-s", target, "shell", f"am force-stop {s_pkg}"], capture_output=True)

    subprocess.run([ADB_BIN, "-s", target, "shell", "am start -n com.atroc.tvhome/.MainActivity"], capture_output=True)
    subprocess.run([ADB_BIN, "-s", target, "shell", "input keyevent 3"], capture_output=True)

    log(f"\n{'='*72}\n  🎉🎉🎉 ALL-IN-ONE REPURPOSING COMPLETED SUCCESSFULLY! 🎉🎉🎉\n{'='*72}")

def main():
    log("=" * 72)
    log("  MRVIDH_STB ZERO-DEPENDENCY ROUTER UNLOCKER (PRO EDITION)")
    log("=" * 72)
    log(f"  STB IP Address : {TARGET_STB_IP}")
    log(f"  PC Gateway IP  : {PC_IP}")
    log(f"  TLS Certificate: {CERT_FILE}")
    log(f"  ADB Binary     : {ADB_BIN}")
    log("=" * 72)

    # Launch Port 80 listener
    threading.Thread(target=http_portal_listener, daemon=True).start()

    # Launch HTTPS Port listeners (8443, 9443)
    for p in PORTS:
        threading.Thread(target=port_listener, args=(p,), daemon=True).start()

    time.sleep(0.5)

    # Check if ADB port 5555 is already open on STB
    try:
        s_check = socket.socket()
        s_check.settimeout(0.8)
        if s_check.connect_ex((TARGET_STB_IP, 5555)) == 0:
            log(f"\n[★] STB Port 5555 is ALREADY ACTIVE on {TARGET_STB_IP}! Proceeding directly to ADB authorization...")
            unlocked_event.set()
        s_check.close()
    except Exception:
        pass

    if not unlocked_event.is_set():
        log("\n" + "=" * 72)
        log("  >>> LISTENER IS FULLY ACTIVE AND WAITING FOR STB! <<<")
        log("  ACTION REQUIRED:")
        log("  1. Please UNPLUG the 12V DC power plug from your Jio STB.")
        log("  2. Wait 5 seconds, then PLUG IT BACK IN.")
        log("  3. The listener will automatically intercept TR-069 & unlock ADB!")
        log("=" * 72 + "\n")

    start_t = time.time()
    last_print = 0
    try:
        while not unlocked_event.is_set():
            time.sleep(2)
            elapsed = int(time.time() - start_t)
            if elapsed - last_print >= 15:
                last_print = elapsed
                log(f"  [*] Waiting for STB connection from {TARGET_STB_IP}... ({elapsed}s elapsed)")
    except KeyboardInterrupt:
        log("[!] Stopped by user.")
        _running.clear()
        return

    log(f"[✓] SetParameterValues completed successfully in {int(time.time() - start_t)}s!")
    log("[*] Waiting for ADB to stabilize on STB...")
    target = f"{TARGET_STB_IP}:5555"
    connected = False
    for i in range(20):
        time.sleep(2)
        res = subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True)
        if "connected" in res.stdout.lower() and "cannot" not in res.stdout.lower():
            log(f"\n{'='*72}\n  🎉🎉🎉 ADB SUCCESSFULLY CONNECTED TO {target}! 🎉🎉🎉\n{'='*72}")
            connected = True
            break
        log(f"  Attempting ADB connect... ({i*2}s)")

    if connected:
        execute_adb_repurpose(target)
    else:
        log("[!] Could not connect to ADB automatically. Try manually running: adb connect " + target)

    _running.clear()

if __name__ == "__main__":
    main()
