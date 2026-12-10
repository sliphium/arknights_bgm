"""音乐调度：谁在场、该放哪首。

规则（对应你提的第 3、4、5 条）：
* 多个敌人同时在场 -> priority 数字小的优先（1 最高）；同优先级按「谁先出现」。
* 只要该敌人还在场（ttl 内反复被看到）就一直放；曲子放完了就从头再放。
* 敌人全部消失 -> 等 battle_end_grace_ms 后停播，并把播放头位置写进 state.json，
  下次再轮到这首时从那个位置继续。
"""
from __future__ import annotations

import os

from .config import resolve


class MusicScheduler:
    def __init__(self, cfg: dict, audio, state: dict):
        self.cfg = cfg
        self.audio = audio
        self.state = state
        self.current_id = None
        self.current_track = ""      # 当前播放曲目（绝对路径）
        self.last_active_ts = 0.0
        self.in_battle = False
        self._fail_at = 0.0

    # ------------------------------------------------------------------
    @staticmethod
    def pick(active):
        """priority 数字小者优先（1 最高）；相同则 first_seen 早者优先。"""
        if not active:
            return None
        return min(active, key=lambda w: (w.priority, w.first_seen))

    def _switch(self, watcher, now: float) -> None:
        track = resolve(watcher.track) if watcher.track else ""
        if not track:
            if self.audio.is_playing():
                self.audio.stop(now)
            self.current_id = watcher.id
            self.current_track = ""
            return
        # 两个敌人共用同一首时不要重启，直接沿用当前播放头
        if self.audio.current == track and self.audio.is_playing():
            self.current_id = watcher.id
            self.current_track = track
            return
        if self.audio.current and self.audio.current != track:
            self.audio.stop(now, keep_progress=True)
        ok = self.audio.play(track, now, resume=True)
        if ok:
            self.current_id = watcher.id
            self.current_track = track
            self._fail_at = 0.0
        else:
            # 播放失败（文件没了/解码不了）时别每帧重试刷屏
            self.current_id = watcher.id
            self.current_track = track
            self._fail_at = now

    # ------------------------------------------------------------------
    def tick(self, now: float, active_enemies, on_battle_end=None) -> None:
        grace = float(self.cfg.get("audio", {}).get("battle_end_grace_ms", 1500)) / 1000.0

        if not active_enemies:
            if self.in_battle and (now - self.last_active_ts) >= grace:
                self.in_battle = False
                self.current_id = None
                self.current_track = ""
                if self.audio.current:
                    self.audio.stop(now, keep_progress=True)
                if on_battle_end:
                    on_battle_end()
            return

        self.in_battle = True
        self.last_active_ts = now
        target = self.pick(active_enemies)
        if target is None:
            return

        if self.current_id != target.id:
            self._switch(target, now)
            return

        # 同一首曲子的后续维护
        if self.audio.finished:
            if target.loop == "while_active" and target.track:
                if now - self._fail_at > 2.0:
                    ok = self.audio.play(resolve(target.track), now, resume=False)
                    if not ok:
                        self._fail_at = now

    def current_name(self) -> str:
        if not self.current_track:
            return "-"
        return os.path.basename(self.current_track)
