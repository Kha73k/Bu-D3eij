"""Format model, shared helpers, and the ConversionError type for Bu D3eij.

Pure, GUI-free logic — importable and testable without launching the app.
"""
from __future__ import annotations

from pathlib import Path


# --------------------------------------------------------------------------- #
# Format model
# --------------------------------------------------------------------------- #
IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "bmp", "gif", "tiff", "tif"}
DOC_EXTS = {"pdf", "docx", "txt", "md"}
PRESENTATION_EXTS = {"pptx"}
AV_EXTS = {"mp4", "mp3", "wav"}

# input extension -> list of compatible target extensions
CONVERSIONS: dict[str, list[str]] = {
    "pdf": ["docx", "txt", "md"],
    "docx": ["pdf", "txt", "md"],
    "txt": ["pdf", "docx", "md"],
    "pptx": ["pdf", "txt", "md"],
    "jpg": ["png", "webp", "bmp", "gif", "tiff"],
    "jpeg": ["png", "webp", "bmp", "gif", "tiff"],
    "png": ["jpg", "webp", "bmp", "gif", "tiff"],
    "webp": ["png", "jpg", "bmp", "gif", "tiff"],
    "bmp": ["png", "jpg", "webp", "gif", "tiff"],
    "gif": ["png", "jpg", "webp", "bmp", "tiff"],
    "tiff": ["png", "jpg", "webp", "bmp", "gif"],
    "tif": ["png", "jpg", "webp", "bmp", "gif", "tiff"],  # alias of tiff
    "mp4": ["mp3", "wav"],
    "mp3": ["wav"],
    "wav": ["mp3"],
}

# extension -> Pillow format name
PILLOW_FORMAT = {
    "jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP",
    "bmp": "BMP", "gif": "GIF", "tiff": "TIFF", "tif": "TIFF",
}


class ConversionError(Exception):
    """Raised when a conversion cannot be completed."""


class Cancelled(ConversionError):
    """Raised (usually from a progress callback) to abort a running job.

    Callers treat it as a silent stop, not an error. Code with a fallback path
    (e.g. the upscaler's Lanczos fallback) must re-raise it, never swallow it.
    """


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def detect_format(path) -> str:
    """Return the lower-case extension (without dot) of a path."""
    return Path(path).suffix.lower().lstrip(".")


def compatible_targets(src_ext: str) -> list[str]:
    """Return the list of formats `src_ext` can be converted to."""
    return CONVERSIONS.get(src_ext.lower().lstrip("."), [])


def unique_path(path: Path) -> Path:
    """Return a non-existing path by appending ' (n)' before the suffix."""
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    n = 1
    while True:
        candidate = parent / f"{stem} ({n}){suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def open_image(src):
    """Open a still image upright and in an 8-bit mode every tool can handle.

    - Applies the EXIF Orientation tag (phone photos store sideways pixels).
    - CMYK -> RGB; 16/32-bit integer and float greyscale (I;16, I, F) -> 8-bit L,
      scaled instead of clipped (a bare convert() turns them almost white).
    - Keeps transparency (RGBA/LA/PA/P+transparency) — use `flatten()` when the
      consumer needs plain RGB.
    Animated sources: only the current frame comes back; callers that keep
    animation must not route through this.
    """
    from PIL import Image, ImageOps

    img = Image.open(src)
    img = ImageOps.exif_transpose(img)
    if img.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        import numpy as np

        a = np.asarray(img, dtype=np.float32)
        peak = float(a.max()) if a.size else 0.0
        if img.mode.startswith("I;16") or peak > 255:
            scale = 65535.0
        elif img.mode == "F" and peak <= 1.0:
            scale = 1.0
        else:
            scale = 255.0
        img = Image.fromarray(np.clip(a * (255.0 / scale) + 0.5, 0, 255).astype(np.uint8), "L")
    elif img.mode == "CMYK":
        img = img.convert("RGB")
    return img


def has_alpha(img) -> bool:
    """True when the image carries transparency in any form."""
    return img.mode in ("RGBA", "LA", "PA", "RGBa", "La") or (
        img.mode == "P" and "transparency" in img.info)


def contrast_bg(img) -> tuple[int, int, int]:
    """Background for `flatten` that keeps the visible content readable.

    White, unless the opaque pixels are mostly light (e.g. white text on a
    transparent PNG), in which case black — a white flatten would erase them.
    For analysis tools; conversions keep the conventional white.
    """
    if not has_alpha(img):
        return (255, 255, 255)
    import numpy as np

    rgba = np.asarray(img.convert("RGBA"), dtype=np.float32)
    alpha = rgba[..., 3]
    if not alpha.any():
        return (255, 255, 255)
    lum = rgba[..., :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    return (0, 0, 0) if (lum * alpha).sum() / alpha.sum() > 140 else (255, 255, 255)


def flatten(img, bg=(255, 255, 255)):
    """RGB copy with any transparency composited onto `bg` (white by default).

    A bare convert("RGB") drops alpha and exposes whatever colour the
    transparent pixels happen to store — usually black.
    """
    from PIL import Image

    if has_alpha(img):
        rgba = img.convert("RGBA")
        base = Image.new("RGBA", rgba.size, tuple(bg) + (255,))
        return Image.alpha_composite(base, rgba).convert("RGB")
    return img.convert("RGB")


def human_size(num: float) -> str:
    """Human-readable file size, e.g. '1.4 MB'."""
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024 or unit == "GB":
            return f"{int(num)} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} GB"


def category_of(ext: str) -> str:
    """Human label for a file extension's category."""
    ext = ext.lower().lstrip(".")
    if ext in IMAGE_EXTS:
        return "Image"
    if ext in PRESENTATION_EXTS:
        return "Presentation"
    if ext in DOC_EXTS:
        return "Document"
    if ext in AV_EXTS:
        return "Audio / Video"
    return "File"
