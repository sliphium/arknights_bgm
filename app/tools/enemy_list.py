"""读「怪物名单.txt」，生成/合并 config.json 的 enemies。

名单格式（很宽松，怎么写都行）：

    # 井号开头是注释，空行忽略
    红刀 = 利刃行动
    奇美拉 ：净罪作战.mp3
    霜星 -> 利刃行动 = 1         # 第三个字段可选，是优先级（数字越小越优先）

* 分隔符支持 = ＝ ： : -> → | 和制表符
* 只写名字也行（曲目留空，之后按 assets/tracks/ 里的文件名猜）
* 编码 UTF-8 / UTF-8 BOM / GBK 都能读

用法：

    python -m app.tools.enemy_list                    # 预览匹配结果
    python -m app.tools.enemy_list --write            # 合并进 config.json
    python -m app.tools.enemy_list --file 别的名单.txt
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

from ..config import CONFIG_PATH, ROOT, load_config, save_config

IMG_EXT = {".png", ".jpg", ".jpeg", ".bmp"}
AUD_EXT = {".mp3", ".ogg", ".wav", ".flac"}
SEP = re.compile(r"\s*(?:=|＝|：|:|\||->|→|\t)\s*")

# 自动找名单文件时优先看这些名字
NAME_HINTS = ("名单", "怪物", "敌人", "enemy", "monster", "list")


def find_list_file(explicit: str = "") -> str:
    if explicit:
        return explicit if os.path.exists(explicit) else ""
    cands = []
    for base in (ROOT, os.path.join(ROOT, "assets")):
        for p in glob.glob(os.path.join(base, "*.txt")):
            cands.append(p)
    if not cands:
        return ""
    hinted = [p for p in cands
              if any(h in os.path.basename(p).lower() for h in NAME_HINTS)]
    return (hinted or cands)[0]


def read_text_any(path: str) -> str:
    for enc in ("utf-8-sig", "gbk", "utf-16"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def _priority(text: str) -> int:
    """第三个字段很随意：'2' / '优先级 2' / 'prio=2' 都认，认不出就默认 10。"""
    m = re.search(r"-?\d+", text or "")
    return int(m.group()) if m else 10


def parse_list(text: str) -> list:
    """返回 [(name, track, priority), ...]"""
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        parts = [p.strip() for p in SEP.split(line) if p.strip()]
        if not parts:
            continue
        name = parts[0]
        track = parts[1] if len(parts) > 1 else ""
        prio = _priority(parts[2]) if len(parts) > 2 else 10
        rows.append((name, track, prio))
    return rows


def list_tracks() -> list:
    base = os.path.join(ROOT, "assets", "tracks")
    if not os.path.isdir(base):
        return []
    return [os.path.join(base, f) for f in sorted(os.listdir(base))
            if os.path.splitext(f)[1].lower() in AUD_EXT]


def resolve_track(want: str, tracks: list) -> str:
    if not want:
        return ""
    want_base = os.path.basename(want)
    stem = os.path.splitext(want_base)[0].lower()
    for t in tracks:
        if os.path.basename(t) == want_base:
            return t
    for t in tracks:
        if os.path.splitext(os.path.basename(t))[0].lower() == stem:
            return t
    for t in tracks:
        s = os.path.splitext(os.path.basename(t))[0].lower()
        if stem and (stem in s or s in stem):
            return t
    return ""


def resolve_templates(name: str) -> list:
    base = os.path.join(ROOT, "assets", "enemies")
    for cand in (name, name.strip(), re.sub(r"\s+", "", name)):
        folder = os.path.join(base, cand)
        if os.path.isdir(folder):
            imgs = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
                    if os.path.splitext(f)[1].lower() in IMG_EXT]
            if imgs:
                return imgs
    return []


def rel(path: str) -> str:
    return os.path.relpath(path, ROOT).replace("\\", "/")


def build(rows: list) -> list:
    tracks = list_tracks()
    entries = []
    for name, track_want, prio in rows:
        track = resolve_track(track_want, tracks)
        tpls = resolve_templates(name)
        entries.append({
            "id": name,
            "name": name,
            "priority": prio,
            "track": rel(track) if track else "",
            "loop": "while_active",
            "detect": {
                # 有模板就按实时模式跑，没模板就是整局模式的面板识别
                "type": "sprite" if tpls else "panel",
                "aliases": [name],
                "templates": [rel(p) for p in tpls],
                "roi": None,
                "scales": [0.9, 1.0, 1.1],
                "threshold": 0.72,
                "ttl_ms": 2500,
            },
            "_want_track": track_want,
        })
    return entries


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="", help="名单 txt 路径")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    path = find_list_file(args.file)
    if not path:
        print("没找到名单 txt。请在项目根目录放一个，比如「怪物名单.txt」。")
        return 1

    rows = parse_list(read_text_any(path))
    if not rows:
        print(f"{path} 里没有解析到有效行。")
        return 1

    entries = build(rows)
    print(f"名单：{path}\n共 {len(entries)} 只\n")
    print(f"{'敌人':<16}{'曲目':<28}{'模板':<8}{'状态'}")
    print("-" * 70)
    missing = 0
    for e in entries:
        n = len(e["detect"]["templates"])
        problems = []
        if not e["track"]:
            problems.append("曲目未找到")
        if problems:
            missing += 1
        tpl_note = f"{n} 张" if n else "—"
        print(f"{e['id']:<16}{(os.path.basename(e['track']) or e['_want_track'] or '-'):<28}"
              f"{tpl_note:<8}{'、'.join(problems) if problems else '就绪'}")

    if missing:
        print(f"\n有 {missing} 只的曲目没对上。")
        print("· 把 mp3 放到 assets/tracks/，文件名写进名单第二列")
    print("\n提示：整局模式（默认）只要曲目，不需要模板图；")
    print("      模板只在你切换到实时模式（session.enabled=false）时才需要。")

    if not args.write:
        print("\n（预览模式，加 --write 写入 config.json）")
        return 0

    cfg = load_config()
    existing = {e.get("id"): e for e in cfg.get("enemies") or []}
    for e in entries:
        e.pop("_want_track", None)
        existing[e["id"]] = e
    cfg["enemies"] = list(existing.values())
    save_config(cfg)
    print(f"\n已写入 {CONFIG_PATH}，当前共 {len(cfg['enemies'])} 个敌人。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
