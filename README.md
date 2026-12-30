# robstride-rs01-debug

灵足时代 **RS01** 关节电机在 **Ubuntu 22.04** 下的学习与调试项目：包含私有 CAN 协议（CH340 USB-CAN `AT` 17 字节串口帧）**只读封装**、分步验证脚本以及零额外依赖的**本地只读网页调试面板**。

> **安全说明**：当前仓库所有脚本均**仅包含只读/安全查询**（获取设备 ID、读取固件版本、通信类型 17 读参数、通信类型 4 `data` 全 0 触发类型 2 反馈帧），不包含使能、运动、写参数、标零或固件升级指令。

📦 **免折腾一键下载（交付压缩包）**：前往 [Releases v1.0](https://github.com/luochuan66/robstride-rs01-debug/releases/tag/v1.0) 下载 `.tar.gz` 或 `.zip` 后执行 `chmod +x install.sh && ./install.sh`。

---

## 目录结构

```text
robstride-rs01-debug/
├── install.sh                 # 一键安装脚本（自动准备 Conda/venv 环境、生成启动脚本与桌面图标）
├── README.md                  # 项目总览与快速上手
├── app/                       # 【核心程序】协议封装与网页调试面板
│   ├── robstride_protocol.py  # RS01 私有 CAN 协议（AT 17 字节帧）只读封装库
│   ├── lesson08_web_debug.py  # 本地 HTTP 后端服务（仅监听 127.0.0.1:8765）
│   └── web_dashboard.html     # 离线深色可视化前端页面（卡片/罗盘/曲线/报文日志）
├── scripts/                   # 【命令行调试】分步只读验证脚本（已自动关联 ../app）
│   ├── lesson03_decode.py     # 离线解析手册示例帧（位运算与 CAN ID 拆分）
│   ├── lesson04_ports.py      # 枚举检查 CH340 串口与 Python 环境
│   ├── lesson05_build_frame.py# 离线构造“获取设备 ID”帧并与手册核对
│   ├── lesson05_read_id.py    # 实机读取电机 CAN ID 与 MCU UID
│   ├── lesson06_read_telemetry.py  # 实机读取电压/角度/速度/电流（类型 17，小端序）
│   └── lesson07_read_temp_fault.py # 实机读取温度/模式/故障位（类型 4→2，大端序）
├── env/                       # 【环境配置】Python 依赖定义
│   ├── environment.yml        # Conda 环境配置（优先使用）
│   └── requirements.txt       # pip / venv 依赖配置（无 Conda 时自动回退使用）
└── docs/                      # 【技术文档】调试记录与二次开发说明
    ├── RS01_Ubuntu调试与对接指南.md    # 完整配置步骤、实测基准与踩坑记录
    └── 网页可视化调试面板制作指南.md   # 网页三层架构原理与正式交付升级方案
```

---

## 硬件与实测基准

- **电机**：灵足时代 RS01，CAN ID `127 (0x7F)`，固件版本 **`0.0.1.1`**
- **USB-CAN 转接板**：CH340（VID/PID `1A86:7523`，串口 `/dev/ttyUSB0`，**不假设支持 SocketCAN**）
- **通信速率**：CAN `1 Mbps`，串口波特率 **`921600`**（已在 Ubuntu 实机验证通过）
- **固件差异提醒**：`0.0.1.1`（`≤ 0.1.2.1`）角度范围为 **`±12.5 rad`**（新版手册为 `±12.57 rad`），且不支持 `0.1.3.0+` 的类型 22/23/24（主动上报等）

---

## 快速上手（环境配置）

### 方式一：一键安装脚本（推荐）

```bash
git clone https://github.com/luochuan66/robstride-rs01-debug.git
cd robstride-rs01-debug
chmod +x install.sh
./install.sh
```

安装完成后直接双击桌面 **“RS01 调试面板”**（或运行 `./start_dashboard.sh`），浏览器会自动打开 `http://127.0.0.1:8765`。

### 方式二：手动配置 Conda 环境

```bash
conda env create -f env/environment.yml
conda activate duoji
python scripts/lesson04_ports.py
python app/lesson08_web_debug.py
```

### 常见环境问题
- **串口权限不足**：执行 `sudo usermod -aG dialout $USER`，注销重新登录后生效。
- **`brltty` 抢占 CH340 串口**：如果不使用盲文显示器，推荐卸载：`sudo apt remove brltty`。
- **详细排错与协议说明**：查看 [docs/RS01_Ubuntu调试与对接指南.md](./docs/RS01_Ubuntu调试与对接指南.md) 和 [docs/网页可视化调试面板制作指南.md](./docs/网页可视化调试面板制作指南.md)。
