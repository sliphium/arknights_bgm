"""整局模式（当前主用玩法）。

流程和你描述的一致：

    进关卡 → 打开敌人面板按 F7 → 识别出本关有哪些敌人
           → 按 priority 挑一首，整局循环播放（记住播放头）
           → 识别到「作战结束/完美作战」→ 停，保存进度
           → 下一局再按 F7，从头开始这一轮

没有实时性要求，所以不需要 TTL、不需要每帧扫描，OCR 一局只跑一两次。
"""
from __future__ import annotations

import os

from .config import resolve


class BattleSession:
    """一局 = 一次面板识别 + 一首曲子。"""

    def __init__(self, cfg: dict, audio, specs: dict):
        self.cfg = cfg
        self.audio = audio
        self.specs = specs          # id -> 敌人配置
        self.roster = []            # 本局识别到的敌人 id（按优先级排好）
        self.active = False
        self.current_id = None
        self.current_track = ""
        self.started_at = 0.0
        self.last_end_check = 0.0
        self._fail_at = 0.0

    # ------------------------------------------------------------------
    def pick(self) -> str:
        """priority 数字小者优先；同优先级按名单里给的顺序。"""
        def key(eid):
            spec = self.specs.get(eid, {})
            return (int(spec.get("priority", 10)), self.roster.index(eid))
        return min(self.roster, key=key) if self.roster else ""

    def start(self, enemy_ids, now: float) -> str:
        """开始一局：enemy_ids 是本次面板识别到的敌人。返回播放的曲目。"""
        ids = [e for e in enemy_ids if e in self.specs]
        if not ids:
            print("[开局] 面板里没有识别到已知敌人，不播")
            return ""
        self.roster = ids
        self.active = True
        self.started_at = now
        eid = self.pick()
        spec = self.specs[eid]
        track = resolve(str(spec.get("track") or ""))
        name = spec.get("name") or eid
        if not track or not os.path.exists(track):
            print(f"[开局] 本局主敌 {name}，但它没有配到曲目")
            self.current_id, self.current_track = eid, ""
            return ""
        if self.audio.current and self.audio.current != track:
            self.audio.stop(now, keep_progress=True)
        if self.audio.current == track and self.audio.is_playing():
            ok = True          # 同一首歌在放，别重启
        else:
            ok = self.audio.play(track, now, resume=True)
        self.current_id = eid
        self.current_track = track if ok else ""
        print(f"[开局] 本局敌人：{'、'.join(self.specs[i].get('name', i) for i in ids)}")
        print(f"[开局] 主敌 {name} -> {os.path.basename(track)}")
        return self.current_track

    def stop(self, now: float, reason: str = "") -> None:
        if not self.active and not self.audio.is_playing():
            return
        if reason:
            print(f"[结束] {reason}")
        if self.audio.current:
            self.audio.stop(now, keep_progress=True)
        self.active = False
        self.roster = []
        self.current_id = None
        self.current_track = ""

    # ------------------------------------------------------------------
    def tick(self, now: float, end_hit: str = "") -> None:
        if not self.active:
            return
        if end_hit:
            self.stop(now, f"识别到「{end_hit}」")
            return
        # 曲子放完了但战斗还没结束 -> 循环
        if self.audio.finished and self.current_track:
            if now - self._fail_at > 2.0:
                ok = self.audio.play(self.current_track, now, resume=False)
                if not ok:
                    self._fail_at = now
