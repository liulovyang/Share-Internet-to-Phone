#!/usr/bin/env python3
"""
Setup / Installer for Internet Sharing Tool (USB 网络共享工具)
==============================================================

This script handles:                             本脚本负责：
  1. OS detection (Windows / Linux)              OS 检测
  2. Python version check & auto-install         Python 版本检测与自动安装
  3. ADB / Platform Tools download & setup       ADB 平台工具下载安装
  4. Dependency installation                     依赖安装
  5. Desktop / Start Menu shortcut creation      桌面快捷方式创建
  6. Gnirehtet binary permission fix (Linux)     Gnirehtet 二进制权限修复

Windows: 本脚本全自动处理
Linux:   请使用 setup_linux.sh 代替
"""

import sys
import os
import subprocess
import platform
import urllib.request
import tempfile
import shutil
import logging
import zipfile
import hashlib
import ctypes
import locale as _locale
from pathlib import Path

# ===========================================================================
# ADB Download configuration
# ===========================================================================

# Multiple mirrors — ordered by preference
ADB_MIRRORS = [
    ("Official Google", "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"),
    ("TUNA (Tsinghua)", "https://mirrors.tuna.tsinghua.edu.cn/google-android/repository/platform-tools-latest-windows.zip"),
    ("Rainyun OSS",      "https://mus.cn-sy1.rains3.com/photo/platform-tools-latest-windows.zip"),
]

# Default ADB install directory
ADB_INSTALL_DIR = Path("C:/platform-tools")

# Known SHA256 for platform-tools (update when Google releases new version)
# Set to None to skip verification
ADB_EXPECTED_SHA256 = None  # SHA256 changes per release; set to skip or provide a value

# GitHub repo URL for self-update / fresh install
REPO_DOWNLOAD_URL = "https://github.com/liulovyang/Share-Internet-with-Phone/archive/refs/heads/main.zip"
# ===========================================================================

EN = {
    # Banner
    "banner_line": "Internet Sharing Tool — Setup",
    # OS
    "win_setup_title": "=== Windows Setup ===",
    "unsupported_os": "Unsupported operating system: {0}\nThis tool supports Windows & Linux only.",
    # Python
    "py_ok": "Python {0}.{1}.{2} — OK.",
    "py_too_old": "Python {0}.{1} detected — minimum required is {2}.{3}.",
    "py_installing": "Attempting to install Python automatically ...",
    "py_downloading": "Downloading Python from {0} ...",
    "py_download_fail": "Failed to download Python installer: {0}",
    "py_running_installer": "Running Python installer (this may take a few minutes) ...",
    "py_installer_error": "Python installer exited with error: {0}",
    "py_installer_timeout": "Python installer timed out.",
    "py_install_ok": "Python installation completed.",
    "py_auto_fail": "Automatic Python installation failed.\nPlease install Python {0}.{1}+ manually from https://www.python.org/downloads/",
    "py_using_new": "Using newly installed Python: {0}",
    "py_still_old": "Python version still too old after install attempt.",
    # Dependencies
    "dep_not_found": "requirements.txt not found — skipping dependency install.",
    "dep_installing": "Installing dependencies from {0} ...",
    "dep_ok": "Dependencies installed successfully.",
    "dep_fail": "pip install failed: {0}",
    # ADB
    "adb_title": "--- ADB / Platform Tools Setup ---",
    "adb_found": "ADB already installed: {0}",
    "adb_not_found": "ADB not found. Will download Android Platform Tools.",
    "adb_select_mirror": "Select a download mirror:",
    "adb_mirror_prompt": "Enter choice (1-{0}) or press Enter for mirror 1: ",
    "adb_downloading": "Downloading platform-tools from {0} ...",
    "adb_download_ok": "Downloaded platform-tools: {0}",
    "adb_download_fail": "Failed to download platform-tools: {0}",
    "adb_sha_skip": "SHA256 verification skipped (no expected hash configured).",
    "adb_sha_ok": "SHA256 checksum verified.",
    "adb_sha_mismatch": "SHA256 mismatch! Expected {0}, got {1}. File may be corrupted.",
    "adb_sha_fail": "SHA256 verification error: {0}",
    "adb_extracting": "Extracting platform-tools to {0} ...",
    "adb_extract_ok": "Platform-tools extracted: {0}",
    "adb_extract_no_adb": "ADB executable not found after extraction.",
    "adb_extract_fail": "Failed to extract platform-tools: {0}",
    "adb_path_exists": "ADB path already in system PATH.",
    "adb_path_added": "Added to system PATH: {0}",
    "adb_path_fail": "Failed to update system PATH: {0}",
    "adb_verify_ok": "ADB is working correctly.",
    "adb_verify_fail": "ADB verification failed.",
    "adb_setup_ok": "ADB setup complete.",
    "adb_setup_fail": "ADB setup failed. You may install it manually.",
    # Shortcut
    "shortcut_no_gui": "gui.py not found — skipping shortcut creation.",
    "shortcut_missing_hint": "Project files may be incomplete. You may have only downloaded the setup script.\n  Install directory: {0}\n  Download full project: git clone https://github.com/liulovyang/Share-Internet-with-Phone.git",
    "shortcut_created": "Start Menu shortcut created: {0}",
    "shortcut_desktop_created": "Desktop shortcut created: {0}",
    "shortcut_fail": "Could not create shortcut: {0}",
    # Done
    "win_done": "=== Windows setup complete! ===",
    "win_location": "Install location: {0}",
    "win_launch_hint": "Run 'python main.py gui' or use the Start Menu shortcut to launch.",
    "linux_use_sh": "Linux detected. Please run 'bash setup_linux.sh' instead of this script.",
    "linux_done": "Linux setup completed.",
}

ZH = {
    # Banner
    "banner_line": "Internet Sharing Tool — 安装程序",
    # OS
    "win_setup_title": "=== Windows 安装 ===",
    "unsupported_os": "不支持的操作系统: {0}\n本工具仅支持 Windows 和 Linux。",
    # Python
    "py_ok": "Python {0}.{1}.{2} — 正常。",
    "py_too_old": "检测到 Python {0}.{1} — 最低要求 {2}.{3}。",
    "py_installing": "正在尝试自动安装 Python ...",
    "py_downloading": "正在下载 Python ({0}) ...",
    "py_download_fail": "下载 Python 安装包失败: {0}",
    "py_running_installer": "正在运行 Python 安装程序（可能需要几分钟）...",
    "py_installer_error": "Python 安装程序异常退出: {0}",
    "py_installer_timeout": "Python 安装超时。",
    "py_install_ok": "Python 安装完成。",
    "py_auto_fail": "自动安装 Python 失败。\n请手动从 https://www.python.org/downloads/ 安装 Python {0}.{1}+",
    "py_using_new": "使用新安装的 Python: {0}",
    "py_still_old": "安装后 Python 版本仍然过低。",
    # Dependencies
    "dep_not_found": "未找到 requirements.txt — 跳过依赖安装。",
    "dep_installing": "正在安装依赖 ({0}) ...",
    "dep_ok": "依赖安装成功。",
    "dep_fail": "pip 安装失败: {0}",
    # ADB
    "adb_title": "--- ADB / 平台工具安装 ---",
    "adb_found": "ADB 已安装: {0}",
    "adb_not_found": "未找到 ADB，将下载 Android 平台工具。",
    "adb_select_mirror": "请选择下载镜像源:",
    "adb_mirror_prompt": "请输入选项 (1-{0}) 或按回车使用镜像 1: ",
    "adb_downloading": "正在下载 platform-tools ({0}) ...",
    "adb_download_ok": "platform-tools 下载完成: {0}",
    "adb_download_fail": "下载 platform-tools 失败: {0}",
    "adb_sha_skip": "跳过 SHA256 校验（未配置预期哈希值）。",
    "adb_sha_ok": "SHA256 校验通过。",
    "adb_sha_mismatch": "SHA256 不匹配！预期 {0}，实际 {1}。文件可能已损坏。",
    "adb_sha_fail": "SHA256 校验出错: {0}",
    "adb_extracting": "正在解压 platform-tools 到 {0} ...",
    "adb_extract_ok": "platform-tools 已解压: {0}",
    "adb_extract_no_adb": "解压后未找到 ADB 可执行文件。",
    "adb_extract_fail": "解压 platform-tools 失败: {0}",
    "adb_path_exists": "ADB 路径已在系统 PATH 中。",
    "adb_path_added": "已添加到系统 PATH: {0}",
    "adb_path_fail": "更新系统 PATH 失败: {0}",
    "adb_verify_ok": "ADB 工作正常。",
    "adb_verify_fail": "ADB 验证失败。",
    "adb_setup_ok": "ADB 安装完成。",
    "adb_setup_fail": "ADB 安装失败，你可以手动安装。",
    # Shortcut
    "shortcut_no_gui": "未找到 gui.py — 跳过快捷方式创建。",
    "shortcut_missing_hint": "项目文件可能不完整，你可能只下载了安装脚本。\n  安装目录: {0}\n  下载完整项目: git clone https://github.com/liulovyang/Share-Internet-with-Phone.git",
    "shortcut_created": "开始菜单快捷方式已创建: {0}",
    "shortcut_desktop_created": "桌面快捷方式已创建: {0}",
    "shortcut_fail": "无法创建快捷方式: {0}",
    # Done
    "win_done": "=== Windows 安装完成！===",
    "win_location": "安装位置: {0}",
    "win_launch_hint": "运行 'python main.py gui' 或使用开始菜单快捷方式启动。",
    "linux_use_sh": "检测到 Linux 系统，请使用 'bash setup_linux.sh' 代替此脚本。",
    "linux_done": "Linux 安装完成。",
}

_current_lang = EN.copy()


def _detect_sys_lang() -> str:
    """Detect system language — 'zh' or 'en'.  检测系统语言。"""
    try:
        loc = _locale.getdefaultlocale()
        if loc and loc[0]:
            return "zh" if loc[0].startswith("zh") else "en"
    except Exception:
        pass
    return "en"


def T(key: str, *args) -> str:
    """
    Translate a message key.  Falls back to English if key missing.
    获取翻译文本，缺失时回退到英文。
    """
    text = _current_lang.get(key, EN.get(key, key))
    if args:
        text = text.format(*args)
    return text


# Auto-detect language on import
if _detect_sys_lang() == "zh":
    _current_lang = ZH

# ===========================================================================
# Constants
# ===========================================================================

# 

# Minimum Python version required
MIN_PYTHON = (3, 8)

# Python download URL (official Windows installer)
PYTHON_DOWNLOAD_URL = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"
PYTHON_INSTALLER_NAME = "python-3.11.9-amd64.exe"


def _get_project_root() -> Path:
    """
    Resolve the project root directory.

    Works both as a plain .py script and as a PyInstaller-frozen .exe:
      - Normal:   uses ``__file__``
      - Frozen:   uses ``sys.executable`` (exe location)
      - Fallback: current working directory
    同时支持 .py 脚本和 PyInstaller 打包的 .exe。
    """
    if getattr(sys, 'frozen', False):
        # Running as a compiled exe — use the exe's directory
        return Path(sys.executable).resolve().parent
    else:
        return Path(__file__).resolve().parent


# Project root (where this setup.py / setup.exe lives)
PROJECT_ROOT = _get_project_root()

# ===========================================================================
# Logging
# ===========================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("setup")


# ===========================================================================
# 1.  OS Detection — returns 'windows' | 'linux' | 'unknown'
#     OS 检测
# ===========================================================================

def detect_os() -> str:
    """
    Detect the current operating system.  /  检测当前操作系统。

    Returns
    -------
    str
        'windows' — Windows (all editions)
        'linux'   — Linux (any distribution)
        'unknown' — anything else (macOS, BSD, …)
    """
    system = platform.system()
    if system == "Windows":
        return "windows"
    elif system == "Linux":
        return "linux"
    else:
        return "unknown"


# ===========================================================================
# 2.  Python version check
#     Python 版本检测
# ===========================================================================

def check_python() -> bool:
    """
    Check whether the running Python meets the minimum version requirement.
    检查当前 Python 版本是否满足最低要求。
    """
    current = sys.version_info[:2]
    if current < MIN_PYTHON:
        log.warning(
            T("py_too_old", current[0], current[1], MIN_PYTHON[0], MIN_PYTHON[1])
        )
        return False
    log.info(T("py_ok", *sys.version_info[:3]))
    return True


# ===========================================================================
# 3.  Python auto-install (Windows only)
#     Python 自动安装（仅 Windows）
# ===========================================================================

def install_python_windows(silent: bool = True) -> bool:
    """
    Download and install Python on Windows.  /  在 Windows 上自动下载安装 Python。

    Parameters
    ----------
    silent : bool
        If True, use quiet installation (no GUI prompts).

    Returns
    -------
    bool
        True if installation succeeded.
    """
    log.info(T("py_downloading", PYTHON_DOWNLOAD_URL))
    tmp_dir = tempfile.gettempdir()
    installer_path = os.path.join(tmp_dir, PYTHON_INSTALLER_NAME)

    try:
        urllib.request.urlretrieve(PYTHON_DOWNLOAD_URL, installer_path)
    except Exception as exc:
        log.error(T("py_download_fail", exc))
        return False

    log.info(T("py_running_installer"))
    install_args = [
        installer_path,
        "/quiet",
        "InstallAllUsers=1",
        "PrependPath=1",
        "Include_test=0",
    ]

    try:
        subprocess.run(install_args, check=True, timeout=600)
    except subprocess.CalledProcessError as exc:
        log.error(T("py_installer_error", exc))
        return False
    except subprocess.TimeoutExpired:
        log.error(T("py_installer_timeout"))
        return False
    finally:
        try:
            os.remove(installer_path)
        except OSError:
            pass

    _refresh_path()
    log.info(T("py_install_ok"))
    return True


def _refresh_path() -> None:
    """Refresh os.environ['PATH'] by reading the registry (Windows)."""
    if sys.platform != "win32":
        return
    try:
        import winreg
        for hive, key_path in [
            (winreg.HKEY_LOCAL_MACHINE,
             r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
            (winreg.HKEY_CURRENT_USER, r"Environment"),
        ]:
            try:
                with winreg.OpenKey(hive, key_path) as key:
                    path_value, _ = winreg.QueryValueEx(key, "PATH")
                    for p in path_value.split(";"):
                        p = p.strip()
                        if p and p not in os.environ.get("PATH", ""):
                            os.environ["PATH"] = p + ";" + os.environ.get("PATH", "")
            except OSError:
                continue
    except Exception:
        pass


# ===========================================================================
# 4.  Dependency installation
#     依赖安装
# ===========================================================================

def install_dependencies(python_exe: str = sys.executable) -> bool:
    """
    Install project dependencies from requirements.txt.  /  安装项目依赖。
    """
    req_file = PROJECT_ROOT / "requirements.txt"
    if not req_file.exists():
        log.warning(T("dep_not_found"))
        return True

    log.info(T("dep_installing", req_file))
    try:
        subprocess.run(
            [python_exe, "-m", "pip", "install", "-r", str(req_file)],
            check=True,
        )
        log.info(T("dep_ok"))
        return True
    except subprocess.CalledProcessError as exc:
        log.error(T("dep_fail", exc))
        return False

# ===========================================================================
# 5.  ADB / Platform Tools setup (Windows)
#     ADB 平台工具安装
# ===========================================================================

def _find_adb_on_path() -> str | None:
    """Check if adb.exe is already available on PATH."""
    return shutil.which("adb")


def _select_adb_mirror() -> str:
    """Let the user pick a download mirror; returns the URL."""
    print(f"\n{T('adb_select_mirror')}")
    for i, (label, url) in enumerate(ADB_MIRRORS, 1):
        print(f"  {i}. {label}  ({url})")
    print()
    try:
        choice = input(T("adb_mirror_prompt", len(ADB_MIRRORS))).strip()
        idx = int(choice) - 1 if choice else 0
        if 0 <= idx < len(ADB_MIRRORS):
            return ADB_MIRRORS[idx][1]
    except (ValueError, EOFError):
        pass
    return ADB_MIRRORS[0][1]


def _download_adb(download_url: str, dest_path: str) -> bool:
    """Download platform-tools zip.  Returns True on success."""
    log.info(T("adb_downloading", download_url))
    try:
        urllib.request.urlretrieve(download_url, dest_path)
        log.info(T("adb_download_ok", dest_path))
        return True
    except Exception as exc:
        log.error(T("adb_download_fail", exc))
        return False


def _verify_sha256(file_path: str, expected_sha256: str | None) -> bool:
    """
    Verify SHA256 checksum of a file.
    校验文件的 SHA256 值。
    """
    if not expected_sha256:
        log.info(T("adb_sha_skip"))
        return True  # skip verification if not configured

    sha256 = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        actual = sha256.hexdigest().upper()
        expected = expected_sha256.upper()
        if actual == expected:
            log.info(T("adb_sha_ok"))
            return True
        else:
            log.error(T("adb_sha_mismatch", expected, actual))
            return False
    except Exception as e:
        log.error(T("adb_sha_fail", str(e)))
        return False


def _extract_adb(zip_path: str, extract_to: str) -> str | None:
    """
    Extract ADB zip and locate adb.exe.
    解压 ADB 压缩包并定位 adb.exe。
    Returns the full path to adb.exe or None.
    """
    log.info(T("adb_extracting", extract_to))
    try:
        os.makedirs(extract_to, exist_ok=True)
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(extract_to)

        # Search for adb.exe (Google's zip has a platform-tools/ subfolder)
        base = Path(extract_to)
        candidates = [
            base / "platform-tools" / "adb.exe",
            base / "adb.exe",
        ]
        for p in candidates:
            if p.exists():
                log.info(T("adb_extract_ok", str(p)))
                return str(p)

        log.error(T("adb_extract_no_adb"))
        return None
    except Exception as e:
        log.error(T("adb_extract_fail", str(e)))
        return None


def _add_to_system_path(new_path: str) -> bool:
    """
    Add a directory to the system PATH environment variable (Windows).
    将目录添加到系统 PATH 环境变量。
    """
    import winreg
    try:
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
            0, winreg.KEY_ALL_ACCESS,
        )
        current, _ = winreg.QueryValueEx(key, "Path")

        # Avoid duplicates
        if new_path.rstrip("\\") in [p.rstrip("\\") for p in current.split(";")]:
            winreg.CloseKey(key)
            log.info(T("adb_path_exists"))
            return True

        new_value = current + ";" + new_path
        winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, new_value)
        winreg.CloseKey(key)

        # Broadcast environment change
        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x1A
        SMTO_ABORTIFHUNG = 0x0002
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment",
            SMTO_ABORTIFHUNG, 5000, None,
        )
        log.info(T("adb_path_added", new_path))
        return True
    except Exception as e:
        log.error(T("adb_path_fail", str(e)))
        return False


def _verify_adb(adb_dir: str) -> bool:
    """Temporarily add adb_dir to PATH and verify adb works."""
    os.environ["PATH"] = adb_dir + ";" + os.environ.get("PATH", "")

    try:
        result = subprocess.run(
            ["adb", "version"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            log.info(T("adb_verify_ok"))
            return True
    except Exception:
        pass

    log.error(T("adb_verify_fail"))
    return False


def setup_adb_windows() -> bool:
    """
    Full ADB setup pipeline on Windows:
      1. Check if already installed
      2. Download platform-tools zip from a mirror
      3. Verify SHA256 (optional)
      4. Extract to C:\platform-tools
      5. Add to system PATH
      6. Verify adb works
    完整 ADB 安装流程。
    """
    log.info(T("adb_title"))

    # 1. Already installed?
    existing = _find_adb_on_path()
    if existing:
        log.info(T("adb_found", existing))
        return True

    log.info(T("adb_not_found"))

    # 2. Select mirror & download
    mirror_url = _select_adb_mirror()
    tmp_dir = tempfile.gettempdir()
    zip_dest = os.path.join(tmp_dir, "platform-tools-latest-windows.zip")

    if not _download_adb(mirror_url, zip_dest):
        log.warning(T("adb_setup_fail"))
        return False

    # 3. Verify
    if not _verify_sha256(zip_dest, ADB_EXPECTED_SHA256):
        log.warning("SHA256 check failed — continuing anyway...")

    # 4. Extract
    adb_exe = _extract_adb(zip_dest, str(ADB_INSTALL_DIR))
    if not adb_exe:
        log.warning(T("adb_setup_fail"))
        return False

    # 5. Add to PATH
    adb_dir = str(Path(adb_exe).parent)
    _add_to_system_path(adb_dir)

    # 6. Verify
    if not _verify_adb(adb_dir):
        log.warning(T("adb_setup_fail"))
        return False

    # Cleanup temp zip
    try:
        os.remove(zip_dest)
    except OSError:
        pass

    log.info(T("adb_setup_ok"))
    return True


# ===========================================================================
# 6.  Shortcut creation (Windows)
#     快捷方式创建
# ===========================================================================

def _create_shortcut_windows() -> bool:
    """
    Create a Start Menu shortcut for the GUI.
    Also optionally creates a Desktop shortcut.
    创建开始菜单和桌面快捷方式。
    """
    gui_py = PROJECT_ROOT / "gui.py"
    if not gui_py.exists():
        log.warning(T("shortcut_no_gui"))
        log.info(T("shortcut_missing_hint", str(PROJECT_ROOT)))
        return True  # not a fatal error

    python_exe = _find_python_exe() or sys.executable
    shortcut_name = "USB Internet Sharing"

    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        shell = win32com.client.Dispatch("WScript.Shell")

        # --- Start Menu shortcut ---
        start_menu = os.path.join(
            os.environ.get("APPDATA", ""),
            r"Microsoft\Windows\Start Menu\Programs",
        )
        shortcut_path = os.path.join(start_menu, f"{shortcut_name}.lnk")
        sc = shell.CreateShortcut(shortcut_path)
        sc.TargetPath = python_exe
        sc.Arguments = f'"{gui_py}"'
        sc.WorkingDirectory = str(PROJECT_ROOT)
        sc.Description = "USB Internet Sharing Tool"
        sc.IconLocation = python_exe + ",0"
        sc.Save()
        log.info(T("shortcut_created", shortcut_path))

        # --- Desktop shortcut ---
        desktop = os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")
        desktop_shortcut = os.path.join(desktop, f"{shortcut_name}.lnk")
        sc2 = shell.CreateShortcut(desktop_shortcut)
        sc2.TargetPath = python_exe
        sc2.Arguments = f'"{gui_py}"'
        sc2.WorkingDirectory = str(PROJECT_ROOT)
        sc2.Description = "USB Internet Sharing Tool"
        sc2.IconLocation = python_exe + ",0"
        sc2.Save()
        log.info(T("shortcut_desktop_created", desktop_shortcut))

        pythoncom.CoUninitialize()
        return True
    except ImportError:
        # Fallback: create a simple .bat launcher in Start Menu
        log.warning("pywin32 not installed — creating .bat fallback shortcut.")
        return _create_shortcut_fallback()
    except Exception as e:
        log.error(T("shortcut_fail", str(e)))
        return _create_shortcut_fallback()


def _create_shortcut_fallback() -> bool:
    """Create a simple .bat file in Start Menu as fallback."""
    shortcut_name = "USB Internet Sharing"
    start_menu = os.path.join(
        os.environ.get("APPDATA", ""),
        r"Microsoft\Windows\Start Menu\Programs",
    )
    bat_path = os.path.join(start_menu, f"{shortcut_name}.bat")
    python_exe = _find_python_exe() or sys.executable
    gui_py = PROJECT_ROOT / "gui.py"

    try:
        os.makedirs(start_menu, exist_ok=True)
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(f'@echo off\n')
            f.write(f'cd /d "{PROJECT_ROOT}"\n')
            f.write(f'"{python_exe}" "{gui_py}"\n')
        log.info(T("shortcut_created", bat_path))
        return True
    except Exception as e:
        log.error(T("shortcut_fail", str(e)))
        return False
# ===========================================================================
# 7.  Windows setup orchestrator
#     Windows 安装流程
# ===========================================================================

def setup_windows() -> bool:
    """Run the full Windows setup pipeline.  /  执行完整 Windows 安装流程。"""
    log.info(T("win_setup_title"))

    # ---- Step 1: Python ----
    python_ok = check_python()
    if not python_ok:
        log.info(T("py_installing"))
        if not install_python_windows():
            log.error(T("py_auto_fail", MIN_PYTHON[0], MIN_PYTHON[1]))
            return False

        new_python = _find_python_exe()
        if new_python:
            log.info(T("py_using_new", new_python))
        if not check_python():
            log.error(T("py_still_old"))
            return False

    python_exe = _find_python_exe() or sys.executable

    # ---- Step 2: Dependencies ----
    if not install_dependencies(python_exe):
        log.error(T("dep_fail", ""))
        return False

    # ---- Step 3: ADB / Platform Tools ----
    setup_adb_windows()

    # ---- Step 4: Shortcuts ----
    _create_shortcut_windows()

    # ---- Done ----
    log.info(T("win_done"))
    log.info(T("win_location", str(PROJECT_ROOT)))
    log.info(T("win_launch_hint"))
    return True


def _find_python_exe() -> str | None:
    """Try to locate a python.exe on PATH (possibly newly installed)."""
    for candidate in ["python", "python3"]:
        found = shutil.which(candidate)
        if found:
            return found
    return None


# ===========================================================================
# 8.  Self-update / fresh install from GitHub
#     GitHub 自动下载 / 更新
# ===========================================================================

def download_and_install_tool() -> bool:
    """
    Download the latest tool snapshot from GitHub and extract into PROJECT_ROOT.
    Useful for one-click setup on a fresh machine.
    从 GitHub 下载最新代码并解压到项目目录。
    """
    log.info("Downloading latest snapshot from GitHub ...")
    tmp_dir = tempfile.gettempdir()
    zip_dest = os.path.join(tmp_dir, "Share-Internet-with-Phone.zip")

    try:
        urllib.request.urlretrieve(REPO_DOWNLOAD_URL, zip_dest)
        log.info("Downloaded: %s", zip_dest)
    except Exception as exc:
        log.error("Download failed: %s", exc)
        return False

    try:
        with zipfile.ZipFile(zip_dest, 'r') as zf:
            # GitHub zip wraps everything in a top-level folder "Share-Internet-with-Phone-main"
            # Extract into a temp location first, then move contents
            extract_tmp = os.path.join(tmp_dir, "_sit_extract")
            os.makedirs(extract_tmp, exist_ok=True)
            zf.extractall(extract_tmp)

        # Find the inner folder
        inner_dirs = [d for d in Path(extract_tmp).iterdir() if d.is_dir()]
        if inner_dirs:
            inner = inner_dirs[0]
            for item in inner.iterdir():
                dest = PROJECT_ROOT / item.name
                if item.is_dir():
                    if dest.exists():
                        shutil.rmtree(dest, ignore_errors=True)
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)
            log.info("Tool extracted to: %s", PROJECT_ROOT)
        shutil.rmtree(extract_tmp, ignore_errors=True)
    except Exception as exc:
        log.error("Extraction failed: %s", exc)
        return False
    finally:
        try:
            os.remove(zip_dest)
        except OSError:
            pass

    return True


# ===========================================================================
# 9.  Main entry point
#     主入口
# ===========================================================================

def main() -> int:
    """
    Main entry point.  /  主入口。

    Workflow:
      1. Detect OS.
      2. Windows → full setup (Python, deps, ADB, shortcuts).
      3. Linux   → redirect user to setup_linux.sh.
      4. macOS / other → error.

    Returns
    -------
    int
        0 on success, 1 on failure / cancellation.
    """
    print("=" * 60)
    print("  " + T("banner_line"))
    print("=" * 60)
    print()

    os_type = detect_os()

    if os_type == "windows":
        success = setup_windows()
        return 0 if success else 1

    elif os_type == "linux":
        print(T("linux_use_sh"))
        print()
        input("Press Enter to exit...")
        return 1

    else:
        log.error(T("unsupported_os", platform.system()))
        return 1


if __name__ == "__main__":
    sys.exit(main())


