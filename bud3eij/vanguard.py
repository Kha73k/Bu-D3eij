"""AI text detection (Vanguard) for Bu D3eij — the first tool of the Vanguard section.

Estimates how likely a piece of text is AI-generated using a local DeBERTa-v3-large
detector (`desklib/ai-text-detector-v1.01`, the #1 open model on the RAID robustness
benchmark) exported to ONNX and run on the already-bundled `onnxruntime` — *no PyTorch*.
The model + its fast tokenizer download once to `~/.bud3eij/models/vanguard/` and cache,
like the rembg/upscaler models. Tokenisation uses the light `tokenizers` library.

The document is split into sentence-group chunks, each scored independently (so passages
can be highlighted and so long documents stream through in bounded batches); the overall
score is a length-weighted mean. Returns a plain dict — GUI-agnostic — with a `progress`
callback mirroring `upscale_image`.

IMPORTANT: detection is probabilistic, NOT proof. False positives happen (especially on
non-native-English or heavily-edited human text) and accuracy drops on paraphrased / newer
text. Callers must present results as an estimate, never an accusation.
"""
from __future__ import annotations

import math
import re
import sys
import threading
from pathlib import Path

from .converters import _docx_text, _pdf_text, _read_text
from .formats import Cancelled, ConversionError
from .hardware import explain, require

# The detector files live next to the other models, in their own subfolder.
_MODEL_DIR = Path.home() / ".bud3eij" / "models" / "vanguard"
_DEV_DIR = Path(__file__).resolve().parent.parent / "vanguard_model"  # dev: local export

# The ONNX model + its fast tokenizer. The model is large (fp32, ~1.7 GB — fp16 won't
# load in onnxruntime for this graph and int8 hurts accuracy), so it is NOT bundled in
# the exe (keeps it lean). It is a derivative of desklib's MIT-licensed detector,
# re-exported by this project (`tools/export_vanguard_model.py`) and self-hosted on the
# Hugging Face Hub for on-demand download. `_ensure_file` resolves, in order: a frozen-exe
# bundle -> a dev export dir -> the local cache -> a SHA-256 + exact-size-verified download
# from `_BASE_URL` (mirroring fontid/upscale).
VANGUARD_FILES = {"onnx": "model.onnx", "tokenizer": "tokenizer.json"}
# Self-hosted model repo. MUST match the Hugging Face repo the two files are uploaded to.
_BASE_URL = "https://huggingface.co/Kha73k/bud3eij-vanguard-detector/resolve/main/"
# kind -> (filename, sha256, exact byte size). Exact size: a truncated download must not
# pass the cache/integrity check (cf. the fontid truncated-download bug).
VANGUARD_FILE_META: dict[str, tuple[str, str, int]] = {
    "onnx": (
        "model.onnx",
        "27175d56c33191f603e1e578c1b0717f96133689dd7a59491c2a657c1ca0c865",
        1_737_826_293,
    ),
    "tokenizer": (
        "tokenizer.json",
        "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
        8_656_624,
    ),
}
DETECTOR_NAME = "desklib DeBERTa-v3-large"
_DOWNLOAD_TIMEOUT = 60   # socket timeout (s) per read
_DOWNLOAD_RETRIES = 6    # resume attempts (HTTP Range) on a slow/stalled connection

_MAX_TOKENS = 768       # the detector's training context length
_MIN_WORDS = 40         # below this, results are unreliable -> caveat
_SENTS_PER_CHUNK = 3    # group ~3 sentences per scored chunk
_MAX_CHUNKS = 200       # cap chunks on huge docs (merge more sentences instead)
_BATCH = 8              # chunks per onnxruntime run

# Score (0-100) -> confidence tier. Ordered low→high; first match wins by upper bound.
CONFIDENCE_TIERS: list[tuple[int, str]] = [
    (20, "Human"),
    (40, "Likely Human"),
    (60, "Uncertain"),
    (80, "Likely AI"),
    (100, "AI"),
]
# A chunk at/above this P(AI) is flagged for highlighting in the UI.
FLAG_THRESHOLD = 0.60

_SESSION = None       # onnxruntime InferenceSession (loaded once)
_TOKENIZER = None     # tokenizers.Tokenizer (loaded once)
_INPUT_NAMES: set[str] = set()
# One lazy init/download at a time: a second Detect (e.g. after Reset) waits
# instead of writing the same .part file or building a second ~2 GB session.
_LOCK = threading.Lock()


def unload_models() -> None:
    """Drop the cached detector session/tokenizer (~2 GB RAM) for reclamation."""
    global _SESSION, _TOKENIZER, _INPUT_NAMES
    _SESSION = None
    _TOKENIZER = None
    _INPUT_NAMES = set()


def tier_for(score: int) -> str:
    """Map a 0-100 score to a CONFIDENCE_TIERS label."""
    for upper, label in CONFIDENCE_TIERS:
        if score < upper or upper == 100:
            return label
    return CONFIDENCE_TIERS[-1][1]


# --------------------------------------------------------------------------- #
# Text extraction (reuses the same engines as converters.py)
# --------------------------------------------------------------------------- #
def extract_document_text(path) -> str:
    """Return the plain text of a .txt / .docx / .pdf file.

    Uses the converters' own readers, so a file yields the same text here as in
    a TXT conversion (DOCX tables included in document order; PDFs via PyMuPDF).
    """
    path = Path(path)
    ext = path.suffix.lower().lstrip(".")
    if ext == "txt":
        return _read_text(path)
    if ext == "docx":
        return _docx_text(path)
    if ext == "pdf":
        return _pdf_text(path)
    raise ConversionError(f"AI text detection needs a .txt/.docx/.pdf; got .{ext or '?'}")


# --------------------------------------------------------------------------- #
# Model + tokenizer (download once, cache)
# --------------------------------------------------------------------------- #
def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download_resumable(url: str, tmp: Path, total: int, on_download=None) -> None:
    """Download `url` to `tmp`, resuming with an HTTP Range request after a stall.

    The detector is ~1.7 GB, so a single slow/dropped read shouldn't throw away the
    whole transfer. Retries up to `_DOWNLOAD_RETRIES` times, each resuming from the
    bytes already in `tmp`; raises if it still can't finish (the `.part` is left in
    place so a later call continues from where it stopped). `on_download(done,
    total)` (bytes) is called after every block, from the calling thread.
    """
    import time
    import urllib.request

    last = None
    for attempt in range(1, _DOWNLOAD_RETRIES + 1):
        have = tmp.stat().st_size if tmp.exists() else 0
        if have >= total:
            return
        req = urllib.request.Request(url)
        if have:
            req.add_header("Range", f"bytes={have}-")
        try:
            with urllib.request.urlopen(req, timeout=_DOWNLOAD_TIMEOUT) as resp:  # noqa: S310
                append = have > 0 and getattr(resp, "status", 200) == 206
                done = have if append else 0
                with open(tmp, "ab" if append else "wb") as fh:
                    for block in iter(lambda: resp.read(1 << 20), b""):
                        fh.write(block)
                        done += len(block)
                        if on_download:
                            on_download(done, total)
            if tmp.stat().st_size >= total:
                return
            last = "connection closed before the file finished"
        except Cancelled:  # raised by on_download: stop, keep the .part for later
            raise
        except Exception as exc:  # noqa: BLE001 - any network error -> resume + retry
            last = exc
        time.sleep(min(2 * attempt, 10))
    raise ConversionError(f"download stalled after {_DOWNLOAD_RETRIES} attempts ({last})")


def _local_file(kind: str) -> Path | None:
    """The detector file if already on disk: frozen-exe bundle, dev export, or cache."""
    filename, _, exact_size = VANGUARD_FILE_META[kind]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        bundled = Path(base) / "bud3eij" / "models" / "vanguard" / filename
        if bundled.exists():
            return bundled
    if (_DEV_DIR / filename).exists():
        return _DEV_DIR / filename
    dest = _MODEL_DIR / filename
    if dest.exists() and dest.stat().st_size == exact_size:
        return dest
    return None


def model_is_cached() -> bool:
    """True when no first-run download is needed (both detector files on disk)."""
    return all(_local_file(kind) for kind in VANGUARD_FILE_META)


def _ensure_file(kind: str, on_download=None) -> Path:
    """Locate a detector file (`_local_file`), else download it.

    On first use the file is downloaded from `_BASE_URL` (SHA-256 + exact-size verified)
    and cached in `_MODEL_DIR`, mirroring fontid/upscale. The 1.7 GB model is not bundled.
    """
    local = _local_file(kind)
    if local:
        return local
    filename, sha256, exact_size = VANGUARD_FILE_META[kind]
    dest = _MODEL_DIR / filename
    _MODEL_DIR.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        _download_resumable(_BASE_URL + filename, tmp, exact_size, on_download)
    except Cancelled:
        raise
    except Exception as exc:  # noqa: BLE001 - keep the .part so a re-run resumes
        raise ConversionError(
            f"Could not download the AI Text Detector model '{filename}': {exc}. "
            f"Re-run to resume the download, or place it manually in {_MODEL_DIR}.") from exc
    if tmp.stat().st_size != exact_size or _sha256(tmp) != sha256:
        tmp.unlink(missing_ok=True)  # corrupt -> start fresh next time
        raise ConversionError(
            "Downloaded detector file failed its integrity check (size/hash mismatch).")
    tmp.replace(dest)
    return dest


def _session(on_download=None):
    global _SESSION, _INPUT_NAMES
    with _LOCK:
        if _SESSION is None:
            import onnxruntime as ort  # lazy: heavy

            require("vanguard", cached=model_is_cached())  # RAM + disk for 1.7 GB
            path = _ensure_file("onnx", on_download)
            session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
            _INPUT_NAMES = {i.name for i in session.get_inputs()}
            _SESSION = session
        return _SESSION


def _tokenizer(on_download=None):
    global _TOKENIZER
    with _LOCK:
        if _TOKENIZER is None:
            from tokenizers import Tokenizer  # lazy

            tok = Tokenizer.from_file(str(_ensure_file("tokenizer", on_download)))
            tok.enable_truncation(max_length=_MAX_TOKENS)
            pad_id = tok.token_to_id("[PAD]")
            tok.enable_padding(pad_id=pad_id if pad_id is not None else 0, pad_token="[PAD]")
            _TOKENIZER = tok
        return _TOKENIZER


def _score_chunks(chunks: list[str], progress=None,
                  on_download=None) -> tuple[list[float], list[int]]:
    """Return (P(AI) in [0,1], scored-token count) for each chunk, in batches.

    The token counts reflect truncation at _MAX_TOKENS, so callers can weight the
    overall score by what was actually *scored* (a merged mega-chunk on a huge doc
    is truncated; weighting it by its full character length would skew the mean).
    """
    import numpy as np

    session = _session(on_download)
    tok = _tokenizer(on_download)
    probs: list[float] = []
    tokens: list[int] = []
    total = max(1, len(chunks))
    for start in range(0, len(chunks), _BATCH):
        batch = chunks[start:start + _BATCH]
        encs = tok.encode_batch(batch)
        ids = np.array([e.ids for e in encs], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids)}
        feed = {k: v for k, v in feed.items() if k in _INPUT_NAMES}
        logits = session.run(None, feed)[0].reshape(-1)
        probs.extend((1.0 / (1.0 + np.exp(-logits))).tolist())
        tokens.extend(int(m.sum()) for m in mask)
        if progress:
            progress(min(1.0, (start + len(batch)) / total))
    return probs, tokens


# --------------------------------------------------------------------------- #
# Chunking + entry point
# --------------------------------------------------------------------------- #
_SENT_RE = re.compile(r".+?(?:[.!?]+(?=\s|$)|\n+|$)", re.DOTALL)


def _sentence_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) char spans of sentence-ish units, in order, covering the text."""
    spans = [(m.start(), m.end()) for m in _SENT_RE.finditer(text) if m.group().strip()]
    return spans or ([(0, len(text))] if text else [])


def _chunk_spans(text: str) -> list[tuple[int, int]]:
    """Group sentences into chunks of (start,end) char offsets, capped at _MAX_CHUNKS."""
    sents = _sentence_spans(text)
    if not sents:
        return []
    per = max(_SENTS_PER_CHUNK, math.ceil(len(sents) / _MAX_CHUNKS))
    chunks = []
    for i in range(0, len(sents), per):
        group = sents[i:i + per]
        chunks.append((group[0][0], group[-1][1]))
    return chunks


def detect_ai_text(source, is_file: bool = False, progress=None, on_download=None) -> dict:
    """Estimate AI-generated probability of `source` (text str, or a file if `is_file`).

    Returns a dict: `score` (0-100 int), `tier` (str), `spans` (list of
    {text, start, end, p_ai} per scored chunk, offsets into the analysed text),
    `text` (the analysed text), `too_short` (bool), `model` (str), `word_count` (int).

    `progress(frac)` (optional) is called with a float in [0,1] as chunks are scored
    (GUI-agnostic — marshal back to the UI thread yourself). `on_download(done, total)`
    (bytes, optional) reports the first-run model download from the same thread — see
    `model_is_cached()`. Failures raise `ConversionError`. Detection is an estimate,
    not proof — present it as such.
    """
    text = extract_document_text(source) if is_file else str(source)
    text = (text or "").strip()
    if not text:
        raise ConversionError("There's no text to analyse.")

    word_count = len(text.split())
    spans = _chunk_spans(text)
    chunk_texts = [text[s:e] for s, e in spans]

    try:
        probs, tokens = _score_chunks(chunk_texts, progress=progress,
                                      on_download=on_download)
    except ConversionError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ConversionError(f"AI text detection failed: {explain(exc)}") from exc

    # Weight by the tokens actually scored (truncation-aware), so a merged
    # mega-chunk on a huge document can't dominate the mean with unscored text.
    weights = [max(1, t) for t in tokens]
    overall = sum(p * w for p, w in zip(probs, weights)) / max(1, sum(weights))
    score = int(round(overall * 100))

    span_objs = [
        {"text": t, "start": s, "end": e, "p_ai": round(p, 4)}
        for (s, e), t, p in zip(spans, chunk_texts, probs)
    ]
    return {
        "score": score,
        "tier": tier_for(score),
        "spans": span_objs,
        "text": text,
        "too_short": word_count < _MIN_WORDS,
        "model": DETECTOR_NAME,
        "word_count": word_count,
    }
