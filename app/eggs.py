"""彩蛋规则引擎。

一条规则 = 条件 + 动作：

    {
      "id": "amiya_slug",
      "when": {
        "enemies": ["slug"],            # 这些敌人中至少一个在场
        "operators": ["amiya"],         # 这些干员中至少一个在场
        "match": "any",                 # any=敌/干员条件都满足即可；all=列表内全部满足
        "track": "assets/tracks/x.mp3"  # 可选：当前 BGM 必须是这首
      },
      "do": {"type": "sound", "path": "assets/eggs/line.mp3", "duck": true},
      "cooldown_ms": 0,
      "once_per_battle": true
    }

动作类型：
    sound   播一个音效（默认把 BGM 压下去，播完自动恢复）
    notify  只在控制台打印一行
    pause   暂停 BGM（比如播一段长语音）
"""
from __future__ import annotations

import os

from .config import resolve


class EggEngine:
    def __init__(self, cfg: dict, audio):
        self.cfg = cfg
        self.audio = audio
        self._fired_this_battle = set()
        self._last_fired = {}

    def on_battle_end(self) -> None:
        self._fired_this_battle.clear()

    # ------------------------------------------------------------------
    @staticmethod
    def _hit(ids, wanted, mode: str) -> bool:
        if not wanted:
            return True
        ids = ids or set()
        if mode == "all":
            return all(w in ids for w in wanted)
        return any(w in ids for w in wanted)

    def _track_matches(self, want: str, current: str) -> bool:
        if not want:
            return True
        if not current:
            return False
        return os.path.normcase(resolve(want)) == os.path.normcase(current) or \
            os.path.basename(want) == os.path.basename(current)

    def _matches(self, rule: dict, enemies: set, operators: set, track: str) -> bool:
        when = rule.get("when") or {}
        mode = str(when.get("match") or "any").lower()
        if not self._hit(enemies, when.get("enemies") or [], mode):
            return False
        if not self._hit(operators, when.get("operators") or [], mode):
            return False
        return self._track_matches(when.get("track") or "", track)

    # ------------------------------------------------------------------
    def tick(self, now: float, enemies: set, operators: set, track: str) -> None:
        for rule in self.cfg.get("eggs") or []:
            rid = str(rule.get("id") or "")
            if not rid:
                continue
            if rule.get("once_per_battle") and rid in self._fired_this_battle:
                continue
            cooldown = float(rule.get("cooldown_ms", 0)) / 1000.0
            if cooldown > 0 and (now - self._last_fired.get(rid, 0.0)) < cooldown:
                continue
            if not self._matches(rule, enemies, operators, track):
                continue
            self._fire(rule, now)

    def _fire(self, rule: dict, now: float) -> None:
        rid = str(rule.get("id"))
        do = rule.get("do") or {}
        action = str(do.get("type") or "notify").lower()
        self._last_fired[rid] = now
        self._fired_this_battle.add(rid)

        if action == "sound":
            path = resolve(str(do.get("path") or ""))
            print(f"[彩蛋] {rid} -> 音效 {os.path.basename(path)}")
            self.audio.play_sound(path, now, duck=bool(do.get("duck", True)))
        elif action == "pause":
            print(f"[彩蛋] {rid} -> 暂停 BGM")
            self.audio.pause(now)
        else:
            print(f"[彩蛋] {rid} 触发：{do.get('text') or ''}")
