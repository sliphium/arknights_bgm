"""按文件夹批量生成 config 条目 —— 专为「一个敌人一首合约曲」准备。

约定（推荐这样放素材）：

    assets/enemies/
        红刀/             <- 文件夹名 = 敌人 id
            1.png
            2.png
        奇美拉/
            1.png
    assets/tracks/
        利刃行动.mp3      <- 文件名里的关键词用来跟 id 对上
        净罪作战.mp3

用法：

    python -m app.tools.scaffold              # 只打印，不写文件
    python -m app.tools.scaffold --write      # 合并进 config.json
    python -m app.tools.scaffold --write --priority prio.json

prio.json 用来给优先级（数字越小越优先）：
{"红刀": 1, "奇美拉": 2}，没写的默认 10（最低）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

from ..config import CONFIG_PATH, ROOT, load_config, save_config

IMG_EXT = {".png", ".jpg", ".jpeg", ".bmp"}
AUD_EXT = {".mp3", ".ogg", ".wav", ".flac"}


def _rel(path: str) -> str:
    return os.path.relpath(path, ROOT).replace("\\", "/")


def scan_enemies() -> list:
    base = os.path.join(ROOT, "assets", "enemies")
    out = []
    if not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base)):
        folder = os.path.join(base, name)
        if not os.path.isdir(folder):
            continue
        imgs = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                if os.path.splitext(f)[1].lower() in IMG_EXT]
        if imgs:
            out.append((name, imgs))
    return out


def scan_tracks() -> list:
    base = os.path.join(ROOT, "assets", "tracks")
    if not os.path.isdir(base):
        return []
    return [os.path.join(base, f) for f in sorted(os.listdir(base))
            if os.path.splitext(f)[1].lower() in AUD_EXT]


def load_track_map() -> dict:
    """assets/tracks/_map.json：{"red_blade": "利刃行动.mp3"}，最可靠的对应方式。"""
    p = os.path.join(ROOT, "assets", "tracks", "_map.json")
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {str(k).lower(): str(v) for k, v in data.items()}
        except Exception as exc:
            print(f"[警告] _map.json 读取失败：{exc}")
    return {}


def _tokens(s: str) -> set:
    return {t for t in re.split(r"[_\-\s.]+", s.lower()) if t}


def guess_track(enemy_id: str, tracks: list, mapping: dict) -> str:
    """优先级：_map.json 直配 > 文件名完全一致 > 词元重合。"""
    key = enemy_id.lower()
    if key in mapping:
        want = mapping[key]
        for t in tracks:
            if os.path.basename(t) == want or \
                    os.path.splitext(os.path.basename(t))[0] == os.path.splitext(want)[0]:
                return t
        cand = os.path.join(ROOT, "assets", "tracks", want)
        if os.path.exists(cand):
            return cand
    for t in tracks:
        stem = os.path.splitext(os.path.basename(t))[0].lower()
        if stem == key:
            return t
    mine = _tokens(key)
    best, best_score = "", 0
    for t in tracks:
        stem = os.path.splitext(os.path.basename(t))[0].lower()
        score = len(mine & _tokens(stem))
        if score > best_score:
            best, best_score = t, score
    return best if best_score >= 1 else ""


def build_entries(priorities: dict) -> list:
    tracks = scan_tracks()
    mapping = load_track_map()
    entries = []
    for enemy_id, imgs in scan_enemies():
        track = guess_track(enemy_id, tracks, mapping)
        entries.append({
            "id": enemy_id,
            "name": enemy_id,
            "priority": int(priorities.get(enemy_id, 10)),
            "track": _rel(track) if track else "",
            "loop": "while_active",
            "detect": {
                "type": "sprite",
                "templates": [_rel(p) for p in imgs],
                "roi": None,
                "scales": [0.9, 1.0, 1.1],
                "threshold": 0.72,
                "ttl_ms": 2500,
            },
        })
    return entries


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="合并进 config.json")
    ap.add_argument("--priority", help='优先级 JSON（数字越小越优先）：{"红刀": 1}')
    args = ap.parse_args(argv)

    priorities = {}
    if args.priority and os.path.exists(args.priority):
        with open(args.priority, "r", encoding="utf-8-sig") as f:
            priorities = json.load(f)

    entries = build_entries(priorities)
    if not entries:
        print("assets/enemies/ 下没有「文件夹 + 图片」结构，先按 README 的约定放素材。")
        return 1

    print(json.dumps(entries, ensure_ascii=False, indent=2))

    if not args.write:
        print(f"\n（共 {len(entries)} 条。加 --write 合并进 {CONFIG_PATH}）")
        return 0

    cfg = load_config()
    existing = {e.get("id"): e for e in cfg.get("enemies") or []}
    for e in entries:
        existing[e["id"]] = e
    cfg["enemies"] = list(existing.values())
    save_config(cfg)
    print(f"\n已写入 {CONFIG_PATH}，当前共 {len(cfg['enemies'])} 个敌人。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
