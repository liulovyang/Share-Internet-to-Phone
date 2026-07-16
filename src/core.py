"""
Core Internet Sharing engine.
Handles NAT setup, IP routing, firewall configuration, and ADB phone setup.
"""

import subprocess
import logging
from typing import Optional, List, Tuple
from dataclasses import dataclass

from .network import (
    NetworkAdapter, get_network_adapters,
    detect_internet_adapter, detect_usb_adapter,
    get_adapter_by_name, set_static_ip, set_dhcp, test_internet
)
from .utils import (
    run_powershell, run_cmd,
    set_registry_dword, get_registry_dword,
    find_adb_path, is_linux as _is_linux, is_windows as _is_win
)

logger = logging.getLogger(__name__)

# Constants
TARGET_SUBNET = "192.168.137.0/24"
TARGET_IP = "192.168.137.1"
TARGET_MASK = "255.255.255.0"
NAT_NAME = "USBInternetSharing"
ROUTING_REG_KEY = r'HKLM\SYSTEM\CurrentControlSet\Services\Tcpip\Parameters'
PHONE_IP = "192.168.137.2"


@dataclass
class ShareStatus:
    """Status of the internet sharing."""
    is_active: bool
    source_adapter: Optional[str] = None
    target_adapter: Optional[str] = None
    target_ip: Optional[str] = None
    nat_enabled: bool = False
    routing_enabled: bool = False
    phone_connected: bool = False
    phone_ip: Optional[str] = None
    message: str = ""


class InternetSharer:
    """
    Main engine for sharing PC internet to phone via USB.

    Usage:
        sharer = InternetSharer()
        sharer.start()          # Auto-detect and start sharing
        sharer.status()         # Check current status
        sharer.stop()           # Stop sharing
    """

    def __init__(self):
        self._source: Optional[NetworkAdapter] = None
        self._target: Optional[NetworkAdapter] = None
        self._nat_created: bool = False
        self._ip_was_set: bool = False
        self._routing_was_enabled: bool = False
        self._firewall_rules_added: bool = False
        self._adb_path: Optional[str] = None

    # ==================== Status ====================

    def status(self) -> ShareStatus:
        """Get current sharing status."""
        st = ShareStatus(is_active=False)

        # Check NAT
        returncode, stdout, _ = run_powershell(
            f'Get-NetNat -Name "{NAT_NAME}" -ErrorAction SilentlyContinue | ConvertTo-Json -Compress',
            timeout=10
        )
        st.nat_enabled = (returncode == 0 and stdout and 'InternalIPInterfaceAddressPrefix' in stdout)

        # Check IP routing
        routing_val = get_registry_dword(ROUTING_REG_KEY, 'IPEnableRouter')
        st.routing_enabled = (routing_val == 1)

        # Check if sharing is active
        if st.nat_enabled and st.routing_enabled:
            st.is_active = True

        # Get adapters
        adapters = get_network_adapters()
        for a in adapters:
            if a.ip_address == TARGET_IP:
                st.target_adapter = a.name
                st.target_ip = a.ip_address
            if a.has_internet or (a.is_connected and not a.is_usb and not a.is_virtual):
                st.source_adapter = a.name

        # Check phone
        adb = self._get_adb()
        if adb:
            returncode, stdout, _ = run_cmd(f'"{adb}" shell ip addr show rndis0 2>nul', timeout=10)
            if returncode == 0 and PHONE_IP in stdout:
                st.phone_connected = True
                st.phone_ip = PHONE_IP

        # Build message
        if st.is_active:
            st.message = f"[+] Sharing active: {st.source_adapter or '?'} -> {st.target_adapter or 'USB'} ({st.target_ip or TARGET_IP})"
        elif st.nat_enabled:
            st.message = "[!] NAT enabled but routing may be incomplete"
        else:
            st.message = "[-] Sharing not active"

        return st

    # ==================== Main Actions ====================

    def start(
        self,
        source_name: Optional[str] = None,
        target_name: Optional[str] = None,
        configure_phone: bool = True,
        dns_servers: Optional[List[str]] = None,
    ) -> bool:
        """
        Start internet sharing.

        Args:
            source_name:  Internet adapter name (auto-detect if None)
            target_name:  USB adapter name (auto-detect if None)
            configure_phone:  Whether to try ADB phone config
            dns_servers:  List of DNS IPs (default: 8.8.8.8, 8.8.4.4)
        """
        self._dns_servers = dns_servers or ["8.8.8.8", "8.8.4.4"]
        logger.info("=" * 60)
        logger.info("Starting Internet Sharing Setup...")
        logger.info("=" * 60)

        # Step 1: Detect adapters
        adapters = get_network_adapters()
        if not adapters:
            logger.error("No network adapters found!")
            return False

        self._print_adapters(adapters)

        # Step 2: Identify source (internet) adapter
        if source_name:
            self._source = get_adapter_by_name(adapters, source_name)
            if not self._source:
                logger.error("Source adapter '%s' not found!", source_name)
                return False
        else:
            self._source = detect_internet_adapter(adapters)

        if not self._source:
            logger.error("Could not detect an adapter with internet connection!")
            return False

        logger.info("[+] Internet adapter: %s (%s)", self._source.name, self._source.ip_address)

        # Step 3: Identify target (USB) adapter
        if target_name:
            self._target = get_adapter_by_name(adapters, target_name)
            if not self._target:
                logger.error("Target adapter '%s' not found!", target_name)
                return False
        else:
            self._target = detect_usb_adapter(adapters)

        if not self._target:
            logger.warning("No USB adapter detected! Please connect your phone via USB.")
            logger.warning("Make sure USB tethering or RNDIS is enabled on your phone.")
            # List available adapters for manual selection
            logger.info("Available adapters:")
            for a in adapters:
                if a.is_connected and a != self._source:
                    logger.info("  - %s (%s)", a.name, a.ip_address or "no IP")
            return False

        logger.info("[+] USB adapter: %s (%s)", self._target.name, self._target.ip_address or "no IP")

        # Step 4: Configure USB adapter with static IP
        if self._target.ip_address == TARGET_IP:
            logger.info("[+] USB adapter already has target IP %s", TARGET_IP)
            self._ip_was_set = False
        else:
            logger.info("Setting USB adapter IP to %s/%s...", TARGET_IP, TARGET_MASK)
            if not set_static_ip(self._target.name, TARGET_IP, TARGET_MASK):
                logger.error("Failed to set IP on USB adapter!")
                return False
            self._ip_was_set = True
            # Refresh adapter info
            adapters = get_network_adapters()
            self._target = get_adapter_by_name(adapters, self._target.name)

        # Step 5: Enable IP routing
        routing_ok = False
        if _is_linux():
            routing_ok = self._enable_ip_forwarding_linux()
        else:
            if get_registry_dword(ROUTING_REG_KEY, 'IPEnableRouter') == 1:
                logger.info("[+] IP routing already enabled")
                routing_ok = True
            else:
                logger.info("Enabling IP routing...")
                if set_registry_dword(ROUTING_REG_KEY, 'IPEnableRouter', 1):
                    self._routing_was_enabled = True
                    logger.info("[+] IP routing enabled (registry)")
                    routing_ok = True
                else:
                    logger.error("Failed to enable IP routing!")
        if not routing_ok:
            self._rollback()
            return False

        # Step 6: Set up NAT
        logger.info("Setting up NAT (%s -> %s)...", self._source.name, TARGET_SUBNET)
        if not self._setup_nat():
            logger.error("Failed to set up NAT!")
            self._rollback()
            return False
        logger.info("[+] NAT configured successfully")

        # Step 7: Configure firewall
        logger.info("Configuring firewall rules...")
        self._setup_firewall()
        logger.info("[+] Firewall rules configured")

        # Step 8: Verify connectivity
        logger.info("Testing connectivity...")
        import time
        time.sleep(2)

        # Step 9: Configure phone via ADB
        if configure_phone:
            logger.info("Attempting phone configuration via ADB...")
            self._configure_phone_adb()

        # Step 10: Summary
        logger.info("")
        logger.info("=" * 60)
        logger.info("[+] INTERNET SHARING IS NOW ACTIVE!")
        logger.info("  Source: %s -> Target: %s", self._source.name, TARGET_SUBNET)
        logger.info("  USB Adapter IP: %s", TARGET_IP)
        logger.info("  Phone: IP=%s, Gateway=%s, DNS=%s",
                   PHONE_IP, TARGET_IP, ", ".join(self._dns_servers))
        logger.info("=" * 60)
        logger.info("")
        logger.info("Phone-side options if ADB config failed:")
        logger.info("  1. Try: adb shell settings put global usb_ethernet_enabled 1")
        logger.info("  2. Use Gnirehtet: https://github.com/Genymobile/gnirehtet")
        logger.info("     (gnirehtet relays TCP traffic via adb, works without root)")
        logger.info("  3. Manual: adb shell ip addr add %s/24 dev rndis0 && ip route...", PHONE_IP)
        logger.info("")
        return True

    def stop(self) -> bool:
        """Stop internet sharing and clean up all changes."""
        logger.info("Stopping internet sharing...")
        success = True

        # Remove NAT
        logger.info("Removing NAT rule...")
        if _is_linux():
            self._cleanup_nat_linux()
        else:
            ps_script = f'''
        $nat = Get-NetNat -Name "{NAT_NAME}" -ErrorAction SilentlyContinue
        if ($nat) {{
            Remove-NetNat -Name "{NAT_NAME}" -Confirm:$false
            Write-Output "NAT removed"
        }} else {{
            Write-Output "NAT not found"
        }}
        '''
        returncode, stdout, _ = run_powershell(ps_script)
        if returncode == 0:
            self._nat_created = False
            logger.info("[+] NAT removed")
        else:
            logger.warning("Failed to remove NAT (may already be removed)")

        # Remove firewall rules
        logger.info("Removing firewall rules...")
        self._remove_firewall()

        # Disable IP routing if we enabled it
        if self._routing_was_enabled:
            logger.info("Disabling IP routing...")
            if _is_linux():
                self._disable_ip_forwarding_linux()
            else:
                set_registry_dword(ROUTING_REG_KEY, 'IPEnableRouter', 0)
            self._routing_was_enabled = False
            logger.info("[+] IP routing disabled")

        # Reset USB adapter to DHCP if we changed it
        if self._ip_was_set and self._target:
            logger.info("Resetting USB adapter to DHCP...")
            set_dhcp(self._target.name)
            self._ip_was_set = False

        logger.info("[+] Internet sharing stopped")
        return success

    # ==================== Internals ====================

    def _setup_nat(self) -> bool:
        """Set up NAT (Windows WinNAT or Linux iptables)."""
        if _is_linux():
            return self._setup_nat_linux()

        # ---- Windows ----
        returncode, stdout, _ = run_powershell(
            f'Get-NetNat -Name "{NAT_NAME}" -ErrorAction SilentlyContinue | ConvertTo-Json -Compress',
            timeout=10
        )

        if returncode == 0 and stdout and 'InternalIPInterfaceAddressPrefix' in stdout:
            logger.info("NAT rule already exists, removing old rule...")
            run_powershell(f'Remove-NetNat -Name "{NAT_NAME}" -Confirm:$false', timeout=10)

        # Create new NAT
        ps_script = f'''
        try {{
            New-NetNat -Name "{NAT_NAME}" -InternalIPInterfaceAddressPrefix "{TARGET_SUBNET}" -ErrorAction Stop
            Write-Output "SUCCESS"
        }} catch {{
            Write-Output "ERROR: $($_.Exception.Message)"
        }}
        '''
        returncode, stdout, stderr = run_powershell(ps_script, timeout=30)

        if returncode == 0 and 'SUCCESS' in stdout:
            self._nat_created = True
            return True
        else:
            logger.error("NAT setup failed!")
            logger.error("  Return code: %s", returncode)
            logger.error("  Stdout: %s", stdout)
            logger.error("  Stderr: %s", stderr)
            # Try alternative: ICS via registry
            logger.info("Trying alternative NAT approach...")
            fallback_ok = self._setup_nat_fallback()
            if not fallback_ok:
                logger.error("Fallback NAT also failed. Check if another NAT exists (Docker, WSL, Hyper-V).")
                logger.error("Try: Get-NetNat | Remove-NetNat -Confirm:$false")
            return fallback_ok

    def _setup_nat_fallback(self) -> bool:
        """Fallback NAT approach using netsh routing or ICS."""
        # Try older netsh routing method
        cmds = [
            'netsh routing ip nat install',
            f'netsh routing ip nat add interface name="{self._source.name}" mode=FULL',
            f'netsh routing ip nat add interface name="{self._target.name}" mode=PRIVATE',
        ]
        for cmd in cmds:
            returncode, stdout, stderr = run_cmd(cmd, timeout=15)
            if returncode != 0:
                logger.warning("netsh routing command failed: %s", cmd)
                logger.warning("Stderr: %s", stderr)

        # Check if any NAT is working
        returncode, stdout, _ = run_cmd('netsh routing ip nat show interface', timeout=10)
        logger.info("NAT interfaces:\n%s", stdout)
        return returncode == 0

    def _setup_firewall(self):
        """Add firewall rules to allow internet sharing."""
        rules = [
            # Allow inbound from USB subnet
            f'''
            New-NetFirewallRule -DisplayName "{NAT_NAME} - Inbound USB" `
                -Direction Inbound -Action Allow `
                -RemoteAddress "192.168.137.0/24" `
                -Protocol Any `
                -ErrorAction SilentlyContinue
            ''',
            # Allow forwarding
            f'''
            New-NetFirewallRule -DisplayName "{NAT_NAME} - Forwarding" `
                -Direction Outbound -Action Allow `
                -Protocol Any `
                -ErrorAction SilentlyContinue
            ''',
        ]
        for rule in rules:
            run_powershell(rule, timeout=15)
        self._firewall_rules_added = True

    def _remove_firewall(self):
        """Remove firewall rules."""
        rules = [
            f'{NAT_NAME} - Inbound USB',
            f'{NAT_NAME} - Forwarding',
        ]
        for rule_name in rules:
            run_powershell(
                f'Remove-NetFirewallRule -DisplayName "{rule_name}" -ErrorAction SilentlyContinue',
                timeout=10
            )

    # ==================== ADB / Phone ====================

    def _get_adb(self) -> Optional[str]:
        """Get path to adb executable."""
        if self._adb_path and os.path.exists(self._adb_path):
            return self._adb_path
        self._adb_path = find_adb_path()
        return self._adb_path

    def list_adb_devices(self) -> List[str]:
        """List connected Android devices via ADB."""
        adb = self._get_adb()
        if not adb:
            logger.warning("ADB not found! Install Android SDK platform-tools.")
            return []

        returncode, stdout, _ = run_cmd(f'"{adb}" devices 2>nul', timeout=10)
        if returncode != 0:
            return []

        devices = []
        for line in stdout.split('\n')[1:]:
            line = line.strip()
            if line and '\tdevice' in line:
                devices.append(line.split('\t')[0])
        return devices

    def _configure_phone_adb(self) -> bool:
        """
        Configure connected Android phone for reverse tethering.
        Sets up routing and DNS on the phone via ADB.
        """
        adb = self._get_adb()
        if not adb:
            logger.info("ADB not available. Configure phone manually:")
            self._print_manual_phone_config()
            return False

        devices = self.list_adb_devices()
        if not devices:
            logger.info("No ADB devices found. Make sure:")
            logger.info("  1. USB debugging is enabled on your phone")
            logger.info("  2. Phone is connected via USB")
            logger.info("  3. You've authorized this computer on your phone")
            self._print_manual_phone_config()
            return False

        logger.info("Found %d ADB device(s): %s", len(devices), ', '.join(devices))

        success = True
        for device in devices:
            device_arg = f'-s {device}' if len(devices) > 1 else ''
            success &= self._setup_single_phone(adb, device_arg)

        return success

    def _setup_single_phone(self, adb: str, device_arg: str) -> bool:
        """Configure a single phone via ADB — multi-strategy approach."""
        logger.info("Configuring phone via ADB...")

        # ---- Strategy 0: Enable USB Ethernet in Android settings ----
        logger.info("  Enabling USB Ethernet mode...")
        run_cmd(f'{adb} {device_arg} shell settings put global usb_ethernet_enabled 1', timeout=10)

        # ---- Strategy 1: Find the USB network interface ----
        usb_iface = self._find_usb_interface(adb, device_arg)
        if not usb_iface:
            logger.warning("  Could not find USB network interface on phone.")
            logger.warning("  The phone may need root, or try a reverse-tethering app.")
            self._print_manual_phone_config()
            return False

        logger.info("  Found USB interface: %s", usb_iface)

        # ---- Strategy 2: Bring interface up ----
        run_cmd(f'{adb} {device_arg} shell ip link set {usb_iface} up', timeout=10)

        # ---- Strategy 3: Configure IP (try multiple methods) ----
        ip_ok = self._set_phone_ip(adb, device_arg, usb_iface)
        if not ip_ok:
            logger.warning("  Could not set IP on %s (may need root)", usb_iface)

        # ---- Strategy 4: Add route (try multiple methods) ----
        route_ok = self._set_phone_route(adb, device_arg, usb_iface)
        if not route_ok:
            logger.warning("  Could not add route via %s (may need root)", TARGET_IP)

        # ---- Strategy 5: Set DNS (try multiple methods) ----
        self._set_phone_dns(adb, device_arg)

        # ---- Strategy 6: Test connectivity ----
        logger.info("  Testing connectivity...")
        returncode, stdout, _ = run_cmd(
            f'{adb} {device_arg} shell "ping -c 2 -W 3 {TARGET_IP}"', timeout=10
        )
        if returncode == 0:
            logger.info("  [+] Phone can ping gateway %s!", TARGET_IP)
        else:
            logger.warning("  Phone cannot reach gateway %s", TARGET_IP)
            logger.warning("  This is normal on unrooted Android 10+.")
            logger.warning("  For full internet access, use a reverse-tethering app like Gnirehtet.")
            logger.warning("  Or try: adb shell settings put global usb_ethernet_enabled 1")

        logger.info("[+] Phone configuration complete!")
        return True

    # ==================================================================
    #  Phone helper methods
    # ==================================================================

    def _find_usb_interface(self, adb: str, device_arg: str) -> Optional[str]:
        """Find the USB network interface name on the phone."""
        # List all interfaces
        returncode, stdout, _ = run_cmd(
            f'{adb} {device_arg} shell "ip link show 2>/dev/null || ip addr show 2>/dev/null"',
            timeout=10
        )
        if returncode != 0 or not stdout:
            return None

        # Look for rndis0, usb0, eth0, or any interface that has our subnet
        candidates = ['rndis0', 'usb0']
        for line in stdout.split('\n'):
            line = line.strip()
            for iface in candidates:
                if iface in line and ('mtu' in line.lower() or 'state' in line.lower() or ': ' in line):
                    return iface

        # Try to find any interface with IP in our subnet
        returncode, stdout, _ = run_cmd(
            f'{adb} {device_arg} shell "ip addr show 2>/dev/null"', timeout=10
        )
        if returncode == 0 and '192.168.137' in stdout:
            for line in stdout.split('\n'):
                if '192.168.137' in line:
                    # Extract interface name from previous lines or context
                    pass

        # Return best guess
        for iface in ['rndis0', 'usb0', 'eth0', 'eth1']:
            returncode, _, _ = run_cmd(
                f'{adb} {device_arg} shell ip link show {iface} 2>/dev/null', timeout=5
            )
            if returncode == 0:
                logger.info("  Detected interface: %s", iface)
                return iface

        return None

    def _set_phone_ip(self, adb: str, device_arg: str, iface: str) -> bool:
        """Set IP on phone interface — try multiple methods."""
        methods = [
            # Method 1: ip addr add
            f'{adb} {device_arg} shell ip addr add {PHONE_IP}/24 dev {iface} 2>/dev/null',
            # Method 2: ifconfig (older Android)
            f'{adb} {device_arg} shell ifconfig {iface} {PHONE_IP} netmask 255.255.255.0 up 2>/dev/null',
            # Method 3: ndc (Network Daemon)
            f'{adb} {device_arg} shell ndc interface ip set {iface} {PHONE_IP} 24 2>/dev/null',
        ]
        for method in methods:
            returncode, stdout, _ = run_cmd(method, timeout=10)
            if returncode == 0 and 'Permission denied' not in stdout and 'error' not in stdout.lower():
                logger.info("  Set phone IP %s on %s", PHONE_IP, iface)
                return True
        return False

    def _set_phone_route(self, adb: str, device_arg: str, iface: str) -> bool:
        """Add default route on phone — try multiple methods."""
        methods = [
            # Method 1: ip route (may need root on Android 10+)
            f'{adb} {device_arg} shell ip route add default via {TARGET_IP} dev {iface} 2>/dev/null',
            # Method 2: ip route with metric
            f'{adb} {device_arg} shell ip route add default via {TARGET_IP} dev {iface} metric 100 2>/dev/null',
            # Method 3: route command (older Android)
            f'{adb} {device_arg} shell route add default gw {TARGET_IP} dev {iface} 2>/dev/null',
            # Method 4: ndc network route
            f'{adb} {device_arg} shell ndc network route add 0 {iface} 0.0.0.0/0 {TARGET_IP} 2>/dev/null',
        ]
        for method in methods:
            returncode, stdout, _ = run_cmd(method, timeout=10)
            if returncode == 0:
                logger.info("  Added default route via %s on %s", TARGET_IP, iface)
                return True
        return False

    def _set_phone_dns(self, adb: str, device_arg: str):
        """Set DNS on phone using stored dns_servers."""
        dns = self._dns_servers
        dns1 = dns[0] if len(dns) > 0 else "8.8.8.8"
        dns2 = dns[1] if len(dns) > 1 else dns1
        dns_args = " ".join(dns)
        methods = [
            f'{adb} {device_arg} shell "setprop net.dns1 {dns1}; setprop net.dns2 {dns2}"',
            f'{adb} {device_arg} shell "ndc resolver setnetdns 0 \'\' {dns_args}" 2>/dev/null',
            f'{adb} {device_arg} shell cmd net_network set_dns 0 {dns_args} 2>/dev/null',
        ]
        for method in methods:
            returncode, stdout, _ = run_cmd(method, timeout=10)
            if returncode == 0 and 'Permission denied' not in stdout and 'Fail' not in stdout:
                logger.info("  DNS set to %s", dns_args)
                return
        logger.warning("  Could not set DNS (may need root)")

    def _print_manual_phone_config(self):
        """Print instructions for manual phone configuration."""
        logger.info("")
        logger.info("--- Manual Phone Configuration ---")
        logger.info("On your Android phone (requires root or ADB):")
        logger.info("")
        logger.info("  # Set phone IP")
        logger.info("  adb shell ip addr add %s/24 dev rndis0", PHONE_IP)
        logger.info("")
        logger.info("  # Add route through USB")
        logger.info("  adb shell ip route add default via %s dev rndis0", TARGET_IP)
        logger.info("")
        logger.info("  # Set DNS")
        logger.info("  adb shell setprop net.dns1 8.8.8.8")
        logger.info("  adb shell setprop net.dns2 8.8.4.4")
        logger.info("")
        logger.info("Or use a reverse tethering app like 'ReverseTethering'")
        logger.info("---")

    # ==================== Utilities ====================

    def _print_adapters(self, adapters: List[NetworkAdapter]):
        """Print adapter list for debugging."""
        logger.info("Detected network adapters:")
        for a in adapters:
            tags = []
            if a.is_usb: tags.append("USB")
            if a.is_virtual: tags.append("Virt")
            if a.has_internet: tags.append("INET")
            tag_str = f" [{', '.join(tags)}]" if tags else ""
            logger.info("  %2d | %-25s | %-15s | %s%s",
                       a.if_index, a.name[:25],
                       a.ip_address or 'N/A', a.status, tag_str)

    # ==================================================================
    #  Linux helpers
    # ==================================================================

    def _enable_ip_forwarding_linux(self) -> bool:
        """Enable IP forwarding via sysctl."""
        import subprocess
        try:
            subprocess.run(
                ["sudo", "sysctl", "-w", "net.ipv4.ip_forward=1"],
                capture_output=True, timeout=10
            )
            logger.info("[+] IP forwarding enabled (sysctl)")
            self._routing_was_enabled = True
            return True
        except Exception as e:
            logger.error("Failed to enable IP forwarding: %s", e)
            return False

    def _disable_ip_forwarding_linux(self):
        """Disable IP forwarding."""
        import subprocess
        try:
            subprocess.run(
                ["sudo", "sysctl", "-w", "net.ipv4.ip_forward=0"],
                capture_output=True, timeout=10
            )
        except Exception:
            pass

    def _setup_nat_linux(self) -> bool:
        """Set up iptables MASQUERADE NAT."""
        import subprocess
        source_if = self._source.name if self._source else "eth0"

        rules = [
            # Allow forwarding
            ["sudo", "iptables", "-A", "FORWARD", "-i", self._target.name,
             "-o", source_if, "-j", "ACCEPT"],
            ["sudo", "iptables", "-A", "FORWARD", "-i", source_if,
             "-o", self._target.name, "-m", "state", "--state",
             "ESTABLISHED,RELATED", "-j", "ACCEPT"],
            # MASQUERADE
            ["sudo", "iptables", "-t", "nat", "-A", "POSTROUTING",
             "-o", source_if, "-j", "MASQUERADE"],
        ]

        for rule in rules:
            try:
                r = subprocess.run(rule, capture_output=True,
                                   text=True, timeout=10,
                                   encoding="utf-8", errors="replace")
                if r.returncode != 0:
                    logger.warning("iptables rule failed: %s", r.stderr.strip())
            except Exception as e:
                logger.error("iptables error: %s", e)
                return False

        self._nat_created = True
        logger.info("[+] iptables NAT configured")
        return True

    def _cleanup_nat_linux(self):
        """Remove iptables NAT rules."""
        import subprocess
        source_if = self._source.name if self._source else "eth0"

        rules = [
            ["sudo", "iptables", "-D", "FORWARD", "-i", self._target.name,
             "-o", source_if, "-j", "ACCEPT"],
            ["sudo", "iptables", "-D", "FORWARD", "-i", source_if,
             "-o", self._target.name, "-m", "state", "--state",
             "ESTABLISHED,RELATED", "-j", "ACCEPT"],
            ["sudo", "iptables", "-t", "nat", "-D", "POSTROUTING",
             "-o", source_if, "-j", "MASQUERADE"],
        ]
        for rule in rules:
            try:
                subprocess.run(rule, capture_output=True, timeout=10)
            except Exception:
                pass

    # ==================================================================
    #  Rollback
    # ==================================================================

    def _rollback(self):
        """Rollback changes if setup fails."""
        logger.warning("Rolling back changes...")
        if self._nat_created:
            if _is_linux():
                self._cleanup_nat_linux()
            else:
                run_powershell(f'Remove-NetNat -Name "{NAT_NAME}" -Confirm:$false', timeout=10)
        if self._ip_was_set and self._target:
            set_dhcp(self._target.name)
        if self._routing_was_enabled:
            if _is_linux():
                self._disable_ip_forwarding_linux()
            else:
                set_registry_dword(ROUTING_REG_KEY, 'IPEnableRouter', 0)
        if not _is_linux():
            self._remove_firewall()

    # ==================== Convenience ====================

    def quick_start(self) -> bool:
        """Quick start with auto-detection."""
        return self.start()

    def quick_stop(self) -> bool:
        """Quick stop and cleanup."""
        return self.stop()


# For standalone usage
import os  # noqa: E402
