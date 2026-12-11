"""入口：跑识别循环。

    start.bat            -> 自检 + 开始
    start.bat debug      -> 带每帧状态输出
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import cv2

from .audio import AudioEngine
from .capture import WindowCapture, enable_dpi_awareness
from .config import CONFIG_PATH, ensure_dirs, load_config, resolve, save_config
from .detectors import (Context, PanelWatcher, build_watchers, find_end_keyword,
                        scan_enemy_panel)
from .eggs import EggEngine
from .hotkeys import KeyPoller, poll_console
from .scheduler import MusicScheduler
from .session import BattleSession
from .state import load_state, save_state


def _small_frame(frame, cfg):
    scan = cfg.get("scan", {})
    scale = float(scan.get("match_scale", 0.5))
    max_side = int(scan.get("max_match_side", 1280))
    h, w = frame.shape[:2]
    f = scale
    longest = max(w, h) * f
    if longest > max_side:
        f *= max_side / longest
    if f == 1.0:
        return frame
    return cv2.resize(frame, (max(1, int(w * f)), max(1, int(h * f))),
                      interpolation=cv2.INTER_AREA)


def _specs(cfg):
    return {e["id"]: e for e in (cfg.get("enemies") or []) if e.get("id")}


def cmd_check(cfg: dict) -> int:
    print("=" * 62)
    print(" 自检")
    print("=" * 62)
    print(f"配置文件：{CONFIG_PATH}")
    print(f"运行模式：{'整局模式（F7 扫面板 -> 整局播放 -> 结算自动停）' if cfg.get('session', {}).get('enabled', True) else '实时模式（模板匹配）'}")

    cap = WindowCapture(cfg)
    ok = cap.refresh()
    if ok:
        x, y, w, h = cap.region()
        print(f"游戏窗口：已找到  client={w}x{h} @ ({x},{y})")
    else:
        print("游戏窗口：未找到（现在跑也能跑，只是会退化成截整屏）")

    specs = _specs(cfg)
    print(f"\n名单里的敌人：{len(specs)} 个")
    for eid, spec in specs.items():
        track = resolve(str(spec.get("track") or ""))
        t_ok = "有" if track and os.path.exists(track) else ("—" if not track else "缺")
        kind = (spec.get("detect") or {}).get("type", "sprite")
        print(f"  {eid:<20} prio={int(spec.get('priority', 10)):<3} 曲目={t_ok:<2} 检测={kind}")

    try:
        import rapidocr_onnxruntime  # noqa: F401
        print("\nOCR：可用")
    except ImportError:
        print("\nOCR：不可用（整局模式需要它：pip install -r requirements.txt）")

    for egg in cfg.get("eggs") or []:
        p = resolve(str((egg.get("do") or {}).get("path") or ""))
        st = "有" if p and os.path.exists(p) else "—"
        print(f"  [彩蛋] {egg.get('id')}  文件={st}")

    audio = AudioEngine(cfg, load_state())
    print(f"\n音频：{'OK' if audio.ok else '不可用'}")
    cap.close()
    return 0


def cmd_run(cfg: dict, debug: bool = False) -> int:
    ensure_dirs()
    if not os.path.exists(CONFIG_PATH):
        save_config(cfg)
        print(f"[初始化] 已生成默认配置：{CONFIG_PATH}")

    state = load_state()
    audio = AudioEngine(cfg, state)
    enemies, operators = build_watchers(cfg)
    specs = _specs(cfg)
    session = BattleSession(cfg, audio, specs)
    sched = MusicScheduler(cfg, audio, state)
    eggs = EggEngine(cfg, audio)
    cap = WindowCapture(cfg)
    keys = KeyPoller()

    session_mode = bool(cfg.get("session", {}).get("enabled", True))

    cap.refresh()
    if cap.hwnd:
        x, y, w, h = cap.region()
        print(f"[窗口] 已锁定游戏窗口 {w}x{h} @ ({x},{y})")
    else:
        print("[窗口] 没找到游戏窗口，先截整屏；进游戏后会自动接上")

    hot = cfg.get("hotkeys", {})
    print("=" * 62)
    print(" 敌人 BGM 触发器" + ("（整局模式）" if session_mode else "（实时模式）"))
    if session_mode:
        print(" 进关卡后打开敌人面板，按 F7 扫描 -> 整局播放")
        print(f" {hot.get('session_stop', 'F9')} = 手动停止本局")
    else:
        print(" 按敌人实时出现切歌")
    print(f" {hot.get('reload_config', 'F8')} = 重载配置   "
          f"{hot.get('quit', 'F10')} = 退出")
    print(" 黑窗口里按 1~9 设音量（0 = 10 级）   Ctrl+C 退出")
    print("=" * 62)

    interval = float(cfg.get("scan", {}).get("interval_ms", 500)) / 1000.0
    end_check = float(cfg.get("session", {}).get("end_check_ms", 1500)) / 1000.0
    last_win_check = 0.0
    last_cfg_check = 0.0
    last_end_check = 0.0
    cfg_mtime = os.path.getmtime(CONFIG_PATH) if os.path.exists(CONFIG_PATH) else 0
    last_print = ""

    def reload_all():
        nonlocal cfg, enemies, operators, specs, interval, end_check, cfg_mtime
        cfg = load_config()
        cfg_mtime = os.path.getmtime(CONFIG_PATH)
        enemies, operators = build_watchers(cfg)
        specs = _specs(cfg)
        session.specs = specs
        session.cfg = cfg
        sched.cfg = cfg
        eggs.cfg = cfg
        audio.cfg = cfg
        audio.volume = float(cfg.get("audio", {}).get("volume", 0.8))
        cap.cfg = cfg
        interval = float(cfg.get("scan", {}).get("interval_ms", 500)) / 1000.0
        end_check = float(cfg.get("session", {}).get("end_check_ms", 1500)) / 1000.0

    try:
        while True:
            now = time.monotonic()

            if now - last_win_check > 2.0 or not cap.hwnd:
                cap.refresh()
                last_win_check = now

            if keys.pressed(hot.get("reload_config", "F8")):
                reload_all()
                print("[热键] 配置已重载")
            elif now - last_cfg_check > 1.0:
                last_cfg_check = now
                try:
                    if os.path.getmtime(CONFIG_PATH) != cfg_mtime:
                        reload_all()
                        print("[配置] 文件有改动，已自动重载")
                except OSError:
                    pass

            if keys.pressed(hot.get("quit", "F10")):
                print("[退出] F10")
                break

            # 游戏不在前台：不截图不识别
            if cfg.get("capture", {}).get("pause_when_unfocused", True) \
                    and not cap.is_foreground():
                poll_console(audio, now)
                time.sleep(0.4)
                continue

            frame = cap.grab()
            if frame is None:
                time.sleep(interval)
                continue

            ctx = Context(frame, _small_frame(frame, cfg), now, cfg)
            for w_ in enemies:
                w_.update(ctx)
            for w_ in operators:
                w_.update(ctx)

            # F7：扫敌人面板，开始一局
            if session_mode and keys.pressed(hot.get("panel_scan", "F7")):
                hits, texts = scan_enemy_panel(frame, cfg, specs)
                if hits:
                    session.start(hits, now)
                else:
                    names = "、".join(t for t, _ in texts) if texts else "（一个字都没识别到）"
                    print(f"[面板] 没匹配上已知敌人，识别到：{names}")

            if session_mode and keys.pressed(hot.get("session_stop", "F9")):
                session.stop(now, "手动停止（F9）")

            audio.tick(now)

            end_hit = ""
            if session_mode:
                if session.active and (now - last_end_check) >= end_check:
                    last_end_check = now
                    end_hit = find_end_keyword(frame, cfg)
                session.tick(now, end_hit)
                active_ids = set(session.roster) if session.active else set()
                cur_track = session.current_track
            else:
                active_enemies = [w_ for w_ in enemies if w_.active(now)]
                sched.tick(now, active_enemies, on_battle_end=eggs.on_battle_end)
                active_ids = {w_.id for w_ in active_enemies}
                cur_track = sched.current_track

            active_ops = {w_.id for w_ in operators if w_.active(now)}
            eggs.tick(now, active_ids, active_ops, cur_track)

            poll_console(audio, now)

            if debug or cfg.get("debug"):
                if session_mode:
                    label = ("播放中 " + os.path.basename(cur_track)) if cur_track else "待机"
                    if session.active:
                        label += f"  本局={','.join(session.roster)}"
                    if label != last_print:
                        last_print = label
                        print(f"[状态] {label}")
                else:
                    key = ",".join(sorted(active_ids)) or "-"
                    if key != last_print:
                        last_print = key
                        print(f"[场上] 敌人={key}  BGM={os.path.basename(cur_track) or '-'}")

            elapsed = time.monotonic() - now
            time.sleep(max(0.0, interval - elapsed))
    except KeyboardInterrupt:
        print("\n[退出] Ctrl+C")
    finally:
        if audio.current:
            audio.stop(time.monotonic(), keep_progress=True)
        save_state(state)
        cap.close()
    return 0


def main(argv=None) -> int:
    if os.name != "nt":
        print("抱歉，本项目目前只支持 Windows。")
        print("原因：窗口枚举、客户区截图、前台判断、全局热键都依赖 Win32 API；")
        print("而且明日方舟 PC 客户端本身也只有 Windows 版。")
        print("如需跨平台，需要重写 capture.py / hotkeys.py（欢迎 PR）。")
        return 2

    parser = argparse.ArgumentParser(prog="arknights_bgm")
    sub = parser.add_subparsers(dest="cmd")
    p_run = sub.add_parser("run", help="开始识别")
    p_run.add_argument("--debug", action="store_true")
    sub.add_parser("check", help="自检配置与素材")
    args = parser.parse_args(argv)

    enable_dpi_awareness()
    cfg = load_config()
    if args.cmd == "check":
        return cmd_check(cfg)
    return cmd_run(cfg, getattr(args, "debug", False))


if __name__ == "__main__":
    sys.exit(main())
