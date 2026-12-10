"""实体识别：敌人 / 干员的「现在还在不在场上」。

两条路线共用同一套外观（EntityWatcher）：

* SpriteWatcher —— 模板匹配。适合小人模型、部署栏头像这类**形状固定**的东西。
  支持多张模板（多帧动画 / 多皮肤）、多尺度、归一化阈值。
* PanelWatcher —— 只在按下热键时 OCR 一次指定区域，命中的实体存活 ttl_ms。
  适合「敌人出怪界面」这种一次给出准确 id、但需要玩家手动打开的面板。

两种 watcher 都只负责回答一件事：这个 id 在不在。播什么、怎么播由 scheduler 决定。
"""
from __future__ import annotations

import os
import time

import cv2
import numpy as np

from .config import resolve
from .imgio import imread


class EntityWatcher:
    kind = "entity"

    def __init__(self, spec: dict):
        self.spec = spec
        self.id = str(spec.get("id") or "")
        self.name = str(spec.get("name") or self.id)
        self.priority = int(spec.get("priority", 0))
        self.track = str(spec.get("track") or "")
        self.loop = str(spec.get("loop") or "while_active")
        self.ttl_ms = float(spec.get("detect", {}).get("ttl_ms", 2500))
        self.last_seen = 0.0
        self.last_score = 0.0
        self.first_seen = 0.0

    # --- 生命周期 -------------------------------------------------------
    def mark(self, now: float) -> bool:
        """打一次「看到了」，返回是否是本次新出现（用于决定 first_seen）。"""
        fresh = not self.active(now)
        self.last_seen = now
        if fresh or self.first_seen <= 0:
            self.first_seen = now
        return fresh

    def active(self, now: float) -> bool:
        return self.last_seen > 0 and (now - self.last_seen) * 1000.0 <= self.ttl_ms

    def reset(self) -> None:
        self.last_seen = 0.0
        self.first_seen = 0.0
        self.last_score = 0.0

    def describe(self) -> str:
        return f"{self.kind}:{self.id}({self.name}) prio={self.priority}"

    # --- 每个 tick 调用 -------------------------------------------------
    def update(self, ctx) -> None:
        raise NotImplementedError


class SpriteWatcher(EntityWatcher):
    """模板匹配。ctx.frame_small 已经按 scan.match_scale 缩过，模板也预缩过。"""

    kind = "enemy"

    def __init__(self, spec: dict, cfg: dict, kind: str = "enemy"):
        super().__init__(spec)
        self.kind = kind
        det = spec.get("detect", {}) or {}
        self.threshold = float(det.get("threshold", 0.72))
        self.scales = [float(s) for s in (det.get("scales") or [1.0])]
        self.roi = det.get("roi")
        self.templates = []
        match_scale = float(cfg.get("scan", {}).get("match_scale", 0.5))
        for rel in det.get("templates") or []:
            path = resolve(rel)
            img = imread(path)
            if img is None:
                print(f"[警告] 模板读不到：{path}")
                continue
            if match_scale != 1.0:
                img = cv2.resize(
                    img, None, fx=match_scale, fy=match_scale,
                    interpolation=cv2.INTER_AREA,
                )
            variants = []
            for s in self.scales:
                t = img if s == 1.0 else cv2.resize(
                    img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA
                )
                if t.shape[0] >= 8 and t.shape[1] >= 8:
                    variants.append(t)
            self.templates.append(variants)
        if not self.templates:
            print(f"[警告] {self.id} 没有任何可用模板，已禁用")

    def _crop(self, frame):
        if not self.roi:
            return frame
        h, w = frame.shape[:2]
        x0, y0, x1, y1 = (float(v) for v in self.roi)
        c = frame[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        return c

    def update(self, ctx) -> None:
        frame = ctx.frame_small
        if frame is None or not self.templates:
            return
        roi = self._crop(frame)
        if roi is None or roi.size == 0:
            return
        rh, rw = roi.shape[:2]
        best = 0.0
        for variants in self.templates:
            for tpl in variants:
                th, tw = tpl.shape[:2]
                if th > rh or tw > rw:
                    continue
                res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
                _, mx, _, _ = cv2.minMaxLoc(res)
                if mx > best:
                    best = float(mx)
                if best >= self.threshold:
                    self.last_score = best
                    self.mark(ctx.now)
                    return
        self.last_score = best


class PanelWatcher(EntityWatcher):
    """按热键 OCR 一次面板，命中别名即认为该实体在场（存活 ttl_ms）。"""

    kind = "enemy"

    def __init__(self, spec: dict, cfg: dict, kind: str = "enemy"):
        super().__init__(spec)
        self.kind = kind
        det = spec.get("detect", {}) or {}
        self.aliases = [str(a) for a in (det.get("aliases") or []) if a]
        self.region = det.get("region")
        # 面板检测不需要每帧跑，由 CLI 在热键按下时调用 scan()
        self.ttl_ms = float(det.get("ttl_ms", 20000))
        self._warned_missing = False

    def update(self, ctx) -> None:
        return

    def scan(self, ctx) -> None:
        from .ocr import read_texts
        frame = ctx.frame
        if frame is None or not self.aliases:
            return
        h, w = frame.shape[:2]
        if self.region and len(self.region) == 4:
            x0, y0, x1, y1 = (float(v) for v in self.region)
            crop = frame[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        else:
            crop = frame
        if crop is None or crop.size == 0:
            return
        try:
            texts = [t for t, _ in read_texts(crop, ctx.cfg)]
        except ImportError:
            if not self._warned_missing:
                self._warned_missing = True
                print("[提示] 面板扫描需要 rapidocr，请先运行：\n"
                      "       .venv\\Scripts\\python -m pip install -r requirements-ocr.txt")
            return
        joined = " ".join(texts)
        for alias in self.aliases:
            if alias in joined:
                self.mark(ctx.now)
                print(f"[面板] 命中 {self.id}（别名「{alias}」）")
                return


class Context:
    """一个 tick 的上下文：一帧图 + 时间 + 配置。"""

    __slots__ = ("frame", "frame_small", "now", "cfg")

    def __init__(self, frame, frame_small, now, cfg):
        self.frame = frame
        self.frame_small = frame_small
        self.now = now
        self.cfg = cfg


def build_watchers(cfg: dict):
    enemies, operators = [], []
    for spec in cfg.get("enemies") or []:
        if not spec.get("id"):
            continue
        dtype = (spec.get("detect") or {}).get("type", "sprite")
        if dtype == "panel":
            enemies.append(PanelWatcher(spec, cfg, "enemy"))
        else:
            enemies.append(SpriteWatcher(spec, cfg, "enemy"))
    for spec in cfg.get("operators") or []:
        if not spec.get("id"):
            continue
        dtype = (spec.get("detect") or {}).get("type", "sprite")
        if dtype == "panel":
            operators.append(PanelWatcher(spec, cfg, "operator"))
        else:
            operators.append(SpriteWatcher(spec, cfg, "operator"))
    return enemies, operators


# ----------------------------------------------------------------------
#  整局模式用到的两个一次性动作：扫面板 / 找结束词
# ----------------------------------------------------------------------
def crop_norm(frame, region):
    """按归一化区域 [x0, y0, x1, y1] 裁剪；region 为空则返回整帧。"""
    if frame is None:
        return None
    if not region or len(region) != 4:
        return frame
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = (float(v) for v in region)
    crop = frame[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
    return crop if crop is not None and crop.size else None


def _aliases(spec: dict) -> list:
    det = spec.get("detect") or {}
    raw = det.get("aliases") or []
    out = [str(a) for a in raw if a]
    if not out:
        for key in ("name", "id"):
            if spec.get(key):
                out.append(str(spec[key]))
    return out


def scan_enemy_panel(frame, cfg: dict, specs: dict):
    """OCR 一次「敌人出怪界面」，返回 (命中的敌人 id 集合, 识别到的文本列表)。"""
    from .ocr import read_texts

    panel = cfg.get("panel", {})
    crop = crop_norm(frame, panel.get("region"))
    if crop is None:
        return set(), []
    try:
        texts = read_texts(crop, cfg, float(panel.get("min_score", 0.6)))
    except ImportError:
        print("[提示] 需要 OCR 依赖：.venv\\Scripts\\python -m pip install rapidocr_onnxruntime")
        return set(), []
    joined = " ".join(t for t, _ in texts)
    hits = set()
    for eid, spec in specs.items():
        for alias in _aliases(spec):
            if alias in joined:
                hits.add(eid)
                break
    return hits, texts


def find_end_keyword(frame, cfg: dict) -> str:
    """在结算区域找结束词，命中返回那个词，否则返回空串。"""
    from .ocr import read_texts

    session = cfg.get("session", {})
    keywords = [k for k in (session.get("end_keywords") or []) if k]
    if not keywords:
        return ""
    crop = crop_norm(frame, session.get("end_region"))
    if crop is None:
        return ""
    max_w = int(session.get("end_scale_width", 960))
    if max_w > 0 and crop.shape[1] > max_w:
        f = max_w / crop.shape[1]
        crop = cv2.resize(crop, (max_w, max(1, int(crop.shape[0] * f))),
                          interpolation=cv2.INTER_AREA)
    try:
        texts = read_texts(crop, cfg, 0.6)
    except ImportError:
        return ""
    joined = " ".join(t for t, _ in texts)
    for kw in keywords:
        if kw in joined:
            return kw
    return ""
