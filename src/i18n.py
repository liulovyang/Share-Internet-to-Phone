"""
i18n / localisation — EN / ZH.
Usage: from src.i18n import L; L("connected")
"""

import locale as _locale
import logging

logger = logging.getLogger(__name__)

# =========================================================================
#  Translation tables
# =========================================================================
EN = {
    "app_title": "Internet Sharing",
    "disconnected": "Disconnected",
    "connecting": "Connecting...",
    "connected": "Connected",
    "connection_failed": "Connection failed",
    "disconnecting": "Disconnecting...",
    "source": "Source",
    "usb_adapter": "USB Adapter",
    "gateway_ip": "Gateway IP",
    "phone_ip": "Phone IP",
    "subnet": "Subnet",
    "dns_servers": "DNS Servers",
    "primary": "Primary",
    "secondary": "Secondary",
    "internet_source": "Internet Source",
    "usb_adapter_label": "USB Adapter",
    "refresh": "Refresh",
    "rescan": "Rescan",
    "test_dns": "Test DNS",
    "testing": "Testing...",
    "no_dns": "No DNS entered",
    "nat_active": "NAT active -- starting Gnirehtet...",
    "gnirehtet_started": "[+] Gnirehtet relay started -- phone online!",
    "gnirehtet_failed": "Gnirehtet failed. Check ADB and phone connection.",
    "gnirehtet_unavailable": "Gnirehtet not available (install in src/gnirehtet/).",
    "gnirehtet_running": "Gnirehtet already running.",
    "admin_required": "Requesting administrator privileges...",
    "shutting_down": "Shutting down...",
    "no_adapters": "No network adapters found.",
    "phone_found": "Phone hardware found -- enable USB tethering, then Refresh.",
    "no_phone": "No phone detected. Connect USB and enable USB tethering.",
    "scanning": "Scanning for new hardware...",
    "rescan_ok": "Rescan complete.",
    "rescan_done": "Rescan finished.",
    "traffic_title": "Traffic Monitor",
    "traffic_rx": "Download",
    "traffic_tx": "Upload",
    "light": "Light",
    "dark": "Dark",
    "preset_custom": "Custom",
    "preset_google": "Google",
    "preset_cloudflare": "Cloudflare",
    "preset_ali": "AliDNS (Alibaba)",
    "preset_baidu": "Baidu (Baidu)",
    "preset_114": "114 DNS",
    "preset_huawei": "Huawei (Huawei)",
    "preset_isp": "Operator (ISP)",
    "dns_test_ok": "OK",
    "dns_test_unreachable": "unreachable",
    "dns_test_error": "error",
}

ZH = {
    "app_title": "网络共享",
    "disconnected": "未连接",
    "connecting": "连接中...",
    "connected": "已连接",
    "connection_failed": "连接失败",
    "disconnecting": "断开中...",
    "source": "互联网源",
    "usb_adapter": "USB 适配器",
    "gateway_ip": "网关 IP",
    "phone_ip": "手机 IP",
    "subnet": "子网",
    "dns_servers": "DNS 服务器",
    "primary": "首选",
    "secondary": "备用",
    "internet_source": "互联网源",
    "usb_adapter_label": "USB 适配器",
    "refresh": "刷新",
    "rescan": "扫描硬件",
    "test_dns": "测试 DNS",
    "testing": "测试中...",
    "no_dns": "未输入 DNS",
    "nat_active": "NAT 已激活 -- 正在启动 Gnirehtet...",
    "gnirehtet_started": "[+] Gnirehtet 中继已启动 -- 手机应可上网！",
    "gnirehtet_failed": "Gnirehtet 启动失败，请检查 ADB 和手机连接。",
    "gnirehtet_unavailable": "Gnirehtet 不可用（请安装到 src/gnirehtet/）。",
    "gnirehtet_running": "Gnirehtet 已在运行。",
    "admin_required": "正在请求管理员权限...",
    "shutting_down": "正在关闭...",
    "no_adapters": "未找到网络适配器。",
    "phone_found": "检测到手机硬件 -- 请开启 USB 网络共享，然后点刷新。",
    "no_phone": "未检测到手机。请连接 USB 并开启 USB 网络共享。",
    "scanning": "正在扫描新硬件...",
    "rescan_ok": "扫描完成。",
    "rescan_done": "扫描结束。",
    "traffic_title": "流量监控",
    "traffic_rx": "下载",
    "traffic_tx": "上传",
    "light": "浅色",
    "dark": "深色",
    "preset_custom": "自定义",
    "preset_google": "Google",
    "preset_cloudflare": "Cloudflare",
    "preset_ali": "阿里 DNS",
    "preset_baidu": "百度 DNS",
    "preset_114": "114 DNS",
    "preset_huawei": "华为 DNS",
    "preset_isp": "运营商默认",
    "dns_test_ok": "正常",
    "dns_test_unreachable": "不可达",
    "dns_test_error": "错误",
}

# =========================================================================
#  Current language
# =========================================================================
_current = EN.copy()


def detect_system_lang() -> str:
    """Return 'zh' or 'en' based on system locale."""
    try:
        loc = _locale.getdefaultlocale()
        if loc and loc[0]:
            return "zh" if loc[0].startswith("zh") else "en"
    except Exception:
        pass
    return "en"


def set_lang(lang: str):
    global _current
    if lang == "zh":
        _current = ZH
    else:
        _current = EN


def L(key: str, *args) -> str:
    """Look up translation.  Falls back to key if missing."""
    text = _current.get(key, EN.get(key, key))
    if args:
        text = text.format(*args)
    return text


def toggle_lang() -> str:
    """Toggle between zh/en, return new lang code."""
    new_lang = "zh" if _current is EN else "en"
    set_lang(new_lang)
    return new_lang


# Auto-detect on import
_lang = detect_system_lang()
set_lang(_lang)
logger.info("Language: %s", _lang)
