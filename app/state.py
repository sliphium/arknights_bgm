"""跨局持久化状态（曲目播放进度等）。

存 state.json：
{
  "tracks": {
    "assets/tracks/boss.mp3": {"pos": 42.5, "finished": false}
  }
}
规则：只要曲子没放完，就记住播放头位置；下次再轮到这首时从该位置继续。
"""
from __future__ import annotations

import json
import os
import tempfile

from .config import STATE_PATH


def load_state(path: str = None) -> dict:
    path = path or STATE_PATH
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("tracks", {})
                return data
        except Exception as exc:
            print(f"[警告] state.json 读取失败，忽略：{exc}")
    return {"tracks": {}}


def save_state(state: dict, path: str = None) -> None:
    """原子写，避免半截文件把进度弄丢。"""
    path = path or STATE_PATH
    try:
        d = os.path.dirname(path) or "."
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".state-", suffix=".json", dir=d)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as exc:
        print(f"[警告] state.json 保存失败：{exc}")
