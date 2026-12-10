"""离线验证：拿一张截图，看面板 OCR 和结束词检测认出了什么。

    start.bat scan shots\\shot_xxx.png
    start.bat scan shots\\shot_xxx.png --panel 0.50 0.06 0.79 0.40
    start.bat scan shots\\shot_xxx.png --save         # 顺便把裁剪区域存成图

用途：不用进游戏，就能调 panel.region / session.end_region / aliases。
"""
from __future__ import annotations

import argparse
import os
import sys

from ..config import load_config, resolve
from ..detectors import crop_norm
from ..imgio import imread, imwrite
from ..ocr import read_texts


def _crop_save(img, region, path):
    crop = crop_norm(img, region)
    if crop is None:
        print(f"  （区域无效，跳过 {path}）")
        return
    imwrite(path, crop)
    print(f"  裁剪图：{path}  {crop.shape[1]}x{crop.shape[0]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--panel", nargs=4, type=float, help="面板区域 x0 y0 x1 y1")
    ap.add_argument("--end", nargs=4, type=float, help="结束词区域 x0 y0 x1 y1")
    ap.add_argument("--save", action="store_true", help="把裁剪区域另存为图片")
    args = ap.parse_args(argv)

    img = imread(args.image)
    if img is None:
        print(f"读不到图片：{args.image}")
        return 1
    print(f"图片：{args.image}  {img.shape[1]}x{img.shape[0]}")

    cfg = load_config()
    if args.panel:
        cfg["panel"]["region"] = args.panel
    if args.end:
        cfg["session"]["end_region"] = args.end

    specs = {e["id"]: e for e in (cfg.get("enemies") or []) if e.get("id")}
    print(f"\n名单里共 {len(specs)} 个敌人")

    # --- 面板 ---
    region = cfg["panel"].get("region")
    print(f"\n[面板] region={region}")
    crop = crop_norm(img, region)
    texts = read_texts(crop, cfg, float(cfg["panel"].get("min_score", 0.6)))
    if not texts:
        print("  没识别到任何文字（区域没框对，或者图太暗）")
    for t, s in texts:
        print(f"  {s:.2f}  {t}")

    joined = " ".join(t for t, _ in texts)
    hits = []
    for eid, spec in specs.items():
        aliases = (spec.get("detect") or {}).get("aliases") or [spec.get("name") or eid, eid]
        for a in aliases:
            if a and a in joined:
                hits.append(eid)
                break
    print(f"\n  命中名单：{('、'.join(hits)) if hits else '（无）'}")
    if not hits and texts:
        print("  提示：如果上面出现了你想匹配的怪，把它的名字加进该敌人的 detect.aliases")

    # --- 会播哪首 ---
    if hits:
        def _key(eid):
            return (int(specs[eid].get("priority", 10)), hits.index(eid))
        best = min(hits, key=_key)
        track = resolve(str(specs[best].get("track") or ""))
        print(f"  如果现在开一局 -> 主敌「{specs[best].get('name', best)}」"
              f"  曲目「{os.path.basename(track) if track else '未配置'}」")

    # --- 结束词 ---
    print(f"\n[结束词] region={cfg['session'].get('end_region')} "
          f"keywords={cfg['session'].get('end_keywords')}")
    from ..detectors import find_end_keyword
    hit = find_end_keyword(img, cfg)
    print(f"  {'命中：' + hit if hit else '未命中'}")

    if args.save:
        base = os.path.splitext(os.path.basename(args.image))[0]
        out_dir = os.path.join(os.path.dirname(args.image) or ".", "crops")
        os.makedirs(out_dir, exist_ok=True)
        print("\n[保存]")
        _crop_save(img, cfg["panel"].get("region"),
                   os.path.join(out_dir, f"{base}_panel.png"))
        _crop_save(img, cfg["session"].get("end_region"),
                   os.path.join(out_dir, f"{base}_end.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
