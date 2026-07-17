#!/usr/bin/env bash
# ===========================================================================
# setup_linux.sh  —  Internet Sharing Tool  Linux 安装脚本
# ===========================================================================
#
# Usage:  bash setup_linux.sh
#
# 本脚本负责:
#   1. 系统检测（仅 Linux）
#   2. Python 3 版本检测与安装
#   3. 系统依赖安装（ADB、pip、venv 等）
#   4. Python 依赖安装（requirements.txt）
#   5. Gnirehtet 二进制权限设置
#   6. udev 规则配置（Android USB 设备）
#   7. 桌面快捷方式创建（.desktop 文件）
#
# ===========================================================================
set -euo pipefail

# ===========================================================================
# i18n — 中英文双语支持
# ===========================================================================

# Detect system language
detect_lang() {
    local lang="${LANG:-en_US.UTF-8}"
    case "$lang" in
        zh_CN*|zh_SG*|zh_TW*|zh_HK*) echo "zh" ;;
        *) echo "en" ;;
    esac
}

LANG_SYS=$(detect_lang)

# ---- Translation tables ----
if [ "$LANG_SYS" = "zh" ]; then
    MSG_BANNER="Internet Sharing Tool — 安装程序 (Linux)"
    MSG_OS_CHECK="=== Linux 系统检测 ==="
    MSG_OS_OK="检测到 Linux 发行版:"
    MSG_NOT_LINUX="错误: 此脚本仅支持 Linux 系统。"
    MSG_ROOT_WARN="注意: 某些操作需要 root 权限，可能会提示输入密码。"

    MSG_PY_TITLE="--- Python 环境检测 ---"
    MSG_PY_FOUND="Python 3 已安装:"
    MSG_PY_NOT_FOUND="未找到 Python 3，正在尝试安装..."
    MSG_PY_TOO_OLD="Python 版本过低 (%s)，最低要求 3.8。"
    MSG_PY_OK="Python 版本满足要求。"
    MSG_PY_INSTALLING="正在安装 Python 3..."
    MSG_PY_INSTALL_OK="Python 3 安装完成。"
    MSG_PY_INSTALL_FAIL="Python 3 安装失败，请手动安装。"

    MSG_SYSDEPS_TITLE="--- 系统依赖安装 ---"
    MSG_SYSDEPS_DISTRO="检测到包管理器:"
    MSG_SYSDEPS_INSTALLING="正在安装系统依赖 (%s)..."
    MSG_SYSDEPS_OK="系统依赖安装完成。"
    MSG_SYSDEPS_FAIL="系统依赖安装失败。"

    MSG_PIP_TITLE="--- Python 依赖安装 ---"
    MSG_PIP_NOT_FOUND="未找到 requirements.txt，跳过依赖安装。"
    MSG_PIP_INSTALLING="正在安装 Python 依赖..."
    MSG_PIP_OK="Python 依赖安装完成。"
    MSG_PIP_FAIL="Python 依赖安装失败。"

    MSG_GNIREHTET_TITLE="--- Gnirehtet 设置 ---"
    MSG_GNIREHTET_FOUND="Gnirehtet 二进制文件已就绪。"
    MSG_GNIREHTET_NOT_FOUND="未找到 Gnirehtet 二进制文件（src/gnirehtet/）。"
    MSG_GNIREHTET_CHMOD="已设置 Gnirehtet 可执行权限。"

    MSG_UDEV_TITLE="--- udev 规则配置 ---"
    MSG_UDEV_SETUP="正在配置 Android USB udev 规则..."
    MSG_UDEV_OK="udev 规则已配置。"
    MSG_UDEV_SKIP="已存在 udev 规则，跳过。"
    MSG_UDEV_FAIL="udev 规则配置失败（可忽略）。"

    MSG_SHORTCUT_TITLE="--- 桌面快捷方式 ---"
    MSG_SHORTCUT_CREATED="桌面快捷方式已创建:"
    MSG_SHORTCUT_SKIP="未找到 gui.py，跳过快捷方式创建。"
    MSG_MISSING_FILES="检测到项目文件不完整，你可能只下载了脚本本身。"
    MSG_INSTALL_DIR="当前安装目录:"
    MSG_DOWNLOAD_HINT="请下载完整项目:\n  git clone https://github.com/liulovyang/Share-Internet-with-Phone.git\n  或将所有项目文件放到上述目录后重新运行本脚本。"

    MSG_DONE="=== Linux 安装完成！==="
    MSG_LAUNCH_HINT="运行 'python3 main.py gui' 或从桌面快捷方式启动。"
    MSG_REBOOT_HINT="提示: 如 ADB 无法识别手机，请重新插拔 USB 或重启系统。"
    MSG_LOCATION="安装位置: %s"
else
    MSG_BANNER="Internet Sharing Tool — Setup (Linux)"
    MSG_OS_CHECK="=== Linux OS Detection ==="
    MSG_OS_OK="Detected Linux distribution:"
    MSG_NOT_LINUX="Error: This script only supports Linux."
    MSG_ROOT_WARN="Note: Some operations require root privileges, you may be prompted for a password."

    MSG_PY_TITLE="--- Python Environment Check ---"
    MSG_PY_FOUND="Python 3 found:"
    MSG_PY_NOT_FOUND="Python 3 not found, attempting to install..."
    MSG_PY_TOO_OLD="Python version too old (%s), minimum required is 3.8."
    MSG_PY_OK="Python version meets requirements."
    MSG_PY_INSTALLING="Installing Python 3..."
    MSG_PY_INSTALL_OK="Python 3 installed successfully."
    MSG_PY_INSTALL_FAIL="Python 3 installation failed. Please install manually."

    MSG_SYSDEPS_TITLE="--- System Dependencies ---"
    MSG_SYSDEPS_DISTRO="Detected package manager:"
    MSG_SYSDEPS_INSTALLING="Installing system dependencies (%s)..."
    MSG_SYSDEPS_OK="System dependencies installed."
    MSG_SYSDEPS_FAIL="System dependency installation failed."

    MSG_PIP_TITLE="--- Python Dependencies ---"
    MSG_PIP_NOT_FOUND="requirements.txt not found — skipping."
    MSG_PIP_INSTALLING="Installing Python dependencies..."
    MSG_PIP_OK="Python dependencies installed."
    MSG_PIP_FAIL="Python dependency installation failed."

    MSG_GNIREHTET_TITLE="--- Gnirehtet Setup ---"
    MSG_GNIREHTET_FOUND="Gnirehtet binary ready."
    MSG_GNIREHTET_NOT_FOUND="Gnirehtet binary not found (src/gnirehtet/)."
    MSG_GNIREHTET_CHMOD="Gnirehtet executable permission set."

    MSG_UDEV_TITLE="--- udev Rules ---"
    MSG_UDEV_SETUP="Setting up Android USB udev rules..."
    MSG_UDEV_OK="udev rules configured."
    MSG_UDEV_SKIP="udev rules already exist — skipping."
    MSG_UDEV_FAIL="udev rule setup failed (non-fatal)."

    MSG_SHORTCUT_TITLE="--- Desktop Shortcut ---"
    MSG_SHORTCUT_CREATED="Desktop shortcut created:"
    MSG_SHORTCUT_SKIP="gui.py not found — skipping shortcut."
    MSG_MISSING_FILES="Project files are incomplete. You may have only downloaded the script itself."
    MSG_INSTALL_DIR="Current install directory:"
    MSG_DOWNLOAD_HINT="Download the full project:\n  git clone https://github.com/liulovyang/Share-Internet-with-Phone.git\n  Or copy all project files into the directory above and re-run this script."

    MSG_DONE="=== Linux setup complete! ==="
    MSG_LAUNCH_HINT="Run 'python3 main.py gui' or use the desktop shortcut to launch."
    MSG_REBOOT_HINT="Tip: If ADB cannot detect your phone, reconnect USB or reboot."
    MSG_LOCATION="Install location: %s"
fi

# ===========================================================================
# Helper functions
# ===========================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$SCRIPT_DIR"

# Print info message
info()  { echo -e "\033[1;34m[INFO]\033[0m  $*"; }
# Print success
ok()    { echo -e "\033[1;32m[OK]\033[0m    $*"; }
# Print warning
warn()  { echo -e "\033[1;33m[WARN]\033[0m  $*"; }
# Print error
error() { echo -e "\033[1;31m[ERR]\033[0m  $*"; }
# Print banner
banner() { echo -e "\n\033[1;36m$*\033[0m"; }

# Check if running as root
is_root() { [ "$(id -u)" -eq 0 ]; }

# Check whether the full project exists (not just this script)
check_project_integrity() {
    local missing=0
    local critical_files=("main.py" "gui.py" "requirements.txt" "src/core.py")

    for f in "${critical_files[@]}"; do
        if [ ! -f "$PROJECT_ROOT/$f" ]; then
            missing=1
            break
        fi
    done

    if [ "$missing" -eq 1 ]; then
        warn "$MSG_MISSING_FILES"
        info "$MSG_INSTALL_DIR $PROJECT_ROOT"
        info ""
        info "$MSG_DOWNLOAD_HINT"
        echo ""
        read -rp "Continue with partial setup anyway? [y/N] " yn
        case "$yn" in
            [Yy]*) info "Continuing with partial setup..." ;;
            *)     info "Exiting. Download the full project and retry."; exit 0 ;;
        esac
    fi
}

# ===========================================================================
# 1. OS Detection
# ===========================================================================

banner "$MSG_BANNER"
echo ""

detect_os() {
    case "$(uname -s)" in
        Linux)  return 0 ;;
        *)      return 1 ;;
    esac
}

echo "$MSG_OS_CHECK"
if ! detect_os; then
    error "$MSG_NOT_LINUX"
    exit 1
fi

# Detect distribution
if [ -f /etc/os-release ]; then
    . /etc/os-release
    DISTRO_NAME="${NAME:-Unknown}"
    DISTRO_ID="${ID:-unknown}"
else
    DISTRO_NAME="Unknown Linux"
    DISTRO_ID="unknown"
fi
ok "$MSG_OS_OK $DISTRO_NAME ($DISTRO_ID)"
echo "$MSG_ROOT_WARN"

# 1.5 Early integrity check — warn if only the script was downloaded
check_project_integrity

# ===========================================================================
# 2. Package manager & system dependency installation
# ===========================================================================

# Determine package manager
detect_pkg_manager() {
    if command -v apt-get &>/dev/null; then
        echo "apt"
    elif command -v dnf &>/dev/null; then
        echo "dnf"
    elif command -v yum &>/dev/null; then
        echo "yum"
    elif command -v pacman &>/dev/null; then
        echo "pacman"
    elif command -v zypper &>/dev/null; then
        echo "zypper"
    elif command -v apk &>/dev/null; then
        echo "apk"
    else
        echo "unknown"
    fi
}

PKG_MANAGER=$(detect_pkg_manager)
ok "$MSG_SYSDEPS_DISTRO $PKG_MANAGER"

# Install a list of packages using the detected package manager
install_packages() {
    local pkgs=("$@")
    banner "$(printf "$MSG_SYSDEPS_INSTALLING" "${pkgs[*]}")"

    case "$PKG_MANAGER" in
        apt)
            sudo apt-get update -qq
            sudo apt-get install -y -qq "${pkgs[@]}"
            ;;
        dnf)
            sudo dnf install -y "${pkgs[@]}"
            ;;
        yum)
            sudo yum install -y "${pkgs[@]}"
            ;;
        pacman)
            sudo pacman -S --noconfirm "${pkgs[@]}"
            ;;
        zypper)
            sudo zypper install -y "${pkgs[@]}"
            ;;
        apk)
            sudo apk add "${pkgs[@]}"
            ;;
        *)
            warn "Unknown package manager — please install manually: ${pkgs[*]}"
            return 1
            ;;
    esac
}

# ===========================================================================
# 3. Python version check & install
# ===========================================================================

banner "$MSG_PY_TITLE"

PYTHON_EXE=""
MIN_PYTHON_MAJOR=3
MIN_PYTHON_MINOR=8

find_python3() {
    for candidate in python3 python; do
        if command -v "$candidate" &>/dev/null; then
            local ver
            ver=$("$candidate" --version 2>&1 | grep -oP '\d+\.\d+')
            if [ -n "$ver" ]; then
                local major minor
                major=$(echo "$ver" | cut -d. -f1)
                minor=$(echo "$ver" | cut -d. -f2)
                if [ "$major" -ge "$MIN_PYTHON_MAJOR" ] && [ "$minor" -ge "$MIN_PYTHON_MINOR" ]; then
                    echo "$candidate"
                    return 0
                fi
            fi
        fi
    done
    return 1
}

PYTHON_EXE=$(find_python3 || true)

if [ -n "$PYTHON_EXE" ]; then
    ok "$MSG_PY_FOUND $($PYTHON_EXE --version 2>&1)"
    ok "$MSG_PY_OK"
else
    # Check if any python3 exists but is too old
    if command -v python3 &>/dev/null; then
        local_ver=$(python3 --version 2>&1 | grep -oP '\d+\.\d+' || echo "0.0")
        warn "$(printf "$MSG_PY_TOO_OLD" "$local_ver")"
    else
        warn "$MSG_PY_NOT_FOUND"
    fi

    info "$MSG_PY_INSTALLING"

    case "$PKG_MANAGER" in
        apt)
            install_packages python3 python3-pip python3-venv
            ;;
        dnf|yum)
            install_packages python3 python3-pip
            ;;
        pacman)
            install_packages python python-pip
            ;;
        zypper)
            install_packages python3 python3-pip
            ;;
        apk)
            install_packages python3 py3-pip
            ;;
        *)
            error "$MSG_PY_INSTALL_FAIL"
            exit 1
            ;;
    esac

    PYTHON_EXE=$(find_python3 || true)
    if [ -z "$PYTHON_EXE" ]; then
        error "$MSG_PY_INSTALL_FAIL"
        exit 1
    fi
    ok "$MSG_PY_INSTALL_OK"
    ok "$MSG_PY_FOUND $($PYTHON_EXE --version 2>&1)"
fi

# ===========================================================================
# 4. System dependencies (ADB, etc.)
# ===========================================================================

banner "$MSG_SYSDEPS_TITLE"

SYS_PACKAGES=()

# ADB / Android tools
if ! command -v adb &>/dev/null; then
    case "$PKG_MANAGER" in
        apt)         SYS_PACKAGES+=("adb" "android-sdk-platform-tools-common") ;;
        dnf|yum)     SYS_PACKAGES+=("android-tools") ;;
        pacman)      SYS_PACKAGES+=("android-tools") ;;
        zypper)      SYS_PACKAGES+=("android-tools") ;;
        apk)         SYS_PACKAGES+=("android-tools") ;;
    esac
fi

# Additional useful packages
case "$PKG_MANAGER" in
    apt)   SYS_PACKAGES+=("iptables" "iproute2") ;;
esac

if [ ${#SYS_PACKAGES[@]} -gt 0 ]; then
    if install_packages "${SYS_PACKAGES[@]}"; then
        ok "$MSG_SYSDEPS_OK"
    else
        warn "$MSG_SYSDEPS_FAIL"
    fi
else
    ok "ADB already installed."
fi

# ===========================================================================
# 5. Python dependencies (pip install)
# ===========================================================================

banner "$MSG_PIP_TITLE"

REQ_FILE="$PROJECT_ROOT/requirements.txt"
if [ -f "$REQ_FILE" ]; then
    info "$MSG_PIP_INSTALLING"
    # Try without venv first, then create one if needed
    if "$PYTHON_EXE" -m pip install --user -r "$REQ_FILE" 2>/dev/null; then
        ok "$MSG_PIP_OK"
    else
        # Fallback: create a virtual environment
        VENV_DIR="$PROJECT_ROOT/.venv"
        if [ ! -d "$VENV_DIR" ]; then
            "$PYTHON_EXE" -m venv "$VENV_DIR"
        fi
        # shellcheck disable=SC1090
        source "$VENV_DIR/bin/activate"
        if pip install -r "$REQ_FILE"; then
            ok "$MSG_PIP_OK (virtual environment)"
        else
            warn "$MSG_PIP_FAIL"
        fi
    fi
else
    info "$MSG_PIP_NOT_FOUND"
fi

# ===========================================================================
# 6. Gnirehtet setup
# ===========================================================================

banner "$MSG_GNIREHTET_TITLE"

GNIREHTET_BIN="$PROJECT_ROOT/src/gnirehtet/gnirehtet"
GNIREHTET_APK="$PROJECT_ROOT/src/gnirehtet/gnirehtet.apk"
GNIREHTET_APK_LINUX="$PROJECT_ROOT/src/gnirehtet_linux/gnirehtet.apk"

# Check for the Linux gnirehtet binary
if [ -f "$GNIREHTET_BIN" ]; then
    chmod +x "$GNIREHTET_BIN"
    ok "$MSG_GNIREHTET_CHMOD"
    ok "$MSG_GNIREHTET_FOUND"
elif [ -f "$PROJECT_ROOT/src/gnirehtet/gnirehtet" ]; then
    chmod +x "$PROJECT_ROOT/src/gnirehtet/gnirehtet"
    ok "$MSG_GNIREHTET_CHMOD"
else
    warn "$MSG_GNIREHTET_NOT_FOUND"
    info "  Download gnirehtet from: https://github.com/Genymobile/gnirehtet/releases"
    info "  Place the Linux 'gnirehtet' binary and 'gnirehtet.apk' in src/gnirehtet/"
fi

# Ensure APK is present
if [ -f "$GNIREHTET_APK_LINUX" ] && [ ! -f "$GNIREHTET_APK" ]; then
    cp "$GNIREHTET_APK_LINUX" "$GNIREHTET_APK"
    ok "Copied gnirehtet.apk to src/gnirehtet/"
fi

# ===========================================================================
# 7. udev rules for Android USB devices
# ===========================================================================

banner "$MSG_UDEV_TITLE"

UDEV_RULES_FILE="/etc/udev/rules.d/51-android.rules"

# Standard Android USB vendor IDs
ANDROID_VENDOR_IDS=(
    "18d1"   # Google
    "04e8"   # Samsung
    "22b8"   # Motorola
    "0bb4"   # HTC
    "1004"   # LG
    "12d1"   # Huawei
    "2717"   # Xiaomi
    "2a70"   # OnePlus
    "22d9"   # Oppo
    "2d95"   # Vivo
    "05c6"   # Qualcomm
    "17ef"   # Lenovo
    "109b"   # Sony
    "0fce"   # Sony Ericsson
    "04da"   # Panasonic
    "19d2"   # ZTE
    "0489"   # Foxconn
    "04e8"   # Samsung 2
)

setup_udev_rules() {
    # Skip if already exists
    if [ -f "$UDEV_RULES_FILE" ]; then
        info "$MSG_UDEV_SKIP"
        return 0
    fi

    if ! is_root && ! sudo -n true 2>/dev/null; then
        warn "Cannot write udev rules without sudo — skipping."
        return 0
    fi

    info "$MSG_UDEV_SETUP"

    # Build rules content
    local rules=""
    rules+="# Android USB devices — Internet Sharing Tool\n"
    rules+="# Generated by setup_linux.sh\n\n"
    rules+='SUBSYSTEM=="usb", ATTR{idVendor}=="18d1", MODE="0666", GROUP="plugdev"\n'

    for vid in "${ANDROID_VENDOR_IDS[@]}"; do
        rules+="SUBSYSTEM==\"usb\", ATTR{idVendor}==\"$vid\", MODE=\"0666\", GROUP=\"plugdev\"\n"
    done

    echo -e "$rules" | sudo tee "$UDEV_RULES_FILE" > /dev/null

    # Reload udev rules
    sudo udevadm control --reload-rules 2>/dev/null || true
    sudo udevadm trigger 2>/dev/null || true

    # Add user to plugdev group if it exists
    if getent group plugdev >/dev/null 2>&1; then
        sudo usermod -aG plugdev "$USER" 2>/dev/null || true
    fi

    ok "$MSG_UDEV_OK"
}

setup_udev_rules

# ===========================================================================
# 8. Desktop shortcut (.desktop file)
# ===========================================================================

banner "$MSG_SHORTCUT_TITLE"

GUI_PY="$PROJECT_ROOT/gui.py"
DESKTOP_FILE="$HOME/.local/share/applications/internet-sharing.desktop"
DESKTOP_SYMLINK="$HOME/Desktop/internet-sharing.desktop"

create_desktop_shortcut() {
    if [ ! -f "$GUI_PY" ]; then
        warn "$MSG_SHORTCUT_SKIP"
        echo ""
        warn "$MSG_MISSING_FILES"
        info "$MSG_INSTALL_DIR $PROJECT_ROOT"
        info ""
        info "$MSG_DOWNLOAD_HINT"
        echo ""
        return 0
    fi

    mkdir -p "$HOME/.local/share/applications"

    cat > "$DESKTOP_FILE" << DESKTOP_EOF
[Desktop Entry]
Type=Application
Name=Internet Sharing
Name[zh_CN]=USB 网络共享
Comment=Share PC internet to phone via USB
Comment[zh_CN]=将电脑网络通过 USB 共享给手机
Exec=$PYTHON_EXE $GUI_PY
Path=$PROJECT_ROOT
Icon=network-wireless
Terminal=false
Categories=Network;Utility;
Keywords=internet;sharing;usb;tethering;phone;
StartupWMClass=InternetSharing
DESKTOP_EOF

    chmod +x "$DESKTOP_FILE" 2>/dev/null || true
    ok "$MSG_SHORTCUT_CREATED $DESKTOP_FILE"

    # Also create a symlink on Desktop if Desktop folder exists
    if [ -d "$HOME/Desktop" ]; then
        ln -sf "$DESKTOP_FILE" "$DESKTOP_SYMLINK" 2>/dev/null || \
            cp "$DESKTOP_FILE" "$DESKTOP_SYMLINK" 2>/dev/null || true
        ok "$MSG_SHORTCUT_CREATED $DESKTOP_SYMLINK"
    fi

    # Update desktop database
    update-desktop-database "$HOME/.local/share/applications/" 2>/dev/null || true
}

create_desktop_shortcut

# ===========================================================================
# 9. Done
# ===========================================================================

echo ""
echo "============================================================"
echo "  $MSG_DONE"
echo "============================================================"
echo ""
printf "  $MSG_LOCATION\n" "$PROJECT_ROOT"
echo ""
echo "  $MSG_LAUNCH_HINT"
echo ""
[ -f "$PROJECT_ROOT/.venv/bin/activate" ] && \
    echo "  虚拟环境: source $PROJECT_ROOT/.venv/bin/activate"
echo ""
echo "  $MSG_REBOOT_HINT"
echo ""
echo "============================================================"

exit 0
