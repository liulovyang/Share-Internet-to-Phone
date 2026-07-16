#!/usr/bin/env python3
"""
Setup / Installer for Internet Sharing Tool (USB 网络共享工具)
==============================================================

This script handles:                             本脚本负责：
  1. OS detection (Windows / Linux)              OS 检测
  2. Python version check & auto-install         Python 版本检测与自动安装
  3. Dependency installation                     依赖安装
  4. Optional: desktop shortcut creation          可选的桌面快捷方式

On Linux, installation is intentionally cancelled for now.
A clear sentinel value is returned so that future Linux support
can be added by modifying the placeholder section below.

Linux 下暂时取消安装，预留接口供后续开发。
"""

import sys
import os
import subprocess
import platform
import urllib.request
import tempfile
import shutil
import logging
import locale as _locale
from pathlib import Path

# ===========================================================================
# i18n — Embedded bilingual support (EN / ZH)
# 国际化 — 内嵌中英双语支持
# ===========================================================================

EN = {
    "banner_line": "Internet Sharing Tool — Setup",
    "win_setup_title": "=== Windows Setup ===",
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
    "dep_not_found": "requirements.txt not found — skipping dependency install.",
    "dep_installing": "Installing dependencies from {0} ...",
    "dep_ok": "Dependencies installed successfully.",
    "dep_fail": "pip install failed: {0}",
    "shortcut_no_gui": "gui.py not found — skipping shortcut creation.",
    "shortcut_created": "Start Menu shortcut created: {0}",
    "shortcut_fail": "Could not create shortcut: {0}",
    "win_done": "=== Windows setup complete! ===",
    "win_launch_hint": "Run 'python main.py gui' or use the Start Menu shortcut to launch.",
    "linux_warn": "Linux support is not yet implemented. Installation cancelled.\nTo add Linux support, edit the 'setup_linux()' function in setup.py.",
    "linux_cancel_msg": "Setup cancelled: Linux is not yet supported.",
    "linux_done": "Linux setup completed.",
    "unsupported_os": "Unsupported operating system: {0}\nThis tool currently supports Windows only. Linux support is planned for a future release.",
}

ZH = {
    "banner_line": "Internet Sharing Tool — 安装程序",
    "win_setup_title": "=== Windows 安装 ===",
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
    "dep_not_found": "未找到 requirements.txt — 跳过依赖安装。",
    "dep_installing": "正在安装依赖 ({0}) ...",
    "dep_ok": "依赖安装成功。",
    "dep_fail": "pip 安装失败: {0}",
    "shortcut_no_gui": "未找到 gui.py — 跳过快捷方式创建。",
    "shortcut_created": "开始菜单快捷方式已创建: {0}",
    "shortcut_fail": "无法创建快捷方式: {0}",
    "win_done": "=== Windows 安装完成！===",
    "win_launch_hint": "运行 'python main.py gui' 或使用开始菜单快捷方式启动。",
    "linux_warn": "Linux 支持尚未实现，安装取消。\n如需添加 Linux 支持，请编辑 setup.py 中的 setup_linux() 函数。",
    "linux_cancel_msg": "安装已取消: 暂不支持 Linux。",
    "linux_done": "Linux 安装完成。",
    "unsupported_os": "不支持的操作系统: {0}\n目前仅支持 Windows，Linux 支持计划在后续版本中推出。",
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

# Sentinel returned when OS is not (yet) supported
# 修改下方 Linux 分支即可支持 Linux
LINUX_NOT_SUPPORTED = "LINUX_NOT_SUPPORTED"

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
# 5.  Post-install: Start Menu shortcut (Windows)
#     安装后：创建开始菜单快捷方式
# ===========================================================================

def create_shortcut_windows() -> None:
    """Create a Start Menu shortcut for the GUI launcher.  创建开始菜单快捷方式。"""
    if sys.platform != "win32":
        return

    gui_script = PROJECT_ROOT / "gui.py"
    if not gui_script.exists():
        log.warning(T("shortcut_no_gui"))
        return

    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        pythonw = sys.executable

    shortcut_dir = os.path.join(
        os.environ.get("APPDATA", ""),
        r"Microsoft\Windows\Start Menu\Programs\Internet Sharing Tool",
    )
    os.makedirs(shortcut_dir, exist_ok=True)
    shortcut_path = os.path.join(shortcut_dir, "Internet Sharing Tool.lnk")

    ps_script = f"""
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut("{shortcut_path}")
$Shortcut.TargetPath = "{pythonw}"
$Shortcut.Arguments = '"{gui_script}"'
$Shortcut.WorkingDirectory = "{PROJECT_ROOT}"
$Shortcut.IconLocation = "{sys.executable},0"
$Shortcut.Save()
"""
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            check=True, capture_output=True,
        )
        log.info(T("shortcut_created", shortcut_path))
    except subprocess.CalledProcessError as exc:
        log.warning(T("shortcut_fail", exc))


# ===========================================================================
# 6.  Linux placeholder — MODIFY FOR FUTURE LINUX SUPPORT
#     Linux 占位函数 — 后续开发时修改此处
# ===========================================================================

def setup_linux() -> str:
    """
    Placeholder for Linux installation logic.  /  Linux 安装逻辑占位。

    When ready to support Linux:
      1. Replace this function body.
      2. Examples: apt-get install, pip install, systemd service, .desktop file.
      3. Return a success indicator (anything except LINUX_NOT_SUPPORTED).

    准备支持 Linux 时：
      1. 替换此函数体。
      2. 例如：apt-get 安装、pip 依赖、systemd 服务、.desktop 文件。
      3. 返回非 LINUX_NOT_SUPPORTED 的值表示成功。
    """
    # TODO: Implement Linux setup when ready.
    # Example skeleton / 示例骨架:
    #   subprocess.run(["sudo", "apt-get", "install", "-y", "python3-venv"])
    #   install_dependencies()
    #   subprocess.run(["sudo", "cp", "share-internet.desktop", "/usr/share/applications/"])
    #   return "linux_ok"

    log.warning(T("linux_warn"))
    return LINUX_NOT_SUPPORTED


# ===========================================================================
# 7.  Windows setup orchestrator
#     Windows 安装流程
# ===========================================================================

def setup_windows() -> bool:
    """Run the full Windows setup pipeline.  /  执行完整 Windows 安装流程。"""
    log.info(T("win_setup_title"))

    # --- Check / install Python ---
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

    # --- Install dependencies ---
    python_exe = _find_python_exe() or sys.executable
    if not install_dependencies(python_exe):
        log.error(T("dep_fail", ""))
        return False

    # --- Create shortcut ---
    create_shortcut_windows()

    log.info(T("win_done"))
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
# 8.  Main entry point
#     主入口
# ===========================================================================

def main() -> int:
    """
    Main entry point.  /  主入口。

    Workflow:
      1. Detect OS.
      2. Windows → full setup (auto-install Python if needed).
      3. Linux   → setup_linux() returns sentinel → cancel.
      4. Unknown → error.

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

    # --- Windows ---
    if os_type == "windows":
        success = setup_windows()
        return 0 if success else 1

    # --- Linux (PLACEHOLDER) ---
    elif os_type == "linux":
        result = setup_linux()
        if result == LINUX_NOT_SUPPORTED:
            log.error(T("linux_cancel_msg"))
            return 1
        log.info(T("linux_done"))
        return 0

    # --- Unknown ---
    else:
        log.error(T("unsupported_os", platform.system()))
        return 1


if __name__ == "__main__":
    sys.exit(main())
