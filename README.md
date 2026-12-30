# robstride-rs01-debug

灵足时代 **RS01** 关节电机在 **Ubuntu 22.04** 下的学习与调试项目：包含私有 CAN 协议（CH340 USB-CAN `AT` 17 字节串口帧）**只读封装**、分阶段验证脚本以及零额外依赖的**本地只读网页调试面板**。

> **安全说明**：当前仓库所有脚本均**仅包含只读/安全查询**（获取设备 ID、读取固件版本、通信类型 17 读参数、通信类型 4 `data` 全 0 触发类型 2 反馈帧），不包含使能、运动、写参数、标零或固件升级指令。

详细排查记录、协议细节与踩坑汇总请查看：[RS01_Ubuntu调试与对接指南.md](./RS01_Ubuntu调试与对接指南.md)  
网页可视化面板实现原理与甲方交付升级思路请查看：[网页可视化调试面板制作指南.md](./网页可视化调试面板制作指南.md)

---

## 硬件与实测基准

- **电机**：灵足时代 RS01，CAN ID `127 (0x7F)`，固件版本 **`0.0.1.1`**
- **USB-CAN 转接板**：CH340（VID/PID `1A86:7523`，串口 `/dev/ttyUSB0`，**不假设支持 SocketCAN**）
- **通信速率**：CAN `1 Mbps`，串口波特率 **`921600`**（已在 Ubuntu 实机验证通过）
- **固件差异提醒**：`0.0.1.1`（`≤ 0.1.2.1`）角度范围为 **`±12.5 rad`**（新版手册为 `±12.57 rad`），且不支持 `0.1.3.0+` 的类型 22/23/24（主动上报等）

---

## 环境配置

### 1. 创建并激活 Conda 环境

```bash
git clone https://github.com/luochuan66/robstride-rs01-debug.git
cd robstride-rs01-debug
conda env create -f environment.yml
conda activate duoji
```

环境依赖（见 [environment.yml](./environment.yml)）：
- `python=3.10`
- `pyserial=3.5`
- 网页调试面板仅使用 Python 标准库（`http.server` / `json` / `threading`），**无需安装任何额外第三方包**。

### 2. 检查串口与权限

```bash
ls -la /dev/ttyUSB0
python lesson04_ports.py
```

若提示权限不足，将当前用户加入 `dialout` 组（重新登录后生效）：
```bash
sudo usermod -aG dialout $USER
```

### 3. 处理 Ubuntu `brltty` 串口抢占问题

Ubuntu 默认的 `brltty`（盲文终端服务）可能会误把 CH340（`1A86:7523`）当成盲文点显器并抢占 `/dev/ttyUSB0`。如果不需要盲文显示器，推荐卸载：

```bash
sudo apt remove brltty
```

（可选）若同时接入多个 USB 串口设备，可添加 udev 规则绑定固定别名 `/dev/ttyRS01`：
```bash
echo 'SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", MODE="0666", SYMLINK+="ttyRS01"' | sudo tee /etc/udev/rules.d/99-robstride-ch340.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

---

## 文件与使用顺序

| 文件 | 说明 |
| :--- | :--- |
| `robstride_protocol.py` | RS01 私有 CAN 协议（AT 17 字节帧）只读封装库 |
| `lesson03_decode.py` | 离线解析手册示例帧（位运算与 CAN ID 拆分） |
| `lesson04_ports.py` | 检查 Conda 环境并枚举 `1A86:7523` 串口 |
| `lesson05_build_frame.py` | 离线构造“获取设备 ID”帧并与手册交叉核对 |
| `lesson05_read_id.py` | 实机读取电机 CAN ID 与 64 位 MCU UID |
| `lesson06_read_telemetry.py` | 实机读取 `VBUS`、`mechPos`、`mechVel`、`iqf`（通信类型 17，小端序） |
| `lesson07_read_temp_fault.py` | 实机读取温度、模式、故障位、反馈角度/速度/力矩（通信类型 4→2，大端序） |
| `lesson08_web_debug.py` + `web_dashboard.html` | 本地只读网页调试面板（`http://127.0.0.1:8765`） |
| `start_dashboard.sh` | 一键启动脚本（自动避开端口占用，独立会话打开 Firefox） |

启动本地网页调试面板：
```bash
conda activate duoji
python lesson08_web_debug.py
```
然后在浏览器打开 `http://127.0.0.1:8765`（按 `Ctrl + C` 安全退出）。

---

## 后续日常同步命令

```bash
git status
git add .
git commit -m "描述你的修改"
git push
```
