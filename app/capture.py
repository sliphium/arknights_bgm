"""找游戏窗口 + 截屏。

和原版一样的思路：EnumWindows 枚举 -> 进程名包含 arknights -> 客户区够大，
取面积最大的那个窗口；然后每次只截这个客户区。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes as wt

import numpy as np

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# 本文件依赖 Win32 API；非 Windows 平台上导入时给个 None，让上层能友好提示而不是直接崩
try:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
except (AttributeError, OSError):
    user32 = None
    kernel32 = None

_WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def enable_dpi_awareness() -> None:
    """不声明 DPI 感知的话，高缩放下截图坐标会整体偏。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _get_process_name(pid: int) -> str:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(
            handle, 0, buf, ctypes.byref(size)
        ):
            return buf.value
        return ""
    except Exception:
        return ""
    finally:
        kernel32.CloseHandle(handle)


def get_client_rect(hwnd) -> tuple:
    """返回客户区在屏幕上的 (x, y, w, h)。"""
    rect = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return (pt.x, pt.y, rect.right - rect.left, rect.bottom - rect.top)


def find_game_window(process_name: str = "arknights",
                     min_width: int = 800,
                     min_height: int = 500):
    """返回 (hwnd, rect)；找不到返回 (None, None)。"""
    found = []

    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        rect = wt.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(rect))
        w, h = rect.right - rect.left, rect.bottom - rect.top
        if w < min_width or h < min_height:
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = _get_process_name(pid.value).lower()
        if process_name.lower() in name:
            found.append((w * h, hwnd))
        return True

    user32.EnumWindows(_WNDENUMPROC(_cb), 0)
    if not found:
        return None, None
    found.sort(reverse=True)
    hwnd = found[0][1]
    return hwnd, get_client_rect(hwnd)


def is_foreground(hwnd) -> bool:
    """游戏窗口（或同进程的其它窗口、控制台）是否在前台。"""
    if not hwnd:
        return True
    try:
        fg = user32.GetForegroundWindow()
        if not fg or fg == hwnd:
            return True
        con = kernel32.GetConsoleWindow()
        if con and fg == con:
            return True
        pid_fg, pid_game = wt.DWORD(), wt.DWORD()
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid_fg))
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_game))
        return pid_fg.value == pid_game.value
    except Exception:
        return True


class WindowCapture:
    """持有一个 mss 实例，按客户区抓帧。"""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.hwnd = None
        self.rect = None
        self._sct = None
        try:
            import mss
            self._sct = mss.mss()
        except Exception as exc:
            print(f"[警告] mss 初始化失败（无法截屏）：{exc}")

    def refresh(self) -> bool:
        cap = self.cfg.get("capture", {})
        hwnd, rect = find_game_window(
            cap.get("process_name", "arknights"),
            int(cap.get("min_width", 800)),
            int(cap.get("min_height", 500)),
        )
        self.hwnd, self.rect = hwnd, rect
        return hwnd is not None

    def region(self):
        """当前截图区域：优先游戏窗口，其次 config.capture.region，最后整个主屏。"""
        if self.hwnd:
            rect = get_client_rect(self.hwnd)
            if rect[2] > 200 and rect[3] > 100:
                return rect
        manual = self.cfg.get("capture", {}).get("region")
        if manual and len(manual) == 4:
            return tuple(int(v) for v in manual)
        if self._sct:
            mon = self._sct.monitors[1]
            return (mon["left"], mon["top"], mon["width"], mon["height"])
        return None

    def grab(self):
        """返回 BGR ndarray；失败返回 None。"""
        if not self._sct:
            return None
        region = self.region()
        if not region:
            return None
        x, y, w, h = (int(v) for v in region)
        if w <= 0 or h <= 0:
            return None
        shot = self._sct.grab({"left": x, "top": y, "width": w, "height": h})
        return np.array(shot, dtype=np.uint8)[:, :, :3]

    def is_foreground(self) -> bool:
        return is_foreground(self.hwnd)

    def close(self):
        if self._sct:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None
