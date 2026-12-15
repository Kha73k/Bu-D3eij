"""Headless verification of the converters / tools (added in the v3.1 fix pass).

Run with the venv python: .\\.venv\\Scripts\\python tests\\test_headless.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:  # check details can hold Arabic/CJK; keep prints safe on a cp1252 pipe
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

import shutil

# Prefer ffmpeg already on PATH; otherwise fall back to the default winget
# (Gyan.FFmpeg) install location under the current user's profile — no
# hard-coded user name, and version-agnostic via glob.
if not shutil.which("ffmpeg"):
    _packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    for _bin in sorted(_packages.glob("Gyan.FFmpeg_*/ffmpeg-*-full_build/bin")):
        if _bin.is_dir():
            os.environ["PATH"] = str(_bin) + os.pathsep + os.environ["PATH"]
            break

import app  # noqa: E402
from bud3eij.formats import CONVERSIONS, IMAGE_EXTS, PILLOW_FORMAT  # noqa: E402
from bud3eij.formats import ConversionError  # noqa: E402

PASS, FAIL = 0, 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  OK   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}  {detail}")


tmp = Path(tempfile.mkdtemp(prefix="bud3eij_verify_"))
print(f"work dir: {tmp}")

# ---- 1. format model: tif alias -------------------------------------------
print("\n[1] .tif alias")
check("tif in IMAGE_EXTS", "tif" in IMAGE_EXTS)
check("tif in CONVERSIONS", "tif" in CONVERSIONS)
check("tif in PILLOW_FORMAT", PILLOW_FORMAT.get("tif") == "TIFF")

# ---- 2. image conversions ---------------------------------------------------
print("\n[2] image conversions")
from PIL import Image  # noqa: E402

src_png = tmp / "photo.png"
Image.new("RGB", (120, 90), (200, 30, 30)).save(src_png)
out = app.convert_file(src_png, "jpg")
check("png->jpg", out.exists() and out.suffix == ".jpg")

src_tif = tmp / "scan.tif"
Image.new("RGB", (60, 60), (10, 120, 10)).save(src_tif, "TIFF")
out = app.convert_file(src_tif, "png")
check("tif->png", out.exists())

# animated gif -> webp keeps frames (frames must differ or Pillow dedupes them)
src_gif = tmp / "anim.gif"
frames = [Image.new("RGB", (40, 40), c) for c in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
frames[0].save(src_gif, save_all=True, append_images=frames[1:], duration=100)
out = app.convert_file(src_gif, "webp")
with Image.open(out) as im:
    n = getattr(im, "n_frames", 1)
check("animated gif->webp keeps frames", n == 3, f"n_frames={n}")
# animated gif -> jpg still flattens cleanly
out = app.convert_file(src_gif, "jpg")
check("animated gif->jpg flattens", out.exists())

# ---- 3. txt -> pdf ----------------------------------------------------------
print("\n[3] txt->pdf")
src_txt = tmp / "note.txt"
src_txt.write_text("hello world\n\nsecond paragraph", encoding="utf-8")
out = app.convert_file(src_txt, "pdf")
check("txt->pdf valid header", out.read_bytes()[:4] == b"%PDF")

# ---- 4. ffmpeg error truncation --------------------------------------------
print("\n[4] ffmpeg error truncation")
bogus = tmp / "fake.mp4"
bogus.write_text("this is not a video", encoding="utf-8")
try:
    app.convert_file(bogus, "mp3")
    check("bogus mp4 raises", False)
except ConversionError as exc:
    msg = str(exc)
    check("bogus mp4 raises ConversionError", True)
    check("error message short", len(msg) <= 420, f"len={len(msg)}")
    check("error is single-paragraph", "\n" not in msg, repr(msg[:80]))

# ---- 5. upscaler: fits, dims, threshold, overwrite --------------------------
print("\n[5] upscaler")
from bud3eij.upscale import upscale_image  # noqa: E402

small = tmp / "small.png"
Image.new("RGB", (160, 120), (40, 40, 200)).save(small)  # 4:3
out_pad = upscale_image(small, tmp / "up_pad.png", "1080p", "Fast", fit="letterbox")
with Image.open(out_pad) as im:
    check("pad output exactly 1920x1080", im.size == (1920, 1080), str(im.size))
    px = im.load()
    check("pad has black bars", px[5, 540] == (0, 0, 0), str(px[5, 540]))
out_crop = upscale_image(small, tmp / "up_crop.png", "1080p", "Fast", fit="crop")
with Image.open(out_crop) as im:
    check("crop output exactly 1920x1080", im.size == (1920, 1080), str(im.size))
    px = im.load()
    check("crop has no black bars", px[5, 540] != (0, 0, 0), str(px[5, 540]))

# overwrite=True replaces the chosen path; default still de-duplicates
target_path = tmp / "up_fixed.png"
out1 = upscale_image(small, target_path, "1080p", "Fast")
out2 = upscale_image(small, target_path, "1080p", "Fast", overwrite=True)
out3 = upscale_image(small, target_path, "1080p", "Fast")  # no overwrite
check("overwrite=True keeps the chosen path", out2 == target_path, str(out2))
check("default still de-duplicates", out3 != target_path, str(out3))

# near-target input skips SR (fast path) but still hits exact dims
near = tmp / "near.png"
Image.new("RGB", (1700, 1000), (90, 90, 90)).save(near)
t0 = time.time()
out_near = upscale_image(near, tmp / "near_up.png", "1080p", "Fast")
dt = time.time() - t0
with Image.open(out_near) as im:
    check("near-target output exact", im.size == (1920, 1080), str(im.size))
check("near-target skipped SR (fast)", dt < 5, f"{dt:.1f}s")

# ---- 6. background remover overwrite ----------------------------------------
print("\n[6] background remover (Flash/u2netp)")
from bud3eij.background import remove_background  # noqa: E402

subject = Image.new("RGB", (96, 96), (255, 255, 255))
for x in range(28, 68):
    for y in range(28, 68):
        subject.putpixel((x, y), (180, 20, 20))
bg_src = tmp / "subject.png"
subject.save(bg_src)
bg_out = tmp / "subject_cut.png"
r1 = remove_background(bg_src, bg_out, "u2netp", overwrite=True)
r2 = remove_background(bg_src, bg_out, "u2netp", overwrite=True)
check("bg overwrite keeps chosen path", r1 == bg_out and r2 == bg_out, f"{r1} {r2}")
with Image.open(bg_out) as im:
    check("bg output is RGBA", im.mode == "RGBA", im.mode)
r3 = remove_background(bg_src, bg_out, "u2netp")  # no overwrite -> ' (1)'
check("bg default de-duplicates", r3 != bg_out, str(r3))

# v4.1 Omega: BiRefNet_HR on torch/CUDA (first ever run downloads ~444 MB)
print("\n[6b] background remover Omega (BiRefNet_HR)")
hr_out = remove_background(bg_src, tmp / "subject_hr.png", "birefnet-hr",
                           overwrite=True)
with Image.open(hr_out) as im:
    check("birefnet-hr output is RGBA", im.mode == "RGBA", im.mode)
    import numpy as np
    alpha = np.asarray(im)[:, :, 3]
    check("birefnet-hr subject opaque", alpha[48, 48] > 200, str(alpha[48, 48]))
    check("birefnet-hr corner transparent", alpha[3, 3] < 60, str(alpha[3, 3]))

# ---- 7. vanguard: token-weighted scoring ------------------------------------
print("\n[7] vanguard detect (loads the 1.7 GB model — slow first run)")
from bud3eij.vanguard import detect_ai_text  # noqa: E402

sample = ("The rapid advancement of artificial intelligence has transformed "
          "numerous industries. " * 6 + "I dunno, my cat just knocked my coffee "
          "over again this morning, classic Tuesday honestly. " * 4)
res = detect_ai_text(sample)
check("score is int 0-100", isinstance(res["score"], int) and 0 <= res["score"] <= 100,
      str(res["score"]))
check("tier present", bool(res["tier"]))
check("spans present", len(res["spans"]) > 0)
print(f"       -> {res['score']}% · {res['tier']} · {len(res['spans'])} spans")

# ---- 7b. vanguard: text extraction (OCR) ------------------------------------
print("\n[7b] text extraction (RapidOCR)")
from bud3eij.ocr import extract_text  # noqa: E402
from PIL import ImageDraw, ImageFont  # noqa: E402

inter = Path(__file__).resolve().parent.parent / "assets/fonts/Inter-SemiBold.ttf"
ocr_img = Image.new("RGB", (640, 200), "white")
d = ImageDraw.Draw(ocr_img)
ttf = ImageFont.truetype(str(inter), 40)
d.text((30, 40), "Hello Bu D3eij", fill="black", font=ttf)
d.text((30, 110), "OCR test 12345", fill="black", font=ttf)
ocr_src = tmp / "ocr_sample.png"
ocr_img.save(ocr_src)
ocr_res = extract_text(ocr_src)
check("ocr finds both lines", ocr_res["count"] == 2, str(ocr_res["lines"]))
check("ocr text content", "Hello" in ocr_res["text"] and "12345" in ocr_res["text"],
      repr(ocr_res["text"]))
check("ocr confidences sane",
      all(0 < c <= 1 for _, c in ocr_res["lines"]), str(ocr_res["lines"]))
# Max tier: English rec + tuned det + pre-upscale -> proper word spacing
max_res = extract_text(ocr_src, model="Max")
check("ocr Max finds both lines", max_res["count"] == 2, str(max_res["lines"]))
check("ocr Max keeps spaces", "OCR test 12345" in max_res["text"],
      repr(max_res["text"]))
try:
    extract_text(ocr_src, model="Ultra")
    check("ocr rejects bad tier", False)
except ConversionError:
    check("ocr rejects bad tier", True)
try:
    extract_text(tmp / "note.txt")
    check("ocr rejects non-image", False)
except ConversionError:
    check("ocr rejects non-image", True)

# ---- 7c. vanguard: font identification ---------------------------------------
print("\n[7c] font identification (downloads the ~64 MB model on first ever run)")
from bud3eij.fontid import identify_font  # noqa: E402

font_res = identify_font(ocr_src, top_k=5)
probs = [m["prob"] for m in font_res["matches"]]
check("font returns 5 matches", len(font_res["matches"]) == 5, str(len(probs)))
check("font probs descending 0-1",
      probs == sorted(probs, reverse=True) and all(0 < p <= 1 for p in probs),
      str(probs))
check("font names non-empty", all(m["name"] for m in font_res["matches"]))
print("       -> " + ", ".join(f"{m['name']} {m['prob']:.0%}"
                               for m in font_res["matches"][:3]))
try:
    identify_font(tmp / "note.txt")
    check("font rejects non-image", False)
except ConversionError:
    check("font rejects non-image", True)

# ---- 7d. sonara: stem splitting (Demucs htdemucs_ft) -------------------------
print("\n[7d] sonara stem splitter (first ever run downloads ~320 MB)")
import math  # noqa: E402
import struct  # noqa: E402
import wave as wave_mod  # noqa: E402

from bud3eij.sonara import STEMS, save_stem, split_stems  # noqa: E402
from bud3eij.stemplayer import StemPlayer  # noqa: E402

sn_src = tmp / "clip.wav"
sr = 44100
frames = []
for i in range(sr * 3):
    t = i / sr
    s = 0.4 * math.sin(2 * math.pi * 82 * t) + 0.3 * math.sin(2 * math.pi * 440 * t)
    v = int(max(-1.0, min(1.0, s)) * 32767)
    frames.append(struct.pack("<hh", v, v))
with wave_mod.open(str(sn_src), "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(b"".join(frames))

sn_fracs = []
sn_res = split_stems(sn_src, progress=sn_fracs.append)
check("sonara returns the 4 stems", set(sn_res["stems"]) == set(STEMS),
      str(set(sn_res["stems"])))
check("sonara stem shapes equal",
      len({a.shape for a in sn_res["stems"].values()}) == 1)
check("sonara samplerate 44100", sn_res["samplerate"] == 44100)
check("sonara duration ~3s", abs(sn_res["duration"] - 3.0) < 0.5,
      str(sn_res["duration"]))
check("sonara progress monotonic to 1.0",
      sn_fracs and sn_fracs == sorted(sn_fracs) and sn_fracs[-1] >= 0.99,
      f"n={len(sn_fracs)}")
sn_out = save_stem(sn_res["stems"]["vocals"], sn_res["samplerate"], tmp / "stem.wav")
sn_out2 = save_stem(sn_res["stems"]["vocals"], sn_res["samplerate"], tmp / "stem.wav")
with wave_mod.open(str(sn_out), "rb") as w:
    check("stem wav valid", w.getnchannels() == 2 and w.getframerate() == 44100)
check("stem save de-duplicates", sn_out2 != sn_out, str(sn_out2))
try:
    split_stems(tmp / "note.txt")
    check("sonara rejects non-audio", False)
except ConversionError:
    check("sonara rejects non-audio", True)

# ---- 7e. stem player mixing math (no audio device needed) --------------------
print("\n[7e] stem player mixing math")
import numpy as np  # noqa: E402

tone = {s: np.full((1000, 2), 0.2, dtype=np.float32) for s in STEMS}
sp = StemPlayer(tone, 44100)
sp.set_mute("drums", True)
check("mute zeroes the stem", sp._gains()["drums"] == 0.0)
sp.set_solo("vocals", True)
g = sp._gains()
check("solo isolates", g["vocals"] == 1.0 and g["bass"] == 0.0 and g["other"] == 0.0)
blk = sp._mix_block(0, 64)
check("solo mix == vocals only", np.allclose(blk, tone["vocals"][:64]))
sp.set_solo("vocals", False)
sp.set_mute("drums", False)
sp.set_volume("bass", 0.5)
check("volume scales", sp._gains()["bass"] == 0.5)
loud = StemPlayer({s: np.full((100, 2), 0.9, dtype=np.float32) for s in STEMS}, 44100)
check("mix clips to [-1,1]", float(np.abs(loud._mix_block(0, 32)).max()) <= 1.0)
tail = sp._mix_block(990, 64)
check("end-of-audio zero pad", tail.shape == (64, 2) and np.allclose(tail[10:], 0.0))

# ---- 7f. nexus: converter (units / currency / timezone) + QR -----------------
print("\n[7f] nexus utilities")
from bud3eij import nexus  # noqa: E402

# units incl. temperature offsets
check("units 100C->212F", abs(nexus.convert_units(100, "degC", "degF") - 212.0) < 1e-6)
check("units 0C->273.15K", abs(nexus.convert_units(0, "degC", "kelvin") - 273.15) < 1e-9)
check("units 1mi->1.609344km",
      abs(nexus.convert_units(1, "mile", "kilometer") - 1.609344) < 1e-6)
check("units 1GiB->1024MiB", nexus.convert_units(1, "gibibyte", "mebibyte") == 1024)
try:
    nexus.convert_units(1, "meter", "gram")
    check("units rejects mismatched dimensions", False)
except ConversionError:
    check("units rejects mismatched dimensions", True)

# currency math against a stubbed base-EUR table (+ inverse round-trip)
stub = {"EUR": 1.0, "USD": 1.25, "GBP": 0.8}
check("currency 100 USD->EUR", abs(nexus.convert_currency(100, "USD", "EUR", stub) - 80.0) < 1e-9)
check("currency 100 USD->GBP", abs(nexus.convert_currency(100, "USD", "GBP", stub) - 64.0) < 1e-9)
rt = nexus.convert_currency(nexus.convert_currency(100, "USD", "GBP", stub), "GBP", "USD", stub)
check("currency inverse round-trips", abs(rt - 100.0) < 1e-9)
try:
    nexus.convert_currency(1, "USD", "XYZ", stub)
    check("currency rejects unknown code", False)
except ConversionError:
    check("currency rejects unknown code", True)
# rates load offline from the bundled seed snapshot
rates = nexus.load_rates()
check("rates load offline (seed/cache)",
      rates["rates"].get("EUR") == 1.0 and len(rates["rates"]) > 10, rates.get("source"))
# USD-pegged Gulf currencies the ECB feed omits are added + correctly derived
check("BHD available (USD-pegged)", "BHD" in rates["rates"])
check("100 USD -> BHD ~ 37.6 (peg)",
      abs(nexus.convert_currency(100, "USD", "BHD", rates["rates"]) - 37.6) < 0.01)
check("100 BHD -> USD ~ 265.96 (peg)",
      abs(nexus.convert_currency(100, "BHD", "USD", rates["rates"]) - 265.957) < 0.01)
check("currency_label shows full name",
      nexus.currency_label("BHD") == "BHD (Bahraini Dinar)", nexus.currency_label("BHD"))

# timezone: known offset + a day rollover
out = nexus.convert_timezone(nexus.parse_datetime("2024-01-01 12:00"),
                             "America/New_York", "Asia/Tokyo")
check("tz NY noon -> Tokyo next day 02:00",
      out.strftime("%Y-%m-%d %H:%M") == "2024-01-02 02:00", out.strftime("%Y-%m-%d %H:%M"))
check("tz offset string", nexus.tz_offset_str(out) == "UTC+09:00", nexus.tz_offset_str(out))
roll = nexus.convert_timezone(nexus.parse_datetime("2024-01-01 23:30"),
                              "America/Los_Angeles", "Europe/London")
check("tz day rollover", roll.day == 2, str(roll))

# QR payloads (Wi-Fi escaping, vCard) + empty-input guard
wifi = nexus.build_qr_payload("Wi-Fi",
                              {"ssid": "Net;1", "password": "p:w", "encryption": "WPA/WPA2"})
check("wifi payload escaped", wifi == r"WIFI:T:WPA;S:Net\;1;P:p\:w;;", repr(wifi))
vc = nexus.build_qr_payload("vCard", {"first": "Ada", "last": "Lovelace", "email": "a@b.c"})
check("vcard payload",
      "BEGIN:VCARD" in vc and "FN:Ada Lovelace" in vc and "EMAIL:a@b.c" in vc, vc)
check("empty payload is blank", nexus.build_qr_payload("Geo", {"lat": "", "lon": ""}) == "")

# make_qr writes a PNG that decodes back to the payload
qr_png = tmp / "qr.png"
nexus.save_qr("https://bud3eij.test/Z9", qr_png, fmt="png", overwrite=True)
check("qr png written", qr_png.exists())
try:
    import cv2  # test-only decode (the app already ships opencv)

    decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.imread(str(qr_png)))
    check("qr decodes back to payload", decoded == "https://bud3eij.test/Z9", repr(decoded))
except ImportError:
    check("qr decode skipped (cv2 unavailable)", True)
# svg export keeps the chosen colors
svg_text = nexus.save_qr("hi", tmp / "qr.svg", fmt="svg", fg="#123456", bg="#ABCDEF",
                         overwrite=True).read_text(encoding="utf-8")
check("qr svg recolored", "#123456" in svg_text and "#ABCDEF" in svg_text)

# ---- 7g. marquee: ASCII art (pure PIL/numpy, no model) -----------------------
print("\n[7g] ASCII art")
from bud3eij.asciiart import image_to_ascii, save_ascii  # noqa: E402

asc_txt = image_to_ascii(ocr_src, width=100)
asc_lines = asc_txt.split("\n")
check("ascii respects width", max(len(line) for line in asc_lines) <= 100,
      str(max(len(line) for line in asc_lines)))
check("ascii has rows", len(asc_lines) > 3, str(len(asc_lines)))
check("ascii invert changes output",
      image_to_ascii(ocr_src, width=100, invert=True) != asc_txt)
asc_out_txt = save_ascii(ocr_src, tmp / "art.txt", width=80)
check("ascii .txt written", asc_out_txt.exists() and asc_out_txt.suffix == ".txt")
asc_out_png = save_ascii(ocr_src, tmp / "art.png", width=80, color=True)
with Image.open(asc_out_png) as im:
    check("ascii .png rendered RGB", im.mode == "RGB" and im.size[0] > 0, str(im.size))
ad1 = save_ascii(ocr_src, tmp / "artdup.txt", width=60)
ad2 = save_ascii(ocr_src, tmp / "artdup.txt", width=60)
ad3 = save_ascii(ocr_src, tmp / "artdup.txt", width=60, overwrite=True)
check("ascii default de-duplicates", ad2 != ad1, str(ad2))
check("ascii overwrite keeps chosen path", ad3 == ad1, str(ad3))
try:
    image_to_ascii(tmp / "note.txt")
    check("ascii rejects non-image", False)
except ConversionError:
    check("ascii rejects non-image", True)

# ---- 7h. marquee: image -> prompt (Qwen2-VL-2B — loads ~4.4 GB, slow) --------
print("\n[7h] image -> prompt (Qwen2-VL-2B; first ever run downloads ~4.4 GB)")
from bud3eij.imageprompt import PROMPT_MODES, image_to_prompt  # noqa: E402

check("PROMPT_MODES has Concise + Detailed",
      set(PROMPT_MODES) >= {"Concise", "Detailed"}, str(set(PROMPT_MODES)))
ip_text = image_to_prompt(src_png, mode="Detailed")
check("image_to_prompt returns text",
      isinstance(ip_text, str) and len(ip_text) > 10, repr(ip_text[:60]))
check("image_to_prompt concise mode returns text",
      isinstance(image_to_prompt(src_png, mode="Concise"), str))
try:
    image_to_prompt(tmp / "note.txt")
    check("image_to_prompt rejects non-image", False)
except ConversionError:
    check("image_to_prompt rejects non-image", True)

# ---- 8. unload functions -----------------------------------------------------
print("\n[8] unload functions")
from bud3eij import (  # noqa: E402
    background, fontid, imageprompt, ocr, sonara, upscale, vanguard,
)

background.unload_models()
upscale.unload_models()
vanguard.unload_models()
ocr.unload_models()
fontid.unload_models()
sonara.unload_models()
imageprompt.unload_models()
check("unload functions run", True)
check("ocr engines cleared", not ocr._ENGINES)
check("fontid session cleared", fontid._SESSION is None and fontid._CONFIG is None)
check("sonara model cleared", sonara._MODEL is None)
check("imageprompt model cleared", imageprompt._MODEL is None)

# ---- 9. youtube validation paths ---------------------------------------------
print("\n[9] youtube validation (no network)")
from bud3eij.youtube import download_youtube  # noqa: E402

try:
    download_youtube("notaurl", "mp4", tmp)
    check("bad url rejected", False)
except ConversionError:
    check("bad url rejected", True)
try:
    download_youtube("https://example.com", "flac", tmp)
    check("bad format rejected", False)
except ConversionError:
    check("bad format rejected", True)

# ---- 10. load_history validation ---------------------------------------------
print("\n[10] history validation")
bad_hist = tmp / "history.json"
bad_hist.write_text('[{"ok": true, "output": "x"}, "corrupt-entry", 42]',
                    encoding="utf-8")
orig = app.HISTORY_FILE
app.HISTORY_FILE = bad_hist
loaded = app.load_history()
app.HISTORY_FILE = orig
check("malformed entries dropped", loaded == [{"ok": True, "output": "x"}], str(loaded))

print("\n[11] feature-gating detection")
from bud3eij import features as _F  # noqa: E402
check("core section always available", _F.section_available("Converter") is True)
check("optional sections available in dev", all(
    _F.section_available(s) for s in ("Marquee", "Vanguard", "Sonara")))
_real_inst = _F._installed
_F._installed = lambda m: False  # simulate a Core-only install
try:
    check("group hidden when sentinel missing", _F.feature_available("marquee") is False)
    check("gated section hidden", _F.section_available("Sonara") is False)
    check("core unaffected when stubbed", _F.section_available("Nexus") is True)
    check("unknown group treated as core", _F.feature_available("") is True)
finally:
    _F._installed = _real_inst

print("\n[12] on-demand ffmpeg helper")
from bud3eij import ffmpeg as _ff  # noqa: E402
check("have_ffmpeg() true (ffmpeg on PATH in tests)", _ff.have_ffmpeg() is True)
_ffdir = _ff.ensure_ffmpeg()
check("ensure_ffmpeg returns a dir with ffmpeg.exe",
      os.path.isfile(os.path.join(_ffdir, "ffmpeg.exe")), _ffdir)
check("pinned ffmpeg url is the gyan github mirror",
      _ff._FFMPEG_URL.startswith("https://github.com/GyanD/codexffmpeg/"))

# ---- 13. v4.5.0 hotfix regressions (no network, no new model downloads) -----
print("\n[13] v4.5.0 hotfix regressions")
import codecs  # noqa: E402
import hashlib  # noqa: E402
import http.server  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import unicodedata  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402
from datetime import datetime  # noqa: E402
from functools import partial  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

import docx  # noqa: E402
import pymupdf  # noqa: E402
from PIL import ImageCms  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.util import Inches  # noqa: E402

from bud3eij import converters as C  # noqa: E402
from bud3eij import tiktok  # noqa: E402
from bud3eij import youtube as yt  # noqa: E402
from bud3eij.device import _arch_supported  # noqa: E402
from bud3eij.formats import Cancelled  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
h = tmp / "hotfix"
h.mkdir()


def raises(fn, exc=ConversionError):
    """The `exc` that fn() raises, else None."""
    try:
        fn()
    except exc as e:
        return e
    return None


def pdf_text(p):
    with pymupdf.open(str(p)) as d:
        return unicodedata.normalize("NFKC", "".join(pg.get_text() for pg in d))


# -- images (A6-02 / A6-03 / A6-15) --
im = Image.new("RGB", (400, 300), "white")
ex = im.getexif()
ex[0x0112] = 6
im.save(h / "rot.jpg", exif=ex.tobytes())
with Image.open(app.convert_file(h / "rot.jpg", "png")) as o:
    check("A6-02 EXIF-rotated jpg -> upright png", o.size == (300, 400), str(o.size))
Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(h / "clear.png")
with Image.open(app.convert_file(h / "clear.png", "jpg")) as o:
    check("A6-03 transparent png -> white jpg (not black)",
          min(o.convert("RGB").getpixel((25, 25))) > 245, str(o.getpixel((25, 25))))
Image.new("CMYK", (40, 40), (0, 255, 255, 0)).save(h / "cmyk.jpg")
for t in ("png", "gif"):
    with Image.open(app.convert_file(h / "cmyk.jpg", t)) as o:
        r, g, _ = o.convert("RGB").getpixel((20, 20))
        check(f"A6-03 CMYK jpg -> {t} stays red", r > 200 and g < 60, str((r, g)))
Image.fromarray(np.tile(np.linspace(0, 65535, 64), (32, 1)).astype(np.uint16)).save(h / "g16.png")
with Image.open(app.convert_file(h / "g16.png", "jpg")) as o:
    mid = o.convert("L").getpixel((32, 16))
    check("A6-03 16-bit grey -> jpg is scaled, not clipped white", 100 < mid < 160, str(mid))
half = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
half.paste((255, 0, 0, 255), (0, 0, 10, 20))
half.save(h / "half.png")
with Image.open(app.convert_file(h / "half.png", "gif")) as o:
    rgba = o.convert("RGBA")
    check("A6-03 hard-edged alpha -> gif keeps transparency",
          "transparency" in o.info and rgba.getpixel((15, 5))[3] == 0
          and rgba.getpixel((2, 5))[:3] == (255, 0, 0), str(o.info.get("transparency")))
noise = Image.fromarray(np.random.default_rng(1).integers(0, 256, (32, 32, 3), dtype=np.uint8))
noise.save(h / "noise.png")
with Image.open(app.convert_file(h / "noise.png", "webp")) as o:
    check("A6-15 png -> webp is lossless",
          np.array_equal(np.asarray(o.convert("RGB")), np.asarray(noise)))
with Image.open(app.convert_file(h / "noise.png", "jpg")) as o:
    check("A6-15 jpg saved at q92", o.quantization[0][0] <= 3, str(o.quantization[0][0]))
srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
Image.new("RGB", (16, 16), "blue").save(h / "icc.jpg", icc_profile=srgb)
with Image.open(app.convert_file(h / "icc.jpg", "png")) as o:
    check("A6-15 sRGB ICC profile kept", bool(o.info.get("icc_profile")))
rswop = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32/spool/drivers/color/RSWOP.icm"
if rswop.exists():
    Image.new("CMYK", (16, 16), (0, 255, 255, 0)).save(h / "cmyk_icc.jpg",
                                                       icc_profile=rswop.read_bytes())
    with Image.open(app.convert_file(h / "cmyk_icc.jpg", "png")) as o:
        icc = o.info.get("icc_profile") or b""
        check("A6-15 CMYK ICC profile not copied onto the RGB output",
              o.mode == "RGB" and icc[16:20] != b"CMYK", f"{o.mode} {icc[16:20]!r}")

# -- documents (A6-04 / A6-05 / A6-11 / A6-12 / A6-13) --
(h / "ml.txt").write_text("مرحبا بالعالم\n你好，世界\n    indented line\na\tb\n", encoding="utf-8")
t = pdf_text(app.convert_file(h / "ml.txt", "pdf"))
check("A6-04 txt->pdf keeps Arabic, CJK, indent and tabs",
      all(s in t for s in ("بالعالم", "你好", "    indented", "a       b")), ascii(t[:80]))
d = docx.Document()
d.add_paragraph("مرحبا بالعالم")
tb = d.add_table(rows=1, cols=2)
tb.cell(0, 0).text = "你好"
tb.cell(0, 1).text = "Cell2"
d.add_paragraph("After")
d.save(h / "fb.docx")
real_word = C._docx_to_pdf_word
C._docx_to_pdf_word = lambda *a: (_ for _ in ()).throw(RuntimeError("no Word"))
try:
    C.docx_to_pdf(h / "fb.docx", h / "fb.pdf")
finally:
    C._docx_to_pdf_word = real_word
t = pdf_text(h / "fb.pdf")
check("A6-04 docx text-only pdf fallback: Arabic, CJK, table in order",
      "بالعالم" in t and "你好" in t and 0 <= t.find("Cell2") < t.find("After"), ascii(t[:80]))
prs = Presentation()
s = prs.slides.add_slide(prs.slide_layouts[5])
s.shapes.title.text = "T"
grp = s.shapes.add_group_shape()
grp.shapes.add_textbox(Inches(1), Inches(2), Inches(3), Inches(1)).text_frame.text = "Grouped 你好"
body = s.notes_slide.notes_placeholder
body._element.getparent().remove(body._element)  # a notes slide without a body
prs.save(h / "deck.pptx")
md = app.convert_file(h / "deck.pptx", "md").read_text(encoding="utf-8")
check("A6-13 pptx->md: grouped text, notes without a body",
      "## T" in md and "Grouped 你好" in md, ascii(md))
check("A6-13 pptx->txt: grouped text",
      "Grouped 你好" in app.convert_file(h / "deck.pptx", "txt").read_text(encoding="utf-8"))
real_pp = C._pptx_to_pdf_powerpoint
C._pptx_to_pdf_powerpoint = lambda *a: (_ for _ in ()).throw(RuntimeError("no PowerPoint"))
try:
    C.pptx_to_pdf(h / "deck.pptx", h / "deck.pdf")
finally:
    C._pptx_to_pdf_powerpoint = real_pp
check("A6-04 pptx text-only pdf fallback keeps grouped CJK",
      "Grouped 你好" in pdf_text(h / "deck.pdf"), ascii(pdf_text(h / "deck.pdf")[:60]))
for enc, bom in (("utf-16", b""), ("utf-16-be", codecs.BOM_UTF16_BE),
                 ("utf-8", codecs.BOM_UTF8), ("cp1252", b"")):
    p = h / f"r_{enc}.txt"
    p.write_bytes(bom + "Héllo\r\nwörld".encode(enc))
    check(f"A6-05 _read_text {enc}{' + BOM' if bom else ''}",
          C._read_text(p) == "Héllo\nwörld", ascii(C._read_text(p)))
(h / "ps.txt").write_bytes("PS log\r\nline2 \x07bell".encode("utf-16"))
paras = [x.text for x in docx.Document(app.convert_file(h / "ps.txt", "docx")).paragraphs]
check("A6-05 utf-16 txt -> docx, control chars stripped",
      paras == ["PS log", "line2 bell"], str(paras))
pd = pymupdf.open()
pd.new_page().insert_text((72, 72), "Hello PDF text")
pd.new_page().insert_text((72, 72), "Page two")
pd.save(str(h / "two.pdf"))
t = app.convert_file(h / "two.pdf", "txt").read_text(encoding="utf-8")
check("A6-11 pdf->txt (PyMuPDF), both pages", 0 <= t.find("Hello PDF") < t.find("Page two"),
      repr(t))
d = docx.Document()
d.add_paragraph("Before")
tb = d.add_table(rows=2, cols=2)
for (r, c), v in {(0, 0): "A1", (0, 1): "B1", (1, 0): "A2", (1, 1): "B2"}.items():
    tb.cell(r, c).text = v
nest = d.add_table(rows=1, cols=2)
nest.cell(0, 0).text = "Name"
inner = nest.cell(0, 1).add_table(rows=2, cols=1)
inner.cell(0, 0).text = "Inner A"
inner.cell(1, 0).text = "Inner B"
d.add_paragraph("After")
d.save(h / "tables.docx")
t = app.convert_file(h / "tables.docx", "txt").read_text(encoding="utf-8")
order = [t.find(x) for x in ("Before", "A1\tB1", "A2\tB2", "Inner A", "Inner B", "After")]
check("A6-12 docx->txt keeps (nested) tables in document order",
      -1 not in order and order == sorted(order), repr(t))
flags = []
real_init = subprocess.Popen.__init__


def _spy(self, args, *a, **kw):
    flags.append(kw.get("creationflags", 0))
    return real_init(self, args, *a, **kw)


subprocess.Popen.__init__ = _spy
try:
    mp3 = app.convert_file(sn_src, "mp3")
finally:
    subprocess.Popen.__init__ = real_init
check("A6-06 wav->mp3 runs ffmpeg directly with no console window",
      mp3.stat().st_size > 1000 and flags
      and all(f & subprocess.CREATE_NO_WINDOW for f in flags), str(flags))

# -- ML / audio modules (A9-01 / A7-0x / A3-05 / A8-0x / A2-04) --
cu126 = ["sm_50", "sm_60", "sm_61", "sm_70", "sm_75", "sm_80", "sm_86", "sm_90"]
check("A9-01 RTX 50 (sm_120) is not runnable on cu126", not _arch_supported((12, 0), cu126))
check("A9-01 sm_89 runs on cu126 (same major)", _arch_supported((8, 9), cu126))
check("A9-01 compute_90 PTX covers sm_120", _arch_supported((12, 0), cu126 + ["compute_90"]))
code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
        "from bud3eij import background, converters, fontid, imageprompt, ocr, sonara, "
        "upscale, vanguard\n"
        "for m in (background, upscale, vanguard, ocr, fontid, sonara, imageprompt):\n"
        "    m.unload_models()\n"
        "print(sorted(m for m in ('PIL', 'pymupdf', 'docx', 'pptx', 'numpy', 'torch', "
        "'reportlab', 'pdfplumber', 'ffmpeg') if m in sys.modules))")
r = subprocess.run([sys.executable, "-c", code, str(ROOT)], capture_output=True, text=True)
check("A2-04 importing + unloading every tool imports no heavy dep (incl. torch)",
      r.stdout.strip() == "[]", r.stdout.strip() + r.stderr[-200:])

up = upscale  # the module (imported in [8])
tiles = []


class _CpuModel:
    _bud3eij_device = "cpu"


real_run, real_sess = up._run_tile, up._session
up._run_tile = lambda _s, tile: (tiles.append(1),
                                 np.ascontiguousarray(tile.repeat(4, 0).repeat(4, 1)))[1]
up._session = lambda tier, device: _CpuModel()
try:
    Image.new("RGB", (854, 480), (10, 120, 30)).save(h / "sd.png")
    up.upscale_image(h / "sd.png", h / "sd_4k.png", "4K", "Fast")
    check("A7-09 a 4.5x gain is one SR pass (8 tiles, not 120)", len(tiles) == 8,
          str(len(tiles)))

    tiles.clear()

    def _stop_after_two(_frac):
        if len(tiles) >= 2:
            raise Cancelled("stop")

    e = raises(lambda: up.upscale_image(h / "sd.png", h / "cancel.png", "4K", "Fast",
                                        progress=_stop_after_two), Cancelled)
    check("A8-03 upscaler Cancelled propagates and saves nothing",
          e is not None and not list(h.glob("cancel*")))
    im = Image.new("RGB", (200, 100), "white")
    ex = im.getexif()
    ex[0x0112] = 6
    im.save(h / "wide.jpg", exif=ex.tobytes())
    with Image.open(up.upscale_image(h / "wide.jpg", h / "wide_up.png", "1080p")) as o:
        check("A7-02 upscaler honours EXIF (portrait -> side bars)",
              o.getpixel((5, 540))[:3] == (0, 0, 0) and o.getpixel((960, 5))[:3] != (0, 0, 0))
    logo = Image.new("RGBA", (160, 90), (0, 0, 0, 0))
    logo.paste((0, 0, 255, 255), (60, 30, 100, 60))
    logo.save(h / "logo.png")
    with Image.open(up.upscale_image(h / "logo.png", h / "logo_up.png", "1080p")) as o:
        px4 = np.asarray(o)
        check("A7-04 upscaler keeps alpha for png",
              o.mode == "RGBA" and px4[540, 960, 3] > 250 and px4[50, 50, 3] < 5, o.mode)
    with Image.open(up.upscale_image(h / "logo.png", h / "logo_up.jpg", "1080p")) as o:
        check("A7-04 upscaler flattens jpg onto white",
              o.mode == "RGB" and min(o.getpixel((100, 100))) > 240, str(o.getpixel((100, 100))))
finally:
    up._run_tile, up._session = real_run, real_sess

cat = h / "cat.png"
Image.new("RGB", (64, 48), (200, 30, 30)).save(cat)
before = cat.read_bytes()
o = remove_background(cat, h / "cat.webp", "u2netp", overwrite=True)
check("A3-05 bg remover: rewritten suffix never clobbers",
      o.name == "cat (1).png" and cat.read_bytes() == before, o.name)
(h / "art.txt").write_text("keep", encoding="utf-8")
o = save_ascii(ocr_src, h / "art.md", width=20, overwrite=True)
check("A3-05 ascii: art.md -> art (1).txt",
      o.name == "art (1).txt" and (h / "art.txt").read_text(encoding="utf-8") == "keep", o.name)
(h / "take.wav").write_bytes(b"keep")
o = save_stem(np.zeros((10, 2), np.float32), 44100, h / "take.flac", overwrite=True)
check("A8-12 stem save: take.flac -> take (1).wav",
      o.name == "take (1).wav" and (h / "take.wav").read_bytes() == b"keep", o.name)

wt = Image.new("RGBA", (640, 200), (0, 0, 0, 0))
ImageDraw.Draw(wt).text((30, 40), "Hello Bu D3eij", fill="white", font=ttf)
wt.save(h / "white_text.png")
check("A7-03 OCR reads white text on transparency",
      "Hello" in extract_text(h / "white_text.png")["text"])
check("A7-10 OCR Fast uses only the bundled models",
      "Global.model_root_dir" not in ocr._tier_params("Fast"))
ft = Image.new("RGBA", (300, 100), (0, 0, 0, 0))
ImageDraw.Draw(ft).text((10, 20), "Brand", fill=(0, 0, 0, 255), font=ttf)
ft.save(h / "font_clear.png")
fw = Image.new("RGB", (300, 100), "white")
ImageDraw.Draw(fw).text((10, 20), "Brand", fill="black", font=ttf)
fw.save(h / "font_white.png")
diff = float(np.abs(fontid._preprocess(h / "font_clear.png", 320)
                    - fontid._preprocess(h / "font_white.png", 320)).max())
check("A7-03 font ID: transparent background == white background", diff < 0.05, f"{diff:.3f}")
sq = Image.new("RGB", (100, 100), "black")
ImageDraw.Draw(sq).rectangle((25, 25, 75, 75), fill="white")
sq.save(h / "sq.png")
lum = np.asarray(Image.open(save_ascii(h / "sq.png", h / "sq_c.png", width=20, color=True))
                 .convert("L"), float)
H, W = lum.shape
check("A7-05 colour ASCII: bright source areas drawn bright",
      lum[H // 3:2 * H // 3, W // 3:2 * W // 3].mean() > 3 * max(lum[:H // 8].mean(), 1))
disc = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
ImageDraw.Draw(disc).ellipse((100, 100, 300, 300), fill=(255, 140, 0, 255))
disc.save(h / "disc.png")
lum = np.asarray(Image.open(save_ascii(h / "disc.png", h / "disc_c.png", width=40,
                                       color=True)).convert("L"), float)
H, W = lum.shape
check("colour ASCII of a cut-out: transparent background stays dark",
      lum[:H // 6, :W // 6].mean() < 1 and lum[H // 3:2 * H // 3, W // 3:2 * W // 3].mean() > 3)

(h / "junk.mp3").write_bytes(b"not audio" * 100)
e = raises(lambda: split_stems(h / "junk.mp3"))
check("A8-05 sonara: undecodable audio fails before the model loads",
      e is not None and str(e).startswith("Could not decode") and sonara._MODEL is None,
      str(e)[:80])
subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc=d=1:s=64x64", "-y", str(h / "mute.mp4")],
               check=True)
e = raises(lambda: split_stems(h / "mute.mp4"))
check("A8-06 sonara: a video with no audio track says so",
      e is not None and "has no audio track" in str(e), str(e)[:80])
check("A8-03 sonara: cancel() stops the split",
      raises(lambda: split_stems(sn_src, cancel=lambda: True), Cancelled) is not None)


class _Stream:
    active = stopped = False

    def __init__(self, fail_stop=False):
        self.calls, self.fail_stop = [], fail_stop

    def stop(self):
        if self.fail_stop:
            raise OSError("device gone")
        self.calls.append("stop")
        self.stopped = True

    def start(self):
        self.calls.append("start")


sp2 = StemPlayer(tone, 44100)
sp2._stream = _Stream()
sp2._idx = sp2._frames  # finished
sp2.play()
check("A8-01 replay after the end stops + restarts the stream",
      sp2._stream.calls == ["stop", "start"] and sp2.is_playing and sp2._idx == 0,
      str(sp2._stream.calls))
sp2._stream = _Stream(fail_stop=True)
check("A4-02 a failed restart leaves the player stopped",
      raises(sp2.play, OSError) is not None and not sp2.is_playing)

d = docx.Document()
d.add_paragraph("Intro line")
tb = d.add_table(rows=1, cols=2)
tb.cell(0, 0).text = "Widget"
tb.cell(0, 1).text = "42.00"
d.add_paragraph("Closing line")
d.save(h / "vg.docx")
t = vanguard.extract_document_text(h / "vg.docx")
check("A6-12 Vanguard reads docx tables in order",
      0 <= t.find("Intro") < t.find("Widget\t42.00") < t.find("Closing"), repr(t))
t = vanguard.extract_document_text(h / "two.pdf")
check("A6-11 Vanguard reads every pdf page (PyMuPDF)", "Hello PDF" in t and "Page two" in t)

# Vanguard first-run download: one download for concurrent callers + byte progress
from tokenizers import Tokenizer, models as tok_models  # noqa: E402

srv_dir = h / "srv"
srv_dir.mkdir()
Tokenizer(tok_models.WordLevel({"[PAD]": 0, "[UNK]": 1}, unk_token="[UNK]")).save(
    str(srv_dir / "tokenizer.json"))
tok_bytes = (srv_dir / "tokenizer.json").read_bytes()
hits = []


class _Slow(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        hits.append(self.path)
        time.sleep(0.3)  # widen the race window
        return super().do_GET()


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(_Slow, directory=str(srv_dir)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
saved = (vanguard._BASE_URL, vanguard._MODEL_DIR, vanguard._DEV_DIR,
         dict(vanguard.VANGUARD_FILE_META))
vanguard._BASE_URL = f"http://127.0.0.1:{srv.server_address[1]}/"
vanguard._MODEL_DIR, vanguard._DEV_DIR = h / "vg_cache", h / "no_dev"
vanguard.VANGUARD_FILE_META["tokenizer"] = (
    "tokenizer.json", hashlib.sha256(tok_bytes).hexdigest(), len(tok_bytes))
vanguard.unload_models()
try:
    check("A4-06 model_is_cached False before the download", vanguard.model_is_cached() is False)
    events, toks = [], []
    ths = [threading.Thread(target=lambda: toks.append(
        vanguard._tokenizer(lambda done, total: events.append((done, total)))))
        for _ in range(2)]
    for th in ths:
        th.start()
    for th in ths:
        th.join(30)
    check("A4-06 two concurrent first runs share one download",
          len(hits) == 1 and len(toks) == 2 and toks[0] is toks[1], str(hits))
    check("A7-12 on_download reports bytes up to the total",
          bool(events) and events[-1] == (len(tok_bytes), len(tok_bytes)), str(events[-2:]))
finally:
    srv.shutdown()
    (vanguard._BASE_URL, vanguard._MODEL_DIR, vanguard._DEV_DIR) = saved[:3]
    vanguard.VANGUARD_FILE_META.clear()
    vanguard.VANGUARD_FILE_META.update(saved[3])
    vanguard.unload_models()

# -- feature gating (A6-18) --
_F._installed = lambda m: m in ("PIL", "numpy")
try:
    check("A6-18 Core-only install keeps Marquee for ASCII Art",
          _F.marquee_tools() == ["ASCII Art"] and _F.section_available("Marquee"))
    _F._installed = lambda m: m in ("PIL", "numpy", "rembg", "onnxruntime")
    check("A6-18 bg remover offered with only its Flash/Mid deps",
          _F.bg_tiers() == ["Flash", "Mid"]
          and _F.marquee_tools() == ["Background Remover", "ASCII Art"], str(_F.marquee_tools()))
finally:
    _F._installed = _real_inst

# -- Nexus (A5-01 / A8-04 / A8-09 / A8-10 / A8-13) --
now = nexus.parse_datetime("now")
check("A8-04 'now' and '' are aware instants",
      now.tzinfo is not None and nexus.parse_datetime("").tzinfo is not None)
tokyo = nexus.convert_timezone(now, "America/Los_Angeles", "Asia/Tokyo")
check("A8-04 now -> Tokyo is the real Tokyo time",
      abs((tokyo - datetime.now(ZoneInfo("Asia/Tokyo"))).total_seconds()) < 5, str(tokyo))
sz = nexus.system_timezone()
check("A5-01 system_timezone matches this PC's UTC offset",
      sz == "UTC" or (sz in nexus.COMMON_TIMEZONES and datetime.now(ZoneInfo(sz)).utcoffset()
                      == datetime.now().astimezone().utcoffset()), sz)
wifi = nexus.build_qr_payload("Wi-Fi", {"ssid": "Home ", "password": "  pass word  "})
check("A8-09 Wi-Fi SSID/password kept verbatim", wifi == "WIFI:T:WPA;S:Home ;P:  pass word  ;;",
      repr(wifi))
vc = nexus.build_qr_payload("vCard", {"first": "Ali", "last": "Smith; Jr", "org": "R&D, Labs; Inc"})
check("A8-10 vCard text values escaped",
      r"N:Smith\; Jr;Ali" in vc and r"ORG:R&D\, Labs\; Inc" in vc, vc)
check("A8-10 vCard FN falls back to the phone",
      "\nFN:+973 555\n" in nexus.build_qr_payload("vCard", {"phone": "+973 555"}))
seed = json.loads((ROOT / "assets/data/rates_seed.json").read_text(encoding="utf-8"))
real_cache, real_urlopen = nexus.RATES_CACHE, urllib.request.urlopen
nexus.RATES_CACHE = h / "rates.json"
try:
    def _cache(**kw):
        nexus.RATES_CACHE.write_text(json.dumps({**seed, **kw}), encoding="utf-8")

    _cache(date="2099-01-01")
    check("A8-13 a newer valid cache wins", nexus.load_rates()["source"] == "cache")
    for label, kw in (("a zero rate", {"date": "2099-01-01", "rates": {**seed["rates"], "USD": 0}}),
                      ("base USD", {"date": "2099-01-01", "base": "USD"}),
                      ("an unpadded old date", {"date": "2026-6-1"})):
        _cache(**kw)
        check(f"A8-13 cache with {label} falls back to the seed",
              nexus.load_rates()["source"] == "seed")
    nexus.RATES_CACHE.write_text('{"base": "EUR", "da', encoding="utf-8")
    check("A8-13 truncated cache falls back to the seed", nexus.load_rates()["source"] == "seed")
    nexus.RATES_CACHE.unlink()
    urllib.request.urlopen = lambda *a, **k: io.BytesIO(
        b'{"base": "EUR", "date": "2026-12-02", "rates": {"USD": 0}}')
    check("A8-13 refresh rejects a bad payload and writes no cache",
          raises(nexus.refresh_rates) is not None and not nexus.RATES_CACHE.exists())
finally:
    nexus.RATES_CACHE, urllib.request.urlopen = real_cache, real_urlopen

# -- downloaders (A6-01 / A6-08 / A3-07 / A6-16 / A6-17 / update_downloader) --
opened, routes = [], {}


class _Resp(io.BytesIO):
    def __init__(self, ct):
        super().__init__(b"DATA")
        self.headers = {"Content-Type": ct, "Content-Length": "4"}


def _fake_urlopen(req, timeout=None):
    opened.append(req.full_url)
    if req.full_url not in routes:
        raise OSError("offline")
    return _Resp(routes[req.full_url])


urllib.request.urlopen = _fake_urlopen
try:
    for bad in ("http://cdn/v.mp4", "file:///C:/Windows/win.ini", ""):
        e = raises(lambda: tiktok._http_download(bad, h / "t.mp4", None, "video"))
        check(f"A6-16 tiktok refuses {bad or 'an empty URL'} before any request",
              e is not None and not opened, str(opened))
    routes["https://cdn/v.mp4"] = "text/html"
    e = raises(lambda: tiktok._http_download("https://cdn/v.mp4", h / "t.mp4", None, "video"))
    check("A6-16 tiktok rejects an HTML error page", e is not None and not (h / "t.mp4").exists())
    routes.update({"https://cdn/hd.mp4": "text/html", "https://cdn/sd.mp4": "video/mp4",
                   "https://cdn/wm.mp4": "video/mp4"})
    opened.clear()
    tiktok._download_from_data({"title": "clip", "hdplay": "https://cdn/hd.mp4",
                                "play": "https://cdn/sd.mp4", "wmplay": "https://cdn/wm.mp4"},
                               "media", h, None)
    check("A6-16 hdplay -> play fallback, never the watermarked wmplay",
          "https://cdn/sd.mp4" in opened and "https://cdn/wm.mp4" not in opened, str(opened))
    opened.clear()
    raises(lambda: tiktok._resolve("https://vm.tiktok.com/ZMabc123/?web_id=999&_t=tok#f"),
           Exception)
    sent = urllib.parse.parse_qs(urllib.parse.urlsplit(opened[0]).query).get("url") \
        if opened else None
    check("A6-17 only the bare link is sent to the resolver",
          sent == ["https://vm.tiktok.com/ZMabc123/"], str(sent))
finally:
    urllib.request.urlopen = real_urlopen


class _FakeYdl:
    def __init__(self, infos):
        self.infos = list(infos)

    def extract_info(self, url, download=False, process=True, ie_key=None):
        return self.infos.pop(0)

    def prepare_filename(self, info):
        return str(h / "guess.webm")


check("A6-08 playlist / channel links are rejected",
      raises(lambda: yt._probe_single(_FakeYdl([{"_type": "playlist"}]), "u")) is not None)
check("A6-08 a url redirect is followed to the video",
      yt._probe_single(_FakeYdl([{"_type": "url", "url": "v"}, {"_type": "video", "id": "x"}]),
                       "u").get("id") == "x")
real_name = h / "عربي [abc].mp3"
real_name.write_bytes(b"x")
check("A6-01 the saved path is the file yt-dlp actually wrote",
      yt._saved_path(_FakeYdl([]), {"requested_downloads": [{"filepath": str(real_name)}]},
                     ".mp3") == real_name)
opts = yt._base_opts("x")
check("A3-07 yt-dlp warnings are logged, not silenced",
      "logger" in opts and "no_warnings" not in opts)
runs = []
real_run = subprocess.run
subprocess.run = lambda cmd, **kw: (runs.append((cmd, kw)),
                                    subprocess.CompletedProcess(cmd, 1, "", "pip: boom"))[1]
try:
    e = raises(yt.update_downloader)
finally:
    subprocess.run = real_run
cmd, kw = runs[0] if runs else ([], {})
check("update_downloader: pip -U yt-dlp[default,deno], no window, no cache, no lock",
      e is not None and "yt-dlp[default,deno]" in cmd and "--no-cache-dir" in cmd
      and "-c" not in cmd and kw.get("creationflags") == subprocess.CREATE_NO_WINDOW
      and kw.get("stdin") == subprocess.DEVNULL, str(cmd))

# -- integration extras --
tp = yt._probe_single(_FakeYdl([{"_type": "url_transparent", "url": "v", "section_start": 29},
                                {"_type": "video", "id": "x"}]), "u")
check("A6-08 url_transparent keeps the outer clip metadata", tp.get("section_start") == 29)
prs = Presentation()
prs.slides.add_slide(prs.slide_layouts[5]).shapes.title.text = "Quarterly Results\vQ3 2026"
prs.save(h / "br.pptx")
check("pptx title soft line break keeps the words apart",
      "## Quarterly Results Q3 2026" in app.convert_file(h / "br.pptx", "md")
      .read_text(encoding="utf-8"))
Image.new("RGBA", (10, 10), (255, 0, 0, 128)).save(h / "semi.png")
with Image.open(app.convert_file(h / "semi.png", "gif")) as o:
    check("A6-03 semi-transparent -> gif is flattened onto white",
          "transparency" not in o.info and o.convert("RGB").getpixel((5, 5))[1] > 100,
          str(o.convert("RGB").getpixel((5, 5))))
code = ("import sys, types; sys.path.insert(0, sys.argv[1])\n"
        "def boom(*a): raise RuntimeError('CUDA init failed')\n"
        "t = types.ModuleType('torch')\n"
        "t.cuda = types.SimpleNamespace(is_available=lambda: True, "
        "get_device_capability=boom, get_device_name=boom)\n"
        "sys.modules['torch'] = t\n"
        "from bud3eij.device import pick_device\n"
        "print(pick_device(), pick_device())")
r = subprocess.run([sys.executable, "-c", code, str(ROOT)], capture_output=True, text=True)
check("A9-01 a CUDA init failure falls back to the CPU (cached)",
      r.stdout.strip() == "cpu cpu", r.stdout.strip() + r.stderr[-200:])
subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "aevalsrc=0.5*sin(2*PI*440*t):d=1",
                "-af", "pan=5.1|FC=c0", "-y", str(h / "c51.flac")], check=True)
arr = sonara._load_audio(h / "c51.flac")
check("A8-08 5.1 downmix keeps the centre channel",
      arr.shape[0] == 2 and arr.dtype == np.float32 and float(np.sqrt((arr ** 2).mean())) > 0.1,
      f"{arr.shape} {arr.dtype}")

# ---- hardware gating: scan, per-tool limits, runtime refusal -------------
print("\n[hw] hardware gating")
from bud3eij import background as _bg, device as _dev, hardware as hw  # noqa: E402

_saved_hw = (hw._SCAN, _dev._DEVICE, hw.disk_free_gb)


def fake_pc(ram, gpus=(), torch="cu126"):
    hw._SCAN = {"ram_gb": ram, "cpu": "Test CPU", "threads": 4, "gpus": list(gpus),
                "torch": torch}
    _dev._DEVICE = None


try:
    g = hw.parse_gpus("NVIDIA GeForce RTX 3070 Ti, 8192, 8.6, 621.47\nnot a gpu line\n"
                      "NVIDIA GeForce GTX 1650, 4096, 7.5, 560.94\n")
    check("parse_gpus reads name/VRAM/cc/driver, skips junk",
          len(g) == 2 and g[0]["vram_gb"] == 8.0 and g[0]["cc"] == (8, 6)
          and g[1]["driver"] == (560, 94), str(g))
    rtx50 = {"name": "RTX 5090", "vram_gb": 32.0, "cc": (12, 0), "driver": (581, 0)}
    check("gpu_usable: Blackwell needs the cu130 build",
          not hw.gpu_usable(rtx50, "cu126") and hw.gpu_usable(rtx50, "cu130"))
    check("gpu_usable: old driver or CPU build -> not usable",
          not hw.gpu_usable(g[0] | {"driver": (512, 0)}, "cu126")
          and not hw.gpu_usable(g[0], "cpu"))
    n_omega = hw.NEEDS["omega"]
    fake_pc(7.8)  # an 8 GB laptop without an NVIDIA GPU
    dev, why = hw.assess("omega")
    check("8 GB, no GPU: Omega is blocked and says what it needs",
          dev == "cpu" and why and f"{n_omega.cpu_ram:g} GB" in why and "has 8 GB" in why,
          str(why))
    fake_pc(7.8, [g[0]])
    check("8 GB + an 8 GB RTX: Omega runs on the GPU",
          hw.assess("omega") == ("cuda", None), str(hw.assess("omega")))
    fake_pc(7.8, [g[1]])  # a 4 GB card: the driver spills the rest to shared memory
    check("a 4 GB card still runs Omega on the GPU, and says it's slower",
          hw.assess("omega") == ("cuda", None) and "shared" in hw.verdict("omega")[1],
          f"{hw.assess('omega')} {hw.verdict('omega')}")
    fake_pc(7.8, [g[0]], torch="cpu")
    why = hw.assess("imageprompt")[1]
    check("CPU-only build + a capable GPU: says to reinstall with the GPU option",
          bool(why) and "reinstall" in why, str(why))
    fake_pc(31.8)
    check("32 GB, no GPU: Omega runs on the processor",
          hw.assess("omega") == ("cpu", None), str(hw.assess("omega")))
    fake_pc(None)
    check("unknown RAM never blocks a tool", hw.assess("omega")[1] is None)
    fake_pc(15.9)
    why = hw.assess("sonara", "cpu", extra_gb=20)[1]
    check("a very long song on 16 GB: asks for a shorter file",
          bool(why) and "shorter file" in why, str(why))
    check("a normal song on 16 GB: no extra need", hw.assess("sonara", "cpu")[1] is None)
    fake_pc(31.8)
    hw.disk_free_gb = lambda path=hw.MODELS_DIR: 2.0
    why = hw.assess("imageprompt", cached=False)[1]
    check("first download refused on a near-full disk", bool(why) and "disk" in why, str(why))
    check("an already-cached model skips the disk check",
          hw.assess("imageprompt", cached=True)[1] is None)
    hw.disk_free_gb = _saved_hw[2]
    fake_pc(7.8)
    _dev._DEVICE = "cpu"
    _bg.unload_models()  # force the load path, where the gate sits
    try:
        app.remove_background(src_png, tmp / "hw_omega.png", model="birefnet-hr")
        check("Omega refuses on an 8 GB PC without a GPU", False, "it ran")
    except ConversionError as exc:
        check("Omega refuses on an 8 GB PC without a GPU (clean message)",
              str(exc).startswith(n_omega.label), str(exc))
    check("explain: CUDA OOM -> names the NVIDIA fallback setting", "Sysmem" in hw.explain(
        RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")))
    check("explain: CPU OOM -> close other apps", "ran out of memory" in hw.explain(
        RuntimeError("DefaultCPUAllocator: not enough memory: you tried to allocate 9 bytes")))
    check("explain: other errors pass through", hw.explain(ValueError("boom")) == "boom")
finally:
    hw._SCAN, _dev._DEVICE, hw.disk_free_gb = _saved_hw

r = subprocess.run([sys.executable, str(ROOT / "app.py"), "--hardware"],
                   capture_output=True, text=True)
check("--hardware prints the scan and exits 0",
      r.returncode == 0 and "Memory:" in r.stdout and "Omega" in r.stdout,
      r.stdout[-300:] + r.stderr[-300:])

check("removed deps stay unused (pdfplumber / reportlab / ffmpeg-python)",
      not {"pdfplumber", "reportlab", "ffmpeg"} & set(sys.modules))

print(f"\n==== {PASS} passed, {FAIL} failed ====")
sys.exit(1 if FAIL else 0)
