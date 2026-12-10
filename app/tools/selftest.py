"""离线自测：不依赖游戏、不依赖素材，验证整条管线。

    python -m app.tools.selftest

会做四件事：
1. 合成一张"假战斗画面"，裁出模板，验证模板匹配能命中 / 不误报
2. 生成一段测试音频，验证播放、暂停、位置记忆、续播
3. 验证调度器：敌人出现切歌、敌人消失停播并保存进度
4. 验证彩蛋规则的条件判断
"""
from __future__ import annotations

import math
import os
import shutil
import struct
import sys
import time
import wave

import cv2
import numpy as np

from ..audio import AudioEngine
from ..config import ROOT, load_config
from ..detectors import Context, SpriteWatcher
from ..eggs import EggEngine
from ..imgio import imwrite
from ..scheduler import MusicScheduler
from ..session import BattleSession
from .. import state as state_mod

WORK = os.path.join(ROOT, "shots", "_selftest")
FAIL = []


def check(name, cond, extra=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name} {extra}")
    if not cond:
        FAIL.append(name)


def make_scene(with_enemy=True):
    """造一张假画面：深色背景 + 噪声 + 一个显眼的红色徽记。"""
    rng = np.random.default_rng(7)
    img = np.full((720, 1280, 3), 24, np.uint8)
    img = cv2.add(img, (rng.random((720, 1280, 3)) * 12).astype(np.uint8))

    if with_enemy:
        x, y = 640, 360
        cv2.rectangle(img, (x - 26, y - 26), (x + 26, y + 26), (30, 30, 200), -1)
        cv2.line(img, (x - 16, y - 16), (x + 16, y + 16), (255, 255, 255), 4)
        cv2.line(img, (x - 16, y + 16), (x + 16, y - 16), (255, 255, 255), 4)
        cv2.circle(img, (x, y), 8, (0, 220, 255), -1)
    # 干扰物：颜色相似但形状不同
    cv2.rectangle(img, (200, 500), (240, 530), (30, 30, 200), -1)
    return img


def make_wav(path, seconds=3.0, freq=440.0):
    rate = 44100
    n = int(rate * seconds)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(n):
            v = int(12000 * math.sin(2 * math.pi * freq * i / rate))
            frames += struct.pack("<hh", v, v)
        w.writeframes(bytes(frames))


def test_detector():
    print("\n[1] 模板匹配")
    scene = make_scene(True)
    tpl = scene[360 - 26:360 + 26, 640 - 26:640 + 26].copy()
    tpl_path = os.path.join(WORK, "enemy.png")
    imwrite(tpl_path, tpl)

    cfg = load_config()
    cfg["scan"]["match_scale"] = 0.5
    spec = {
        "id": "test_enemy", "name": "测试怪", "priority": 50,
        "track": "",
        "detect": {"type": "sprite", "templates": [tpl_path],
                   "scales": [0.9, 1.0, 1.1], "threshold": 0.8,
                   "ttl_ms": 1000},
    }
    w = SpriteWatcher(spec, cfg)
    small = cv2.resize(scene, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    now = time.monotonic()
    w.update(Context(scene, small, now, cfg))
    check("命中带敌人的画面", w.active(now), f"score={w.last_score:.3f}")

    blank = make_scene(False)
    w2 = SpriteWatcher(spec, cfg)
    small2 = cv2.resize(blank, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    w2.update(Context(blank, small2, now, cfg))
    check("空画面不误报", not w2.active(now), f"score={w2.last_score:.3f}")

    # TTL 过期
    check("ttl 到期后失效", not w.active(now + 1.2))


def test_audio():
    print("\n[2] 音频与进度记忆")
    wav = os.path.join(WORK, "bgm.wav")
    make_wav(wav, 4.0)
    cfg = load_config()
    cfg["audio"]["volume"] = 0.5
    cfg["audio"]["battle_end_grace_ms"] = 200
    state = {"tracks": {}}
    audio = AudioEngine(cfg, state)
    if not audio.ok:
        print("  SKIP  本机没有可用音频设备")
        return None, None, cfg

    now = time.monotonic()
    ok = audio.play(wav, now, resume=True)
    check("播放成功", ok)
    time.sleep(0.6)
    check("播放头在走", audio.position(time.monotonic()) > 0.3,
          f"pos={audio.position(time.monotonic()):.2f}s")
    audio.stop(time.monotonic(), keep_progress=True)
    saved = state["tracks"][audio.key(wav)]["pos"]
    check("停止后记住位置", 0.3 < saved < 1.5, f"saved={saved:.2f}s")

    now = time.monotonic()
    audio.play(wav, now, resume=True)
    check("续播从记忆位置开始", abs(audio.base - saved) < 0.05,
          f"base={audio.base:.2f}s")
    audio.stop(time.monotonic(), keep_progress=True)
    return audio, state, cfg


def test_scheduler(audio, state, cfg):
    print("\n[3] 调度：切歌 / 停播")
    if audio is None:
        print("  SKIP  依赖音频")
        return
    wav = os.path.join(WORK, "bgm.wav")
    spec = {
        "id": "boss", "name": "Boss", "priority": 90, "track": wav,
        "loop": "while_active",
        "detect": {"type": "sprite", "templates": [], "ttl_ms": 1000},
    }
    w = SpriteWatcher(spec, cfg)
    now = time.monotonic()
    w.mark(now)
    sched = MusicScheduler(cfg, audio, state)
    sched.tick(now, [w])
    check("有敌人时切到对应曲目",
          audio.current == os.path.normpath(wav) and audio.is_playing())

    now2 = now + 5.0
    sched.tick(now2, [])
    check("敌人消失后停播", not audio.is_playing())
    pos = state["tracks"][audio.key(wav)]["pos"]
    check("停播时保存了进度", pos >= 0.0, f"pos={pos:.2f}s")


def test_session(cfg):
    print("\n[3] 整局模式")
    wav_a = os.path.join(WORK, "bgm.wav")
    wav_b = os.path.join(WORK, "boss.wav")
    make_wav(wav_b, 4.0, 660.0)
    state = {"tracks": {}}
    audio = AudioEngine(cfg, state)
    if not audio.ok:
        print("  SKIP  本机没有可用音频设备")
        return

    specs = {
        "small": {"id": "small", "name": "小怪", "priority": 2, "track": wav_a},
        "boss": {"id": "boss", "name": "Boss", "priority": 1, "track": wav_b},
    }
    sess = BattleSession(cfg, audio, specs)
    now = time.monotonic()
    track = sess.start(["small", "boss"], now)
    check("开局按优先级选曲（1 最高）",
          os.path.basename(track) == "boss.wav", f"track={os.path.basename(track)}")
    check("会话处于激活状态", sess.active)

    sess.tick(now + 0.6, "")
    check("没命中结束词就继续播", audio.is_playing())

    sess.tick(now + 1.2, "作战结束")
    check("命中结束词后停止", not audio.is_playing() and not sess.active)

    # 面板里只有未知敌人 -> 不开局
    sess2 = BattleSession(cfg, audio, specs)
    check("未知敌人不开局", sess2.start(["unknown"], now) == "" and not sess2.active)


def test_eggs():
    print("\n[4] 彩蛋条件")
    cfg = load_config()
    cfg["eggs"] = [
        {"id": "e1", "when": {"enemies": ["slug"], "operators": ["amiya"]},
         "do": {"type": "notify", "text": "amiya + slug"}, "once_per_battle": True},
        {"id": "e2", "when": {"enemies": ["slug"], "operators": ["amiya"],
                              "match": "all"},
         "do": {"type": "notify"}, "once_per_battle": True},
    ]
    eng = EggEngine(cfg, None)
    check("敌人+干员同时在场命中", eng._matches(cfg["eggs"][0], {"slug"},
                                             {"amiya"}, ""))
    check("只有敌人不命中", not eng._matches(cfg["eggs"][0], {"slug"}, set(), ""))
    check("all 模式下缺一个不命中",
          not eng._matches(cfg["eggs"][1], {"slug"}, {"other"}, ""))
    check("track 条件不满足时不命中",
          eng._matches({"when": {"track": "a/b.mp3"}}, set(), set(), "") is False)


def main() -> int:
    os.makedirs(WORK, exist_ok=True)
    # 自测的进度写到临时目录，不要污染真实 state.json
    state_mod.STATE_PATH = os.path.join(WORK, "state.json")
    print("=" * 62)
    print(" 离线自测")
    print("=" * 62)
    try:
        test_detector()
        audio, state, cfg = test_audio()
        test_scheduler(audio, state, cfg)
        test_session(cfg)
        test_eggs()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)

    print("\n" + "=" * 62)
    if FAIL:
        print(f"失败 {len(FAIL)} 项：{', '.join(FAIL)}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
