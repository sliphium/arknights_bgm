"""热键与控制台按键。

用 GetAsyncKeyState 轮询而不是 RegisterHotKey：
* 不需要窗口句柄，也不需要消息循环
* 游戏在全屏前台时也能响应

控制台按键走 msvcrt（只在黑窗口是前台时有效），用来调音量。
"""
from __future__ import annotations

import ctypes

try:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
except (AttributeError, OSError):
    user32 = None

_VK = {
    "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74,
    "F6": 0x75, "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79,
    "F11": 0x7A, "F12": 0x7B,
}


class KeyPoller:
    """边沿触发：按住只算一次，松开再按才算第二次。"""

    def __init__(self):
        self._down = {}

    def pressed(self, name: str) -> bool:
        if user32 is None:
            return False
        vk = _VK.get(name.upper())
        if vk is None:
            return False
        now_down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
        was_down = self._down.get(name, False)
        self._down[name] = now_down
        return now_down and not was_down


def poll_console(engine, now: float) -> None:
    """控制台按 1~9 设音量，按 0 设 10 级，+/- 微调。"""
    try:
        import msvcrt
    except Exception:
        return
    while msvcrt.kbhit():
        ch = msvcrt.getwch()
        if ch in "123456789":
            engine.set_volume_level(int(ch), now)
        elif ch == "0":
            engine.set_volume_level(10, now)
        elif ch == "+":
            engine.set_volume_level(engine.volume_level() + 1, now)
        elif ch == "-":
            engine.set_volume_level(engine.volume_level() - 1, now)
