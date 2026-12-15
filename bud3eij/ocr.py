"""Text extraction from images (RapidOCR) for Bu D3eij — a Vanguard tool."""
from __future__ import annotations

import threading
from pathlib import Path

from .formats import ConversionError, IMAGE_EXTS, has_alpha, open_image

# OCR quality tiers -> (config key, one-line blurb). Both run locally on the
# onnxruntime that ships with rapidocr — no APIs, no accounts, no usage limits.
# Pinned to rapidocr 3.9.x; the models are set explicitly per tier below so a
# rapidocr upgrade can't silently change what each tier runs.
# Fast = the PP-OCRv6 *small* det/rec (+ v2 cls) bundled inside the rapidocr
#        wheel: no download, fully offline; multilingual (reads Chinese too) and
#        keeps English word spacing.
# Max  = the measured-best English recipe (A/B on rendered English screenshots,
#        Dec 2026, rapidocr 3.9.1): the same bundled v6 small detector, loosened
#        (box_thresh 0.4 / unclip_ratio 2.0 — recovers faint/small lines) + the
#        English-dedicated PP-OCRv5 mobile recognizer + a ~2x Lanczos pre-upscale
#        of small images. Word error rate 1.2% vs Fast's 3.9% on the hard set, at
#        Fast's speed; only the ~8 MB en recognizer downloads once (SHA-256-checked
#        by rapidocr) into ~/.bud3eij/models/rapidocr/ — the bundled det/cls are
#        used in place. Measured and rejected: PP-OCRv6 *medium* det+rec (~140 MB
#        download, ~8x slower, WER 4-5%), v6 medium rec alone (3x slower, 2.2%).
OCR_MODELS = {
    "Fast": ("bundled", "Instant · fully offline · also reads Chinese"),
    "Max":  ("english", "Best for English · proper spacing, catches faint/small "
                        "lines · tiny one-time download (~8 MB)"),
}
DEFAULT_OCR_TIER = "Fast"

_MODEL_DIR = Path.home() / ".bud3eij" / "models" / "rapidocr"  # Max downloads only
_MAX_PRE_MIN = 1600   # Max tier: images smaller than this get pre-upscaled…
_MAX_PRE_CAP = 2000   # …toward this longest side (rapidocr's own max_side_len)

# Lazily-created RapidOCR engines, cached per tier (each loaded once).
_ENGINES: dict = {}
_LOCK = threading.Lock()  # one engine build (and Max's first download) at a time


def unload_models() -> None:
    """Drop the cached OCR engines so their memory can be reclaimed."""
    _ENGINES.clear()


def _tier_params(tier: str) -> dict:
    """Explicit rapidocr params for `tier` (every model named, nothing defaulted)."""
    import rapidocr
    from rapidocr import LangCls, LangDet, LangRec, ModelType, OCRVersion

    bundled = Path(rapidocr.__file__).parent / "models"
    params = {
        "Det.ocr_version": OCRVersion.PPOCRV6, "Det.model_type": ModelType.SMALL,
        "Det.lang_type": LangDet.CH,
        "Rec.ocr_version": OCRVersion.PPOCRV6, "Rec.model_type": ModelType.SMALL,
        "Rec.lang_type": LangRec.CH,
        "Cls.ocr_version": OCRVersion.PPOCRV4, "Cls.model_type": ModelType.MOBILE,
        "Cls.lang_type": LangCls.CH,
    }
    if tier == "Max":
        params.update({
            "Global.model_root_dir": str(_MODEL_DIR),  # only the en rec lands here
            "Det.model_path": str(bundled / "PP-OCRv6_det_small.onnx"),
            "Cls.model_path": str(bundled / "ch_ppocr_mobile_v2.0_cls_mobile.onnx"),
            "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE,
            "Rec.lang_type": LangRec.EN,
            "Det.box_thresh": 0.4, "Det.unclip_ratio": 2.0,
        })
    return params


def _engine(tier: str):
    with _LOCK:
        eng = _ENGINES.get(tier)
        if eng is None:
            from rapidocr import RapidOCR  # lazy: heavy (onnxruntime + models)

            eng = RapidOCR(params=_tier_params(tier))
            _ENGINES[tier] = eng
        return eng


def _prepared_input(src: Path, tier: str):
    """Return the engine input for `src` as an ndarray rapidocr accepts.

    The image is opened upright (EXIF) in an 8-bit mode (palette, 16-bit and
    CMYK files would otherwise reach the model as raw indices / clipped white).
    Transparent images go in as RGBA so rapidocr composites them onto whichever
    of black/white contrasts with the text (a plain white flatten would erase
    white-on-transparent text); everything else goes in as BGR. Max also
    Lanczos-upscales small images ~2x: at native size the detector misses faint
    or tiny lines and the recognizer fumbles spacing.
    """
    import numpy as np
    from PIL import Image

    im = open_image(src)
    im = im.convert("RGBA") if has_alpha(im) else im.convert("RGB")
    side = max(im.size)
    if tier == "Max" and side < _MAX_PRE_MIN:
        f = min(2.0, _MAX_PRE_CAP / side)
        im = im.resize((max(1, round(im.width * f)),
                        max(1, round(im.height * f))), Image.LANCZOS)
    arr = np.asarray(im)
    return arr if im.mode == "RGBA" else arr[:, :, ::-1].copy()  # RGB -> BGR


def extract_text(src, model: str = DEFAULT_OCR_TIER) -> dict:
    """OCR every text line out of an image; return a GUI-agnostic result dict.

    `model` is an `OCR_MODELS` tier ("Fast" = the bundled models, "Max" = see
    `OCR_MODELS`). Returns ``{"text": str, "lines": [(text, confidence)],
    "count": int}`` — `text` is the detected lines joined with newlines in
    reading order. Like the other Vanguard/Marquee models this lives outside
    `convert_file`/`CONVERSIONS` (it produces text, not a converted file).
    """
    if model not in OCR_MODELS:
        raise ConversionError(
            f"Unknown OCR tier '{model}' — use one of: {', '.join(OCR_MODELS)}")
    src = Path(src)
    ext = src.suffix.lower().lstrip(".")
    if ext not in IMAGE_EXTS:
        raise ConversionError(f"Text extraction needs an image; got .{ext or '?'}")
    if not src.is_file():
        raise ConversionError(f"File not found: {src}")

    try:
        result = _engine(model)(_prepared_input(src, model))
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(f"Text extraction failed: {exc}") from exc

    if result is None or not result.txts:
        return {"text": "", "lines": [], "count": 0}

    scores = result.scores or [0.0] * len(result.txts)
    lines = [(txt, float(score)) for txt, score in zip(result.txts, scores)]
    return {
        "text": "\n".join(txt for txt, _ in lines),
        "lines": lines,
        "count": len(lines),
    }
