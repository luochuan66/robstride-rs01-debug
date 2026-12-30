"""第八课：RS01 只读本地网页调试面板（仅使用 Python 标准库 + pySerial，零额外依赖）。

安全声明：
- 服务仅监听本机回环地址 http://127.0.0.1:8765，不对局域网开放。
- 所有串口操作均为只读/安全查询（类型 0 读 ID、类型 4 data 全 0 读反馈、类型 4 读版本、类型 17 读只读参数）。
- 不包含任何使能、运动、写参数、标零、修改 ID 或固件升级功能。
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import serial

from robstride_protocol import (
    AT_FOOTER,
    AT_FRAME_LEN,
    AT_HEADER,
    COMM_TYPE_GET_ID,
    DEFAULT_HOST_ID,
    DEFAULT_MOTOR_ID,
    PARAM_IQF,
    PARAM_MECH_POS,
    PARAM_MECH_VEL,
    PARAM_VBUS,
    build_get_device_id_frame,
    build_read_param_frame,
    build_read_version_frame,
    build_stop_frame,
    decode_at_frame,
    parse_feedback_frame,
    parse_read_param_response,
    parse_version_response,
)

PORT = "/dev/ttyUSB0"
BAUDRATE = 921600
TIMEOUT_S = 0.25
HOST = "127.0.0.1"
HTTP_PORT = 8765
HTML_PATH = Path(__file__).with_name("web_dashboard.html")


def find_at_frames(buf: bytes) -> list[bytes]:
    """从串口字节流中提取所有完整的 17 字节 AT ... \\r\\n 帧。"""
    frames: list[bytes] = []
    start = 0
    while True:
        idx = buf.find(AT_HEADER, start)
        if idx == -1 or idx + AT_FRAME_LEN > len(buf):
            break
        candidate = buf[idx : idx + AT_FRAME_LEN]
        if candidate[-2:] == AT_FOOTER:
            frames.append(candidate)
            start = idx + AT_FRAME_LEN
        else:
            start = idx + 1
    return frames


class MotorReadOnlyClient:
    """线程安全的 RS01 只读串口客户端。"""

    def __init__(self, port: str = PORT, baudrate: int = BAUDRATE) -> None:
        self.port = port
        self.baudrate = baudrate
        self.motor_id = DEFAULT_MOTOR_ID
        self.host_id = DEFAULT_HOST_ID
        self._lock = threading.Lock()
        self._ser: serial.Serial | None = None
        self.mcu_uid: str | None = None
        self.firmware_version: str | None = None
        self.logs: deque[dict[str, str]] = deque(maxlen=40)

    def _ensure_open(self) -> serial.Serial:
        if self._ser is None or not self._ser.is_open:
            self._ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=TIMEOUT_S,
            )
        return self._ser

    def _record_log(self, label: str, tx: bytes, rx: bytes) -> None:
        self.logs.appendleft(
            {
                "time": time.strftime("%H:%M:%S"),
                "label": label,
                "tx": tx.hex(" ").upper(),
                "rx": rx.hex(" ").upper() if rx else "(无应答)",
            }
        )

    def _exchange(self, label: str, tx_frame: bytes, log: bool = False) -> list[bytes]:
        ser = self._ensure_open()
        ser.reset_input_buffer()
        ser.write(tx_frame)
        ser.flush()
        rx = ser.read(AT_FRAME_LEN)
        if log:
            self._record_log(label, tx_frame, rx)
        return find_at_frames(rx)

    def read_device_id(self) -> dict[str, Any]:
        with self._lock:
            tx = build_get_device_id_frame(self.motor_id, self.host_id)
            frames = self._exchange("获取设备 ID (类型 0)", tx, log=True)
            if not frames:
                return {"ok": False, "error": "未收到应答帧"}
            decoded = decode_at_frame(frames[0])
            if decoded.comm_type == COMM_TYPE_GET_ID and decoded.target_id == 0xFE:
                replied_id = decoded.data_area2 & 0xFF
                uid = decoded.data.hex(" ").upper()
                self.mcu_uid = uid
                return {"ok": True, "motor_id": replied_id, "mcu_uid": uid}
            return {"ok": False, "error": f"非预期应答: CAN ID=0x{decoded.can_id:08X}"}

    def read_version(self) -> dict[str, Any]:
        with self._lock:
            tx = build_read_version_frame(self.motor_id, self.host_id)
            frames = self._exchange("读取固件版本 (类型 4/C4)", tx, log=True)
            if not frames:
                return {"ok": False, "error": "未收到版本号应答帧"}
            try:
                ver = parse_version_response(frames[0])
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            self.firmware_version = ver
            return {"ok": True, "version": ver}

    def read_snapshot(self, log: bool = False) -> dict[str, Any]:
        """读取一次完整只读快照：电压、位置、速度、电流 + 温度、模式、故障。"""
        with self._lock:
            result: dict[str, Any] = {
                "ok": True,
                "timestamp": time.time(),
                "time_str": time.strftime("%H:%M:%S"),
                "port": self.port,
                "baudrate": self.baudrate,
                "motor_id": self.motor_id,
                "host_id": self.host_id,
                "mcu_uid": self.mcu_uid,
                "firmware_version": self.firmware_version,
            }

            try:
                # 1. 类型 17 只读参数
                params = [
                    ("vbus", PARAM_VBUS, "读 VBUS"),
                    ("mech_pos", PARAM_MECH_POS, "读 mechPos"),
                    ("mech_vel", PARAM_MECH_VEL, "读 mechVel"),
                    ("iqf", PARAM_IQF, "读 iqf"),
                ]
                for key, index, label in params:
                    tx = build_read_param_frame(index, self.motor_id, self.host_id)
                    frames = self._exchange(label, tx, log=log)
                    if frames:
                        resp = parse_read_param_response(frames[0])
                        result[key] = round(resp.as_float(), 4) if resp.ok else None
                    else:
                        result[key] = None

                # 2. 类型 4（data 全 0）触发类型 2 反馈帧：温度、模式、故障、角度、速度、力矩
                tx_fb = build_stop_frame(self.motor_id, self.host_id)
                frames = self._exchange("安全查询反馈 (类型 4->2)", tx_fb, log=log)
                if frames:
                    fb = parse_feedback_frame(frames[0])
                    result.update(
                        {
                            "fb_motor_id": fb.motor_id,
                            "mode_state": fb.mode_state,
                            "mode_name": fb.mode_name,
                            "temperature_c": round(fb.temperature_c, 1),
                            "fb_pos": round(fb.position_rad, 4),
                            "fb_vel": round(fb.velocity_rad_s, 4),
                            "fb_torque": round(fb.torque_nm, 4),
                            "fault_bits": f"0b{fb.fault_bits:06b}",
                            "fault_count": len(fb.active_faults),
                            "active_faults": fb.active_faults,
                        }
                    )
                else:
                    result["fb_error"] = "未收到类型 2 反馈帧"
            except (serial.SerialException, ValueError, OSError) as exc:
                self.close_unlocked()
                result["ok"] = False
                result["error"] = str(exc)

            result["logs"] = list(self.logs)
            return result

    def close_unlocked(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except OSError:
                pass
            self._ser = None

    def close(self) -> None:
        with self._lock:
            self.close_unlocked()


CLIENT = MotorReadOnlyClient()


class DebugHTTPRequestHandler(BaseHTTPRequestHandler):
    """处理本地网页与 JSON API 请求。"""

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            if not HTML_PATH.exists():
                self._send_json({"ok": False, "error": "找不到 web_dashboard.html"}, HTTPStatus.NOT_FOUND)
                return
            content = HTML_PATH.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)
            return

        if parsed.path == "/api/status":
            log_flag = "log=1" in parsed.query
            self._send_json(CLIENT.read_snapshot(log=log_flag))
            return

        if parsed.path == "/api/device_id":
            try:
                self._send_json(CLIENT.read_device_id())
            except (serial.SerialException, ValueError, OSError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        if parsed.path == "/api/version":
            try:
                self._send_json(CLIENT.read_version())
            except (serial.SerialException, ValueError, OSError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return

        self._send_json({"ok": False, "error": "未知路径"}, HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # 屏蔽高频轮询的终端刷屏，只保留启动信息
        pass


def main() -> None:
    server = ThreadingHTTPServer((HOST, HTTP_PORT), DebugHTTPRequestHandler)
    print("============================================================")
    print("  灵足时代 RS01 只读本地网页调试面板已启动")
    print(f"  打开浏览器访问: http://{HOST}:{HTTP_PORT}")
    print(f"  目标串口: {PORT} @ {BAUDRATE} bps (仅只读查询)")
    print("  按 Ctrl+C 安全退出并关闭串口")
    print("============================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务与串口...")
    finally:
        server.server_close()
        CLIENT.close()


if __name__ == "__main__":
    main()
