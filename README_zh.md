# Internet Sharing Tool / USB 网络共享工具

> 一根连接电脑与手机的虚拟网线——通过 USB 共享网络。

将电脑网络通过 USB 共享给手机。支持 Windows (WinNAT) 和 Linux (iptables)。For English docs, see [README.md](README.md).

## 免责声明

本工具相当于一根**虚拟网线**，用于在您拥有的设备之间合法共享网络。您必须：

- **仅在**您拥有或有权管理的设备和网络上使用本软件。
- 遵守您所在地区的**所有适用网络安全法律和法规**。
- 未经明确授权，不得使用本工具绕过网络限制、防火墙或访问控制。

开发者对任何误用、违法行为或因使用本软件造成的损害**不承担任何责任**。使用本工具即表示您同意对自己的行为负全部责任。

---

## 功能特性

- 跨平台：**Windows** (PowerShell / WinNAT) 和 **Linux** (iptables / iproute2)
- 自动检测网络适配器（Wi-Fi、以太网、USB RNDIS）
- 一键配置 NAT + IP 转发 + 防火墙
- 内置 **Gnirehtet** 集成——通过 ADB 中继 TCP 流量（无需 root）
- ADB 手机自动配置（多策略回退）
- 双主题 GUI（暗色 / 亮色一键切换），WARP 风格精修设计
- 完整 CLI，中英双语帮助文本
- 硬件扫描、PnP 手机检测、USB 网络共享分步指引

## 工作原理

```
+-------------+     USB 数据线     +--------------+
|    电脑      | <----------------> |    手机       |
|             |                    |              |
|  互联网      | ----NAT 转发---->  |  通过电脑上网  |
|  (WiFi/ETH) |  192.168.137.0/24  | 192.168.137.2|
+-------------+                    +--------------+
       |                                   ^
       +-------- Gnirehtet ADB VPN --------+
                (回退方案，无需 root)
```

1. 在电脑 USB 网卡上设置静态 IP `192.168.137.1`
2. 启用 IP 转发（注册表 / sysctl）
3. 创建 NAT（WinNAT / iptables MASQUERADE）
4. 自动启动 Gnirehtet 通过 ADB 中继手机流量（无需 root）

## 环境要求

| 组件 | 最低要求 |
|------|---------|
| 操作系统 | Windows 10+ / Linux (kernel 4.x+) |
| Python | 3.8+ |
| 手机 | Android，需开启 USB 调试 |
| 权限 | 管理员 / root（配置 NAT 和 IP 需要） |

### 可选依赖

```bash
pip install -r requirements.txt   # psutil 用于增强网络状态显示
```

## 快速开始

### 1. 手机设置

- 开启「开发者选项」>「USB 调试」
- 用 USB 数据线连接手机和电脑
- 手机上信任此电脑
- 开启「USB 网络共享」（设置 > 连接 > 移动热点和网络共享 > USB 网络共享）

### 2. 命令行

```bash
python main.py list               # 列出适配器
python main.py start              # 自动检测并开始共享
python main.py start -s "Wi-Fi"   # 指定互联网源适配器
python main.py start --no-phone   # 仅配置电脑端
python main.py status             # 查看状态
python main.py stop               # 停止共享并清理
python main.py gnirehtet-start    # 手动启动 Gnirehtet 中继
```

### 3. 图形界面

```bash
python gui.py                     # 或: python main.py gui
```

- 右上角图标切换暗色 / 亮色主题
- 点击**滑动开关**连接 / 断开
- NAT 配置成功后自动启动 Gnirehtet

## 手机上网方式

电脑端 NAT 配置全自动。手机端通过以下方式上网：

1. **ADB 路由**（首先尝试——Android 10+ 可能需要 root）
2. **Gnirehtet**（自动回退——创建 ADB VPN，无需 root）

如果 `bin/` 中没有 Gnirehtet，请从 [Genymobile/gnirehtet](https://github.com/Genymobile/gnirehtet) 下载，将二进制文件和 APK 放入 `bin/` 目录。

手动 ADB 配置（如有需要）：
```bash
adb shell settings put global usb_ethernet_enabled 1
adb shell ip addr add 192.168.137.2/24 dev rndis0
adb shell ip route add default via 192.168.137.1 dev rndis0
```

## Linux 说明

Linux 下工具使用：
- `ip addr` / `ip link` 管理适配器
- `iptables -t nat -A POSTROUTING -j MASQUERADE` 配置 NAT
- `sysctl net.ipv4.ip_forward` 控制路由转发
- `udevadm trigger` 触发硬件扫描
- `lsusb` 检测手机

请使用 `sudo` 运行，或确保用户对网络命令有无密码 sudo 权限。

## 项目结构

```
Share-Internet-to-Phone/
├── bin/                  # Gnirehtet 二进制文件 + APK
├── src/
│   ├── __init__.py
│   ├── utils.py          # 管理员检测、PowerShell/shell、注册表、平台辅助
│   ├── network.py        # 适配器检测、IP 配置（Win + Linux）
│   ├── core.py           # NAT、路由、防火墙、ADB 手机配置（Win + Linux）
│   └── gnirehtet.py      # Gnirehtet 中继进程管理
├── main.py               # CLI 入口（中英双语帮助）
├── gui.py                # GUI 入口（双主题、WARP 设计）
├── requirements.txt
├── README.md             # 英文文档
└── README_zh.md          # 中文文档（本文件）
```

## 故障排除

| 症状 | 解决方案 |
|------|---------|
| "Access denied" / 权限错误 | 以管理员身份运行 (Win) 或使用 `sudo` (Linux) |
| 找不到 USB 适配器 | 在手机上开启 USB 网络共享，然后点 Refresh |
| NAT 创建失败 | 检查 Docker/WSL/Hyper-V NAT 冲突。运行 `Get-NetNat \| Remove-NetNat` (Win) |
| Gnirehtet 不可用 | 将 `gnirehtet.exe` + `gnirehtet.apk` 放入 `bin/` 目录 |
| 连接后手机仍无法上网 | ADB 路由可能需要 root。Gnirehtet 应自动处理。如未生效，手动运行 `gnirehtet.exe run` |

## 许可证

MIT License。欢迎提交 Issue 和 Pull Request！

## 致谢

本项目集成了 Genymobile 的 **[Gnirehtet](https://github.com/Genymobile/gnirehtet)**，通过 ADB 实现反向网络共享。Gnirehtet 是目前最可靠的无需 root 即可将手机流量中转到电脑的方案。衷心感谢 Genymobile 团队开发了这一优秀工具。
