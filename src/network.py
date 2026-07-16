"""
Network adapter detection and management for the Internet Sharing Tool.
"""

import json
import logging
from typing import List, Optional, Dict
from dataclasses import dataclass, field

from .utils import run_powershell

logger = logging.getLogger(__name__)


@dataclass
class NetworkAdapter:
    """Represents a Windows network adapter."""
    name: str
    description: str
    status: str          # 'Up', 'Down', 'Disconnected', etc.
    if_index: int
    ip_address: Optional[str] = None
    subnet_mask: Optional[str] = None
    prefix_length: Optional[int] = None
    is_usb: bool = False
    has_internet: bool = False
    is_virtual: bool = False

    @property
    def display_name(self) -> str:
        """Human-readable display name."""
        extra = []
        if self.is_usb:
            extra.append("USB")
        if self.has_internet:
            extra.append("Internet")
        if self.is_virtual:
            extra.append("Virtual")
        tags = f" [{' | '.join(extra)}]" if extra else ""
        ip = f" - {self.ip_address}" if self.ip_address else ""
        return f"{self.name}{ip}{tags}"

    @property
    def is_connected(self) -> bool:
        """Check if adapter is up and has IP."""
        return self.status == 'Up' and self.ip_address is not None


def _prefix_to_mask(prefix: int) -> str:
    """Convert CIDR prefix length to subnet mask."""
    mask = (0xFFFFFFFF << (32 - prefix)) & 0xFFFFFFFF
    return f"{(mask >> 24) & 0xFF}.{(mask >> 16) & 0xFF}.{(mask >> 8) & 0xFF}.{mask & 0xFF}"


def _mask_to_prefix(mask: str) -> int:
    """Convert subnet mask to CIDR prefix length."""
    parts = mask.split('.')
    binary = ''.join(f'{int(p):08b}' for p in parts)
    return binary.count('1')


def get_network_adapters() -> List[NetworkAdapter]:
    """Get all network adapters (Windows / Linux)."""
    from .utils import is_linux as _linux
    if _linux():
        return _get_adapters_linux()
    return _get_adapters_windows()


def _get_adapters_windows() -> List[NetworkAdapter]:
    ps_script = '''
    $adapters = Get-NetAdapter | ForEach-Object {
        $adapter = $_
        $ipInfo = Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1
        [PSCustomObject]@{
            Name = $adapter.Name
            InterfaceDescription = $adapter.InterfaceDescription
            Status = [string]$adapter.Status
            ifIndex = $adapter.ifIndex
            IPAddress = if ($ipInfo) { $ipInfo.IPAddress } else { "" }
            PrefixLength = if ($ipInfo) { $ipInfo.PrefixLength } else { 0 }
        }
    }
    $adapters | ConvertTo-Json -Compress
    '''
    returncode, stdout, stderr = run_powershell(ps_script, timeout=30)

    if returncode != 0 or not stdout:
        logger.error("Failed to get network adapters: %s", stderr)
        return _fallback_adapter_detection()

    try:
        data = json.loads(stdout)
        if isinstance(data, dict):
            data = [data]

        adapters = []
        for item in data:
            desc = item.get('InterfaceDescription', '')
            name = item.get('Name', '')
            desc_lower = desc.lower()
            name_lower = name.lower()

            # Detect USB-related adapters  (broad match for various Android / phone drivers)
            is_usb = any(kw in desc_lower or kw in name_lower for kw in [
                'rndis', 'remote ndis', 'android', 'usb ethernet',
                'tether', 'shared network', 'ethernet over usb',
                'linux', 'cdc', 'ecm', 'ncm',
                # Broader Android / phone patterns
                'samsung', 'xiaomi', 'huawei', 'oneplus', 'oppo', 'vivo',
                'google nexus', 'pixel', 'motorola', 'nokia', 'realme',
                'lenovo', 'asus', 'sony', 'lg', 'htc', 'zte',
                'adb interface', 'composite adb',
                'usb composite device', 'usb controller',
                'generic android', 'android adapter',
                'usb serial', 'usb modem',
                'gadget', 'ethernet gadget',
                'remote ndis compatible device',
                'usb network adapter',
            ])

            # Detect virtual adapters (VPN, Hyper-V, WSL, etc.)
            is_virtual = any(kw in desc_lower or kw in name_lower for kw in [
                'virtual', 'hyper-v', 'vpn', 'tunnel', 'wsl',
                'loopback', 'pseudo', 'vethernet', 'vswitch',
                'wireguard', 'openvpn', 'tailscale', 'zerotier'
            ])

            ip = item.get('IPAddress', '') or None
            prefix = item.get('PrefixLength', 0) or 0

            mask = _prefix_to_mask(int(prefix)) if ip and int(prefix) > 0 else None

            adapter = NetworkAdapter(
                name=name,
                description=desc,
                status=item.get('Status', 'Unknown'),
                if_index=int(item.get('ifIndex', 0)),
                ip_address=ip,
                subnet_mask=mask,
                prefix_length=int(prefix) if prefix else None,
                is_usb=is_usb,
                is_virtual=is_virtual,
            )
            adapters.append(adapter)

        return adapters
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        logger.error("Failed to parse adapter info: %s", e)
        return _fallback_adapter_detection()


def _fallback_adapter_detection() -> List[NetworkAdapter]:
    """Fallback: use ipconfig to detect adapters."""
    import subprocess
    import re

    adapters = []
    try:
        result = subprocess.run(
            ['ipconfig', '/all'],
            capture_output=True, text=True,
            encoding='utf-8', errors='replace',
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        output = result.stdout

        # Parse ipconfig output
        adapter_blocks = re.split(r'\r?\n\r?\n(?=\S)', output)
        for block in adapter_blocks:
            if not block.strip():
                continue

            # Extract adapter name
            name_match = re.search(r'^(?:Ethernet adapter|Wireless LAN adapter|Unknown adapter)\s+(.+?):', block, re.MULTILINE)
            if not name_match:
                continue
            name = name_match.group(1).strip()

            # Extract description
            desc_match = re.search(r'Description\s*\.+\s*:\s*(.+)', block)
            description = desc_match.group(1).strip() if desc_match else name

            # Extract IP
            ip_match = re.search(r'IPv4 Address[^:]*:\s*([\d.]+)', block)
            ip = ip_match.group(1).strip() if ip_match else None

            # Extract subnet mask
            mask_match = re.search(r'Subnet Mask[^:]*:\s*([\d.]+)', block)
            mask = mask_match.group(1).strip() if mask_match else None

            # USB detection
            desc_lower = description.lower()
            name_lower = name.lower()
            is_usb = any(kw in desc_lower or kw in name_lower for kw in [
                'rndis', 'remote ndis', 'android', 'usb', 'tether'
            ])

            adapter = NetworkAdapter(
                name=name,
                description=description,
                status='Up' if ip else 'Disconnected',
                if_index=0,
                ip_address=ip,
                subnet_mask=mask,
                is_usb=is_usb,
            )
            adapters.append(adapter)

    except Exception as e:
        logger.error("Fallback adapter detection failed: %s", e)

    return adapters


def _get_adapters_linux() -> List[NetworkAdapter]:
    """Linux: parse `ip -j addr` or fallback to `ip addr show`."""
    import subprocess
    import json
    import re
    adapters = []

    try:
        result = subprocess.run(
            ["ip", "-j", "addr", "show"],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10
        )
        if result.returncode == 0 and result.stdout.strip():
            data = json.loads(result.stdout)
            for entry in data:
                name = entry.get("ifname", "unknown")
                state = entry.get("operstate", "DOWN").upper()
                if_index = entry.get("ifindex", 0)
                ip = None; mask = None; prefix = None
                for addr_info in entry.get("addr_info", []):
                    if addr_info.get("family") == "inet":
                        ip = addr_info.get("local")
                        prefix = addr_info.get("prefixlen")
                        if prefix:
                            mask = _prefix_to_mask(prefix)
                        break
                is_usb = any(kw in name.lower() for kw in [
                    "usb", "rndis", "eth", "enp", "enx"
                ]) and name != "lo"
                is_virtual = any(kw in name.lower() for kw in [
                    "lo", "docker", "virbr", "veth", "tun", "tap", "wg", "vpn"
                ])
                adapters.append(NetworkAdapter(
                    name=name, description=name, status=state,
                    if_index=if_index, ip_address=ip, subnet_mask=mask,
                    prefix_length=prefix, is_usb=is_usb, is_virtual=is_virtual,
                ))
            return adapters
    except Exception:
        pass

    # Fallback text parse
    try:
        result = subprocess.run(
            ["ip", "addr", "show"],
            capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10
        )
        if result.returncode == 0:
            return _parse_ip_addr_text(result.stdout)
    except Exception:
        pass
    return adapters


def _parse_ip_addr_text(output: str) -> List[NetworkAdapter]:
    """Parse `ip addr show` plain-text output."""
    import re
    adapters = []
    cur_name = None; cur_state = "DOWN"; cur_idx = 0; ip = None; mask = None

    for line in output.split("\n"):
        m = re.match(r"^(\d+):\s+(\S+).*state\s+(\S+)", line)
        if m:
            if cur_name and cur_name != "lo":
                adapters.append(NetworkAdapter(
                    name=cur_name, description=cur_name, status=cur_state,
                    if_index=cur_idx, ip_address=ip, subnet_mask=mask,
                    is_usb=any(kw in cur_name for kw in ["usb", "eth", "rndis"]),
                ))
            cur_idx = int(m.group(1)); cur_name = m.group(2).rstrip(":")
            cur_state = m.group(3).upper(); ip = None; mask = None
            continue
        m2 = re.match(r"\s+inet\s+([\d.]+)/(\d+)", line)
        if m2:
            ip = m2.group(1); mask = _prefix_to_mask(int(m2.group(2)))

    if cur_name and cur_name != "lo":
        adapters.append(NetworkAdapter(
            name=cur_name, description=cur_name, status=cur_state,
            if_index=cur_idx, ip_address=ip, subnet_mask=mask,
            is_usb=any(kw in cur_name for kw in ["usb", "eth", "rndis"]),
        ))
    return adapters


def detect_internet_adapter(adapters: List[NetworkAdapter]) -> Optional[NetworkAdapter]:
    """
    Find the adapter most likely connected to the internet.
    Tests connectivity for each connected adapter.
    """
    from .utils import run_powershell

    # First, filter to connected adapters that are not USB and not virtual
    candidates = [
        a for a in adapters
        if a.is_connected and not a.is_usb and not a.is_virtual
    ]

    # Test each candidate for internet connectivity
    for adapter in candidates:
        ps_script = f'''
        $result = Test-Connection -ComputerName 8.8.8.8 -Count 1 -Quiet -SourceIP "{adapter.ip_address}"
        if ($result) {{ Write-Output "true" }} else {{ Write-Output "false" }}
        '''
        returncode, stdout, _ = run_powershell(ps_script, timeout=10)
        if returncode == 0 and stdout.strip().lower() == 'true':
            adapter.has_internet = True
            return adapter

    # Fallback: return first connected non-USB adapter
    for adapter in candidates:
        return adapter

    # Last resort: any connected adapter
    for adapter in adapters:
        if adapter.is_connected:
            return adapter

    return None


def detect_usb_adapter(adapters: List[NetworkAdapter]) -> Optional[NetworkAdapter]:
    """Find the USB RNDIS / tethering network adapter."""
    # Priority: USB adapters that are up
    for adapter in adapters:
        if adapter.is_usb and adapter.status == 'Up':
            return adapter

    # Fallback: any USB adapter
    for adapter in adapters:
        if adapter.is_usb:
            return adapter

    return None


def get_adapter_by_name(adapters: List[NetworkAdapter], name: str) -> Optional[NetworkAdapter]:
    """Find adapter by name (partial match)."""
    name_lower = name.lower()
    for adapter in adapters:
        if name_lower == adapter.name.lower():
            return adapter
    for adapter in adapters:
        if name_lower in adapter.name.lower() or name_lower in adapter.description.lower():
            return adapter
    return None


def get_adapter_by_index(adapters: List[NetworkAdapter], if_index: int) -> Optional[NetworkAdapter]:
    """Find adapter by interface index."""
    for adapter in adapters:
        if adapter.if_index == if_index:
            return adapter
    return None


def set_static_ip(adapter_name: str, ip: str, mask: str) -> bool:
    """Set static IP (Windows PowerShell/netsh or Linux ip)."""
    from .utils import is_linux as _linux, is_windows as _win, run_shell

    # ---- Linux: ip addr ----
    if _linux():
        prefix = _mask_to_prefix(mask)
        import subprocess
        try:
            # Remove existing IPs
            subprocess.run(
                ["sudo", "ip", "addr", "flush", "dev", adapter_name],
                capture_output=True, timeout=10
            )
            # Assign new IP
            result = subprocess.run(
                ["sudo", "ip", "addr", "add", f"{ip}/{prefix}", "dev", adapter_name],
                capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=10
            )
            if result.returncode == 0:
                # Bring interface up
                subprocess.run(["sudo", "ip", "link", "set", adapter_name, "up"], timeout=5)
                logger.info("Set IP %s/%s on '%s' (ip)", ip, mask, adapter_name)
                return True
            logger.error("Linux ip addr failed: %s", result.stderr.strip())
            return False
        except Exception as e:
            logger.error("Error setting IP on '%s': %s", adapter_name, e)
            return False

    # ---- Windows ----
    if not _win():
        logger.error("Unsupported OS for set_static_ip")
        return False
    import subprocess
    from .utils import run_powershell

    # ---- Method 1: PowerShell New-NetIPAddress (most reliable) ----
    prefix = _mask_to_prefix(mask)
    ps_script = f'''
    $target = Get-NetAdapter -Name "{adapter_name}" -ErrorAction SilentlyContinue
    if (-not $target) {{
        Write-Output "ADAPTER_NOT_FOUND"
        exit 1
    }}

    # If the target IP is already used elsewhere, remove it first
    $conflict = Get-NetIPAddress -IPAddress "{ip}" -AddressFamily IPv4 -ErrorAction SilentlyContinue
    if ($conflict) {{
        Write-Output "Removing conflicting IP {ip} from $($conflict.InterfaceAlias)..."
        Remove-NetIPAddress -IPAddress "{ip}" -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue
    }}

    # Remove any existing IP on the target adapter
    $existing = Get-NetIPAddress -InterfaceIndex $target.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue
    if ($existing) {{
        Remove-NetIPAddress -InterfaceIndex $target.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue
    }}

    New-NetIPAddress -InterfaceIndex $target.ifIndex -IPAddress "{ip}" -PrefixLength {prefix} -ErrorAction Stop
    Write-Output "OK"
    '''
    returncode, stdout, stderr = run_powershell(ps_script, timeout=30)
    if returncode == 0 and 'OK' in stdout:
        logger.info("Set static IP %s/%s on '%s' (PowerShell)", ip, mask, adapter_name)
        return True

    ps_err = (stderr or stdout).strip()

    # ---- Method 2: netsh (older Windows compatibility) ----
    cmd = f'netsh interface ip set address name="{adapter_name}" source=static addr={ip} mask={mask}'
    try:
        result = subprocess.run(
            cmd, shell=True,
            capture_output=True, text=True,
            encoding='utf-8', errors='replace',
            timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        if result.returncode == 0:
            logger.info("Set static IP %s/%s on '%s' (netsh)", ip, mask, adapter_name)
            return True
        else:
            netsh_err = result.stderr.strip() or result.stdout.strip()
            logger.error("Failed to set IP on '%s'", adapter_name)
            logger.error("  PowerShell error: %s", ps_err)
            logger.error("  netsh error: %s", netsh_err)
            logger.error("  Try running as Administrator, or check adapter is not managed by another app.")
            return False
    except Exception as e:
        logger.error("Error setting IP on '%s': %s", adapter_name, e)
        logger.error("  PowerShell error: %s", ps_err)
        return False


def set_dhcp(adapter_name: str) -> bool:
    """Reset adapter to DHCP (Linux dhclient or Windows netsh)."""
    from .utils import is_linux as _linux
    import subprocess

    if _linux():
        try:
            subprocess.run(
                ["sudo", "dhclient", "-r", adapter_name],
                capture_output=True, timeout=15
            )
            subprocess.run(
                ["sudo", "dhclient", adapter_name],
                capture_output=True, timeout=15
            )
            logger.info("Reset '%s' to DHCP (dhclient)", adapter_name)
            return True
        except Exception as e:
            logger.error("DHCP reset failed on '%s': %s", adapter_name, e)
            return False
    import subprocess
    cmd = f'netsh interface ip set address name="{adapter_name}" source=dhcp'
    try:
        subprocess.run(cmd, shell=True, capture_output=True, timeout=30,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        logger.info("Reset '%s' to DHCP", adapter_name)
        return True
    except Exception as e:
        logger.error("Error resetting DHCP on '%s': %s", adapter_name, e)
        return False


def test_internet(source_ip: str) -> bool:
    """Test if internet is accessible through a specific source IP."""
    from .utils import run_powershell
    ps_script = f'''
    $r = Test-Connection -ComputerName 8.8.8.8 -Count 2 -Quiet -SourceIP "{source_ip}"
    if ($r) {{ Write-Output "OK" }} else {{ Write-Output "FAIL" }}
    '''
    returncode, stdout, _ = run_powershell(ps_script, timeout=15)
    return returncode == 0 and stdout.strip() == "OK"


# =========================================================================
#  Hardware rescan & phone detection helpers
# =========================================================================

def rescan_hardware() -> bool:
    """Trigger hardware rescan (Windows pnputil, Linux udev)."""
    from .utils import is_linux as _linux
    import subprocess

    if _linux():
        try:
            subprocess.run(["sudo", "udevadm", "trigger"], capture_output=True, timeout=10)
            subprocess.run(["sudo", "udevadm", "settle"], capture_output=True, timeout=10)
            logger.info("Linux udev rescan triggered")
            return True
        except Exception as e:
            logger.warning("Linux rescan failed: %s", e)
            return False
    import subprocess
    try:
        result = subprocess.run(
            ['pnputil', '/scan-devices'],
            capture_output=True, text=True,
            encoding='utf-8', errors='replace',
            timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        if result.returncode == 0:
            logger.info("Hardware rescan triggered successfully")
            return True
        else:
            logger.warning("Hardware rescan returned: %s", result.stderr.strip())
            # pnputil may fail, try devcon if available
            return _rescan_via_devcon()
    except FileNotFoundError:
        return _rescan_via_devcon()
    except Exception as e:
        logger.error("Hardware rescan failed: %s", e)
        return False


def _rescan_via_devcon() -> bool:
    """Fallback: try devcon.exe to rescan."""
    import subprocess
    for path in [
        r'C:\Windows\System32\devcon.exe',
        r'C:\Windows\SysWOW64\devcon.exe',
    ]:
        try:
            subprocess.run(
                [path, 'rescan'],
                capture_output=True, timeout=15,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            logger.info("Hardware rescan triggered via devcon")
            return True
        except Exception:
            continue
    return False


def detect_android_pnp_devices() -> List[str]:
    """Detect phone via PnP (Windows) or lsusb (Linux)."""
    from .utils import is_linux as _linux

    if _linux():
        import subprocess
        try:
            result = subprocess.run(
                ["lsusb"], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=10
            )
            if result.returncode == 0:
                devices = []
                for line in result.stdout.split("\n"):
                    low = line.lower()
                    if any(kw in low for kw in [
                        "android", "samsung", "xiaomi", "huawei", "oneplus",
                        "google", "pixel", "motorola", "oppo", "vivo", "realme",
                        "nokia", "sony", "lg", "htc", "zte", "lenovo", "asus",
                    ]):
                        devices.append(line.strip())
                return devices
        except Exception:
            pass
        return []
    from .utils import run_powershell
    ps_script = r'''
    Get-PnpDevice -PresentOnly -Class 'Net','AndroidUsb','Ports','USB' -ErrorAction SilentlyContinue |
        Where-Object {
            $_.FriendlyName -match 'Android|RNDIS|ADB|Tether|Phone|Samsung|Xiaomi|Huawei|OnePlus|Google|Pixel|Motorola|OPPO|Vivo|Realme|Nokia|Lenovo|Sony|LG|HTC|ZTE|Composite ADB|USB Composite|Modem'
        } |
        Select-Object -ExpandProperty FriendlyName
    '''
    returncode, stdout, stderr = run_powershell(ps_script, timeout=15)
    if returncode != 0 or not stdout:
        return []
    return [line.strip() for line in stdout.split('\n') if line.strip()]


def get_tethering_guide() -> str:
    """
    Return step-by-step instructions to enable USB tethering on the phone,
    so Windows can detect the RNDIS network adapter.
    """
    return """
    --- Phone USB Tethering Setup ---

    1. On your Android phone, open "Settings"
    2. Go to "Connections" (or "Network & Internet")
    3. Tap "Mobile Hotspot and Tethering"
    4. Enable "USB tethering"

       (If USB tethering is greyed out, connect the USB cable first.)

    5. Windows should now detect a new network adapter
       (e.g. "Remote NDIS Compatible Device" or "USB Ethernet/RNDIS")

    6. Click "Refresh" in this tool to see the new adapter.

    --- Alternative: ADB-only mode ---
    If USB tethering is not available on your phone:
    - Ensure "USB debugging" is enabled in Developer Options
    - Install ADB (Android Platform Tools)
    - The tool will configure the phone via ADB automatically
    """
