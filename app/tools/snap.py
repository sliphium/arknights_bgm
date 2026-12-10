"""截图采集：进游戏按 F8 存一张到 shots/。

    python -m app.tools.snap

用途：给模板匹配准备素材。截原图（PNG 无损），别用 QQ/微信截图，
那些会压缩/缩放，模板尺寸会不对。
"""
from __future__ import annotations

import os
import sys
import time

import cv2

from ..capture import WindowCapture, enable_dpi_awareness
from ..config import SHOTS_DIR, ensure_dirs, load_config
from ..hotkeys import KeyPoller
from ..imgio import imwrite


def main() -> int:
    ensure_dirs()
    cfg = load_config()
    cap = WindowCapture(cfg)
    if not cap.refresh():
        print("[提示] 没找到游戏窗口，先截整屏。进游戏后重开本工具即可。")
    keys = KeyPoller()
    print("F8 = 存图   F10 = 退出")
    print(f"存到：{SHOTS_DIR}")
    n = 0
    try:
        while True:
            frame = cap.grab()
            if frame is None:
                time.sleep(0.2)
                continue
            if keys.pressed("F8"):
                n += 1
                name = time.strftime("shot_%Y%m%d_%H%M%S") + f"_{n}.png"
                path = os.path.join(SHOTS_DIR, name)
                imwrite(path, frame)
                h, w = frame.shape[:2]
                print(f"[保存] {path}  ({w}x{h})")
            if keys.pressed("F10"):
                break
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        cap.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
