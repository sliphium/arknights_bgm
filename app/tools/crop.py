"""从整屏截图里裁模板。

    # 单张：鼠标框选（推荐）
    python -m app.tools.crop shots/shot_xxx.png --pick

    # 一张图里批量裁多只怪（最省事，一次能裁完一屏）
    python -m app.tools.crop shots/shot_xxx.png --batch

    # 手填坐标（左上角 x y + 宽高）
    python -m app.tools.crop shots/shot_xxx.png --x 640 --y 300 --w 60 --h 60

单张模式默认输出 assets/enemies/<图名>_crop.png；
批量模式按敌人名建文件夹：assets/enemies/<敌人名>/1.png、2.png……
裁完会打印归一化 ROI，方便填到 config 的 detect.roi 限制搜索范围。
"""
from __future__ import annotations

import argparse
import os
import sys

import cv2

from ..config import ASSETS_DIR
from ..imgio import imread, imwrite

IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp")


def pick_box(img, title="drag a box, Enter=ok, c=cancel"):
    """弹窗框选，返回原图坐标 (x, y, w, h)；取消返回 None。"""
    h, w = img.shape[:2]
    scale = 1.0
    view = img
    if w > 1600:
        scale = 1600 / w
        view = cv2.resize(img, (1600, int(h * scale)))
    box = cv2.selectROI(title, view, showCrosshair=True, fromCenter=False)
    cv2.destroyAllWindows()
    if not box or box[2] == 0 or box[3] == 0:
        return None
    return tuple(int(round(v / scale)) for v in box)


def crop_and_save(img, box, pad, path):
    H, W = img.shape[:2]
    x, y, w, h = box
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
    crop = img[y0:y1, x0:x1]
    if crop.size == 0:
        return None
    imwrite(path, crop)
    return f"[{x0 / W:.4f}, {y0 / H:.4f}, {x1 / W:.4f}, {y1 / H:.4f}]"


def batch(img, pad):
    """一张图里连续裁多只怪，每只可以框多帧。"""
    base = os.path.join(ASSETS_DIR, "enemies")
    os.makedirs(base, exist_ok=True)
    while True:
        try:
            name = input("\n敌人名（直接回车结束）：").strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if not name:
            return 0
        folder = os.path.join(base, name)
        os.makedirs(folder, exist_ok=True)
        n = len([f for f in os.listdir(folder)
                 if os.path.splitext(f)[1].lower() in IMG_EXT]) + 1
        print(f"→ {folder}")
        while True:
            box = pick_box(img, f"{name} 第 {n} 帧")
            if box is None:
                break
            roi = crop_and_save(img, box, pad, os.path.join(folder, f"{n}.png"))
            if roi is None:
                print("  裁剪失败，重试")
                continue
            print(f"  已存 {n}.png   ROI={roi}")
            n += 1
            try:
                again = input("  继续框同一只？(Y/n)：").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return 0
            if again in ("n", "no", "q"):
                break


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--pick", action="store_true", help="弹窗鼠标框选")
    ap.add_argument("--batch", action="store_true", help="一张图批量裁多只")
    ap.add_argument("--x", type=int)
    ap.add_argument("--y", type=int)
    ap.add_argument("--w", type=int)
    ap.add_argument("--h", type=int)
    ap.add_argument("--out")
    ap.add_argument("--pad", type=int, default=2, help="四周多留几像素")
    args = ap.parse_args(argv)

    img = imread(args.image)
    if img is None:
        print(f"读不到图片：{args.image}")
        return 1
    H, W = img.shape[:2]

    if args.batch:
        return batch(img, args.pad)

    if args.pick:
        box = pick_box(img)
        if box is None:
            print("取消了")
            return 1
        x, y, w, h = box
    else:
        if None in (args.x, args.y, args.w, args.h):
            print("要么用 --pick / --batch，要么给全 --x --y --w --h")
            return 1
        x, y, w, h = args.x, args.y, args.w, args.h

    out = args.out
    if not out:
        base = os.path.splitext(os.path.basename(args.image))[0]
        out = os.path.join(ASSETS_DIR, "enemies", f"{base}_crop.png")
    roi = crop_and_save(img, (x, y, w, h), args.pad, out)
    if roi is None:
        print("裁剪区域为空")
        return 1
    ch = min(H, y + h + args.pad) - max(0, y - args.pad)
    cw = min(W, x + w + args.pad) - max(0, x - args.pad)
    print(f"[保存] {out}  ({cw}x{ch})")
    print(f"[ROI ] 归一化区域（想缩小搜索范围就填进 detect.roi）: {roi}")
    print("       注意：ROI 是 [x0, y0, x1, y1]，不是 x,y,w,h")
    return 0


if __name__ == "__main__":
    sys.exit(main())
