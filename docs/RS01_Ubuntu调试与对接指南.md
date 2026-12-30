# 灵足时代 RS01 关节电机 Ubuntu 调试与对接指南

> 本文档整理了当前已完成的配置、实测参数、协议要点、踩坑记录与安全边界，方便后续同学快速接手调试。  
> **当前阶段所有代码均为只读/安全查询**，不包含任何使能、运动、写参数、标零或固件升级指令。

---

## 1. 硬件与开发环境清单

### 硬件情况
| 项目 | 规格 / 实测状态 |
| :--- | :--- |
| 主测电机 | 灵足时代 **RS01**，CAN ID = **`127 (0x7F)`**，固件版本 **`0.0.1.1`** |
| MCU 唯一标识符 | `8B 29 30 02 0C 34 38 0A`（实测通过通信类型 0 读取） |
| 备用电机 | **RS04**（暂时缺少线束，未调试） |
| USB-CAN 转接板（已通） | **CH340**（VID/PID：`1A86:7523`，串口 `/dev/ttyUSB0`），Windows 官方上位机与 Ubuntu 串口均已调通 |
| USB-CAN 转接板（待测） | **DingLab USB2CAN V2.0**（暂未测试） |
| 通信参数 | CAN 速率 **1 Mbps**；CH340 串口波特率 **`921600`**（已在 Ubuntu 实机验证） |

### 软件环境
- 操作系统：**Ubuntu 22.04.5 LTS**
- 编辑器：VS Code
- 项目目录：`/home/rm/Projects/duoji`
- Conda 环境：**`duoji`**（Python `3.10`，`pyserial=3.5`）
- 配置文件：[environment.yml](file:///home/rm/Projects/duoji/environment.yml)

---

## 2. 项目文件说明

| 文件 | 作用 |
| :--- | :--- |
| `rodstride调试/` | RS01 / RS04 官方说明书、上位机压缩包、参考资料与链接记录 |
| `environment.yml` | Conda 环境 `duoji` 依赖配置 |
| `lesson03_decode.py` | 离线解析手册示例帧（练习十六进制、移位、按位与、CAN ID 拆分） |
| `lesson04_ports.py` | 检查 Python / Conda 环境并枚举 `1A86:7523` 串口（不打开串口） |
| `robstride_protocol.py` | RS01 私有 CAN 协议（AT 17 字节串口帧）**只读基础封装库** |
| `lesson05_build_frame.py` | 离线构造“获取设备 ID”帧并与手册示例交叉验证 |
| `lesson05_read_id.py` | 实机发送通信类型 0，读取电机 CAN ID 与 64 位 MCU UID |
| `lesson06_read_telemetry.py` | 实机发送通信类型 17，读取 `VBUS`、`mechPos`、`mechVel`、`iqf` |
| `lesson07_read_temp_fault.py` | 实机发送安全停止帧（类型 4，`data` 全 0），读取类型 2 反馈帧（温度、模式、故障） |
| `lesson08_web_debug.py` | 本地只读网页调试面板后端（`http://127.0.0.1:8765`，零额外依赖） |
| `web_dashboard.html` | 深色离线前端页面（卡片、角度罗盘、实时曲线、原始报文日志） |
| `start_dashboard.sh` | 一键启动脚本（自动避开重复占用端口，独立会话打开 Firefox） |
| `~/Desktop/RS01-调试面板.desktop` | 桌面快捷方式 |

---

## 3. 新手从零配置步骤

### 步骤 1：创建并激活 Conda 环境
```bash
cd ~/Projects/duoji
conda env create -f environment.yml
conda activate duoji
```
如果环境已存在，只需：
```bash
conda activate duoji
cd ~/Projects/duoji
```

### 步骤 2：检查 USB-CAN 串口识别与权限
```bash
ls -la /dev/ttyUSB0
python lesson04_ports.py
```
预期看到：
- `/dev/ttyUSB0` 权限属组为 `dialout`（确保当前用户已在 `dialout` 组）
- `Conda 环境目录：/home/rm/miniconda3/envs/duoji`
- `pySerial 版本：3.5`
- `匹配串口：/dev/ttyUSB0`，`匹配数量：1`

### 步骤 3：处理 `brltty` 串口抢占（重要）
**`brltty` 是什么？**  
Linux 自带的盲文终端守护进程，用来驱动盲文点显器。部分盲文设备内部使用 CH340/FTDI 芯片，导致 Ubuntu 误把 `1A86:7523` 转接板当成盲文显示器并抢走 `/dev/ttyUSB0`。一般机器人、电机、单片机、ROS2 项目都完全用不到它。

**本机当前状态（已排查）：**
- `brltty-udev.service`：**`masked`**（重启后仍保持屏蔽）
- `brltty.service`：**`disabled`**
- `brltty` 软件包与 `/usr/lib/udev/rules.d/85-brltty.rules` 仍在系统中

**如果后续换新电脑或想彻底根除，建议执行：**
```bash
sudo apt remove brltty
```

**（可选）多串口设备时固定别名 `/dev/ttyRS01`：**
```bash
echo 'SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", MODE="0666", SYMLINK+="ttyRS01"' | sudo tee /etc/udev/rules.d/99-robstride-ch340.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

---

## 4. 逐级验证流程与实测基准数据

每次只验证一个小阶段，全部在已激活 `duoji` 环境且位于 `~/Projects/duoji` 目录的终端运行：

### ① 离线组帧验证（无需通电）
```bash
python lesson05_build_frame.py
```
预期：与第三课手册示例帧完全一致，并构造出获取设备 ID 帧：
```text
TX: 41 54 00 07 EB FC 08 00 00 00 00 00 00 00 00 0D 0A
```

### ② 串口通信与设备 ID 验证（需安全上电）
```bash
python lesson05_read_id.py
```
实测基准：
```text
RX: 41 54 00 03 FF F4 08 8B 29 30 02 0C 34 38 0A 0D 0A
CAN ID=0x00007FFE | 通信类型=0 | 电机 CAN ID=127 (0x7F) | MCU UID=8B 29 30 02 0C 34 38 0A
```
此步证实：`/dev/ttyUSB0`、波特率 **`921600`**、CH340 透传协议全部正常。

### ③ 读取电压、位置、速度、电流滤波值（通信类型 17）
```bash
python lesson06_read_telemetry.py
```
实测基准（静止、未使能状态）：
- `VBUS (0x701C)`：`23.8250 V`（`status=0x00`）
- `mechPos (0x7019)`：`-0.8800 rad`
- `mechVel (0x701B)`：`-0.0047 rad/s`
- `iqf (0x701A)`：`0.0000 A`

> **供电提醒**：RS01 官方手册标明工作电压为 **24~50 VDC**（额定 36 V）。当前实测 **`23.8250 V`** 略低于 24 V 下限，虽未触发欠压故障，但后续做带载或使能测试前建议调高到 24 V 以上（如 36 V）。

### ④ 读取温度、模式状态与故障位（通信类型 4 → 2）
```bash
python lesson07_read_temp_fault.py
```
实测基准：
- 模式状态：`0 -> Reset（复位模式）`
- 温度：`25.3 ℃`
- 反馈角度（类型 2）：`-0.8799 rad`
- 反馈速度：`0.0490 rad/s`
- 反馈力矩：`-0.0003 N·m`
- 故障掩码：`0b000000`（无故障）

### ⑤ 启动本地只读网页调试面板
**方式 A（命令行）：**
```bash
python lesson08_web_debug.py
```
浏览器打开：`http://127.0.0.1:8765`，按 `Ctrl + C` 安全退出。

**方式 B（桌面快捷方式）：**
直接双击桌面的 **“RS01 调试面板”** 图标（会自动检测端口占用并在独立会话拉起 Firefox 打开页面）。  
若在新机器上首次使用桌面图标无反应，请先**右键图标 → 允许启动**。

---

## 5. 协议要点与固件 `0.0.1.1` 差异（极易踩坑）

1. **CH340 不是 SocketCAN**
   - 直接走串口 `/dev/ttyUSB0` 的 **17 字节 `AT` 帧**：
     `AT`（2B）+ `(can_id << 3) | 0x04`（4B 大端）+ 长度 `0x08`（1B）+ 数据（8B）+ `\r\n`（2B）。
   - `bit2 = 1`（`0x04`）代表 29 位扩展数据帧。

2. **固件 `0.0.1.1` 的角度范围是 `±12.5 rad`（不是新版的 `±12.57 rad`）**
   - 手册第 43 页注明：`0.1.2.1` 及之前版本为 `±12.5 rad`，之后版本为 `±12.57 rad`。
   - **实测交叉验证**：按 `±12.5 rad` 解码类型 2 得到 `-0.8799 rad`，与类型 17 浮点 `mechPos = -0.8800 rad` 仅差 `0.0001 rad`（若误用 `±12.57 rad` 会变成 `-0.8848 rad`）。

3. **旧固件不支持部分新版通信类型**
   - 手册第 35–36 页标注：通信类型 **22（数据保存）**、**23（改波特率）**、**24（主动上报）** 均为 **`0.1.3.0` 后才支持**。
   - 因此不要依赖主动上报，应采用主动轮询。

4. **大端序与小端序混用（最容易写反）**
   - AT 帧头里的 `raw_id`：**大端序**（`big`）
   - 通信类型 **17** 数据区（`index` 与 `float` 值）：**小端序**（`<H`、`<f`）
   - 通信类型 **2** 数据区（位置、速度、力矩、温度）：**大端序**（`>HHHH`）

5. **通信类型 4 查反馈时 `Byte0` 必须为 `0`**
   - 手册规定 `Byte0 = 1` 会**清除故障**；排查阶段务必发送全 0 数据区，避免掩盖真实故障位。

---

## 6. 实际遇到的问题与解决办法汇总

| 问题现象 | 原因 | 解决方法 |
| :--- | :--- | :--- |
| `python: can't open file '/home/rm/lesson04_ports.py'` | 终端当前目录在 `~`（`/home/rm`），使用了相对路径 | 先执行 `cd ~/Projects/duoji` 再运行脚本 |
| CH340 `/dev/ttyUSB0` 被抢占 / 找不到 | `brltty` 误把 `1A86:7523` 当成盲文显示器 | 屏蔽 `brltty-udev.service`；如需彻底根除运行 `sudo apt remove brltty` |
| 双击桌面快捷方式“没反应、弹窗闪退” | 之前终端里仍运行着 `lesson08_web_debug.py`，占用了 `127.0.0.1:8765`，新实例报 `Address already in use` 后退出 | 更新 `start_dashboard.sh`：先检测 `8765` 端口是否已在运行，若已在运行则直接开浏览器；异常退出时 `read` 暂停窗口保留报错 |
| 桌面启动脚本退出后 Firefox 没打开 | 临时终端关闭时，普通后台 `xdg-open` 随进程组被中断 | 改用 `setsid -f firefox "http://127.0.0.1:8765"`（找不到时回退 `xdg-open`），让浏览器在独立会话启动 |

---

## 7. 安全规范与后续计划

### 安全红线
- 未明确确认**供电电压（24~50 VDC）、机械固定/空载安全、急停手段**之前，**禁止发送**：使能（类型 3）、运控/位置/速度/电流指令（类型 1 / 类型 18）、标零（类型 6）、改 ID（类型 7）、升级固件。
- `robstride_protocol.py` 与 `lesson08_web_debug.py` 当前均刻意保持**只读/安全查询**。

### 后续可继续对接的任务
1. 在网页调试面板点击 **“读取固件版本”**，通过通信类型 4（`Byte0=0x00, Byte1=0xC4`）实测核对 `0.0.1.1`。
2. 补齐 **RS04** 线束后，按同样只读流程验证其 ID、固件版本与参数范围（**注意 RS04 力矩/速度/角度量程与 RS01 不同，需单独核对 RS04 手册**）。
3. 测试 **DingLab USB2CAN V2.0** 的 Linux 驱动/协议兼容情况。
4. 在确认机械固定与供电达标后，再设计带**参数限幅、急停（类型 4）、超时看门狗**的独立控制脚本。
