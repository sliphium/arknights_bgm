"""模板打分：在截图上试一个模板，看能打到多少分。

    python -m app.tools.match shots/shot_1.png assets/enemies/slug.png
    python -m app.tools.match shots/*.png assets/enemies/slug.png --scale 0.5 --save

调 threshold 就靠这个：分数明显高于背景噪声（通常 >0.75）才说明模板可区分。
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import cv2
import numpy as np

from ..imgio import imread, imwrite


def best_score(img, tpl, scale=1.0, roi=None):
    if scale != 1.0:
        img = cv2.resize(img, None, fx=scale, fy=scale,
                         interpolation=cv2.INTER_AREA)
        tpl = cv2.resize(tpl, None, fx=scale, fy=scale,
                         interpolation=cv2.INTER_AREA)
    if roi:
        h, w = img.shape[:2]
        x0, y0, x1, y1 = roi
        img = img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    if img is None or img.size == 0 or tpl.shape[0] > img.shape[0] \
            or tpl.shape[1] > img.shape[1]:
        return -1.0, None
    res = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    return float(mx), loc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+")
    ap.add_argument("--template", required=True)
    ap.add_argument("--scale", type=float, default=0.5,
                    help="和 config.scan.match_scale 保持一致（默认 0.5）")
    ap.add_argument("--roi", type=float, nargs=4, default=None,
                    help="x0 y0 x1 y1（归一化）")
    ap.add_argument("--save", action="store_true", help="把命中位置画出来")
    args = ap.parse_args(argv)

    tpl = imread(args.template)
    if tpl is None:
        print(f"读不到模板：{args.template}")
        return 1

    files = []
    for pattern in args.images:
        files.extend(sorted(glob.glob(pattern)))
    if not files:
        print("没有匹配到图片")
        return 1

    print(f"模板 {os.path.basename(args.template)} {tpl.shape[1]}x{tpl.shape[0]}"
          f"  scale={args.scale}  roi={args.roi}")
    print("-" * 60)
    for path in files:
        img = imread(path)
        if img is None:
            print(f"{os.path.basename(path):<40} 读不到")
            continue
        score, loc = best_score(img, tpl, args.scale, args.roi)
        flag = "命中" if score >= 0.72 else ("可疑" if score >= 0.6 else "")
        print(f"{os.path.basename(path):<40} score={score:.4f} {flag}")
        if args.save and loc:
            out = os.path.join("shots", "match_" + os.path.basename(path))
            canvas = cv2.resize(img, None, fx=args.scale, fy=args.scale) \
                if args.scale != 1.0 else img.copy()
            th, tw = (int(tpl.shape[0] * args.scale), int(tpl.shape[1] * args.scale))
            cv2.rectangle(canvas, loc, (loc[0] + tw, loc[1] + th), (0, 0, 255), 2)
            imwrite(out, canvas)
            print(f"         -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
