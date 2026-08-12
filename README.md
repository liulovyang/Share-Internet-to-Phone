# Internet Sharing Tool

> A virtual network cable between your PC and phone — share internet over USB.

Share your PC's internet connection to a phone via USB. Supports Windows (WinNAT) and Linux (iptables).  For Chinese docs, see [README_zh.md](README_zh.md).

## Disclaimer

This tool acts as a **virtual Ethernet cable** between your computer and phone for legitimate network sharing purposes.  You must:

- Use this software **only** on devices and networks you own or are authorized to manage.
- Comply with **all applicable local and national cybersecurity laws and regulations** in your jurisdiction.
- Not use this tool to bypass network restrictions, firewalls, or access controls without explicit authorization.

The developer assumes **no liability** for any misuse, illegal activity, or damage resulting from the use of this software.  By using this tool, you agree that you are solely responsible for your actions.

---

<p align="center">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-blue" alt="platform">
  <img src="https://img.shields.io/badge/python-3.8%2B-green" alt="python">
  <img src="https://img.shields.io/badge/license-MIT-brightgreen" alt="license">
</p>

## Features

- Cross-platform: **Windows** (PowerShell / WinNAT) & **Linux** (iptables / iproute2)
- Auto-detect network adapters (Wi-Fi, Ethernet, USB RNDIS)
- One-click NAT + IP forwarding + firewall setup
- Built-in **Gnirehtet** integration -- relays TCP via ADB (no root needed)
- ADB-based Android phone auto-configuration (multi-strategy fallback)
- Dual-theme GUI (dark / light, toggle on the fly) with polished WARP-style design
- Full CLI with bilingual (EN / ZH) help text
- Hardware rescan, PnP phone detection, step-by-step tethering guide

## How It Works

```
+-------------+     USB cable      +--------------+
|     PC      | <----------------> |    Phone     |
|             |                    |              |
|  Internet   | ----NAT route--->  |  via PC net  |
|  (WiFi/ETH) |  192.168.137.0/24  | 192.168.137.2|
+-------------+                    +--------------+
       |                                   ^
       +-------- Gnirehtet ADB VPN --------+
                (fallback, no root)
```

1. Set static IP `192.168.137.1` on the PC's USB network adapter
2. Enable IP forwarding (registry / sysctl)
3. Create NAT (WinNAT / iptables MASQUERADE)
4. Auto-start Gnirehtet to relay phone traffic through ADB (no root required)

## Requirements

| Component | Minimum |
|-----------|---------|
| OS | Windows 10+ / Linux (kernel 4.x+) |
| Python | 3.8+ |
| Phone | Android with USB debugging enabled |
| Admin | Administrator / root (for NAT + IP config) |

### Optional

```bash
pip install -r requirements.txt   # psutil for enhanced stats
```

## Quick Start

### 1. Phone Setup

- Enable **Developer Options** > **USB Debugging**
- Connect phone to PC via USB cable
- Trust this computer on the phone pop-up
- Enable **USB tethering** (Settings > Connections > Mobile Hotspot > USB tethering)

### 2. CLI

```bash
python main.py list               # List adapters
python main.py start              # Auto-detect & start sharing
python main.py start -s "Wi-Fi"   # Specify source adapter
python main.py start --no-phone   # PC-only, skip ADB
python main.py status             # Show status
python main.py stop               # Stop sharing & cleanup
python main.py gnirehtet-start    # Start Gnirehtet relay manually
```

### 3. GUI

```bash
python gui.py                     # or: python main.py gui
```

- Dark / light theme toggle (top-right corner icon)
- Click the **toggle switch** to connect / disconnect
- Gnirehtet starts automatically after NAT setup

## Phone Internet Access

The NAT setup on the PC is fully automated. Phone connectivity is achieved via:

1. **ADB routing** (tried first -- may need root on Android 10+)
2. **Gnirehtet** (automatic fallback -- creates ADB VPN, no root needed)

If Gnirehtet is not in `bin/`, download it from [Genymobile/gnirehtet](https://github.com/Genymobile/gnirehtet) and place the binary + APK into the `bin/` folder.

Manual ADB config (if needed):
```bash
adb shell settings put global usb_ethernet_enabled 1
adb shell ip addr add 192.168.137.2/24 dev rndis0
adb shell ip route add default via 192.168.137.1 dev rndis0
```

## Linux Notes

On Linux the tool uses:
- `ip addr` / `ip link` for adapter management
- `iptables -t nat -A POSTROUTING -j MASQUERADE` for NAT
- `sysctl net.ipv4.ip_forward` for routing
- `udevadm trigger` for hardware rescan
- `lsusb` for phone detection

Run with `sudo` or ensure the user has passwordless sudo for the networking commands.

## Project Structure

```
Share-Internet-to-Phone/
├── bin/                  # Gnirehtet binaries + APK
├── src/
│   ├── __init__.py
│   ├── utils.py          # Admin check, PowerShell/shell, registry, platform helpers
│   ├── network.py        # Adapter detection, IP config (Win + Linux)
│   ├── core.py           # NAT, routing, firewall, ADB phone setup (Win + Linux)
│   └── gnirehtet.py      # Gnirehtet relay process manager
├── main.py               # CLI entry point (bilingual help)
├── gui.py                # GUI entry point (dual-theme, WARP design)
├── requirements.txt
├── README.md             # English (this file)
└── README_zh.md          # Chinese
```

## Troubleshooting

| Symptom | Solution |
|---------|----------|
| "Access denied" / Permission error | Run as Administrator (Win) or with `sudo` (Linux) |
| No USB adapter detected | Enable USB tethering on the phone, then Refresh |
| NAT creation failed | Check for Docker/WSL/Hyper-V NAT conflicts. Run `Get-NetNat \| Remove-NetNat` (Win) |
| Gnirehtet not available | Place `gnirehtet.exe` + `gnirehtet.apk` in `bin/` |
| Phone still no internet after connect | ADB routing may need root. Gnirehtet should handle this automatically. If not, run `gnirehtet.exe run` manually. |

## License

MIT License. Issues and pull requests welcome!

## Acknowledgments

This project integrates **[Gnirehtet](https://github.com/Genymobile/gnirehtet)** by Genymobile for reverse tethering over ADB.  Gnirehtet is the most reliable way to relay phone traffic through a PC without requiring root access.  Huge thanks to the Genymobile team for this excellent tool.

My dear DeepSeek