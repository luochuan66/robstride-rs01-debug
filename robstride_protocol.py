"""灵足时代 RS01 私有 CAN 协议（AT 串口转 CAN 封装）只读基础库。

当前阶段（第五课）只提供离线组帧、解帧与只读查询命令，
刻意不包含使能、运动、写参数、标零、修改 ID 或固件升级指令。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

# 常用默认值（与第三课示例及 RS01 官方手册一致）
DEFAULT_HOST_ID = 0xFD  # 主机 CAN ID = 253
DEFAULT_MOTOR_ID = 0x7F  # 你的 RS01 实测 CAN ID = 127

# 通信类型（29 位 CAN ID 的 bit28~bit24）
COMM_TYPE_GET_ID = 0x00  # 获取设备 ID 与 64 位 MCU 唯一标识符
COMM_TYPE_FEEDBACK = 0x02  # 电机反馈数据
COMM_TYPE_STOP = 0x04  # 停止运行 / 版本号读取（Byte0=0x00, Byte1=0xC4）
COMM_TYPE_READ_PARAM = 0x11  # 通信类型 17：单个参数读取
COMM_TYPE_FAULT = 0x15  # 通信类型 21：故障反馈帧

# 只读遥测参数索引（来自 RS01 手册第 38 页）
PARAM_MECH_POS = 0x7019  # 负载端计圈机械角度 (float, rad, R)
PARAM_IQF = 0x701A  # iq 滤波值 (float, A, R)
PARAM_MECH_VEL = 0x701B  # 负载端转速 (float, rad/s, R)
PARAM_VBUS = 0x701C  # 母线电压 (float, V, R)

# RS01 物理量范围（重要：固件差异提醒）
# 手册第 43 页注明：0.1.2.1 及之前版本 P_MIN/P_MAX 为 ±12.5 rad，之后为 ±12.57 rad。
# 你的 RS01 当前固件为 0.0.1.1，因此这里使用 ±12.5。
P_MIN_FW_LEGACY = -12.5
P_MAX_FW_LEGACY = 12.5
V_MIN = -44.0
V_MAX = 44.0
T_MIN = -17.0
T_MAX = 17.0

# AT 串口帧固定参数（CH340 USB-CAN 透传格式）
AT_HEADER = b"AT"  # 0x41 0x54
AT_FOOTER = b"\r\n"  # 0x0D 0x0A
AT_EXT_FRAME_FLAG = 0x04  # 低 3 位：bit2=1 表示 29 位扩展帧，bit1=0 表示数据帧
AT_FRAME_LEN = 17


@dataclass(frozen=True)
class DecodedAtFrame:
    """解码后的 AT 串口 CAN 帧。"""

    raw_id: int
    can_id: int
    comm_type: int
    data_area2: int
    target_id: int
    data: bytes

    @property
    def host_id(self) -> int:
        """在主机发出的请求帧中，data_area2 的低 8 位通常是主机 ID。"""
        return self.data_area2 & 0xFF


def build_can_id(comm_type: int, data_area2: int, target_id: int) -> int:
    """按灵足私有协议规则拼接 29 位扩展 CAN ID。

    位布局：
      - bit28~bit24 (5 位): 通信类型 comm_type (0x00 ~ 0x1F)
      - bit23~bit8 (16 位): 数据区 2 data_area2 (0x0000 ~ 0xFFFF)
      - bit7~bit0  (8 位): 目标地址 target_id (0x00 ~ 0xFF)
    """
    if not (0 <= comm_type <= 0x1F):
        raise ValueError(f"comm_type 超出 5 位范围 (0..31): {comm_type}")
    if not (0 <= data_area2 <= 0xFFFF):
        raise ValueError(f"data_area2 超出 16 位范围 (0..65535): {data_area2}")
    if not (0 <= target_id <= 0xFF):
        raise ValueError(f"target_id 超出 8 位范围 (0..255): {target_id}")
    return (comm_type << 24) | (data_area2 << 8) | target_id


def encode_at_frame(can_id: int, data: bytes = b"\x00" * 8) -> bytes:
    """将 29 位扩展 CAN ID 和 8 字节数据区封装为 17 字节 CH340 AT 串口帧。

    帧格式（共 17 字节）：
      [0:2]  帧头 b"AT" (41 54)
      [2:6]  (can_id << 3) | 0x04，大端序 4 字节（bit2=1 表示扩展帧）
      [6]    数据长度（固定 8）
      [7:15] 8 字节 CAN 数据区
      [15:17] 帧尾 b"\\r\\n" (0D 0A)
    """
    if not (0 <= can_id <= 0x1FFFFFFF):
        raise ValueError(f"can_id 超出 29 位范围: 0x{can_id:X}")
    if len(data) != 8:
        raise ValueError(f"CAN 数据区长度必须为 8 字节，实际为 {len(data)}")

    raw_id = (can_id << 3) | AT_EXT_FRAME_FLAG
    return AT_HEADER + raw_id.to_bytes(4, byteorder="big") + bytes([len(data)]) + data + AT_FOOTER


def decode_at_frame(frame: bytes) -> DecodedAtFrame:
    """把 17 字节 AT 串口帧解析回 CAN ID 字段和数据区。"""
    if len(frame) != AT_FRAME_LEN:
        raise ValueError(f"帧长度必须为 {AT_FRAME_LEN} 字节，实际为 {len(frame)}")
    if frame[:2] != AT_HEADER or frame[-2:] != AT_FOOTER:
        raise ValueError("帧头不是 AT 或帧尾不是 \\r\\n")

    raw_id = int.from_bytes(frame[2:6], byteorder="big")
    if (raw_id & 0x04) == 0:
        raise ValueError("该帧不是 29 位扩展帧（bit2 不为 1）")

    can_id = raw_id >> 3
    length = frame[6]
    data = frame[7:-2]
    if length != len(data):
        raise ValueError(f"长度字段 {length} 与实际数据长度 {len(data)} 不一致")

    comm_type = (can_id >> 24) & 0x1F
    data_area2 = (can_id >> 8) & 0xFFFF
    target_id = can_id & 0xFF
    return DecodedAtFrame(
        raw_id=raw_id,
        can_id=can_id,
        comm_type=comm_type,
        data_area2=data_area2,
        target_id=target_id,
        data=data,
    )


def build_get_device_id_frame(
    motor_id: int = DEFAULT_MOTOR_ID,
    host_id: int = DEFAULT_HOST_ID,
) -> bytes:
    """构造通信类型 0（获取设备 ID）的只读请求帧。

    官方手册定义：
      - comm_type = 0x00
      - bit15~8   = host_id (如 0xFD)
      - bit7~0    = target motor_id (如 0x7F)
      - data      = 8 个 0x00
    """
    can_id = build_can_id(COMM_TYPE_GET_ID, host_id, motor_id)
    return encode_at_frame(can_id, b"\x00" * 8)


def build_read_param_frame(
    index: int,
    motor_id: int = DEFAULT_MOTOR_ID,
    host_id: int = DEFAULT_HOST_ID,
) -> bytes:
    """构造通信类型 17（单个参数读取，0x11）的只读请求帧。

    官方手册定义：
      - comm_type = 0x11
      - bit15~8   = host_id
      - bit7~0    = target motor_id
      - Byte0~1   = index（小端序：低字节在前，高字节在后）
      - Byte2~7   = 全 0
    """
    if not (0 <= index <= 0xFFFF):
        raise ValueError(f"参数索引超出 16 位范围: 0x{index:X}")
    can_id = build_can_id(COMM_TYPE_READ_PARAM, host_id, motor_id)
    data = struct.pack("<H6s", index, b"\x00" * 6)
    return encode_at_frame(can_id, data)


@dataclass(frozen=True)
class ParamReadResponse:
    """通信类型 17（单个参数读取）的应答解析结果。"""

    motor_id: int
    host_id: int
    status: int  # 0x00 表示读取成功，0x01 表示读取失败
    index: int
    raw_value: bytes  # Byte4~7，小端序

    @property
    def ok(self) -> bool:
        return self.status == 0x00

    def as_float(self) -> float:
        """按 32 位小端序 IEEE-754 浮点数解码 Byte4~7。"""
        return struct.unpack("<f", self.raw_value)[0]


def parse_read_param_response(frame: bytes) -> ParamReadResponse:
    """解析通信类型 17（0x11）的应答帧（手册第 35、39 页）。

    应答帧 CAN ID：
      - bit28~24: 0x11
      - bit23~16: 0x00 成功 / 0x01 失败
      - bit15~8 : 电机 CAN ID
      - bit7~0  : 主机 CAN ID
    数据区：
      - Byte0~1: index（小端序）
      - Byte2~3: 00 00
      - Byte4~7: 参数值（小端序）
    """
    decoded = decode_at_frame(frame)
    if decoded.comm_type != COMM_TYPE_READ_PARAM:
        raise ValueError(f"不是通信类型 17 的应答帧，实际类型: 0x{decoded.comm_type:02X}")

    status = (decoded.data_area2 >> 8) & 0xFF
    motor_id = decoded.data_area2 & 0xFF
    index = struct.unpack_from("<H", decoded.data, 0)[0]
    raw_value = decoded.data[4:8]
    return ParamReadResponse(
        motor_id=motor_id,
        host_id=decoded.target_id,
        status=status,
        index=index,
        raw_value=raw_value,
    )


def uint_to_float(value: int, x_min: float, x_max: float, bits: int = 16) -> float:
    """把无符号整数线性还原为物理浮点数（与手册 float_to_uint 互为逆运算）。"""
    max_int = (1 << bits) - 1
    return value * (x_max - x_min) / max_int + x_min


def build_stop_frame(
    motor_id: int = DEFAULT_MOTOR_ID,
    host_id: int = DEFAULT_HOST_ID,
) -> bytes:
    """构造通信类型 4（停止运行，data 全 0）的安全帧，用于触发电机返回通信类型 2 反馈帧。

    注意：这里固定把 Byte0 置为 0x00，刻意不置 1（Byte0=1 会清除故障状态，不利于排查）。
    """
    can_id = build_can_id(COMM_TYPE_STOP, host_id, motor_id)
    return encode_at_frame(can_id, b"\x00" * 8)


# 通信类型 2 中的故障位定义（29 位 CAN ID 的 bit21~bit16，手册第 33 页）
FEEDBACK_FAULT_BITS = [
    (21, "未标定"),
    (20, "堵转/过载故障"),
    (19, "磁编码故障"),
    (18, "过温故障"),
    (17, "三相电流故障"),
    (16, "欠压故障"),
]

FEEDBACK_MODE_NAMES = {
    0: "Reset（复位模式）",
    1: "Cali（标定模式）",
    2: "Motor（运行模式）",
}


@dataclass(frozen=True)
class FeedbackResponse:
    """通信类型 2（电机反馈帧）的解析结果。"""

    motor_id: int
    host_id: int
    mode_state: int
    fault_bits: int  # 6 位故障掩码（对应 bit21~bit16）
    position_rad: float
    velocity_rad_s: float
    torque_nm: float
    temperature_c: float

    @property
    def mode_name(self) -> str:
        return FEEDBACK_MODE_NAMES.get(self.mode_state, f"未知模式({self.mode_state})")

    @property
    def active_faults(self) -> list[str]:
        """返回当前置 1 的故障名称列表。"""
        faults: list[str] = []
        for bit_pos, name in FEEDBACK_FAULT_BITS:
            # fault_bits 已经右移了 16 位，所以这里对应 (bit_pos - 16)
            if (self.fault_bits >> (bit_pos - 16)) & 0x01:
                faults.append(f"bit{bit_pos}: {name}")
        return faults


def parse_feedback_frame(
    frame: bytes,
    p_min: float = P_MIN_FW_LEGACY,
    p_max: float = P_MAX_FW_LEGACY,
) -> FeedbackResponse:
    """解析通信类型 2（电机反馈帧，手册第 33 页）。

    注意：与通信类型 17 相反，类型 2 的 8 字节数据区是**大端序**（高字节在前）。
    你的 RS01 固件为 0.0.1.1（<= 0.1.2.1），默认使用 p_min=-12.5, p_max=12.5。
    """
    decoded = decode_at_frame(frame)
    if decoded.comm_type != COMM_TYPE_FEEDBACK:
        raise ValueError(f"不是通信类型 2 的反馈帧，实际类型: 0x{decoded.comm_type:02X}")

    can_id = decoded.can_id
    mode_state = (can_id >> 22) & 0x03
    fault_bits = (can_id >> 16) & 0x3F
    motor_id = (can_id >> 8) & 0xFF
    host_id = can_id & 0xFF

    raw_pos, raw_vel, raw_torque, raw_temp = struct.unpack(">HHHH", decoded.data)
    return FeedbackResponse(
        motor_id=motor_id,
        host_id=host_id,
        mode_state=mode_state,
        fault_bits=fault_bits,
        position_rad=uint_to_float(raw_pos, p_min, p_max, 16),
        velocity_rad_s=uint_to_float(raw_vel, V_MIN, V_MAX, 16),
        torque_nm=uint_to_float(raw_torque, T_MIN, T_MAX, 16),
        temperature_c=raw_temp / 10.0,
    )




def build_read_version_frame(
    motor_id: int = DEFAULT_MOTOR_ID,
    host_id: int = DEFAULT_HOST_ID,
) -> bytes:
    """构造版本号读取帧（通信类型 4，Byte0=0x00, Byte1=0xC4，手册第 33-34 页）。"""
    can_id = build_can_id(COMM_TYPE_STOP, host_id, motor_id)
    data = bytes([0x00, 0xC4, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
    return encode_at_frame(can_id, data)


def parse_version_response(frame: bytes) -> str:
    """解析版本号应答帧（手册第 34 页：comm_type=0x02, Byte0=00, Byte1=C4, Byte2=56, Byte3~6=版本号）。"""
    decoded = decode_at_frame(frame)
    if decoded.comm_type != COMM_TYPE_FEEDBACK:
        raise ValueError(f"不是版本号应答帧（预期类型 2，实际 0x{decoded.comm_type:02X}）")
    if decoded.data[0:3] != bytes([0x00, 0xC4, 0x56]):
        raise ValueError(f"版本号标志字节不匹配: {decoded.data[0:3].hex(' ').upper()}")
    return ".".join(str(b) for b in decoded.data[3:7])
