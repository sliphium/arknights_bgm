"""音乐引擎：单轨 BGM + 音效 + 播放头进度记忆。

用法上只有一件事要注意：**位置由我们自己算**，不依赖 pygame。
pygame 的 get_pos() 在 pause 期间的行为在不同 SDL 版本里不一致，
自己用 monotonic 记账最稳，也方便「暂停时存位置、下次从该位置续上」。
"""
from __future__ import annotations

import os

from .config import ROOT
from .state import save_state


class AudioEngine:
    def __init__(self, cfg: dict, state: dict):
        self.cfg = cfg
        self.state = state
        self.pg = None
        self.ok = False
        try:
            import pygame
            pygame.mixer.pre_init(44100, -16, 2, 512)
            pygame.mixer.init()
            self.pg = pygame
            self.ok = True
        except Exception as exc:
            print(f"[警告] 音频初始化失败（仍会跑识别，只是没声音）：{exc}")

        audio = cfg.get("audio", {})
        self.volume = float(audio.get("volume", 0.8))
        self.fade_ms = int(audio.get("fade_ms", 400))
        self.duck_volume = float(audio.get("duck_volume", 0.25))

        self.current = None          # 当前曲目绝对路径
        self.base = 0.0              # 本次 play 的起点（秒）
        self.t0 = 0.0                # 起点对应的 monotonic 时刻
        self.playing = False
        self.finished = False        # 当前曲目是否自然放完
        self._duck_until = 0.0
        self._durations = {}
        self._sounds = {}

    # --- 工具 -----------------------------------------------------------
    @staticmethod
    def key(path: str) -> str:
        try:
            return os.path.relpath(path, ROOT).replace("\\", "/")
        except Exception:
            return path

    def duration(self, path: str) -> float:
        path = path or ""
        if path in self._durations:
            return self._durations[path]
        dur = 0.0
        try:
            from mutagen import File as MFile
            info = MFile(path)
            if info is not None and info.info is not None:
                dur = float(info.info.length)
        except Exception:
            dur = 0.0
        if dur <= 0 and self.ok:
            try:
                dur = float(self.pg.mixer.Sound(path).get_length())
            except Exception:
                dur = 0.0
        self._durations[path] = dur
        return dur

    def _entry(self, path: str) -> dict:
        return self.state.setdefault("tracks", {}).setdefault(
            self.key(path), {"pos": 0.0, "finished": False}
        )

    def _flush(self) -> None:
        save_state(self.state)

    # --- 查询 -----------------------------------------------------------
    def position(self, now: float) -> float:
        if not self.playing:
            return self.base
        return self.base + max(0.0, now - self.t0)

    def is_playing(self) -> bool:
        return bool(self.playing and self.ok)

    # --- 控制 -----------------------------------------------------------
    def _target_volume(self, now: float) -> float:
        if self._duck_until and now < self._duck_until:
            return self.volume * self.duck_volume
        return self.volume

    def apply_volume(self, now: float = 0.0) -> None:
        if self.ok:
            try:
                self.pg.mixer.music.set_volume(self._target_volume(now))
            except Exception:
                pass

    def play(self, path: str, now: float, resume: bool = True) -> bool:
        """从上次停下的位置继续播（resume=True 且没放完的话）。"""
        if not self.ok or not path or not os.path.exists(path):
            if path:
                print(f"[错误] 曲目不存在：{path}")
            return False
        entry = self._entry(path)
        start = 0.0
        if resume and not entry.get("finished"):
            start = float(entry.get("pos") or 0.0)
        dur = self.duration(path)
        if dur > 0 and start >= dur - 0.5:
            start = 0.0
        try:
            self.pg.mixer.music.load(path)
            self.pg.mixer.music.set_volume(self._target_volume(now))
            self.pg.mixer.music.play(0, start, fade_ms=self.fade_ms)
        except Exception as exc:
            print(f"[错误] 播放失败 {os.path.basename(path)}：{exc}")
            return False
        self.current = path
        self.base = start
        self.t0 = now
        self.playing = True
        self.finished = False
        print(f"[BGM] {os.path.basename(path)} 从 {start:.1f}s 开始"
              f"（总长 {dur:.1f}s）")
        return True

    def pause(self, now: float) -> None:
        if not (self.ok and self.playing):
            return
        self.base = self.position(now)
        try:
            self.pg.mixer.music.pause()
        except Exception:
            pass
        self.playing = False
        self._save_pos()

    def resume(self, now: float) -> None:
        if not (self.ok and self.current and not self.playing):
            return
        try:
            self.pg.mixer.music.unpause()
        except Exception:
            return
        self.t0 = now
        self.playing = True

    def stop(self, now: float, keep_progress: bool = True) -> None:
        pos = self.position(now) if self.playing else self.base
        dur = self.duration(self.current) if self.current else 0.0
        if dur > 0 and pos >= dur - 0.2:
            pos, finished = 0.0, True
        else:
            finished = False
        self.playing = False
        self.finished = False
        if self.ok:
            try:
                self.pg.mixer.music.stop()
            except Exception:
                pass
        if keep_progress and self.current:
            entry = self._entry(self.current)
            entry["pos"] = round(pos, 2)
            entry["finished"] = finished
            self._flush()
        print(f"[BGM] 停止，记忆位置 {pos:.1f}s")

    def _save_pos(self) -> None:
        if not self.current:
            return
        entry = self._entry(self.current)
        pos = self.base
        dur = self.duration(self.current)
        if dur > 0 and pos >= dur - 0.2:
            # 记下的位置已经越过结尾，等于已放完
            entry["pos"] = 0.0
            entry["finished"] = True
        else:
            entry["pos"] = round(pos, 2)
            entry["finished"] = False
        self._flush()

    # --- 音量（1~10 级，和原版一致的手感）--------------------------------
    def volume_level(self) -> int:
        return max(1, min(10, int(round(self.volume * 10))))

    def set_volume_level(self, level, now: float) -> None:
        level = max(1, min(10, int(level)))
        self.volume = level / 10.0
        self.cfg.setdefault("audio", {})["volume"] = round(self.volume, 2)
        self.apply_volume(now)
        try:
            from .config import save_config
            save_config(self.cfg)
        except Exception:
            pass
        print(f"[音量] {level}/10")

    # --- 每帧 -----------------------------------------------------------
    def tick(self, now: float) -> None:
        if not self.ok:
            return
        if self._duck_until and now >= self._duck_until:
            self._duck_until = 0.0
            self.apply_volume(now)
        if self.playing and not self.pg.mixer.music.get_busy():
            # 自然放完：位置归零，标记 finished，交给 scheduler 决定是否重播
            self.playing = False
            self.finished = True
            if self.current:
                entry = self._entry(self.current)
                entry["pos"] = 0.0
                entry["finished"] = True
                self._flush()
            print(f"[BGM] 放完了：{os.path.basename(self.current or '')}")

    # --- 音效 -----------------------------------------------------------
    def play_sound(self, path: str, now: float, duck: bool = True) -> bool:
        if not self.ok or not path or not os.path.exists(path):
            print(f"[错误] 音效不存在：{path}")
            return False
        try:
            snd = self._sounds.get(path)
            if snd is None:
                snd = self.pg.mixer.Sound(path)
                self._sounds[path] = snd
            snd.play()
        except Exception as exc:
            print(f"[错误] 音效播放失败：{exc}")
            return False
        if duck:
            self._duck_until = now + max(0.3, snd.get_length()) + 0.2
            self.apply_volume(now)
        return True
