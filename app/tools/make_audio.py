"""生成占位音频，让整条链路先跑起来（正式曲子你自己替换）。

    start.bat audio

读 `怪物名单.txt` 里的曲目名，给每个还缺文件的曲目生成一段 10 秒的柔和和弦垫
（每首调性不同，一听就能分辨），存到 assets/tracks/。
音量刻意做得很低，只用来确认「放没放、停没停」。

之后把真正的 `尖灭测试.mp3` 放进同一个目录即可——
程序优先用同名 .mp3，占位 .wav 留着也不碍事。
"""
from __future__ import annotations

import math
import os
import sys
import wave

from ..config import ASSETS_DIR
from .enemy_list import find_list_file, parse_list, read_text_any

AUD_EXT = (".mp3", ".ogg", ".wav", ".flac")

# 每首曲子一个根音（Hz），互相拉开听感
ROOTS = [261.63, 293.66, 329.63, 349.23, 392.00, 440.00, 493.88, 220.00]

# I - V - vi - IV 的柔和进行（半音偏移）
PROGRESSION = [
    (0.0, 4.0, 7.0),
    (7.0, 11.0, 14.0),
    (9.0, 12.0, 16.0),
    (5.0, 9.0, 12.0),
]

GAIN = 0.10          # 刻意压低，占位音不该吓人
RATE = 44100


def _semi(root: float, semitones: float) -> float:
    return root * (2.0 ** (semitones / 12.0))


def _write_pad(path: str, root: float, seconds: float = 10.0):
    n = int(RATE * seconds)
    seg = n // len(PROGRESSION)
    fade = int(RATE * 0.45)
    buf = [0.0] * n

    for i in range(n):
        idx = min(len(PROGRESSION) - 1, i // seg)
        chord = PROGRESSION[idx]
        # 段内淡入淡出，避免咔哒声
        pos = i - idx * seg
        if pos < fade:
            env = pos / fade
        elif pos > seg - fade:
            env = max(0.0, (seg - pos) / fade)
        else:
            env = 1.0
        v = 0.0
        for k, st in enumerate(chord):
            f = _semi(root, st)
            # 轻微失谐，让声音更"垫"而不是电子音
            v += math.sin(2 * math.pi * (f - 0.4) * i / RATE)
            v += math.sin(2 * math.pi * (f + 0.4) * i / RATE)
        v /= (len(chord) * 2)
        buf[i] = v * env

    peak = max(1e-6, max(abs(x) for x in buf))
    scale = (GAIN * 32767) / peak
    frames = bytearray()
    for x in buf:
        s = int(x * scale)
        s = max(-32768, min(32767, s))
        frames += s.to_bytes(2, "little", signed=True) * 2

    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))


def main(argv=None) -> int:
    path = find_list_file()
    if not path:
        print("没找到怪物名单.txt")
        return 1
    rows = parse_list(read_text_any(path))
    names = []
    for _, track, _ in rows:
        if not track:
            continue
        stem = os.path.splitext(os.path.basename(track))[0]
        if stem and stem not in names:
            names.append(stem)
    if not names:
        print("名单里没有写曲目")
        return 1

    out_dir = os.path.join(ASSETS_DIR, "tracks")
    os.makedirs(out_dir, exist_ok=True)
    made = 0
    for i, stem in enumerate(names):
        if any(os.path.exists(os.path.join(out_dir, stem + e)) for e in AUD_EXT):
            print(f"  跳过 {stem}（已有音频）")
            continue
        out = os.path.join(out_dir, stem + ".wav")
        _write_pad(out, ROOTS[i % len(ROOTS)])
        made += 1
        print(f"  生成 {os.path.basename(out)}  ({os.path.getsize(out) // 1024} KB)")
    print(f"\n完成，新生成 {made} 个占位音频（音量很低，只用来确认播放状态）。")
    print("把真曲子放进 assets/tracks/ 后，程序会优先用同名 .mp3。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
