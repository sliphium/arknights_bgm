"""带 Unicode 路径的图片读写。

OpenCV 在 Windows 上用窄字符 API 打开文件，路径里有中文（敌人名、皮肤名）
会静默失败：cv2.imread 返回 None、cv2.imwrite 返回 False。
所以统一走 numpy 缓冲：读用 imdecode，写用 imencode + tofile。
"""
from __future__ import annotations

import os

import cv2
import numpy as np


def imread(path: str, flags: int = cv2.IMREAD_COLOR):
    if not path or not os.path.exists(path):
        return None
    try:
        buf = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if buf.size == 0:
        return None
    return cv2.imdecode(buf, flags)


def imwrite(path: str, img) -> bool:
    if img is None:
        return False
    ext = os.path.splitext(path)[1].lower() or ".png"
    try:
        ok, buf = cv2.imencode(ext, img)
    except Exception:
        return False
    if not ok:
        return False
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        buf.tofile(path)
        return True
    except OSError:
        return False
