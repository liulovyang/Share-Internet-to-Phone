"""
Utility functions for the Internet Sharing Tool.
Provides admin check, PowerShell execution, and registry management.
"""

import subprocess
import ctypes
import winreg
import sys
import os
import logging
from typing import Tuple, Optional

logger = logging.getLogger(__name__)


def is_admin() -> bool:
    """Check if the script is running with administrator privileges."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def ensure_admin():
    """If not running as admin, re-launch with elevation and exit current process."""
    if not is_admin():
        logger.info("Requesting administrator privileges...")
        script = sys.argv[0]
        params = ' '.join(f'"{a}"' if ' ' in a else a for a in sys.argv[1:])
        ret = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable,
            f'"{script}" {params}', None, 1
        )
        if ret <= 32:
            logger.error("Failed to obtain administrator privileges (error code: %d)", ret)
            sys.exit(1)
        sys.exit(0)


def run_powershell(command: str, timeout: int = 60) -> Tuple[int, str, str]:
    """
    Run a PowerShell command and return (returncode, stdout, stderr).
    Forces UTF-8 encoding for reliable non-ASCII handling.
    """
    # Force PowerShell to output UTF-8 so subprocess can decode it cleanly
    utf8_preamble = '[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; '
    try:
        result = subprocess.run(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
             '-Command', utf8_preamble + command],
            capture_output=True,
            text=True,
            encoding='utf-8', errors='replace',
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except subprocess.TimeoutExpired:
        logger.error("PowerShell command timed out after %d seconds", timeout)
        return -1, "", "Command timed out"
    except FileNotFoundError:
        logger.error("PowerShell not found. Are you running on Windows?")
        return -1, "", "PowerShell not found"
    except Exception as e:
        logger.error("PowerShell execution error: %s", e)
        return -1, "", str(e)


def run_cmd(command: str, timeout: int = 30) -> Tuple[int, str, str]:
    """Run a CMD command and return (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            command, shell=True,
            capture_output=True, text=True,
            encoding='utf-8', errors='replace',
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except subprocess.TimeoutExpired:
        logger.error("Command timed out after %d seconds", timeout)
        return -1, "", "Command timed out"
    except Exception as e:
        logger.error("Command execution error: %s", e)
        return -1, "", str(e)


def set_registry_dword(key_path: str, value_name: str, value: int) -> bool:
    """Set a DWORD value in the Windows registry."""
    try:
        # Parse hive and subkey
        hive_map = {
            'HKLM': winreg.HKEY_LOCAL_MACHINE,
            'HKEY_LOCAL_MACHINE': winreg.HKEY_LOCAL_MACHINE,
            'HKCU': winreg.HKEY_CURRENT_USER,
            'HKEY_CURRENT_USER': winreg.HKEY_CURRENT_USER,
        }
        parts = key_path.split('\\', 1)
        hive_name = parts[0]
        subkey = parts[1] if len(parts) > 1 else ''

        hive = hive_map.get(hive_name)
        if hive is None:
            logger.error("Unknown registry hive: %s", hive_name)
            return False

        key = winreg.OpenKey(hive, subkey, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, value_name, 0, winreg.REG_DWORD, value)
        winreg.CloseKey(key)
        return True
    except Exception as e:
        logger.error("Registry write error (%s\\%s): %s", key_path, value_name, e)
        return False


def get_registry_dword(key_path: str, value_name: str) -> Optional[int]:
    """Get a DWORD value from the Windows registry."""
    try:
        hive_map = {
            'HKLM': winreg.HKEY_LOCAL_MACHINE,
            'HKEY_LOCAL_MACHINE': winreg.HKEY_LOCAL_MACHINE,
            'HKCU': winreg.HKEY_CURRENT_USER,
            'HKEY_CURRENT_USER': winreg.HKEY_CURRENT_USER,
        }
        parts = key_path.split('\\', 1)
        hive_name = parts[0]
        subkey = parts[1] if len(parts) > 1 else ''

        hive = hive_map.get(hive_name)
        if hive is None:
            return None

        key = winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ)
        value, _ = winreg.QueryValueEx(key, value_name)
        winreg.CloseKey(key)
        return value
    except FileNotFoundError:
        return None
    except Exception:
        return None


def find_adb_path() -> Optional[str]:
    """Find the path to adb.exe on the system."""
    # Check common locations
    common_paths = [
        os.path.expandvars(r'%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe'),
        os.path.expandvars(r'%ANDROID_HOME%\platform-tools\adb.exe'),
        os.path.expandvars(r'%ANDROID_SDK_ROOT%\platform-tools\adb.exe'),
        r'C:\Android\Sdk\platform-tools\adb.exe',
        r'C:\platform-tools\adb.exe',
    ]

    for path in common_paths:
        if os.path.isfile(path):
            return path

    # Check if adb is in PATH
    returncode, stdout, _ = run_cmd('where adb 2>nul', timeout=5)
    if returncode == 0 and stdout:
        lines = stdout.strip().split('\n')
        return lines[0].strip()

    return None


# =========================================================================
#  Platform helpers
# =========================================================================
import platform as _platform

_IS_WINDOWS = _platform.system() == "Windows"
_IS_LINUX   = _platform.system() == "Linux"


def is_windows() -> bool:
    return _IS_WINDOWS


def is_linux() -> bool:
    return _IS_LINUX


def run_shell(command: str, timeout: int = 30) -> Tuple[int, str, str]:
    """Run a shell command (platform-aware: PowerShell on Windows, bash on Linux)."""
    if _IS_WINDOWS:
        return run_powershell(command, timeout)
    else:
        return run_cmd(command, timeout)


def get_adb_path() -> Optional[str]:
    """Cross-platform ADB discovery."""
    # Check PATH first
    import shutil
    adb = shutil.which("adb")
    if adb:
        return adb

    if _IS_WINDOWS:
        return find_adb_path()

    # Linux common locations
    for p in [
        os.path.expanduser("~/Android/Sdk/platform-tools/adb"),
        "/usr/lib/android-sdk/platform-tools/adb",
        "/usr/bin/adb",
    ]:
        if os.path.isfile(p):
            return p

    return None
