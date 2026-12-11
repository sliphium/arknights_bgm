"""配置加载 / 保存。

原则：config.json 里只写用户关心的东西；缺的字段用 DEFAULTS 补齐，
所以升级版本后旧配置文件不会因为缺字段而崩。
"""
from __future__ import annotations

import copy
import json
import os

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP_DIR)

CONFIG_PATH = os.path.join(ROOT, "config.json")
STATE_PATH = os.path.join(ROOT, "state.json")
ASSETS_DIR = os.path.join(ROOT, "assets")
SHOTS_DIR = os.path.join(ROOT, "shots")

DEFAULTS = {
    "capture": {
        # 进程名（小写包含匹配）。明日方舟 PC 客户端是 Arknights.exe
        "process_name": "arknights",
        # 窗口客户区最小尺寸，用来滤掉启动器/小工具窗
        "min_width": 800,
        "min_height": 500,
        # 手动指定截图区域 [x, y, w, h]；null = 自动找游戏窗口
        "region": None,
        # 游戏不在前台时暂停识别（省 CPU）
        "pause_when_unfocused": True,
        "dpi_aware": True,
    },
    "scan": {
        # 模板匹配的节拍（毫秒）。500 = 每秒 2 次
        "interval_ms": 500,
        # 匹配前把整帧缩到多宽。越小越快，越小也越容易漏
        "match_scale": 0.5,
        "max_match_side": 1280,
    },
    "audio": {
        "volume": 0.8,
        # 切歌淡入淡出
        "fade_ms": 400,
        # 彩蛋音效播放时把 BGM 压到多少（0~1）
        "duck_volume": 0.25,
        # 没有敌人多久算战斗结束（毫秒）—— 仅在旧的实时模式里用
        "battle_end_grace_ms": 1500,
    },
    # 整局模式：开局扫一次敌人面板，整局放一首，检测到结算就停
    "session": {
        "enabled": True,
        # 出现这些词就认为战斗结束
        "end_keywords": ["作战结束", "完美作战", "行动结束", "行动失败"],
        # 结束检测区域 [x0, y0, x1, y1]（归一化）；null = 整个客户区
        # 默认值按 1920x1080 的结算横幅校准，换分辨率可用 start.bat scan 重调
        "end_region": [0.38, 0.36, 0.65, 0.55],
        # 结束检测间隔（毫秒）。OCR 一次约 0.3 秒，别调太小
        "end_check_ms": 1500,
        # 检测前把截图缩到这个宽度（越小越快）
        "end_scale_width": 960,
    },
    # 敌人出怪面板的 OCR 设置
    "panel": {
        # 面板区域 [x0, y0, x1, y1]；默认按 1920x1080 右上角面板校准
        "region": [0.50, 0.06, 0.80, 0.72],
        # OCR 置信度下限（名字是严格包含匹配，放宽一点没问题）
        "min_score": 0.5,
    },
    # 敌人 / 干员 实体表，见 README「配置详解」
    "enemies": [],
    # 实验性：彩蛋规则与干员表还没打磨，暂不写入默认配置也不进文档。
    # 需要时手写 "operators": [...], "eggs": [...] 即可生效（引擎仍然存在）。
    "hotkeys": {
        "panel_scan": "F7",
        "session_stop": "F9",
        "reload_config": "F8",
        "quit": "F10",
    },
    "debug": False,
}


def _deep_merge(base, override):
    """把 override 合并进 base（就地），返回 base。列表整体替换。"""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config(path: str = CONFIG_PATH) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                user = json.load(f)
            if isinstance(user, dict):
                _deep_merge(cfg, user)
        except Exception as exc:  # 配置写坏了也要能跑起来
            print(f"[警告] 配置文件读取失败，使用默认值：{exc}")
    return cfg


def save_config(cfg: dict, path: str = CONFIG_PATH) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def resolve(path: str, root: str = ROOT) -> str:
    """把配置里的相对路径按项目根目录展开。"""
    if not path:
        return ""
    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(root, path))


def ensure_dirs() -> None:
    for d in (ASSETS_DIR, SHOTS_DIR,
              os.path.join(ASSETS_DIR, "enemies"),
              os.path.join(ASSETS_DIR, "operators"),
              os.path.join(ASSETS_DIR, "tracks"),
              os.path.join(ASSETS_DIR, "eggs")):
        os.makedirs(d, exist_ok=True)
