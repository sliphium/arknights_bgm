"""生成占位音频，让整条链路先跑起来（正式曲子你自己替换）。

    start.bat audio

会读 `怪物名单.txt` 里出现的曲目名，给每个还缺文件的曲目生成一段
12 秒的和弦 wav（每首音高不同，一听就能分辨），存到 assets/tracks/。

之后你把真正的 尖灭测试.mp3 放进同一个目录即可——
程序会优先用同名的 .mp3，占位 .wav 留着也不会碍事。
"""
from __future__ import annotations

import math
import os
import sys
import wave

from ..config import ASSETS_DIR, ROOT
from .enemy_list import find_list_file, parse_list, read_text_any

AUD_EXT = (".mp3", ".ogg", ".wav", ".flac")

# 一组听感差别明显的和弦（频率）
CHORDS = [
    (261.63, 329.63, 392.00),   # C
    (293.66, 369.99, 440.00),   # D
    (329.63, 415.30, 493.88),   # E
    (349.23, 440.00, 523.25),   # F
    (392.00, 493.88, 587.33),   # G
    (440.00, 554.37, 659.26),   # A
    (493.88, 622.25, 739.99),   # B
    (261.63, 349.23, 440.00),   # Am
]


def _write_wav(path: str, chord, seconds: float = 12.0, rate: int = 44100):
    n = int(rate * seconds)
    fade = int(rate * 0.4)
    frames = bytearray()
    for i in range(n):
        # 缓慢起伏 + 轻微颤音，避免死板
        env = 0.6 + 0.4 * math.sin(2 * math.pi * 0.15 * i / rate)
        if i < fade:
            env *= i / fade
        elif i > n - fade:
            env *= max(0.0, (n - i) / fade)
        v = 0.0
        for k, f in enumerate(chord):
            v += math.sin(2 * math.pi * f * i / rate + k) / len(chord)
        s = int(12000 * env * v)
        s = max(-32768, min(32767, s))
        frames += s.to_bytes(2, "little", signed=True) * 2  # 双声道
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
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
        exists = any(os.path.exists(os.path.join(out_dir, stem + e))
                     for e in AUD_EXT)
        if exists:
            print(f"  跳过 {stem}（已有音频）")
            continue
        out = os.path.join(out_dir, stem + ".wav")
        _write_wav(out, CHORDS[i % len(CHORDS)])
        made += 1
        print(f"  生成 {os.path.basename(out)}  ({os.path.getsize(out) // 1024} KB)")
    print(f"\n完成，新生成 {made} 个占位音频。")
    print("把真曲子放进 assets/tracks/ 后，程序会优先用同名 .mp3。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
