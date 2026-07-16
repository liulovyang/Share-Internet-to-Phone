#!/usr/bin/env python3
"""
Internet Sharing Tool - CLI Entry Point  (USB 网络共享工具 - 命令行入口)
Share your PC's internet connection to a phone via USB.
将电脑网络通过 USB 共享给手机等设备。

Usage / 用法:
    python main.py list               List all network adapters / 列出所有网络适配器
    python main.py start              Start sharing (auto-detect) / 自动检测并开始共享
    python main.py stop               Stop sharing / 停止共享
    python main.py status             Show current status / 查看当前状态
    python main.py gnirehtet-start    Start Gnirehtet relay / 启动 Gnirehtet 中继
    python main.py gnirehtet-stop     Stop Gnirehtet relay / 停止 Gnirehtet 中继
    python main.py gui                Launch graphical interface / 启动图形界面

Examples / 示例:
    python main.py start --source "Wi-Fi" --target "Remote NDIS"
    python main.py start --no-phone     Skip phone ADB config / 跳过手机 ADB 配置
"""

import sys
import os
import argparse
import logging

# Add parent directory to path for direct script execution
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.utils import ensure_admin, is_admin, find_adb_path
from src.network import (
    get_network_adapters, detect_internet_adapter, detect_usb_adapter,
    rescan_hardware, detect_android_pnp_devices, get_tethering_guide,
)
from src.core import InternetSharer, ShareStatus
from src.gnirehtet import GnirehtetRunner

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False):
    """Configure logging based on verbosity."""
    level = logging.DEBUG if verbose else logging.INFO
    fmt = '%(asctime)s [%(levelname)s] %(message)s' if verbose else '%(message)s'
    logging.basicConfig(level=level, format=fmt)


def cmd_list(args):
    """List all network adapters."""
    adapters = get_network_adapters()
    if not adapters:
        print("No network adapters found!")
        _show_phone_detection()
        return

    print("\n" + "=" * 80)
    print(f"{'Idx':>4}  {'Status':<12}  {'Name':<30}  {'IP Address':<16}  {'Type':<20}")
    print("=" * 80)

    for a in adapters:
        type_tags = []
        if a.is_usb: type_tags.append("USB")
        if a.is_virtual: type_tags.append("Virtual")
        if a.has_internet: type_tags.append("INTERNET")
        type_str = ", ".join(type_tags) if type_tags else "--"

        print(f"{a.if_index:>4}  {a.status:<12}  {a.name:<30}  {a.ip_address or 'N/A':<16}  {type_str:<20}")

    print("=" * 80)

    # Highlight recommendations
    internet = detect_internet_adapter(adapters)
    usb = detect_usb_adapter(adapters)

    if internet:
        print(f"[+] Detected internet adapter: {internet.name} ({internet.ip_address})")
    else:
        print("[!] No internet-connected adapter detected!")

    if usb:
        print(f"[+] Detected USB adapter:      {usb.name} ({usb.ip_address or 'no IP'})")
    else:
        print("[!] No USB network adapter detected!")
        _show_phone_detection()

    print()


def _show_phone_detection():
    """Check for phone PnP devices and show tethering instructions."""
    devices = detect_android_pnp_devices()
    if devices:
        print(f"[*] Phone hardware detected: {devices[0]}")
        print("    The phone is connected but no network adapter is active.")
        print("    You need to enable USB tethering on the phone.")
    else:
        print("[!] No phone detected via USB. Make sure:")
        print("    1. Phone is connected via USB cable")
        print("    2. USB debugging is enabled (Settings > Developer Options)")

    print(get_tethering_guide())


def cmd_start(args):
    """Start internet sharing."""
    # Ensure admin privileges
    if not is_admin():
        print("This operation requires administrator privileges.")
        print("Requesting elevation...")
        ensure_admin()
        return  # ensure_admin() will restart the script as admin

    sharer = InternetSharer()
    success = sharer.start(
        source_name=args.source,
        target_name=args.target,
        configure_phone=not args.no_phone
    )

    if success:
        print("\nInternet sharing is now active!")
        print(f"  Phone gateway: 192.168.137.1")
        print(f"  Phone IP:      192.168.137.2")
        print(f"  DNS:           8.8.8.8")
        print(f"\nRun 'python main.py stop' to stop sharing.")
    else:
        print("\nFailed to start internet sharing.")
        print("  Check the log messages above for details.")


def cmd_stop(args):
    """Stop internet sharing."""
    if not is_admin():
        print("This operation requires administrator privileges.")
        print("Requesting elevation...")
        ensure_admin()
        return

    sharer = InternetSharer()
    sharer.stop()
    print("\nInternet sharing stopped.")


def cmd_status(args):
    """Show current sharing status."""
    sharer = InternetSharer()
    status = sharer.status()

    print("\n" + "=" * 50)
    print("  INTERNET SHARING STATUS")
    print("=" * 50)
    print(f"  Status:        {status.message}")
    print(f"  NAT Enabled:   {'Yes' if status.nat_enabled else 'No'}")
    print(f"  IP Routing:    {'Yes' if status.routing_enabled else 'No'}")
    print(f"  Source:        {status.source_adapter or 'N/A'}")
    print(f"  Target:        {status.target_adapter or 'N/A'}")
    print(f"  Target IP:     {status.target_ip or 'N/A'}")
    print(f"  Phone:         {'Connected' if status.phone_connected else 'Not detected'}")
    if status.phone_ip:
        print(f"  Phone IP:      {status.phone_ip}")
    print("=" * 50)
    print()


def cmd_phone(args):
    """Show ADB phone info."""
    sharer = InternetSharer()
    adb = find_adb_path()

    print("\n--- ADB Status ---")
    if adb:
        print(f"[+] ADB found: {adb}")
    else:
        print("[!] ADB not found!")
        print("  Install Android SDK Platform Tools:")
        print("  https://developer.android.com/tools/releases/platform-tools")
        return

    devices = sharer.list_adb_devices()
    if devices:
        print(f"[+] Connected devices: {len(devices)}")
        for d in devices:
            print(f"  - {d}")
    else:
        print("[!] No devices connected.")
        print("  Enable USB debugging on your phone and connect via USB.")
    print()


def cmd_gui(args):
    """Launch the GUI."""
    try:
        from gui import main as gui_main
        gui_main()
    except ImportError as e:
        print(f"Failed to start GUI: {e}")
        print("Make sure gui.py exists in the project directory.")


def cmd_gnirehtet_start(args):
    """Start Gnirehtet relay."""
    runner = GnirehtetRunner()
    if not runner.is_available():
        print("[!] Gnirehtet or ADB not found.")
        print("    Place gnirehtet.exe in bin/ or install ADB.")
        return
    print("Starting Gnirehtet relay...")
    ok = runner.start()
    if ok:
        print("[+] Gnirehtet relay started — phone should have internet.")
    else:
        print("[!] Failed to start Gnirehtet.")


def cmd_gnirehtet_stop(args):
    """Stop Gnirehtet relay."""
    runner = GnirehtetRunner()
    runner.stop()
    print("[+] Gnirehtet relay stopped.")


def main():
    parser = argparse.ArgumentParser(
        description="Share PC internet to phone via USB / USB 网络共享工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples / 示例:
  python main.py list                  List all adapters / 列出所有适配器
  python main.py start                 Auto-detect and start sharing / 自动检测并开始共享
  python main.py start -s "Wi-Fi"      Specify source adapter / 指定源适配器
  python main.py stop                  Stop sharing / 停止共享
  python main.py status                Show status / 查看状态
  python main.py gnirehtet-start       Start Gnirehtet relay / 启动 Gnirehtet
  python main.py gui                   Launch GUI / 启动图形界面
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Commands / 命令')

    # list
    parser_list = subparsers.add_parser('list', help='List network adapters / 列出网络适配器')

    # start
    parser_start = subparsers.add_parser('start', help='Start internet sharing / 开始共享')
    parser_start.add_argument('-s', '--source', help='Source (internet) adapter name / 源适配器名称')
    parser_start.add_argument('-t', '--target', help='Target (USB) adapter name / 目标适配器名称')
    parser_start.add_argument('--no-phone', action='store_true',
                              help='Skip ADB phone configuration / 跳过 ADB 手机配置')

    # stop
    parser_stop = subparsers.add_parser('stop', help='Stop internet sharing / 停止共享')

    # status
    parser_status = subparsers.add_parser('status', help='Show sharing status / 查看状态')

    # phone
    parser_phone = subparsers.add_parser('phone', help='ADB phone status / ADB 手机状态')

    # gui
    parser_gui = subparsers.add_parser('gui', help='Launch GUI / 启动图形界面')

    # gnirehtet
    parser_gn_start = subparsers.add_parser('gnirehtet-start',
                                            help='Start Gnirehtet relay / 启动 Gnirehtet 中继')
    parser_gn_stop = subparsers.add_parser('gnirehtet-stop',
                                           help='Stop Gnirehtet relay / 停止 Gnirehtet 中继')

    # Global options
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose output / 详细输出')

    args = parser.parse_args()

    setup_logging(args.verbose)

    if args.command is None:
        parser.print_help()
        return

    # Route to handler
    handlers = {
        'list': cmd_list,
        'start': cmd_start,
        'stop': cmd_stop,
        'status': cmd_status,
        'phone': cmd_phone,
        'gui': cmd_gui,
        'gnirehtet-start': cmd_gnirehtet_start,
        'gnirehtet-stop': cmd_gnirehtet_stop,
    }

    handler = handlers.get(args.command)
    if handler:
        handler(args)


if __name__ == '__main__':
    main()
