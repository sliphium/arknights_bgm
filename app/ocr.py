"""OCR 封装（面板扫描 + 结束词检测都用它）。

兼容两个版本的 rapidocr_onnxruntime：
* 1.3+ 支持 det_limit_side_len / use_cls / intra_op_num_threads 这类关键字
* 1.2.x 只吃自己的配置项，传不认识的会抛异常 -> 退化成默认构造
"""
from __future__ import annotations

_OCR = None
_OCR_FAILED = False


def get_ocr(cfg: dict):
    global _OCR, _OCR_FAILED
    if _OCR is not None or _OCR_FAILED:
        return _OCR
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        _OCR_FAILED = True
        raise ImportError(exc)
    try:
        _OCR = RapidOCR(
            det_limit_side_len=int(cfg.get("scan", {}).get("ocr_det_side", 480)),
            det_limit_type="max",
            use_cls=False,
            intra_op_num_threads=2,
        )
    except Exception:
        try:
            _OCR = RapidOCR()
        except Exception as exc:
            _OCR_FAILED = True
            print(f"[警告] OCR 初始化失败：{exc}")
            _OCR = None
    return _OCR


def read_texts(image_bgr, cfg: dict, min_score: float = 0.6):
    """返回 [(text, score), ...]；不可用或失败返回空列表。"""
    if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
        return []
    try:
        ocr = get_ocr(cfg)
    except ImportError:
        raise
    if ocr is None:
        return []
    result, _ = ocr(image_bgr)
    out = []
    for item in result or []:
        try:
            text, score = item[1], float(item[2])
        except Exception:
            continue
        if score >= min_score and text.strip():
            out.append((text.strip(), score))
    return out
