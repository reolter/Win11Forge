# MRvidh_STB All-in-One Master Repurposing Workstation (v2.6)

**Created by:** MRVIDH ([YouTube: @mrvidh](https://www.youtube.com/@mrvidh))  
**Credits:** Otus9051, ak_0o7, Sandip Bhadoriya, JFC-Group, SharmaJi, krishnasen2401

A 100% pure-Python, zero-dependency master toolkit to unlock, debloat, customize, and root Reliance Jio Set-Top Boxes (`JHSD200`, `JHSC200`, `JMSD200A`, `JMSC200A`, `JMSB200A`, AirFiber).

---

## ⚡ Key Highlights

* **Pure Python Architecture:** Zero Docker, Zero WSL, Zero Linux VMs, Zero MongoDB.
* **Instant Port Liberation:** Automatically frees ports 53 (`SharedAccess`), 123 (`w32time`), and mock ACS ports.
* **Default Leanback Launcher:** Features **TV Home** (`com.atroc.tvhome`) with built-in `HomeKeeper` accessibility service (zero blank screen, zero setup wizards, ~15MB RAM).
* **Direct P2P Ethernet Automation:** Auto-detects physical NIC, resolves VirtualBox/VMware IP conflicts, sets `192.168.50.1` + aliases (`8.8.8.8`, `142.250.190.46`, `49.44.112.10`), and restores DHCP upon completion.
* **Clean 2-Way Unlock Options:** Router Mode (Auto-detect) and Direct P2P Ethernet Mode.

---

## 🚀 How to Run

### Method 1: Router / Wi-Fi Mode (Recommended if STB & PC share router)
1. Double-click **`1CLICK_START.bat`**.
2. Select **Option [1] ⚡ 1-Click Fully Automatic**.
3. Cold power-cycle the Jio STB (unplug 12V DC power cord for 5s, replug).
4. The toolkit auto-detects the STB, injects USB Debugging, sets TV Home as default, sideloads all companion APKs, and deactivates Jio bloatware.

### Method 2: Direct P2P Ethernet Mode (PC directly connected to STB)
1. Connect an RJ45 Ethernet cable directly between your PC/Laptop and the Jio STB.
2. Double-click **`UNLOCK_ADB_ETHERNET.bat`** (Accept the Windows UAC Administrator prompt).
3. The script automatically:
   - Configures your Ethernet adapter to `192.168.50.1 / 24`.
   - Binds Google connectivity and Fake ACS aliases.
   - De-conflicts VirtualBox/VMware adapters squatting on `192.168.50.x`.
   - Starts the pure-Python DHCP, DNS, NTP, HTTP, and Mock ACS servers.
4. Cold power-cycle the STB (unplug power cord for 5s, replug).
5. Once ADB connects at `192.168.50.2:5555`, it completes repurposing and restores your Ethernet adapter to DHCP.

---

## 🛠️ Specialized 1-Click Scripts

* **`1CLICK_START.bat`**: Master workstation interface (All modes & tools).
* **`UNLOCK_ADB_ETHERNET.bat`**: Dedicated direct P2P Ethernet unlocker with auto-UAC elevation.
* **`SET_TVHOME_LAUNCHER.bat`**: Instant recovery tool to set TV Home and fix blank/stuck screens.
* **`RESET_NETWORK_AND_UNLOCK.bat`**: Restores PC network adapter back to router DHCP and clears firewall rules.
* **`INSTALL_ALL_APPS.bat`**: Sideloads all companion APKs from `apks/` directory.
* **`ROOT_AND_BOOTLOADER.bat`**: Stage 2 Bootloader Unlock & Stage 3 Magisk Root workstation.
* **`KILL_JIO_ADS.bat`**: Disables pre-roll home screen video ads and banners.
* **`EXTRACT_CREDENTIALS.bat`**: Extracts TR-069 credentials profile from STB.
