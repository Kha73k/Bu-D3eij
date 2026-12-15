# CLAUDE.md — Bu D3eij

Guidance for working on this project across sessions. Keep this file and
`PROGRESS.md` up to date when things change.

## What this is
Bu D3eij is a Windows desktop **file converter** (documents, images, audio/video)
built with **CustomTkinter** + **tkinterdnd2** drag-and-drop. The pure logic lives
in the **`bud3eij/` package** (`formats`, `converters`, `youtube`, `background`) as
plain module-level functions (importable and testable without the GUI); **`app.py`**
is the GUI (`App` class + views), the Recent-history store, the CLI, and the entry
point, and it **re-exports** the package functions so `app.<fn>` and `import app`
keep working for headless tests. (It was one big `app.py` through v2.1; the logic
was split into the package in **v2.2** — same single program and same UI/output,
reorganized for safe growth before the image-editing section expands.)
**v2.0** opens a second direction — an image-editing area called **Marquee**;
its first tool is a **Background Remover** (rembg) that exports a transparent PNG.
**v3.1** was a full audit-fix pass (no new direction): COM safety, thread-race
fixes, shared panel helpers, and an in-repo `tests/` suite — details inline below.
**v3.2** turns **Vanguard into a multi-tool page** (same switcher pattern as
Marquee): AI Detector + two new image tools — **Text Extraction** (RapidOCR) and
**What's The Font** (Storia font-classify) — details inline below.
**v4.0** opens a third direction — an audio-tools area called **Sonara**; its
first tool is an **Audio Stem Splitter** (Demucs `htdemucs_ft` on **PyTorch
CUDA** — the app's first torch dependency) with a real-time 4-stem playback
mixer (`sounddevice`) — details inline below.
**v4.1** gave both Marquee tools the same GPU treatment: the upscaler moved to
**UltraSharp V2 via spandrel** and the bg remover's Omega tier to
**BiRefNet_HR** — details inline below.
**v4.2** opens a fourth direction — a utilities area called **Nexus** (same
multi-tool switcher as Marquee/Vanguard): a **Converter** (currency · units ·
time zones — all offline, no account, no limits) and a **QR Code** generator.
Pure logic lives in `bud3eij/nexus.py`; new deps are **`pint`** (units),
**`tzdata`** (time zones) and **`qrcode[pil]`** (QR) — no ML, nothing in
`~/.bud3eij/models/` — details inline below.
**v4.3** adds two more **Marquee** tools (the switcher is now 4 tools):
**Image → Prompt** (`bud3eij/imageprompt.py` — describe an image as a detailed
text-to-image prompt via **Qwen2-VL-2B** on torch CUDA; copy-to-clipboard, no
file output) and **ASCII Art** (`bud3eij/asciiart.py` — pure PIL/numpy, no
model). **No new pip dep or build collector** — Qwen2-VL is a first-class
transformers model (no `trust_remote_code`), so the already-collected
`transformers`/`torch`/`torchvision` cover it. (Florence-2 was the first pick
and was dropped: its remote-code config crashes on transformers 5.x.) Details
inline below.
**v4.4** adds a **TikTok** downloader page (`bud3eij/tiktok.py`).
**v4.5** (released 2026-12-16; built 2026-12-03 to 06 on `v4.5-hotfix`) is **Phase 0 of
`docs/OVERHAUL_PLAN.md`**: a fix pass driven by `docs/AUDIT_2026-12.md`. Finding
IDs like `A6-02` refer to that audit. It adds no new section. The main changes:
- one shared image opener, `formats.open_image`/`flatten`;
- PyMuPDF text PDFs, and reportlab/pdfplumber/ffmpeg-python dropped;
- `bud3eij/device.py` (RTX 50-safe device pick);
- cancellable Sonara/Upscaler runs and per-panel run tokens;
- yt-dlp with deno and self-update;
- a pinned, GPU-aware installer (`requirements/constraints.txt`,
  `torch-cu130.txt`);
- a hardware check (`bud3eij/hardware.py`) that refuses heavy AI tools a PC
  can't run, with measured limits.

v5 (Tauri UI over a Python sidecar, then Rust) is planned in
`docs/OVERHAUL_PLAN.md`. Fix logic in `bud3eij/` (it becomes the sidecar), and
keep `app.py` changes small.

## Environment (important)
- **Runtime is the Python 3.11 venv at `.venv`** — always use it:
  `.\.venv\Scripts\python ...`. Since v4.5 the `.venv` is an **overlay on the
  installed app's own env** (the standalone Python the installer lays down),
  created with
  `"%LOCALAPPDATA%\Programs\Bu D3eij\python\python.exe" -m venv --system-site-packages .venv`.
  So torch (2.12.0+cu126) and most deps come from the installed app's
  site-packages, and `.venv` holds dev extras plus anything newer than the
  installed app (currently pymupdf* 1.28.2 and yt-dlp + deno). If the `.venv` is missing,
  recreate it that way. Don't `pip install` into the installed app env itself.
  3.11 was chosen for guaranteed wheels of the doc stack (pdf2docx→PyMuPDF,
  pywin32, lxml).
- **Dev install from scratch** (same constraint scheme as the installer; `-c` = the tested lock):
  `pip install -r requirements/torch-<x>.txt -c requirements/constraints.txt`,
  then `pip install -r requirements.txt -c requirements/torch-<x>.txt`, then
  `pip install -U "yt-dlp[default,deno]"`. `<x>` is `cpu`, `cuda` (CUDA 12.6,
  GTX 900…RTX 40, driver ≥ 527.41) or `cu130` (CUDA 13.0, RTX 50/Blackwell,
  driver ≥ 580). `requirements.txt` already carries `-c requirements/constraints.txt`.
- **ffmpeg** (for MP4/MP3/WAV) is installed via winget (Gyan.FFmpeg) at:
  `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.1.1-full_build\bin`
  It is on the **user PATH for newly-opened terminals only**. An agent shell
  started before the install will NOT see it, so for A/V work prepend that
  `bin` to `$env:PATH`, or `shutil.which("ffmpeg")` returns None.
  **App runtime (launch prep, 2026-06-15):** the shipped app no longer requires a
  system ffmpeg — `bud3eij/ffmpeg.py` `ensure_ffmpeg()` uses one if on PATH, else
  downloads a pinned static build (gyan 8.1.1 essentials, SHA-256 + size verified,
  ~109 MB) into `~/.bud3eij/ffmpeg/` on first A/V use and prepends it to PATH;
  `convert_av`/`download_youtube`/Sonara's `_load_audio` call it (and propagate its
  error — there is no torchaudio fallback any more). `have_ffmpeg()` (system PATH or
  the cached copy) drives the Tools row. Not bundled/re-distributed.
  **SSL (launch prep, 2026-06-15):** the relocatable standalone Python (installer)
  ships **no CA bundle**, and Python's `ssl` reads only a static Windows-cert-store
  snapshot — so on a clean machine every **urllib/torch.hub** download fails with
  `CERTIFICATE_VERIFY_FAILED` (ffmpeg + Vanguard/font/upscale models + Demucs; the
  huggingface_hub paths survive via bundled certifi). Fix: `truststore` (in
  `base.txt`) + `truststore.inject_into_ssl()` in `bud3eij/__init__.py` routes SSL
  through the live OS trust store. Masked on dev hosts that have ambient certs;
  only a pristine VM/Sandbox reveals it.
  **VC++ runtime (same pass):** the standalone Python ships the C runtime but not
  the C++ one (`msvcp140.dll`/`vcomp140.dll`) that **onnxruntime** needs, and a
  clean machine has no VC++ redistributable — so onnxruntime (Vanguard
  detector/OCR/fontid + rembg Flash/Mid) fails with *"DLL load failed … importing
  onnxruntime_pybind11_state"*. Fix: `installer/build.ps1` bundles the
  redistributable VC++ DLLs next to `python.exe`, and `bud3eij/__init__.py` calls
  `os.add_dll_directory(<python dir>)` (the correct path for 3.8+ extension-module
  deps — PATH is no longer searched for those). Also masked on dev hosts (VC++ in
  System32).
- **Microsoft Word is installed**, so DOCX→PDF uses a high-fidelity **direct
  Word-COM** path (`_docx_to_pdf_word`; docx2pdf was dropped in v3.1 — it leaked
  a hidden WINWORD.EXE on every failed conversion); the text-only fallback is
  `_write_text_pdf` (PyMuPDF — reportlab was dropped in v4.5).
- **Microsoft PowerPoint** (if installed) is used for PPTX→PDF via COM
  (`win32com.client` + `SaveAs(..., 32)`); the text-only fallback is
  `_pptx_to_pdf_text` (PyMuPDF, one page per slide).
- **PyTorch** (Sonara/Demucs, the Marquee upscaler via spandrel, the bg remover's
  Omega tier and Image → Prompt via transformers) comes from the PyTorch index,
  so it's **pinned per build in `requirements/torch-*.txt`** — `torch==2.12.0`,
  `torchvision==0.27.0`, `torchaudio==2.11.0` with a **local label**
  (`+cpu` / `+cu126` / `+cu130`) so a bare `==` can't be "already satisfied" by the
  wrong build. `torch-cuda.txt` = CUDA 12.6 (no Blackwell kernels);
  `torch-cu130.txt` = CUDA 13.0, the lowest tag with sm_100/sm_120 kernels for this
  exact torch on cp311 (it drops Maxwell/Pascal/Volta, so older GPUs stay on
  cu126). The files use **`--extra-index-url`**, not `--index-url`: pip honours
  index options inside `-c` files, and an `--index-url` there hides PyPI from the
  later steps. Install the torch file before any torch group, then pass it as a second `-c` so no
  group can swap the build (this replaces the old "reinstall the cu126
  torchvision with `--force-reinstall --no-deps`" dance). The dev machine's
  RTX 3070 Ti runs `htdemucs_ft` in seconds; CPU works, ~20× slower. At runtime
  every torch tool picks its device through `bud3eij/device.py` (see
  Architecture). Vanguard/OCR/fontid stay on onnxruntime.
- **The dependency lock — `requirements/constraints.txt`** (a pip `-c` file, 107
  pins from a `pip freeze` of the tested env). Every installer pip step uses it
  except the yt-dlp upgrade. **Deliberately unpinned:** torch (per build, above);
  `yt-dlp`/`yt-dlp-ejs`/`deno` (always upgraded — yt-dlp must track YouTube); and
  `certifi`/`requests`/`urllib3` (yt-dlp[default] keeps raising their floors, so a
  pin would undo every upgrade). Deliberate pins: pymupdf / pymupdf4llm /
  pymupdf-layout **1.28.2** (pymupdf-layout 1.28.0 was Polyform Noncommercial;
  1.28.2 is AGPL), customtkinter 6.0.0, **rapidocr 3.9.1** (the OCR tiers name its
  models explicitly), and opencv-python == opencv-python-headless (they share one
  `cv2` folder). Bump a pin deliberately and re-run `tests/`.

## Commands
```powershell
# Run the GUI
.\.venv\Scripts\python app.py

# Headless conversion (also works on the exe)
.\.venv\Scripts\python app.py --convert "C:\path\photo.png" jpg

# Headless background removal -> transparent PNG (also works on the exe)
.\.venv\Scripts\python app.py --remove-bg "C:\path\photo.png"

# Headless OCR / font identification (also work on the exe)
.\.venv\Scripts\python app.py --extract-text "C:\path\screenshot.png"
.\.venv\Scripts\python app.py --identify-font "C:\path\text.png"

# Headless Marquee image->prompt / ASCII art (also work on the exe)
.\.venv\Scripts\python app.py --image-prompt "C:\path\photo.png" Detailed
.\.venv\Scripts\python app.py --ascii "C:\path\photo.png" 120

# What this PC can run: RAM / GPU / disk + every heavy AI tool's verdict
.\.venv\Scripts\python app.py --hardware

# Headless stem splitting -> 4 WAVs next to the source (also works on the exe)
.\.venv\Scripts\python app.py --split-stems "C:\path\song.mp3"

# Headless Nexus utilities (also work on the exe)
.\.venv\Scripts\python app.py --qr "https://example.com" out.png   # PNG or .svg
.\.venv\Scripts\python app.py --convert-units "100 km to mi"
.\.venv\Scripts\python app.py --convert-currency 100 USD EUR
.\.venv\Scripts\python app.py --convert-tz "2026-06-13 14:30" Asia/Dubai America/New_York

.\.venv\Scripts\python app.py --convert-tz now Asia/Tokyo UTC   # "now" = real current instant

# Install / update deps (with the lock; torch file first, see Environment)
.\.venv\Scripts\python -m pip install -r requirements/torch-cuda.txt -c requirements/constraints.txt
.\.venv\Scripts\python -m pip install -r requirements.txt -c requirements/torch-cuda.txt
.\.venv\Scripts\python -m pip install -U "yt-dlp[default,deno]"

# Installer bootstrap: preview the pip plan / the GPU decision (no install)
.\.venv\Scripts\python installer\bootstrap.py --features all --torch auto --dry-run
.\.venv\Scripts\python installer\bootstrap.py --detect-gpu      # -> cpu | cu126 | cu130

# Tests (plain scripts, venv python)
.\.venv\Scripts\python tests\test_installer.py
.\.venv\Scripts\python tests\test_gui_smoke.py
.\.venv\Scripts\python tests\test_com_paths.py     # needs Word + PowerPoint
.\.venv\Scripts\python tests\test_headless.py      # loads every model; slow first run

# LEGACY — the old standalone one-folder exe (dist\Bu D3eij\Bu D3eij.exe).
# Releases ship the installer (installer\README.md, docs\DISTRIBUTION.md); this
# PyInstaller path and `Bu D3eij.spec` are unused by build.ps1/CI (audit A9-14) and
# kept only for reference. It would NOT bundle the deno binary, and the in-app
# "Update downloaders" refuses to run in a frozen build.
.\.venv\Scripts\pyinstaller --noconfirm --windowed --name "Bu D3eij" `
  --icon "AppLogo.ico" `
  --add-data "AppLogo.ico;." --add-data "DashboardLogo.png;." `
  --add-data "bud3eij_theme.json;." --add-data "assets;assets" `
  --add-data "assets/data/rates_seed.json;assets/data" `
  --collect-all customtkinter --collect-all tkinterdnd2 `
  --collect-all pptx --collect-all mammoth --collect-all markdownify --collect-all bs4 `
  --collect-data docx --collect-data pdf2docx `
  --collect-submodules pymupdf4llm --hidden-import tabulate `
  --collect-all yt_dlp `
  --collect-all rembg --collect-all onnxruntime --copy-metadata pymatting --copy-metadata rembg `
  --collect-all tokenizers --collect-all rapidocr `
  --collect-all demucs --collect-all torch --collect-all torchaudio `
  --collect-all sounddevice --copy-metadata torch `
  --collect-all spandrel --collect-all transformers --collect-all timm `
  --collect-all kornia --collect-all torchvision `
  --collect-all pint --collect-all tzdata --collect-all qrcode `
  --exclude-module pymupdf.layout --exclude-module rapidocr_onnxruntime `
  --hidden-import win32timezone app.py
```

> **v4.2 Nexus (utilities) build note — already applied above:**
> `--collect-all pint` (its unit-definition data file isn't picked up by static
> analysis), `--collect-all tzdata` (the IANA zone database — Windows has none),
> and `--collect-all qrcode`. The ECB seed snapshot is bundled with
> `--add-data "assets/data/rates_seed.json;assets/data"` (belt-and-suspenders —
> `--add-data "assets;assets"` already sweeps it in, but the explicit flag
> documents the dependency). **No ML models** — nothing downloads into
> `~/.bud3eij/models/`; the only writable cache is `~/.bud3eij/nexus/rates.json`
> (the in-app **Refresh**), and the app converts offline from the seed without it.

> **v4.1 Marquee GPU models build note — already applied above:**
> `--collect-all spandrel/transformers/timm/kornia/torchvision` cover the new
> upscaler loader and the BiRefNet_HR path (transformers needs its data files;
> BiRefNet's pinned remote code imports timm + kornia + torchvision at
> runtime). The UltraSharp V2 weights (~28 + ~133 MB) download SHA-256-verified
> into `~/.bud3eij/models/`; BiRefNet_HR (~444 MB + code, revision-pinned)
> lands in `HF_HOME = ~/.bud3eij/models/hf` — none are bundled.

> **v4.0 Sonara (stem splitter) build note — already applied above:**
> `--collect-all demucs` (it ships `remote/*.yaml` model manifests),
> `--collect-all torch --collect-all torchaudio --copy-metadata torch` (the CUDA
> DLLs ride inside `torch/lib` — the exe folder grows to **~6 GB** and the build
> takes much longer; this is a personal build, disk-only cost), and
> `--collect-all sounddevice` (bundles the PortAudio DLL). The Demucs
> checkpoints (4 × ~80 MB) are **not bundled** — they download once via
> torch.hub into `TORCH_HOME = ~/.bud3eij/models/torch` (set by
> `bud3eij/sonara.py` before the lazy demucs import).

> **v3.2 Vanguard tools (OCR + font ID) build note — already applied above:**
> `--collect-all rapidocr` was added: Text Extraction uses the **`rapidocr`** pip
> package whose default models (PP-OCRv6 small det/rec + v2 cls as of the pinned
> rapidocr 3.9.1; PP-OCRv4 mobile when this note was written) and config YAMLs ship
> **inside the wheel** — collect-all bundles them, so OCR's Fast tier is fully
> offline in the exe. This does NOT conflict with `--exclude-module rapidocr_onnxruntime` (that's
> the *legacy* package name, kept excluded for the pymupdf.layout trap). What's The
> Font's model (`storia/font-classify-onnx`, ~64 MB + config) is **not bundled** —
> it downloads SHA-256-verified into `~/.bud3eij/models/fontid/` on first use
> (`fontid._ensure_file`), like the upscaler/Vanguard models.

> **v3.0 Vanguard (AI text detector) build note — already applied above:**
> `--collect-all tokenizers` was added: the detector tokenizes with the HF
> `tokenizers` (Rust) library, whose binary extension + data PyInstaller misses by
> static analysis. `onnxruntime`/`numpy` are already collected (rembg/upscaler), so
> nothing else changes. The DeBERTa-v3 ONNX model (~1.7 GB) + `tokenizer.json` are
> **not bundled** (keeps the exe lean) but **are now self-hosted** on the Hugging Face
> Hub (`_BASE_URL` in `vanguard.py`) and **download on demand**, SHA-256 + exact-size
> verified, into `~/.bud3eij/models/vanguard/` — same pattern as fontid/upscale (launch
> prep, 2026-06-15). `_ensure_file` still prefers a `_MEIPASS` bundle → dev `vanguard_model/`
> → cache before downloading.

> **v2.0 Background Remover (rembg) build notes — already applied above:**
> - **rembg needs `onnxruntime` at runtime**, so the old `--exclude-module
>   onnxruntime` was removed and `--collect-all rembg --collect-all onnxruntime`
>   added.
> - **Keep** `--exclude-module pymupdf.layout` and `--exclude-module
>   rapidocr_onnxruntime` — `pymupdf.layout` (NOT onnxruntime) is the real PDF→MD
>   trap-fix, so dropping only the onnxruntime exclude keeps PDF→MD structure-aware.
> - **`--copy-metadata pymatting` is required:** rembg imports `pymatting` at
>   import time, and `pymatting/__init__.py` calls `importlib.metadata.version(...)`
>   on itself — without its dist-info the frozen exe dies with *"No package metadata
>   was found for pymatting"*. (`--collect-all` copies code/data but NOT metadata.)
>   `--copy-metadata rembg` is kept defensively.
> - **The u2net model is NOT bundled** (mirrors the ffmpeg decision): rembg
>   downloads `%USERPROFILE%\.u2net\u2net.onnx` (~176 MB) on first use and caches
>   it. To make the exe fully offline on a fresh machine, add
>   `--add-data "%USERPROFILE%\.u2net\u2net.onnx;u2net"` and point `U2NET_HOME` at
>   that bundled dir before importing rembg.

## Verifying changes
- **In-repo test scripts (`tests/`, added v3.1):** plain scripts (no pytest) —
  each prints OK/FAIL lines and exits non-zero on failure. Run with the venv
  python: `tests\test_headless.py` (format model, conversions incl. animated
  GIF, ffmpeg error truncation, upscaler fits/overwrite/SR-threshold,
  bg-remover overwrite, vanguard scoring, OCR text extraction, font ID,
  sonara stem split + StemPlayer mix math, **v4.2 nexus** (units incl.
  temperature, currency math + inverse against a stubbed rate table, tz offset +
  day rollover, Wi-Fi/vCard payloads, `make_qr`→PNG that decodes back via cv2,
  SVG recolour),
  history validation — loads the Vanguard + Demucs models, so the first run is
  slow), `tests\test_gui_smoke.py` (all
  frames + the v3.1 widgets/counters + the v3.2 Vanguard switcher/panels + the
  v4.0 Sonara page/stub-player toggles + the **v4.2 Nexus** switcher/category
  swaps + live conversion + QR type swap),
  `tests\test_com_paths.py` (direct-Word
  DOCX→PDF incl. the no-WINWORD-leak check and (v4.5) a password-protected docx
  that must fail within 90 s without leaking WINWORD, owned-PowerPoint PPTX→PDF;
  needs Office installed), and `tests\test_installer.py` (bootstrap plan order and
  flags, `pick_torch` cases, torch-file labels/index option, constraints/base.txt
  invariants, end-to-end dry runs, the `.iss` wiring incl. `AppVersion ==
  APP_VERSION`). **v4.5 baseline:** test_installer 55, test_gui_smoke 134,
  test_com_paths 7, test_headless 204 — all passing (the hardware gating added
  18 headless + 6 GUI checks, all on a faked `hardware._SCAN`). v4.5 added checks for
  EXIF/CMYK/16-bit/alpha images, Arabic/CJK TXT→PDF, nested DOCX tables, PPTX
  groups, the cancel paths, run tokens, the Vanguard emoji highlight, the Time
  Zone default, ASCII in a Core-only install, Batch cancel, and a "removed deps
  stay unused" guard (no runtime import of reportlab/pdfplumber/ffmpeg-python).
- **Conversions (headless, ad-hoc):** `import app`, generate samples (PIL image,
  a PyMuPDF-built PDF — not reportlab, which is no longer a dep —, python-docx
  DOCX, `wave` WAV, ffmpeg for MP4) in a temp dir, call
  `app.convert_file(src, target)`, and assert the output exists/opens.
  Run with the venv python; prepend the ffmpeg bin to PATH first.
- **GUI:** construct `app.App()`, call `update()`, switch frames via
  `show_frame(...)`, then `after(300, destroy); mainloop()`.
- **Installer:** `tests\test_installer.py` + a `--dry-run`; the real gate is a
  clean **Windows Sandbox** run of the compiled setup (`installer\test-sandbox.ps1`)
  — not yet done for v4.5.0.
- **Frozen exe (legacy PyInstaller build only):** run
  `dist\Bu D3eij\Bu D3eij.exe --convert <file> <fmt>` (and `--remove-bg <image>`,
  `--download <url> <fmt>`) and check the output file (proves bundled
  modules/data work, not just startup).

## Architecture / key code
**Where things live (after the v2.2 package split):** the pure logic is in the
`bud3eij/` package — `formats.py` (format model, helpers, `ConversionError`,
`Cancelled`, and the shared image helpers `open_image`/`flatten`/`has_alpha`/
`contrast_bg`), `device.py` (v4.5 — torch device pick + CUDA cache release),
`converters.py` (`convert_file` + every document/image/AV converter),
`youtube.py` (`download_youtube`), `background.py` (`remove_background` +
`BG_MODELS`), and (v4.2) `nexus.py` (the Nexus utilities — currency/units/tz
converters + QR builders). `app.py` holds the GUI (`App`, `GradientButton`, palette/icons),
the Recent-history store (`load_history`/`save_history`), the CLI (`_run_cli`),
and `main()`, and it re-exports the package functions (so `app.convert_file`,
`app.remove_background`, etc. still resolve). Converters still **import heavy deps
lazily** inside each function — keep that. The bullets below describe behaviour and
still apply; only the file a function lives in changed.
- **Format model:** `IMAGE_EXTS`/`DOC_EXTS`/`PRESENTATION_EXTS`/`AV_EXTS`, and
  `CONVERSIONS` (input ext → list of valid targets). `md` is an **output-only**
  format (it has no `CONVERSIONS` key); `txt` is both an input
  (`txt → pdf/docx/md`) and an output. `compatible_targets()` drives the UI's
  "Convert to" options — **a missing `CONVERSIONS` key is exactly why a format
  shows "Unsupported"** (the v3.0 `.txt`-input bug: `txt` was an output target but
  had no key, so it was rejected as input). Add new conversions here AND in the
  `convert_file` dispatch.
- **Dispatch:** `convert_file(src, target)` validates against `CONVERSIONS`,
  computes a non-clobbering output path with `unique_path()` (saves next to the
  source; never overwrites — adds ` (n)`), and routes to the right converter.
  **`tif` is an input alias of `tiff`** (v3.1) — present in `IMAGE_EXTS`,
  `CONVERSIONS`, `PILLOW_FORMAT`, and `EXT_ICON`.
  **Overwrite exception (v3.1):** `remove_background`/`upscale_image`/
  `save_ascii`/`save_stem`/`save_qr` take `overwrite=True`, used by the GUI when the
  path came from `asksaveasfilename` (the dialog already confirmed replacing);
  auto-named outputs still never clobber. **v4.5 (A3-05/A8-12/A4-11):** when a tool
  has to *rewrite* the requested suffix (e.g. `.jpg` asked of the bg remover → `.png`),
  that new path was never confirmed, so it goes through `unique_path` again — the
  rule is `if rewritten or not (overwrite and out_path)` (`save_stem`:
  `rewritten or not overwrite`). Only the exact confirmed path is ever replaced.
- **Shared image helpers (`formats.py`, v4.5 — A6-02/A6-03/A7-02…04):** every tool
  opens still images through **`open_image(src)`**: EXIF transpose (phone photos
  store sideways pixels), CMYK → RGB, 16/32-bit int and float greyscale
  (`I;16*`/`I`/`F`) → 8-bit `L` *scaled* (a bare `convert()` clips them to
  near-white); transparency is **kept**. Only the current frame comes back, so
  animated paths must not use it. **`flatten(img, bg=white)`** composites any
  alpha onto `bg` (a bare `convert("RGB")` exposes whatever colour transparent
  pixels store — usually black). **`has_alpha`** covers RGBA/LA/PA/P+`transparency`.
  **`contrast_bg(img)`** returns black when the opaque pixels are mostly light
  (weighted luminance > 140), else white — used by Font ID, Image → Prompt and
  ASCII Art's .txt/mono output (`_grid(bg=None)`; the colour render keeps its black
  canvas) so white-on-transparent artwork doesn't vanish into a white flatten (a
  v4.4→v4.5 regression caught at integration). Conversions keep the conventional white.
  **`Cancelled(ConversionError)`** is the cooperative-cancel exception: usually
  raised from a progress callback; callers treat it as a silent stop, and any code
  with a fallback (the upscaler's Lanczos path, the TikTok hdplay→play loop) must
  **re-raise it, never swallow it**.
- **Converters:** `convert_image` (Pillow via `open_image`), `pdf_to_txt`
  (`_pdf_text` — PyMuPDF `page.get_text()`, 61–93× faster than the old pdfplumber),
  `pdf_to_md` (pymupdf4llm, `_pdf_text` fallback), `pdf_to_docx` (pdf2docx),
  `docx_to_txt` (`_docx_text`), `docx_to_md` (mammoth→HTML + markdownify→MD),
  `docx_to_pdf` (`_docx_to_pdf_word` → `_write_text_pdf(out, [("", _docx_text(src))])`
  fallback), `txt_to_pdf` (`_write_text_pdf`, monospace), `txt_to_docx`
  (python-docx; XML-illegal control chars stripped per line), `txt_to_md`
  (verbatim copy via `_read_text`), `pptx_to_md`/`pptx_to_txt` (python-pptx),
  `pptx_to_pdf` (`_pptx_to_pdf_powerpoint` COM → `_pptx_to_pdf_text` fallback,
  one page per slide), `convert_av` (ffmpeg via `subprocess`). Each **imports its
  heavy deps lazily** inside the function for fast startup — keep this pattern.
  **reportlab, pdfplumber and ffmpeg-python are gone** (v4.5) — don't reintroduce
  them; `vanguard.py` imports `_read_text`/`_pdf_text`/`_docx_text` from here, so
  keep those names. Details:
  - `convert_image` keeps **animation** when the source has `n_frames > 1` and the
    target supports it (gif/webp/tiff/png → `save_all=True`; that path is untouched
    by v4.5, so it still saves WebP at Pillow's lossy q80 — A6-14). Stills: jpg/
    jpeg/bmp `flatten` onto white; gif goes through **`_gif_ready`** (hard-edged
    alpha → quantize to 255 colours + index 255 transparent; any semi-transparent
    pixel → flatten onto white); a P+transparency image → RGBA for tiff (TIFF drops
    a palette's transparency index); png/webp keep alpha. JPEG saves at
    **quality=92**; WebP is **lossless** from png/bmp/gif/tiff/tif sources, else
    quality=90. The ICC profile is `info.pop`ped (PNG/TIFF savers otherwise fall
    back to `info["icc_profile"]`) and re-added **only when its colour space
    (header bytes 16:20) matches the output mode** (`GRAY` for 1/L/LA, else
    `RGB `) — so a CMYK profile never rides on the RGB result. Known cost: 16-bit
    greyscale → png/tiff now comes out 8-bit.
  - **`_write_text_pdf(out, sections, mono=False)`** (A6-04) renders through a
    **PyMuPDF `Story` + `DocumentWriter`** (HarfBuzz shaping + bidi, MuPDF's
    built-in Noto/Droid fallback fonts, so Arabic and CJK are real glyphs, not
    boxes). Each `(title, body)` section starts a page; **one `<p dir="auto">` per
    line** so an Arabic line right-aligns and an English one doesn't; CSS
    `white-space: pre-wrap` + `overflow-wrap: break-word`; tabs expanded to 8;
    XML-illegal control chars stripped (`_XML_ILLEGAL`); blank lines become
    `&#160;`; fonts are subset on save (a CJK file ~54 KB instead of ~4 MB).
    **The Tahoma span:** when `%WINDIR%\Fonts\tahoma.ttf` exists, Arabic letter runs
    (`_ARABIC_RUN`) are wrapped in a span set in Tahoma (loaded via
    `pymupdf.Archive`), because MuPDF's built-in Noto Naskh *renders* correctly but
    maps lam / lam-alef to wrong code points, breaking copy/search. Only the letters
    are wrapped — Tahoma's space would extract as NBSP. Basic Arabic letters
    round-trip; some ligatures (e.g. the Allah ligature), Arabic-Indic digits and
    Extended-A letters still may not. Without Tahoma it falls back to the built-ins
    (renders fine, extracts wrong). Known cost: layout is quadratic on one huge
    unbroken token (a 200 KB line with no spaces ≈ 24 s).
  - **`_read_text`** (A6-05) reads bytes: a UTF-16 LE/BE BOM decodes as utf-16;
    else `utf-8-sig` (strips a UTF-8 BOM), then `locale.getpreferredencoding(False)`
    (e.g. cp1256 on Arabic Windows), then cp1252 with `errors="replace"`. Newlines
    are normalised to LF (bytes decoding does no universal newlines — without it md
    output would get `\r\r\n`).
  - **`_docx_text`** (A6-12) walks `Document.iter_inner_content()` in document order
    via the recursive `_block_lines`: paragraphs → text, each table row → one
    tab-joined line, cells recurse (nested tables kept). **`_iter_shapes`** (A6-13)
    recurses into pptx `GroupShape` (an `isinstance` check — `shape_type` can raise);
    `_slide_title` returns the title (soft line breaks `\v` → space) or "Slide N"
    plus the title's `shape_id`; `_slide_text` returns each shape's text with tables
    as tab-separated rows; `pptx_to_md` guards `notes_text_frame is None`.
  - `_docx_to_pdf_word` is **direct Word COM** (see Conventions — never reintroduce
    docx2pdf).
  - **`convert_av`** (A6-06) runs `[ffmpeg, -hide_banner, -nostdin, -nostats, -y,
    -i, <abs src>, (-vn for mp4 sources), -acodec libmp3lame -b:a 192k |
    -acodec pcm_s16le, <abs out>]` via `subprocess.run(capture_output=True,
    creationflags=CREATE_NO_WINDOW)` — without the flag, the installer's pythonw
    launcher pops a console window per conversion. The exe is
    `shutil.which("ffmpeg", path=ensure_ffmpeg())`; paths are absolute so an output
    named `-x.mp3` can't parse as a flag; an `OSError` launching becomes
    `ConversionError`. Error contract unchanged: the **full stderr** goes to
    stderr, only the last 3 non-empty lines (` · `-joined, ≤400 chars) are raised as
    `ffmpeg failed: …` so the GUI status label can't be flooded.
- **YouTube download:** `download_youtube(url, fmt, out_dir, progress_hook,
  compatible=False)` (yt-dlp, lazy import) — `fmt` is `mp3` (FFmpegExtractAudio
  192 kbps) or `mp4` (`bestvideo+bestaudio`, `merge_output_format=mp4`). Needs
  ffmpeg. Not part of `convert_file` (it has no source file); the GUI **YouTube**
  page (`_build_youtube` + `on_youtube_download`/`_youtube_worker`/`_yt_hook`) and
  the `--download URL FORMAT` CLI both call it. Output folder is asked
  per-download (filedialog, remembers the last folder); results go through
  `add_history`. v3.1: the mp4 path adds an **`FFmpegVideoRemuxer`** postprocessor
  (`preferedformat` — yt-dlp's spelling) so a single-file webm-only download still
  lands as `.mp4`; `_yt_hook` is **throttled to ≥100 ms** between UI posts
  (yt-dlp fires per network block — unthrottled it floods the Tk event queue).
  **v4.5 (A6-01, A6-08, A3-07/A6-09/A9-03, A6-10):**
  - **outtmpl `%(title).150B [%(id)s].%(ext)s`, no `restrictfilenames`** — that
    flag turned every non-Latin title into `_`, so a second Arabic-titled download
    returned/overwrote the first. The id keeps names unique; yt-dlp's Windows
    sanitiser still swaps out `<>:"|?*`. The result path is **`_saved_path`**:
    `info["requested_downloads"][-1]["filepath"]`, falling back to
    `prepare_filename()` (+suffix), else `ConversionError`.
  - **Playlists/channels are rejected:** `_probe_single(ydl, url)` runs
    `extract_info(download=False, process=False)`, follows up to 3 `url`/
    `url_transparent` hops, and raises *"That link is a playlist or channel…"* for
    `playlist`/`multi_video` (`noplaylist` only covers `watch?v=…&list=…`). The
    probe is then passed to `ydl.process_ie_result(…, download=True)`, so a
    normal video is still extracted once. When any hop was `url_transparent`
    (clips/embeds) it returns the **outer** dict so yt-dlp merges `section_start`/
    `end` itself — returning the inner one downloaded the whole video.
  - **`_base_opts(ffmpeg_dir)`** (shared with the TikTok fallback):
    `ffmpeg_location`, `quiet`, and a `_Log` logger that drops debug chatter and
    prints **warnings/errors to stderr → `app.log`** (the old `no_warnings` hid
    why formats went missing). When the pip **`deno`** package is installed it
    sets `js_runtimes={"deno": {"path": deno.find_deno_bin()}}` — YouTube now
    needs a JS runtime, and without it formats silently disappear.
  - **`compatible=True`** (mp4 only; GUI switch "Compatible (H.264)") sets
    `format_sort=["vcodec:h264", "res", "acodec:aac"]` — the best codec *no better
    than* H.264, so AV1/VP9 is only used when no H.264 exists (it never fails).
  - **`update_downloader() -> str`** runs `<python.exe> -m pip install -U
    "yt-dlp[default,deno]" --no-cache-dir` (`YTDLP_SPEC`; the sibling `python.exe`,
    since pythonw has no console streams for pip) with `CREATE_NO_WINDOW`,
    `stdin=DEVNULL` and a 900 s timeout; **never `-c constraints.txt`** (the lock
    leaves yt-dlp and its deps unpinned on purpose). Returns "updated to X. Restart
    Bu D3eij to use it." / "already up to date (X)."; raises `ConversionError` with
    the last 3 pip lines (full log → stderr) and refuses in a frozen build. A
    restart is needed — yt-dlp loads extractor modules lazily, so new files on disk
    under an old in-memory core can break. The Tools **Update downloaders** button
    (`_update_downloaders` → `_update_dl_worker` → `_update_dl_done`) refuses while
    `_active_jobs > 0`.
  - `formats.Cancelled` is re-raised unchanged.
- **TikTok download (v4.4):** `download_tiktok(url, mode, out_dir, progress_hook)`
  in `bud3eij/tiktok.py` (lazy import) — SnapTik-style, **no watermark**. `mode` is
  `"media"` or `"mp3"`; the post type (video vs photo) is **auto-detected**. Primary
  engine is a TikTok **resolver API** (tikwm) returning the direct no-watermark
  video URL (`hdplay`, then `play` — **`wmplay` is never used**, not even as a
  fallback, since v4.5/A6-16), the photo `images` array, and the `music` track —
  fetched straight via stdlib `urllib` (emitting yt-dlp-shaped progress dicts so the
  GUI hook is unchanged). **v4.5 hardening:** `_resolve` sends tikwm only
  `urlsplit(url)._replace(query="", fragment="")` (short links keep their code in
  the path; tracking params never leave — A6-17), and the GUI card says links go
  through tikwm.com. Every media fetch goes through **`_open(url, kind)`**:
  relative paths resolve against the resolver host, anything not **https** is
  refused before a request, and a response whose Content-Type isn't `kind/*` or an
  octet-stream (an HTML/JSON error page) is rejected. `_http_download` deletes the
  partial file and re-raises `ConversionError`/`Cancelled` unchanged.
  **yt-dlp is an automatic fallback** (`_ytdlp_fallback`, built on youtube's
  `_base_opts`/`_saved_path`/`_probe_single` — so a profile/collection link is
  refused instead of downloading the whole account) for when the resolver is
  unreachable — but TikTok's yt-dlp web extractor is frequently broken upstream
  ("can't extract universal data for rehydration"), which is exactly why the
  resolver is primary. (If the resolver answers but both hdplay and play fail to
  download, the error is raised; the fallback doesn't run.) Returns the saved
  **file** (video/mp3) or, for a photo post, the **folder** its images landed in.
  Sits outside `convert_file`/`CONVERSIONS`. GUI **TikTok** page (`_build_tiktok` +
  `on_tiktok_download`/`_tiktok_worker`/`_tt_hook`, a **Media / MP3** segmented
  toggle) mirrors the YouTube page; results go through `add_history`. No pip dep of
  its own (urllib/json are stdlib; yt-dlp comes with Core; ffmpeg is fetched on
  demand by `ensure_ffmpeg()`). Nav icon reuses
  `music`. CLI: `--tiktok URL [media|mp3]`.
- **Marquee = a multi-tool image-editing page (tool switcher added v2.3, now 4
  tools).** `_build_marquee` is a shared `_section_header` + a
  `CTkSegmentedButton` (`self.mq_tool`: "Background Remover" / "Upscaler" /
  "Image → Prompt" / "ASCII Art") + a container holding four self-contained
  panels (`_build_mq_bgremover`, `_build_mq_upscaler`, `_build_mq_imageprompt`,
  `_build_mq_ascii`), swapped by `_show_mq_tool` (grid/grid_remove). Each panel
  keeps its own drop zone, controls, progress bar, and status, with its own
  `mq_*`/`up_*`/`ip_*`/`asc_*` attrs and handlers. Add the next image tool as a
  fifth value + `_build_mq_<tool>` panel — and a `features.MARQUEE_TOOL_SENTINELS`
  entry. **Per-tool gating (v4.5, A6-18):** the switcher and the panels are built
  only for `features.marquee_tools()` (installed tools, in switcher order), and the
  bg-remover QUALITY tiers only for `features.bg_tiers()` (default Mid if present).
  So a **Core-only install still shows Marquee with just ASCII Art** (the
  installer advertised it, but the old whole-section gate hid it). The header
  subtitle is deliberately generic ("Image editing — pick a tool below.") so it
  never names a tool that isn't installed.
- **Marquee → Background Remover (v2.0, model selector in v2.1):**
  `remove_background(src, out_path=None, model="isnet-general-use")` (rembg, lazy
  import) opens the image, runs the chosen rembg model, and saves a transparent
  **PNG** (output is always PNG — the only listed image format that keeps alpha).
  Like `download_youtube` it sits **outside** `convert_file`/`CONVERSIONS` (no
  target-format choice). Sessions are cached per model in the module-level dict
  `_REMBG_SESSIONS` (each model loaded once). **v2.1** added a **QUALITY** tier
  selector (`CTkSegmentedButton`) mapped by `BG_MODELS` (top of module):
  **Flash** = `u2netp` (fastest, ~4.7 MB), **Mid** (default `DEFAULT_BG_TIER`) =
  `isnet-general-use` (balanced) — both rembg/onnx, downloading their `.onnx`
  into `~/.u2net/` on first use. **Omega was upgraded in v4.1** to
  **`birefnet-hr`** = the official **BiRefNet_HR** (MIT, ZhengPeng7/BiRefNet_HR)
  on **torch CUDA** fp16 at 2048², loaded via `transformers`
  `AutoModelForImageSegmentation(trust_remote_code=True)` with a **pinned
  revision** (`BIREFNET_HR_REVISION`); weights+code cache in
  `HF_HOME = ~/.bud3eij/models/hf`. **v4.5 (A7-01):** the device comes from
  `pick_device()` *first* and `from_pretrained` gets `dtype=torch.float16` on CUDA,
  **`torch.float32` on CPU** — the fp16 weights + fp32 input crashed Omega on every
  CPU-only machine. 2048² fp32 on CPU peaks at **17.3 GB RAM** (measured), so
  `hardware.require("omega")` refuses it below 24 GB (see "Hardware gating"). The
  forward runs under `torch.inference_mode()`, then `free_cuda()` (one Omega run
  used to leave 8.3 GB of an 8.6 GB card reserved — A7-06). Inputs: Omega gets
  `flatten(open_image(src))`, rembg tiers get `open_image(src).convert("RGBA")`
  (EXIF-upright). `remove_background` imports rembg on every tier, so the Omega
  feature sentinel includes rembg too. Measured: keeps individual hair strands
  that Flash deletes outright; ~1.4 s warm on the 3070 Ti (~8 s first load).
  RMBG-2.0 scored higher overall in published benchmarks but is **gated behind
  a HF account** — rejected (no-accounts rule); BiRefNet_HR beats it on hair.
  The bg-remover panel (`_build_mq_bgremover` + `_on_mq_model_change`/
  `on_marquee_drop`/`browse_marquee`/`set_marquee_file`/`on_marquee_remove`/
  `_marquee_worker`/`_marquee_done`) validates the drop is an image (`IMAGE_EXTS`),
  asks the output path per-run via `asksaveasfilename` (defaults `<stem>_no-bg.png`),
  shows a **filling (determinate) progress bar** while the worker thread runs, and
  records the result via `add_history`. Because rembg's `remove()` has no progress
  callback, the bar is an **eased simulated fill** (`_fill_start(bar)`/`_fill_tick`/
  `_fill_stop(bar)` — generalised per-bar in v3.2, also used by the Vanguard OCR and
  font panels): a timer creeps the bar toward ~90% while the worker runs and snaps
  it to 100% on success — a filling bar, not the old back-and-forth one. Nav icon
  reuses the bundled `assets/ui/sparkles.png`. v3.1: `remove_background` gained
  `overwrite` (see Dispatch bullet) and `unload_models()` (clears
  `_REMBG_SESSIONS`; wired to the Tools "Unload AI models" button).
- **Marquee → Image Upscaler (v2.3; engine replaced in v4.1):**
  `upscale_image(src, out_path=None, target="2K", model="Fast",
  fit="letterbox")` in `bud3eij/upscale.py` (lazy import) super-resolves a
  low-quality image with **Kim2091's UltraSharp V2** models loaded through
  **spandrel** on **torch CUDA** (auto CPU fallback). Runs enough ×4 passes
  (tiled, capped at ×16) to exceed the fitted size, then Lanczos-fits +
  **letterboxes** to the exact `TARGETS` resolution (1080p 1920×1080 / 2K
  2560×1440 / 4K 3840×2160) — output is always exactly W×H. Always saves (PNG
  default; honours a chosen `.jpg`/`.webp`), via `unique_path`. Falls back to
  Lanczos if the model can't load (never hard-fails). **QUALITY tiers** in
  `UPSCALE_MODELS` (`DEFAULT_UPSCALE_TIER = "Fast"`): **Fast** =
  `4x-UltraSharpV2_Lite` (RealPLKSR, ~28 MB), **Max** = `4x-UltraSharpV2`
  (DAT-2, ~133 MB). **Chosen by a measured A/B** (PSNR on degraded test
  renders + visual crops): Lite beat the old ONNX *Max* by ~1.8 dB at a
  fraction of its time, full V2 by ~2.6 dB; SPAN models (ClearReality) were
  faster but artifact-prone, and HAT-L was slower AND worse — don't revisit
  without re-measuring. **Licence:** *both* tiers are CC BY-NC-SA 4.0
  (non-commercial). That's fine while the app is free; OVERHAUL_PLAN D3 proposes an
  A/B against 4xNomos2 (CC-BY). Models cached per tier in `_UPSCALE_SESSIONS` (loaded
  via `spandrel.ModelLoader`, device remembered on the model object); each
  downloads once to `~/.bud3eij/models/` (or a bundled copy via
  `sys._MEIPASS`). GUI panel `_build_mq_upscaler` + `_on_up_model_change`/`on_upscale_drop`/
  `browse_upscale`/`set_upscale_file`/`on_upscale_run`/`_upscale_worker`/
  `_set_up_progress`/`_upscale_done`; **QUALITY** (`self.up_model`, Fast/Max) +
  **TARGET** (`self.up_target`, 1080p/2K/4K) `CTkSegmentedButton`s. **Real filling
  progress bar + live %:** `upscale_image` takes an optional `progress(frac)` callback
  — it plans the per-pass tile count up front and reports `tiles_done/total` (reserving
  the tail for the fit/save step, ending at 1.0); `_upscale_worker` marshals each
  fraction back via `self.after(0, self._set_up_progress, …)`, which sets the bar and
  shows `Upscaling to <target> with <tier>…  N%`. (CPU SR is slow, esp. Max → 4K, so
  the live bar matters.) CLI: `--upscale FILE [TARGET]` (uses the Fast tier).
  **v3.1 changes:** `UPSCALE_MODELS` values are now **4-tuples** `(filename, url,
  blurb, sha256)` — the blurb stays at index 2; downloads stream via `urlopen`
  with a **30 s socket timeout** and are **SHA-256-verified** (mismatch → delete +
  clear error). `fit` is now real: `"letterbox"` (pad, default) or `"crop"`
  (cover + center-trim), exposed as the **FIT** segmented (`self.up_fit`,
  Pad/Crop via `App.UPSCALE_FITS`). SR is **skipped below `_SR_MIN_GAIN`
  (1.25×)** — a full ×4 pass then a Lanczos *down*scale costs minutes + ~GB RAM
  for a near-identical result. Also gained `overwrite` + `unload_models()`.
  **v4.5 changes:**
  - Device via `pick_device()`; `_run_tile` runs under `torch.inference_mode()`;
    `free_cuda()` after the run.
  - **Both** the planning loop and the run loop use `while fit_scale / factor >
    _SR_MIN_GAIN and passes < _MAX_PASSES` (A7-09). The second ×4 pass used to
    ignore it: 14× the work for a 1.1× gain.
  - **Alpha is kept for `.png`/`.webp`.** The RGB is upscaled, the alpha is
    Lanczos-resized to the SR size and fitted with the same fitter (letterbox bars
    become transparent), and the result is saved as RGBA. JPEG flattens onto white
    first.
  - **Cancellable:** a `progress` callback may raise `formats.Cancelled`.
    `except Cancelled: raise` sits **before** the Lanczos-fallback catch-all, and the
    final `progress(1.0)` fires just before the write (the last cancel point), so a
    cancelled job never saves anything. The GUI's progress closure raises it when
    `run != self._up_run`.
  - The GUI's size check reads the EXIF Orientation tag (5–8 → swap width/height)
    without decoding the image, so portrait phone photos report the right size.
- **Marquee → Image → Prompt (v4.3):** `image_to_prompt(src, mode="Detailed",
  progress=None)` in `bud3eij/imageprompt.py` (lazy import) describes an image as
  a detailed text-to-image prompt (subject/setting/style/lighting/colour/
  composition). Runs **Qwen2-VL-2B-Instruct** (`Qwen/Qwen2-VL-2B-Instruct`,
  Apache-2.0, **ungated**, ~4.4 GB) on **torch CUDA** in **bf16** (~5–6 GB peak,
  fits 8 GB), loaded once via `from_pretrained` (model + `AutoProcessor`) into
  `HF_HOME = ~/.bud3eij/models/hf` with a **pinned `QWEN_REVISION`**; vision
  tokens bounded via the processor's `min_pixels`/`max_pixels` so a big image
  can't blow the budget. Cached in module globals `_MODEL`/`_PROCESSOR`/`_DEVICE`
  + `unload_models()` (Tools button). It's a **first-class transformers model
  (NO `trust_remote_code`)** → compatible with the `transformers>=5` pin and
  needs **no new dep/collector** (transformers/torch/torchvision already
  bundled). **`PROMPT_MODES`** (`DEFAULT_PROMPT_MODE = "Detailed"`) maps a free
  **DETAIL** mode (Concise / Detailed) to the *instruction string* handed to the
  model — same model, no tier. Sits **outside** `convert_file`/`CONVERSIONS`;
  produces text (copied to the clipboard), **no file output, no `add_history`**.
  GUI panel `_build_mq_imageprompt` (attrs `ip_*`, file `self.iprompt_file`)
  **mirrors the Vanguard OCR panel** (`_on_ip_mode_change`/`on_ip_drop`/
  `browse_ip`/`set_ip_file` via `_set_image_file`/`on_ip_run`/`_ip_worker`/
  `_ip_done` (custom — no history)/`_ip_copy`/`reset_imageprompt`): drop zone →
  DETAIL segmented (`self.ip_mode`) → **Describe Image** GradientButton →
  eased-fill progress → results card (read-only textbox + Copy to clipboard).
  Panel icon `assets/ui/type.png`. CLI: `--image-prompt FILE [Concise|Detailed]`.
  **Florence-2 was the original choice and was dropped** — its
  `trust_remote_code` config (`configuration_florence2.py`) crashes on
  transformers 5.x (`Florence2LanguageConfig` has no `forced_bos_token_id` —
  generation attrs moved out of `PretrainedConfig`); don't reintroduce it without
  re-verifying against the installed transformers. Moondream2 (also remote-code)
  and BLIP-large (native but too terse) were the documented fallbacks; Qwen2-VL
  beat both (native + instructable + detailed). **Do not downgrade transformers**
  to revive Florence-2 — it would break BiRefNet/the other 5.x paths.
  **v4.5:** `from_pretrained(..., dtype=…)` (not the deprecated `torch_dtype=`).
  It uses bf16 on CUDA and **fp32 on CPU (13.0 GB peak RAM, measured)**; the
  device comes from `hardware.require("imageprompt")`, which refuses the CPU path
  below 16 GB and checks free disk before the 4.4 GB download (`model_is_cached()`). The image is opened and flattened (`contrast_bg`, so white-on-
  transparent text stays visible) *before* `_load()`, so a bad image fails before
  the 4.4 GB download. `generate` runs under `inference_mode` + `free_cuda()`.
  The planned move to Qwen3-VL-2B (OVERHAUL_PLAN Phase 0 "cheap wins") was
  **deferred** until an A/B test.
- **Marquee → ASCII Art (v4.3):** `image_to_ascii(src, width=120, invert=False)`
  (plain text for preview/copy/`.txt`) and `save_ascii(src, out_path, *,
  width=120, invert=False, color=False, overwrite=False)` in `bud3eij/asciiart.py`
  — **pure PIL+numpy, no model, no download, instant, fully offline**. Maps
  luminance onto the `RAMP` (brightest→darkest) at `width` columns with a ~0.5
  vertical `ASPECT` correction (chars are ~2× tall); `_grid()` is the shared
  helper returning the char/colour ndarrays. `.txt` writes the text; `.png`
  renders a **fixed character-cell grid** (cell sized to the widest ramp glyph of
  `ImageFont.load_default(size=…)` so columns align regardless of font
  proportionality), `color=True` tints each glyph from the source on black.
  **v4.5 (A7-05):** the colour PNG calls `_grid` with `invert != bool(color)`, so on
  its black canvas the dense glyphs mark *bright* pixels. It used to be
  luminance-inverted. Invert in colour mode now gives the old look. `_grid(…, bg=)`
  flattens transparency onto the render's own canvas colour: black for colour,
  white for the `.txt`/mono PNG. Otherwise a transparent cut-out became a wall of
  `@`. Images open via `open_image` (EXIF-upright).
  Honours the standard `overwrite`/`unique_path` contract. Sits **outside**
  `convert_file`/`CONVERSIONS`; **produces a file → uses `add_history`**. GUI
  panel `_build_mq_ascii` (attrs `asc_*`, file `self.ascii_file`): drop zone →
  **WIDTH** segmented (`self.ASCII_WIDTHS` 80/120/160/200) + **Invert** + **Colour
  (PNG)** `CTkSwitch`es → **Convert to ASCII** GradientButton (computes the
  preview) → eased-fill progress → results card (monospace preview textbox
  `wrap="none"` + **Copy** + **Save…**). Handlers `on_asc_drop`/`browse_asc`/
  `set_asc_file`/`on_asc_run`/`_asc_worker`/`_asc_done`/`_asc_copy`/`on_asc_save`
  (asks `.txt`/`.png` via `_ask_save("ascii_save")` → `_asc_save_worker`/
  `_asc_save_done` → `add_history`)/`reset_ascii`; the run stores `self._asc_opts`
  (width/invert) so Save matches the preview (colour read live). Panel icon
  reuses `assets/ui/sparkles.png`. CLI: `--ascii FILE [WIDTH]` (prints the text).
- **Vanguard = a multi-tool AI-text page (tool switcher added v3.2).** Same
  pattern as Marquee: `_build_vanguard` is `_section_header` + a
  `CTkSegmentedButton` (`self.vg_tool`: "AI Detector" / "Text Extraction" /
  "What's The Font") + a container of self-contained panels in `self.vg_panels`,
  swapped by `_show_vg_tool` (grid/grid_remove). The detector lives in
  `_build_vg_detector` (attrs `vg_*`), Text Extraction in `_build_vg_ocr`
  (attrs `vgo_*`), What's The Font in `_build_vg_font` (attrs `vgf_*`). Add the
  next text tool as a fourth value + `_build_vg_<tool>` panel.
- **Vanguard → AI Text Detector (v3.0):** `detect_ai_text(source, is_file=False,
  progress=None, on_download=None)` in `bud3eij/vanguard.py` (lazy import) estimates how likely text is
  AI-generated using **`desklib/ai-text-detector-v1.01`** (a DeBERTa-v3-large fine-tune,
  #1 open model on the **RAID** robustness benchmark) exported to ONNX and run on the
  already-bundled **onnxruntime** — *no PyTorch*. Tokenises with the light **`tokenizers`**
  (Rust) lib via the model's own `tokenizer.json` (verified byte-identical to HF's
  tokenizer). The text is split into ~3-sentence chunks (`_chunk_spans`, capped at
  `_MAX_CHUNKS=200` by merging more sentences on huge docs), **batch**-scored
  (`_score_chunks`, `_BATCH=8`) through sigmoid→P(AI); the **overall score** is a
  **scored-token-weighted** mean (v3.1 — `_score_chunks` returns `(probs, tokens)`;
  char-length weights let truncated mega-chunks dominate with unscored text)
  → `CONFIDENCE_TIERS` (Human / Likely Human / Uncertain / Likely AI
  / AI). Returns a GUI-agnostic dict (`score` 0-100, `tier`, per-chunk `spans` with char
  offsets + `p_ai`, `too_short`, `model`); chunks ≥ `FLAG_THRESHOLD=0.60` get highlighted.
  `extract_document_text` reads `.txt/.docx/.pdf` through **the converters' own
  readers** (`converters._read_text`/`_docx_text`/`_pdf_text` — so Vanguard sees the
  same text as a TXT conversion, tables included; v4.5 dropped its pdfplumber path).
  Like the other models it sits **outside** `convert_file`/`CONVERSIONS`. **Model export
  is a one-off dev step** (`_export_vanguard.py`, run in a throwaway `.venv_export` with
  torch — never the runtime venv): the custom head (backbone → attention-masked mean-pool →
  linear → 1 logit) is rebuilt and `torch.onnx.export`ed (`dynamo=False`) → **fp32, ~1.7 GB**
  `model.onnx`. **fp32 is the only viable format here:** it matched torch exactly
  (Δ=0.0000), but dynamic **int8** drifted +0.15 toward false positives and **fp16 won't
  load in onnxruntime** for this graph (`Cast`/`Clip` op-type mismatches) — both rejected.
  The 1.7 GB `model.onnx` + `tokenizer.json` are **not bundled** (keeps the exe lean) but
  **self-hosted on the Hugging Face Hub** (`VANGUARD_FILE_META` + `_BASE_URL` in
  `vanguard.py`) and **downloaded on demand** — SHA-256 + exact-size verified — into the
  cache `~/.bud3eij/models/vanguard/`, mirroring fontid/upscale (launch prep, 2026-06-15).
  `_ensure_file` checks, in order, a `sys._MEIPASS` bundle → a dev-local `vanguard_model/`
  → the cache (`_local_file(kind)`) → download. The download is **resumable** (HTTP
  Range, `.part` kept on failure; v4.3.3).
  **v4.5 (A4-06/A7-12):**
  - A module **`threading.Lock` (`_LOCK`)** wraps the lazy `_session`/`_tokenizer`
    init, including the download. Before, Reset + Detect during the first-run
    download started a second writer on the same `.part`.
  - **`on_download(done_bytes, total_bytes)`** is called after every 1 MB block:
    first for the 1.7 GB model, then for the 8.6 MB tokenizer, each with its own
    total. A `Cancelled` raised from it propagates without the retry loop and keeps
    the `.part`.
  - **`model_is_cached()`** (from `_local_file`) lets the GUI say "First run:
    downloading the ~1.7 GB detector model once…" instead of a silent "loading…".
  - fontid's `_config`/`_session` and ocr's `_engine` use the same lock pattern.
  - Known gap: `unload_models()` during a running detect resets `_INPUT_NAMES`.
  **Caveat (by design):**
  desklib catches AI text near-100% but over-flags some clean/simple/non-native *human*
  writing as AI — inherent to all detectors; the UI shows an estimate + disclaimer, never an
  accusation. GUI panel `_build_vg_detector` (was `_build_vanguard` before the
  v3.2 switcher; paste `CTkTextbox` + Upload/
  drag-drop, **Detect AI Text** button, determinate progress + live %, results card with big
  score %, tier chip, a read-only textbox that **highlights flagged passages** via tk
  `Text` tags, a **Reset** button (`reset_vanguard`, beside Detect — clears input/
  results/highlights/score back to the initial state), and a visible **disclaimer**).
  Tier colour is split for contrast: **`_vg_tier_text`** (mode-aware (light,dark) for
  the score + status text) and **`_vg_tier_chip`** (a solid dark bg so the white chip
  text clears WCAG AA in both modes). Handlers
  `on_vanguard_drop`/`browse_vanguard`/`set_vanguard_file`/`on_vanguard_detect`/
  `reset_vanguard`/`_vanguard_worker`/`_set_vg_progress`/`_vanguard_done`/
  `_render_vanguard_result`. Nav icon `assets/ui/shield-check.png`. CLI: `--detect FILE`.
  **v3.1 GUI hardening:** `set_vanguard_file` extracts on a **worker thread**
  (`_vg_load_worker`/`_vg_load_done` — a big PDF used to freeze the whole window);
  detect/reset are guarded by the **`self._vg_run` generation counter** (Reset
  increments it; stale `_vanguard_done`/`_set_vg_progress` callbacks return
  early instead of resurrecting results); the private `_textbox` access is
  centralised as `self.vg_out_text`; `unload_models()` frees the ~2 GB session
  (Tools button). **Highlighting (v4.5, A4-03):** `_render_vanguard_result` inserts
  the text **segment by segment**, passing the `ai` tag on each flagged insert
  (overlapping spans clamped, `start = max(start, prev)`). There's no offset
  arithmetic. The v3.1 `tk_off`/bisect "surrogate-pair correction" was wrong: it
  shifted highlights right by one char per emoji before them. **Never map Python
  string offsets onto Tk text indices; insert tagged segments.** (The v5 sidecar
  will return segments for the same reason.) **First-run download (v4.5):**
  `on_vanguard_detect` checks `model_is_cached()`. The worker passes `on_download`,
  throttled to one UI post per 100 ms, to `_set_vg_download`, which shows the bar
  plus "N% · X / Y MB". That handler is gated on **`self._vg_detecting`** (a detect
  is in flight), not on `run == self._vg_run`, because the download is global: a
  Reset+Detect during it must keep showing the first worker's progress.
  **Detection is an estimate, NOT proof**
  — the UI says so; never phrase results as an accusation.
- **Vanguard → Text Extraction (v3.2):** `extract_text(src, model="Fast")` in
  `bud3eij/ocr.py` (lazy import) OCRs every text line out of an image with
  **RapidOCR** (`rapidocr` pip package, Apache-2.0) on the already-bundled
  **onnxruntime**. **QUALITY tiers** in `OCR_MODELS` (`DEFAULT_OCR_TIER =
  "Fast"`), engines cached per tier in `_ENGINES` (built under `_LOCK`) +
  `unload_models()`. **v4.5 (A7-10):** rapidocr is **pinned to 3.9.1**, and
  `_tier_params(tier)` names **every model explicitly**. An unpinned rapidocr had
  silently moved the defaults from PP-OCRv4 to v6 under the app, and the old Max
  had started re-downloading models.
  - **Fast** = the **PP-OCRv6 small** det/rec plus the v2 mobile cls, all
    **bundled inside the wheel**: no downloads, fully offline, multilingual
    (reads Chinese), and it keeps English word spacing.
  - **Max** = the measured-best English recipe (an A/B on rendered English
    screenshots with rapidocr 3.9.1; WER 1.2% vs Fast's 3.9% on the hard set, at
    Fast's speed). It uses the **same bundled v6 small detector** (passed as
    `Det.model_path`), loosened (`Det.box_thresh=0.4`, `Det.unclip_ratio=2.0` —
    recovers faint/small lines; the default unclip crops glyphs). It adds the
    bundled cls (`Cls.model_path`) and the **English PP-OCRv5 mobile
    recogniser**, the only download: **~8 MB**, once, SHA-256-checked by rapidocr,
    into `~/.bud3eij/models/rapidocr/` via `Global.model_root_dir` (not the package
    dir). `_prepared_input` adds a Lanczos ~2× pre-upscale of images < 1600 px.
    Max never re-downloads the bundled models. **Measured and rejected:**
    PP-OCRv6 *medium* det+rec (~140 MB download, ~8× slower, WER 4–5%), v6
    medium rec alone (3× slower, 2.2%), and earlier the PP-OCRv4 *server* models
    (fragment UI screenshots). Don't "upgrade" without re-measuring.
  - **Input:** `_prepared_input` opens via `open_image` (EXIF-upright; palette,
    16-bit and CMYK normalised). **Transparent images go to rapidocr as an RGBA
    ndarray.** rapidocr composites them onto whichever of black/white contrasts
    with the text, whereas a white `flatten` would erase white-on-transparent
    text. Everything else goes in as BGR. This is the one tool that deliberately
    doesn't `flatten`.
  - The GUI tier captions are `OCR_MODELS[tier][1]` (Fast: "Instant · fully
    offline · also reads Chinese"; Max: "Best for English · proper spacing,
    catches faint/small lines · tiny one-time download (~8 MB)"). Keep them
    accurate; `test_gui_smoke` asserts "English" in the Max caption.
  Returns a GUI-agnostic `{"text", "lines": [(text, conf)], "count"}`. Sits
  **outside** `convert_file`/`CONVERSIONS` (produces text, not a file). GUI
  panel `_build_vg_ocr` + `_on_vgo_model_change`/`on_vg_ocr_drop`/
  `browse_vg_ocr`/`set_vg_ocr_file` (via `_set_image_file`)/`on_vg_ocr_run`/
  `_vg_ocr_worker`/`_vg_ocr_done`/`_vg_ocr_copy`: drop zone → **QUALITY**
  segmented (`self.vgo_model`, Fast/Max) → **Extract Text** GradientButton →
  eased-fill progress → results card with a read-only textbox + a **Copy to
  clipboard** button (`clipboard_clear()`/`clipboard_append()` — pure Tk).
  Zero lines found is a WARNING status, not an error. No history entries (like
  the detector — nothing is saved to disk). Panel icon `assets/ui/scan-text.png`.
  CLI: `--extract-text FILE [TIER]` (Fast/Max, prints the text).
- **Sonara = the audio-tools page (v4.0); first tool: Audio Stem Splitter.**
  `split_stems(src, progress=None, cancel=None)` in `bud3eij/sonara.py` (lazy
  import) splits a song into **vocals / drums / bass / other** with **Demucs
  `htdemucs_ft`** (a fine-tuned *bag of 4* Hybrid Transformer models; it was the
  best open option when chosen, but is now aging: demucs is archived upstream and
  its author calls the weights licence unclear, see OVERHAUL_PLAN) on **PyTorch**
  via `pick_device()` (seconds per song on the 3070 Ti, ~20 min on CPU). **PyPI demucs (4.0.1, pinned) predates
  `demucs.api`**, so the module drives `pretrained.get_model` + per-submodel
  `apply_model` directly (mirroring BagOfModels weight-averaging) and injects a
  lazy **`_CountingPool`** for real segment-level progress (apply_model submits
  every segment up front, executes lazily in `result()` — done/submitted is the
  fraction; pool/job params are **positional-only** because demucs forwards its
  own `pool=` inside the kwargs). Audio is decoded via its own `_load_audio`
  because demucs' `load_track` **`sys.exit`s** on failure. **v4.5
  (A8-05/06/08, A6-06):** `_load_audio` runs the `ensure_ffmpeg()` binary directly
  through `subprocess.run` (`CREATE_NO_WINDOW`, `stdin=DEVNULL`):
  `-map 0:a:0 -ac 2 -ar 44100 -f f32le -`. That gives a proper surround downmix
  and returns a (2, n) float32 ndarray. "No audio stream" becomes "<name> has no
  audio track."; other failures become "Could not decode <name>: <last 3 stderr
  lines>"; ensure_ffmpeg's own error propagates. The dead demucs `AudioFile` /
  torchaudio fallback is gone (`torchaudio.load` now needs TorchCodec). Decoding
  runs **before** `_get_model()`, so a bad file fails fast, and the model's rate
  and channels are asserted against `_SR=44100`/`_CHANNELS=2`. **Cancel (A8-03):**
  `_CountingPool` takes `cancel`, and each `_Job.result()` raises
  `formats.Cancelled` before running its segment. That stops a split within ~one
  segment (~8 s of audio). Cancel is also checked after decoding and after the
  model loads, and `Cancelled` passes through the `except ConversionError: raise`.
  The whole bag loop and post-processing run under `torch.inference_mode()` (it
  has to cover the in-place weighting too, or "Inplace update to inference
  tensor"), then `free_cuda()`. Returns GUI-agnostic `{"stems": {name: float32
  (N,2) ndarray}, "samplerate", "duration", "model", "device"}`. `save_stem`
  writes WAV via the **stdlib `wave`** module (torchaudio 2.11 delegated
  `ta.save` to the separate torchcodec pkg — not worth a dep) and MP3 via
  demucs' lameenc `encode_mp3`; same `overwrite` contract as the other tools.
  Checkpoints download once to `TORCH_HOME = ~/.bud3eij/models/torch`;
  `model_is_cached()` drives the one-time first-run download warning;
  `unload_models()` frees the model + `free_cuda(collect=True)` (Tools button).
  **Playback — `bud3eij/stemplayer.py`:** `StemPlayer(stems, samplerate)` mixes
  all stems through **one `sounddevice.OutputStream`** (a single clock = no
  drift; gain changes apply next ~23 ms block). Solo semantics are standard DAW:
  any solo → only soloed stems audible, else non-muted stems at their volume.
  The gain/mix math lives in `_gains()`/`_mix_block()` (pure numpy — unit-tested
  without an audio device). `play/pause/toggle`, `seek(frac)`, `position`,
  `finished` flag (callback raises `CallbackStop` at end; the GUI tick poll
  flips the ▶ button back), `close()` releases the device (wired into
  `_on_close`). Note: Bluetooth sinks take ~1 s to wake before position advances.
  **Restart gotcha (v4.5, A8-01/A4-02):** a stream that ended via `CallbackStop`
  (still draining, or done) is **not** "stopped", and PortAudio ignores `start()`
  until `Pa_StopStream` has run. So `play()` sets `_playing=True` *before*
  `start()` (a sub-block tail can end and clear it immediately), calls
  `stream.stop()` whenever `not stream.stopped`, and resets `_playing` if
  stop/start raises. `pause()` clears `_playing` *first*. Before this, Play after
  the song ended was silent. The GUI's `_sn_toggle_play` catches a device failure
  and shows "✕  Can't play audio: …" (A4-07). The seek slider's
  `<MouseWheel>` binding is removed (seek-on-wheel); the volume sliders keep
  wheel-to-volume.
  GUI page `_build_sonara` (attrs `sn_*`): drop zone (AUDIO_EXTS incl. mp4/webm
  — ffmpeg uses the audio track) → **Split Stems** GradientButton → real
  progress bar + live % → **player card** (hidden until done): ▶/⏸ (`PLAY_GLYPH`/
  `PAUSE_GLYPH`, Segoe UI Symbol), seek slider (0-1000; `_sn_slider_drag` flag
  stops the 100 ms `_sn_tick` updater's writes from re-triggering seek), time
  label, and 4 stem rows (icon `mic`/`drum`/`guitar`/`music` via
  `SONARA_STEM_META` + name + **M**/**S** toggles (red when active,
  `_sn_style_toggle`) + volume slider 0-100 + per-stem **Save** →
  `_ask_save("sonara_save")`, wav/mp3, worker + `add_history`). Handlers
  `on_sonara_drop/browse_sonara/set_sonara_file/on_sonara_split/_sonara_worker/
  _set_sn_progress/_sonara_done/_sn_toggle_play/_sn_tick/_sn_on_seek/
  _sn_toggle_mute/_sn_toggle_solo/_sn_set_volume/on_sn_save_stem/
  _sn_save_worker/_sn_save_done`; `_sn_run` generation counter. The worker calls
  `split_stems(..., cancel=lambda: run != self._sn_run)`, so Clear or a new file
  really stops a split. `Cancelled` is caught first and treated as a silent stop
  (no history, no traceback), and `set_sonara_file` abandons a running split. A
  new split `_sn_close_player()`s the old mix (~340 MB RAM for a 4-min song). Nav icon
  `assets/ui/audio-lines.png`. CLI: `--split-stems FILE` (4 WAVs next to it).
- **Vanguard → What's The Font (v3.2):** `identify_font(src, top_k=5)` in
  `bud3eij/fontid.py` (lazy import) classifies the lettering in an image against
  **~3,500 Google Fonts** with `storia/font-classify-onnx` (EfficientNet-B3, MIT)
  on the already-bundled **onnxruntime**. Preprocessing **must mirror the
  upstream pipeline exactly**: CutMax = *crop* (not resize) to 1024 →
  letterbox-resize to the config's 320×320 with a **WHITE pad** → ImageNet
  normalise → NCHW (a black pad made everything score as "Zilla Slab Highlight" —
  cost real time in v3.2). `model.onnx` (~64 MB) + `model_config.yaml`
  (classnames + input size) download SHA-256-verified (30 s timeout, **exact**
  byte-size gate — a truncated download once passed a `>` min-size check) into
  `~/.bud3eij/models/fontid/`; `_ensure_file` checks `sys._MEIPASS` first like
  the upscaler. **v4.5:** the input is `flatten(open_image(src), contrast_bg(im))`.
  It is EXIF-upright, and white lettering on a transparent PNG lands on black
  instead of vanishing into white. The letterbox pad stays white. Returns `{"matches": [{"name","family","style","prob"}],
  "model"}`, softmax top-k descending; `_display_name` splits classnames
  (`AbhayaLibre-Bold` → "Abhaya Libre", "Bold"; `[wght]` suffix → "Variable").
  **Closest-match only, never an exact ID** — commercial fonts come back as their
  nearest Google lookalike; the UI disclaimer says so (tight crops of large text
  work best — e.g. Inter → "Instrument Sans" at 86%). Session cached in
  `fontid._SESSION` + `unload_models()`. GUI panel `_build_vg_font` +
  `on_vg_font_drop`/`browse_vg_font`/`set_vg_font_file`/`on_vg_font_run`/
  `_vg_font_worker`/`_vg_font_done`: drop zone → bare **Identify Font**
  GradientButton (no blurb card — the 5-row results card needs the vertical room
  at the default 1000×680 window) → eased-fill progress → results card with 5
  pre-built rows (rank, name, confidence bar + %), disclaimer. Panel icon
  `assets/ui/type.png`. CLI: `--identify-font FILE` (prints top-5).
- **Nexus = the utilities page (v4.2); two tools: Converter + QR Code.** Same
  multi-tool switcher as Marquee/Vanguard: `_build_nexus` = `_section_header` +
  a `CTkSegmentedButton` (`self.nx_tool`: "Converter" / "QR Code") + a container
  of panels in `self.nx_panels`, swapped by `_show_nx_tool`. Pure logic in
  **`bud3eij/nexus.py`** (lazy imports), re-exported from `app.py`; **no ML**,
  nothing in `~/.bud3eij/models/`, nothing for the Tools "Unload AI models"
  button. Registered as a **lazy frame builder** (don't build eagerly). Nav icon
  `assets/ui/compass.png`.
  - **Nexus → Converter (`_build_nx_convert`, attrs `nxc_*`):** a top category
    `CTkSegmentedButton` (`self.nxc_cat`: Currency / Units / Time Zone) swaps the
    input sub-frame (`self.nxc_frames`, grid/grid_remove via `_show_nxc_cat`);
    a shared result card shows a big result + detail line + **Copy result**
    (`_nxc_copy` → pure Tk clipboard) + **⇄ Swap** (`_nxc_swap`). **Live** —
    every input recomputes on a **150 ms debounce** (`_nxc_schedule` → `after` →
    `_nxc_compute`, which dispatches to `_nxc_compute_currency/_units/_tz`). No
    file output ⇒ **no `add_history`, no progress bar, no GradientButton**. The
    `_show_*`/`_nxc_unit_cat_change` handlers `.set()` their segmented/option
    value so they're correct when called programmatically (tests), not only on
    click. Use `_bind_typing(widget, handler)` to fire on every keystroke (binds
    the entry, reaching `widget._entry` for comboboxes).
    - **Currency:** `load_rates()` → `convert_currency(amount, src, dst, rates)`
      (base-EUR cross-rate; EUR is implied 1.0). Rates load **offline-first:
      cache (`~/.bud3eij/nexus/rates.json`) → bundled seed
      (`assets/data/rates_seed.json`)** — a fresh machine still converts. The
      ECB/Frankfurter feed omits the **USD-pegged Gulf currencies**, so
      `USD_PEGGED` (BHD/AED/SAR/QAR/OMR, fixed units-per-USD) is added by
      `_augment_pegged` at load (derived from the USD rate, so the pegs stay
      consistent across a refresh; the cache stores only the pure ECB set).
      Dropdowns show **full-name labels** (`currency_label` → `USD (US Dollar)`;
      `_code_from_label` extracts the code back) and are **typeahead-filtered**
      via `_attach_search` (the combobox values narrow as you type).
      **Refresh** (`_nxc_refresh_rates`, worker thread) calls `refresh_rates()`
      → fetches ECB rates from the open **Frankfurter** endpoint
      (`api.frankfurter.dev/v1/latest`, stdlib `urllib`, **needs a User-Agent**
      — a bare request 403s; `.dev/latest` 404s, the `/v1/` path is required),
      caches them, and recomputes; a failure is a **WARNING, not an error**
      (keeps the cached set). "Rates as of <date> · live/cached/bundled snapshot".
      **v4.5 (A8-13):** `_valid_rates(data)` gates every table. It needs base
      `EUR`, a zero-padded `YYYY-MM-DD` date (unpadded dates are rejected,
      because the tables are compared as strings), a dict of finite, positive,
      non-bool numbers, USD present, and ≥ 20 codes. EUR is added as 1.0.
      `refresh_rates` validates the payload (`ConversionError` if bad) and writes
      `rates.json.tmp` → `os.replace` (atomic). `load_rates` checks **both** the
      cache and the seed and returns the **newer valid one** by date (a tie keeps
      the cache), so a stale or corrupt cache can't shadow a newer bundled seed.
    - **Units:** `convert_units(value, src_unit, dst_unit)` via **`pint`** (one
      shared lazy `UnitRegistry`). `UNIT_CATEGORIES` (11 categories → `[(label,
      pint_unit)]`) drives a category `CTkOptionMenu` + From/To menus; pint
      handles **temperature offsets** correctly (the reason we don't roll our own
      factor table). Mismatched dimensions raise `ConversionError`.
    - **Time Zone:** `convert_timezone(dt, src_tz, dst_tz)` (stdlib `zoneinfo` +
      the bundled **`tzdata`**); `parse_datetime` accepts ISO / `YYYY-MM-DD HH:MM`
      / bare date / bare time / "now"; `tz_offset_str` shows `UTC±HH:MM`; a
      **day-rollover note** (next/previous day) and a pinned **world clock**
      (`WORLD_CLOCK_ZONES`). The From/To comboboxes show a short curated list
      (`COMMON_TIMEZONES`, ~32) by default — the full IANA set (`list_timezones()`,
      ~600) is a scroll-arrow mess — and `_attach_search` **filters the full set
      as you type** (prefix matches first), falling back to the curated list when
      cleared. `_attach_search(combo, get_values, on_change, get_default=None)` is
      the shared typeahead helper (binds the combobox's `_entry` KeyRelease).
      **v4.5 (A5-01/A8-04), "now" is an instant, not a wall-clock:**
      `parse_datetime("now"/""/whitespace)` returns
      `datetime.now().astimezone()` (**aware**, local), so `convert_timezone`
      moves it with `astimezone`. Before, a naive "now" was the PC's clock time
      relabelled as the From zone (default Dubai), so it was wrong out of the box,
      in the GUI and the CLI. The GUI fills the time entry with
      `_nxc_now_text(zone)` (`datetime.now(ZoneInfo(zone))`, UTC fallback for a
      half-typed zone). The **From default** is `_nxc_default_from()` →
      **`nexus.system_timezone()`**, which tries the Windows zone key first
      (`_windows_zone()` reads `HKLM\…\TimeZoneInformation\TimeZoneKeyName` via
      stdlib `winreg`, then `_WINDOWS_ZONES` maps it to a `COMMON_TIMEZONES`
      entry for the same-offset groups: Paris/Berlin, Istanbul/Moscow/Riyadh,
      Shanghai/Singapore/Perth, Tokyo/Seoul). It then falls back to the first
      `COMMON_TIMEZONES` entry whose UTC offset matches now, on Jan 1 and on Jul 1,
      else `UTC`. A wrong map entry can't produce a wrong time, only a different
      label. The To default is picked to differ from From.
  - **Nexus → QR Code (`_build_nx_qr`, attrs `nxq_*`):** a content-type
    `CTkSegmentedButton` (`self.nxq_type`, `QR_TYPES`: Text/URL · Wi-Fi · Email ·
    Phone · SMS · vCard · Geo) swaps the field group (`self.nxq_groups`, built by
    `_build_nxq_group` from `QR_FIELD_SPECS`; widgets stored in
    `self.nxq_fields[kind]`). `build_qr_payload(kind, fields)` makes the encoded
    string (e.g. `WIFI:T:WPA;S:..;P:..;;` with `;,:"\\` escaped — the SSID and
    password are used **verbatim**, never `.strip()`ped (A8-09); vCard 3.0 with
    `_esc_vcard` escaping `\ ; ,` and newlines in N/FN/ORG/TITLE (A8-10 — TEL/EMAIL/
    URL aren't text values; FN falls back to org → email → phone);
    `mailto:`/`tel:`/`SMSTO:`/`geo:`) — **returns "" when essentials are blank**
    so the empty state shows a placeholder, not a meaningless QR. Options:
    EC L/M/Q/H, module size + quiet-zone margin sliders, FG/BG via
    `tkinter.colorchooser`, optional **centre logo** (`make_qr` auto-bumps EC to
    H and pastes it on a white backing). **Live preview** (180 ms debounce,
    `_nxq_compute` → `make_qr` → `CTkImage`). **Save** = a `GradientButton` (icon
    `qr-code`, busy "Generating") → `_ask_save("nexus_qr")` → worker `save_qr`
    (PNG or **SVG**, `overwrite=True`) → `add_history(f"QR Code · {kind}", out,
    True)`. **Copy image** → clipboard `CF_DIB` via pywin32,
    `EmptyClipboard`/`SetClipboardData` inside `try/finally: CloseClipboard`
    (A5-04). The payload-text fallback is used **only when pywin32 is missing**.
    Any other failure shows "Couldn't copy the QR image (clipboard busy?)", and it
    never silently puts the payload (possibly a Wi-Fi password) on the clipboard.
    Encoder = `qrcode[pil]`.
    **Gotcha (cost real time):** `CTkLabel.configure(image=None)` after an image
    has been shown is a CustomTkinter bug ("image doesn't exist" on the *next*
    set) and `image=""` warns — the empty/error state swaps in a reusable 1×1
    transparent `CTkImage` (`self._nxq_blank`) instead. **Never pass `image=None`
    to a CTkLabel that has shown an image.**
- **Hardware gating (v4.5, `bud3eij/hardware.py`):** the heavy AI tools check
  this PC before they load a model, so a PC that can't run one gets a reason
  instead of a frozen machine or a crash halfway.
  - **`scan()`** reads the PC once, without importing torch: installed RAM
    (`GlobalMemoryStatusEx`), the CPU name (registry), NVIDIA GPUs (`nvidia-smi
    --query-gpu=name,memory.total,compute_cap,driver_version`, `CREATE_NO_WINDOW`)
    and the torch build label (`importlib.metadata`). The App warms it on a thread
    at startup. Anything it can't read counts as "enough": a scan failure never
    blocks a tool.
  - **`NEEDS`** holds per-tool limits in GB: `cpu_ram`, `gpu_vram` (full GPU
    speed), `gpu_ram`, and `download` (free disk for the first download). Each
    limit is the measured peak plus ~3 GB for Windows and the app, rounded to a
    common RAM size. The measurements sit in a comment above `NEEDS` (Omega on
    the CPU peaks at 17.3 GB, Image → Prompt at 13.0 GB). Gated: Omega (24 GB of
    RAM on the CPU / 8 GB on the GPU), Image → Prompt (16 / 8, plus 4.5 GB of
    disk), Upscaler Fast (4 / 4) and Max (8 / 6), Stem Splitter (8 / 8 for a
    10-minute song), AI Text Detector (6, plus 1.8 GB of disk). The light tools
    peak near 1 GB and aren't gated.
  - **`assess(tool, device=None, cached=True, extra_gb=0)`** returns `(device,
    reason | None)`. It predicts the GPU when `gpu_usable(gpu, build)` holds, which
    mirrors bootstrap: cu126 needs cc 5.0–9.x and driver ≥ 527.41, cu130 needs
    cc ≥ 7.5 and driver ≥ 580. It also predicts the CPU once the real probe
    (`device._DEVICE`) has said so. It then compares installed RAM (+0.5 GB slack)
    against the need, and checks free disk on `~/.bud3eij` when `cached=False`.
  - **A small GPU is not a reason to use the CPU.** A card with less VRAM than
    `gpu_vram` still runs the tool. Since driver 536.40, NVIDIA's Windows driver
    moves the overflow into shared system memory ("CUDA - Sysmem Fallback
    Policy"). A 9.1 GB peak ran fine on the 8 GB dev card. The CPU path would need
    far more RAM (Omega: 17 GB). `verdict(tool)` says "Runs on the GPU, slower" in
    that case. `explain(exc)` turns a CUDA/CPU out-of-memory error into one line:
    unload models, close apps, or turn the NVIDIA fallback setting back on.
  - **`require(tool, cached=, extra_gb=)`** is the runtime gate. Each tool calls it
    where its model loads (Omega in `_birefnet_hr`, `imageprompt._load` with
    `cached=model_is_cached()`, `vanguard._session`, `split_stems` after decoding,
    `upscale_image` before its try block). It calls `pick_device()` and raises
    `ConversionError(reason)`, so the CLI is gated too. Every tool's catch-all
    re-raises `ConversionError` unchanged, so the message isn't prefixed. The
    upscaler calls it **before** its Lanczos fallback: a refusal must never turn
    into a silent Lanczos result.
  - Stem Splitter RAM grows ~0.33 GB per minute of audio. `split_stems` passes
    `extra_gb = 0.35 × (minutes − 10)`, and the reason then says "Try a shorter
    file".
  - **GUI:**
    - `_hw_blocked(tool, status, cached=)` runs in every heavy start handler, after
      `_still_finishing` and before any save dialog. The Omega check only applies
      when that tier is selected.
    - The single-model panels (Image → Prompt, Sonara, AI Detector) also call it
      when they're built, so the reason shows up front.
    - `_tier_caption` replaces a blocked tier's caption with "⚠ reason" (Omega,
      upscaler tiers).
    - Tools has a **This PC** card: the `hardware.report()` rows, plus a
      `verdict()` row for each tool in `app.heavy_ai_tools()` (the installed gated
      tools).
    - The CLI has `--hardware`.
- **GUI:** sidebar nav (Home, Converter, Recent, Batch Convert, YouTube, TikTok,
  Marquee, Vanguard, Sonara, Nexus, Tools) showing stacked frames — all functional.
  Vanguard/Sonara hide when their group isn't installed and Marquee shows per tool
  (`bud3eij/features.py`; the Home quick actions go through the same
  `section_available`). The sidebar foot has a **sun/moon
  appearance toggle** (`_toggle_appearance`, `SUN_GLYPH`/`MOON_GLYPH` in
  "Segoe UI Symbol"), replacing the old Light/Dark/System dropdown. Each
  `_build_*` view starts with `_section_header(title, subtitle)`; controls sit in
  rounded "cards" (`fg_color=CARD_SOFT` — the constant replaced the repeated
  `("#DFD9DA","#2B2629")` literal in v3.1). Conversions run on a worker
  `threading.Thread`; UI updates are marshalled back with `self.after(0, ...)`
  (Tkinter is not thread-safe). Drop zones are built via the shared
  **`_build_drop_zone(parent, row=…, icon=…, title=…, hint=…, on_drop=…,
  on_click=…)`** helper (v3.1 — used by Converter, Batch, both Marquee panels;
  returns `{"zone","icon","primary","secondary"}`), which wires
  `_register_drop` (DnD + click + drag-hover border) and `_make_labels_wrap`.
  **Use it for any new tool panel.** Other v3.1 shared plumbing — use these
  rather than re-rolling per panel:
  - **`_job_started()`/`_job_finished()`** count active jobs; `_on_close` (wired
    to `WM_DELETE_WINDOW`) warns before quitting while `_active_jobs > 0`. The
    standard finish is **`_job_done(run_attr=…, run=…, status_label=…,
    progress_bar=…, button=…, src=…, out=…, error=…)`**: it hides progress,
    re-enables, sets the ✓/✕ status and records history. `run_attr`/`run` are
    **required** since v4.5. A *stale* completion still records history, because
    the file really was written, but leaves the panel UI alone.
  - **Per-panel run tokens (v4.5, A4-01/A8-02, A2-01, A3-02, A4-05, A4-14) — use
    these for every new worker.** Each panel has a generation counter attr,
    created on first use: `_convert_run`, `_mq_run` (bg remover), `_up_run`,
    `_ip_run`, `_asc_run` (preview + Save), `_vgo_run`, `_vgf_run`, `_yt_run`,
    `_tt_run`, `_sn_run`, `_batch_run`. The Vanguard detector keeps its own
    `_vg_run` + `_vg_detecting` scheme.
    - **`_start_run(run_attr)`** starts a worker: it takes a job slot, adds the
      attr to **`self._inflight`** and returns the new token. Pass the token
      through to every done/progress callback (the YouTube/TikTok hooks carry it
      too).
    - **`_job_current(run_attr, run)`** runs in every done handler. It releases
      the slot and the in-flight mark **first**, *then* says whether the run is
      still current (A4-14: release-then-check, or a stale run leaks its slot).
    - **`_abandon_run(run_attr, button, progress)`** is for Clear or a new file
      mid-run. It bumps the counter, `stop_busy()`s the button, `_fill_stop`s and
      hides the bar. `_reset_image_tool(…, run_attr=…)` and
      `_set_image_file(…, run_attr=…, progress=…)` call it, and both now
      *require* those args.
    - **One worker per panel:** most runs can't be stopped mid model download or
      load, and two first-run loaders of the same tool race on the same `.part`
      file and on VRAM. So each start handler calls
      **`_still_finishing(run_attr, status)`** first, before any save/folder
      dialog. While a detached run is still in `_inflight`, it shows
      `FINISHING_NOTE` ("The previous run is still finishing in the background —
      try again once it's done.") and refuses. When that run ends, `_job_current`
      swaps the note for "The previous run has finished — ready to go again." ASCII
      Art (instant, no model), the Converter, Batch (it has Cancel) and the AI
      Detector (its own `_vg_detecting` scheme) don't use it.
    - **Real cancel exists only for the Upscaler and Sonara**, which raise
      `formats.Cancelled` through their progress/cancel callbacks. Their workers
      catch `Cancelled` first and post `_job_current` silently (no history). For
      the other panels, an abandoned worker finishes and its result is dropped.
      **Known gap:** dropping a new file on a *busy* Upscaler/Sonara panel cancels
      that run without telling the user (the status just says "Ready to …").
  - **Batch (A2-02):** `_batch_run` + **`self._batch_cancel`** (a
    `threading.Event`, `None` when idle). While running, "Convert All" becomes
    " Cancel" (sets the event; the worker stops before its next file), the
    target menu is disabled, and drops/browse are refused via `_batch_busy()`.
    `_batch_step` (stale-checked) updates the counter and log, and `_batch_done`
    shows "Done: N converted, M failed" or "Cancelled: N converted, M failed, K
    skipped". History is always recorded.
  - YouTube/TikTok `on_*_download` return early while the button is `_busy`. The
    URL field's Enter key calls the same handler, so it can't start a second
    download.
  - **`_ask_open`/`_ask_open_multiple`/`_ask_save`/`_ask_dir(key, …)`** wrap the
    filedialogs and remember the last folder per key (`self._last_dirs`).
  - **`_set_image_file(...)`** is the shared image-validation/preview for the
    Marquee panels; `_not_a_file_message(path)` words folder-vs-file drops.
  - **Guarded GUI imports (v4.5, A9-02):** `import customtkinter`/`tkinterdnd2`
    at the top of `app.py` sit in `try/except ImportError`. On failure, a stdlib
    `tkinter.messagebox` says "Some components are missing — run the Bu D3eij
    installer again… install.log" and exits 1. Under pythonw a broken install
    otherwise exits silently from its shortcut. That's enough: the bud3eij
    imports only load the guarded truststore, and Pillow arrives via
    customtkinter.
  - **CLI output (v4.5):** `_run_cli` reconfigures stdout/stderr with
    `errors="backslashreplace"`. A piped/redirected cp1252 stdout would otherwise
    raise `UnicodeEncodeError` printing an Arabic/emoji filename, which is
    common now that YouTube names keep their real titles.
  - **`_setup_frozen_logging()`** (called in `main()`) tees stdout/stderr to
    `%LOCALAPPDATA%\Bu D3eij\app.log` **whenever they're `None`** — any no-console
    launch: the installer's `pythonw.exe` shortcut OR a PyInstaller `--windowed` exe.
    (NOT gated on `sys.frozen` — that gate let Sonara/Demucs crash with *"'NoneType'
    object has no attribute 'write'"* under the pythonw install; **v4.3.3** dropped
    it.) Without it, prints/tracebacks vanish and any stdout/stderr-writing lib crashes.
  - The Recent table only refreshes when it's the visible frame
    (`self._current_frame`, set by `show_frame`); Tools stats refresh on show
    (`_refresh_tools`; since v4.5 the ffmpeg row uses `ffmpeg.have_ffmpeg()` and
    shows "Downloads automatically on first use (~109 MB)" when absent); a bare
    file argument to the exe preloads the Converter.
  - **Tools page buttons:** "Unload AI models" (refuses while a job runs) and
    (v4.5) **"Update downloaders"** (see the YouTube bullet). Unloading never
    imports torch on the UI thread: the torch modules' `unload_models()` call
    `free_cuda(collect=True)`, which no-ops unless `torch` is already in
    `sys.modules` (A2-04). The old code imported torch just to empty its cache,
    freezing the UI 3–10 s and *adding* ~0.5 GB.
- **Animated action buttons (`GradientButton`, redesigned v3.1.5):** all eight
  primary CTAs — Converter "Convert Now", YouTube "Download", Marquee "Remove
  Background" + "Upscale Image", Vanguard "Detect AI Text" + "Extract Text"
  + "Identify Font" (v3.2), Sonara "Split Stems" (v4.0) — are the same
  custom `GradientButton(ctk.CTkFrame)` (defined just above `class App`), not
  `CTkButton`s. CustomTkinter has no CSS, so the whole visual is **composed in
  Pillow** and animated by swapping a `CTkImage` on an inner label each tick.
  v3.1.5 "dopamine" effects: a **living lava base** (the gradient scrolls
  through the looping `LAVA` palette deep-red → red → ember orange → hot pink),
  top gloss + sweeping shine, an **orbiting comet** (white-hot head + golden
  trail racing along the rounded-rect border via `_perimeter`), **rising ember
  particles** (`_spawn_ember`, capped per state), a **click ripple** from the
  press point (`_burst`), and on `stop_busy(success=True)` a **confetti burst +
  white flash** (`_celebrate` — the payoff; `_job_done` passes
  `success=error is None`). Busy = lava + **flowing diagonal candy stripes** +
  double shine + animated `busy_text` dots (per-button: Converting /
  Downloading / Removing / Upscaling / Detecting / Extracting / Identifying /
  Splitting); `icon=` names an
  `assets/ui/*.png` tinted white. Drop-in API: `grid`, `command`,
  `configure(state=…)`, `start_busy()`/`stop_busy(success=…)`. Static layers
  cache by `(w, h, alive)` where **alive = enabled or busy** (a running button
  shows full lava even though clicks are disabled — keying on `enabled` alone
  made the old busy state grey). The loop only runs while **mapped** (pauses on
  `<Unmap>`, cancelled on `<Destroy>`) and pauses after `IDLE_PAUSE_MS` (12 s)
  without input — clicks/celebrations reset the idle clock, plain embers don't
  (or it would never pause). Particle/orbit sprites are pre-rendered radial
  glows (`_glow_dot`) — never per-tick Gaussian blurs; out-of-canvas particles
  are skipped (negative `alpha_composite` coords raise). Render is
  device-pixel correct via `_get_widget_scaling()` (source rendered at realized
  px, `CTkImage size = px / scaling`). **v4.5 (A1-02):** `_on_press` sets
  `_hover = True` along with `_press` (a press proves the pointer is on the
  button). Otherwise the first click after a job, with the pointer never having
  left the button, was ignored. The Batch button is a CTkButton that turns into
  "Cancel" while running.
- **Avoiding text overflow:** a fixed-size container (`grid_propagate(False)`)
  does NOT clip its children, so an unbounded label (e.g. a long filename) spills
  past the border. Use `_make_labels_wrap(container, labels)` (binds
  `<Configure>` → responsive `wraplength`) for wrapping text, or `_ellipsize()`
  for single-line text like the export path. Set `wraplength` on any free-text
  label you add.
- **Icons (1.4):** bundled PNGs under `assets/`. `_filetype_icon(ext, size)`
  returns a colored, aspect-preserved `CTkImage` (ext mapped via `EXT_ICON`/
  `icon_key_for_ext`, fallback `default`). `_ui_icon(name, size, light, dark)`
  loads a black lucide silhouette and **re-tints its alpha** per theme (pass
  white/white for icons on the red active-nav pill). Both cache in
  `self._icon_cache`. Regenerate assets with `tools/fetch_icons.py` (needs the
  dev-only svglib/pycairo, not in requirements).
- **Typography — Inter (enhancement pass):** the UI font is **Inter**, bundled as
  four static TTFs under `assets/fonts/` (OFL) and loaded *privately* (process-only)
  at startup by `_load_app_fonts()` via GDI `AddFontResourceExW(..., FR_PRIVATE)` — so
  Inter renders **without a system install**, in dev and the frozen exe alike (it's
  bundled by the existing `--add-data "assets;assets"`; **no build-command change**).
  `App._init_fonts()` (called first in `__init__`, before any widget) confirms the
  family is visible to Tk and sets the theme default (`bud3eij_theme.json` `CTkFont` →
  Inter), falling back IBM Plex Sans → Segoe UI. Use **`self._font(size, weight)`** for
  any new label — `weight` is a *role*: `"regular"` (400 body, family `Inter`),
  `"medium"` (500 labels, family `Inter Medium`), `"semibold"` (600 headings/CTAs,
  family `Inter SemiBold`). Inter's heavier faces register as their **own Tk families**
  (that's why medium/semibold are selected by family at `weight="normal"`, not by Tk's
  binary bold flag). Plain body labels can omit the font (they inherit Inter from the
  theme default). Don't reintroduce raw `CTkFont(weight="bold")` for UI text — use the
  helper so the weight scale stays intentional. (`GradientButton` draws its text in
  Pillow from the bundled `Inter-SemiBold.ttf`.)
- **Frame stacking gotchas (cost real time in 1.4):** `show_frame` uses
  **grid/grid_remove**, NOT `tkraise` — a `CTkScrollableFrame` (Home) will not
  raise above plain sibling frames sharing the grid cell. A top-level page frame
  must be **opaque** (a transparent one shows the stacked sibling behind it). And
  an **empty `CTkFrame` keeps its default 200×200** — only build a sub-frame once
  it has children, or it stretches its row (hit on failed Recent rows).
- **Lazy frame building + UI responsiveness (perf, 2026-06-13):** `_build_frames`
  no longer builds all nine pages up front — it stores `self._frame_container` +
  `self._frame_builders` (name→`_build_*` method) and leaves `self.frames` empty;
  **`show_frame` builds a frame on its first visit** and caches it. Reason:
  `set_appearance_mode` redraws *every* registered CTk widget, so building only
  what's been opened keeps both startup and the Light/Dark toggle cheap (toggle
  right after launch went ~252 → ~38 ms). Keep new pages lazy — register the
  builder, don't call it in `_build_frames`. Two more levers, both in `app.py`:
  (1) **drag-only animation pause** — `GradientButton._suspended` (class flag)
  makes the button's `_tick` skip its window-repainting compose; the App raises it
  **only on a genuine root move/resize** (`_on_root_configure`: root `<Configure>`
  with a changed `(x,y,w,h)`, debounced 130 ms via `_resume_animations`) so a
  dragged window stops churning. Do NOT trigger it on tab switches or wrap the
  toggle in it (an earlier global version did and broke first-paint / helped
  nothing). (2) **flicker-free toggle** — `_frozen_redraw(fn)` wraps
  `set_appearance_mode` in a Windows **`WM_SETREDRAW`** freeze on **Tk's content
  HWND (`self.winfo_id()`)**, then one `RedrawWindow`. Freeze the content window,
  **never `GA_ROOT`** — that froze the OS title bar and blanked the min/close
  buttons. Degrades gracefully without pywin32.
- **Per-monitor-v2 DPI awareness (smooth exe drag, v4.3.1):** the **very top of
  `app.py`** (before *any* GUI import) calls
  **`ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)`**
  (`DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2`), falling back to
  `shcore.SetProcessDpiAwareness(2)` → `user32.SetProcessDPIAware()`. It must run
  **first** so CustomTkinter's own (per-monitor **v1**) call becomes a no-op.
  Under v1, Windows redraws the window frame/content laggily while it is
  **dragged or resized** — the app itself uses ~0 % CPU during a drag, so the
  cost is the OS window redraw, which DPI awareness governs. The fix matters most
  in the **frozen exe**: running from `python.exe` inherits that interpreter's
  manifest awareness, but the PyInstaller exe has none, so it would otherwise sit
  at CTk's v1. No visual change at 100 % scaling. (The 2026-06-13 GradientButton
  drag-suspend is still needed/kept — it stops the button repainting during a
  drag; this is the *separate* OS-level half.)
- **Debounced resize reflow (`ScrollArea`, v4.3.2):** setting the embedded
  window's WIDTH (`itemconfigure(self._win, width=…)`) forces a full CustomTkinter
  relayout of the visible page — profiled at **~500 Tcl draw calls / ~50 ms per
  frame on heavy pages** (Marquee/Nexus; near-zero on light ones — it's CTk
  re-rendering each card's rounded-rect via `draw_engine`/`ctk_canvas`, an
  architecture cost, not something Python-tunable). Doing it per resize pixel was
  the resize lag. So `_on_canvas` now **fully defers** the width apply: while the
  drag is live it only records `_pending_w` + resets a timer (microsecond-cheap,
  so the `<Configure>` stream stays dense and the timer can't fire mid-drag),
  applying the width **once `_RESIZE_MS` (120 ms) after the drag settles**
  (`_flush_width_timer` → `_flush_width`). The window frame stays fluid (PMv2);
  the content **snaps** to the new width on release. **No leading-edge apply** —
  an earlier version did one reflow per burst, but that 40 ms block spaced out
  the event stream enough that a short timer fired mid-drag → jank; removing it
  let the settle time alone govern smoothness. `_sync` calls
  **`_apply_pending_width()`** first so a page switch (`to_top`) / the GUI test
  measure the page at its real width even with an apply still pending. This is a
  deliberate **smooth-drag-vs-live-content trade** (user chose smooth; the ~50 ms
  CTk reflow makes "both" impossible on busy tabs). Height/scrollbar `_sync`
  stays coalesced via `after_idle`. **v4.5 (A1-01):** `_flush_width_timer` calls
  `_schedule_sync()` in its `else` branch too. A **height-only** resize used to
  leave the page clipped with no scrollbar, because no width change meant no
  re-sync.
- **Visible-page-only theme toggle (perf, 2026-06-14):** `ctk.set_appearance_mode`
  redraws *every* registered CTk widget — **including the ones on hidden pages** —
  so lazy building (above) only keeps the toggle cheap until you've actually opened
  the tool pages; once all nine were built it crept back to **~320 ms**. Fix:
  `_toggle_appearance` calls **`_detach_hidden_pages()`** first, which walks every
  built-but-hidden page's subtree (`_collect_widgets`) and **removes those widgets'
  callbacks from `AppearanceModeTracker.callback_list`** (CustomTkinter's
  appearance-redraw registry) for the duration of the `set_appearance_mode` call —
  so only the page on screen + the sidebar/chrome recolour (**~46 ms regardless of
  how many pages are built**). The callbacks are restored in a `finally`
  (`_reattach_pages`), and each hidden page is flagged in **`self._appearance_stale`**;
  `show_frame` recolours a stale page's whole subtree (**`_refresh_page_appearance`**,
  cost = that one page) just before showing it, then clears the flag. The detach
  degrades to a no-op (full redraw) if CustomTkinter's internals ever move. This
  **supersedes** the old Recent-rows-destroy hack (the hidden Recent page, like
  every other, is simply detached now). When adding a page, nothing special is
  needed — it rides this automatically.
- **Scrollable page host (`ScrollArea`, v4.2.1):** the content area (root col 1)
  is a `ScrollArea` (a `tk.Canvas` + `CTkScrollbar` + inner `CTkFrame`); pages
  grid into **`self._frame_container = self._scroll_area.inner`** exactly as
  before — `show_frame` is unchanged in how it grids/raises. The trick that keeps
  it invisible at normal sizes: the canvas window item's height is set to
  `max(canvas_height, content_reqheight)` (`_sync`), so when the viewport is tall
  enough the inner frame is **stretched to fill** and the pages'
  `grid_rowconfigure(weight=1)` still expands results to the bottom (no visual
  change); only when the window is shrunk **below a page's natural height** does a
  scrollbar appear and the mouse wheel scroll. `_on_wheel` (a single `bind_all`)
  no-ops unless the page overflows, so inner scrollables (the Recent list,
  textboxes) keep their own wheel. **v4.5 (A4-08):** it also walks the event
  widget's master chain and returns for any `CTkSlider`. CustomTkinter 6.0 made
  the wheel move sliders, and the page used to scroll at the same time. The raw `tk.Canvas` bg isn't theme-aware —
  `_toggle_appearance` calls `_scroll_area.refresh_bg()`; `show_frame` calls
  `to_top()` (a new page may be a different height). When adding a page, nothing
  special is needed — it rides this automatically.
  **Resize perf (2026-06-14):** `_sync` (the part that measures content height,
  resizes the scrollregion and shows/hides the scrollbar) used to run on *every*
  resize pixel via both the canvas and the inner `<Configure>` — that forced a
  synchronous `winfo_reqheight()` reflow per pixel and grid/grid_removed the
  scrollbar constantly (a parent relayout), ~24 ms of churn per resize step with
  every page built. Now `_on_canvas` sets only the embedded window **width**
  immediately (so the page keeps filling horizontally) and **coalesces `_sync` to
  one call per idle** (`_schedule_sync` → `after_idle` → `_run_sync`); `_sync`
  only touches the scrollbar's grid when the **overflow state actually flips**
  (tracked in `self._overflow`). `to_top()` (page switch — infrequent, wants a
  snappy first paint) still calls `_sync()` **synchronously**; only the rapid
  resize-event stream is debounced.
- **Clear/Reset buttons (v4.2.1):** every file/result tool page has one beside its
  primary CTA (the Converter + AI Detector already did). The outlined button comes
  from **`_clear_button(parent, command)`**; image/audio drop-zone panels reset via
  the shared **`_reset_image_tool(..., run_attr=…)`**. Since v4.5 it first
  `_abandon_run`s the panel's in-flight run, which stops the busy button and the
  fill timer. Before, Clear left Split stuck busy until restart (A4-01). It then
  clears the file attr, restores the drop zone's icon/title/hint, disables the
  CTA, hides progress and results, and resets the status. Per-page handlers:
  `reset_marquee`/`reset_upscale`/`reset_vg_ocr`/`reset_vg_font`/
  `reset_imageprompt`/`reset_ascii`/`reset_sonara` (also `_sn_close_player()`s;
  the split is cancelled through its run token), `reset_youtube`/`reset_tiktok`
  (abandon the run and re-enable the button), `reset_batch` (bumps `_batch_run`
  and sets the cancel event), and the Nexus `reset_nxc` (all three converter
  categories → defaults + recompute) / `reset_nxq` (clears every field group +
  options). Add one for any new tool page.
- **Recent/history:** persisted to `%LOCALAPPDATA%\Bu D3eij\history.json`
  (`load_history`/`save_history`, cap `MAX_HISTORY`). `add_history()` mutates the
  shared `self.history`, so off the main thread it must be called via
  `self.after(0, self.add_history, ...)` (both the single and batch paths do).
  v3.1: `load_history` drops non-dict entries (one corrupt entry used to crash
  `_recent_row` at startup); "Clear history" asks for confirmation.
  **Perf (2026-06-13):** the Recent table is the app's heaviest widget set
  (~12 CTk widgets/row, up to 100 rows). `_refresh_recent` is **guarded by
  `self._recent_dirty`** and rebuilds only when the history actually changed —
  `show_frame` calls it on every Recent visit but it no-ops when clean (it was
  rebuilding from scratch each time: ~0.5 s at 14 rows, seconds at 100).
  `add_history`/`clear_history`/the initial build set the flag. Don't
  reintroduce an unconditional per-show rebuild. (The Recent rows also used to
  tax the theme toggle, so `_toggle_appearance` destroyed them when Recent was
  off-screen; that hack is **gone as of 2026-06-14** — the visible-page-only
  toggle detaches the whole hidden Recent page along with every other, so its
  rows no longer redraw on a toggle regardless.)
- **CLI:** `_run_cli()` / `main()` — `--convert FILE FORMAT`,
  `--download URL FORMAT` (mp3/mp4, saves to cwd),
  `--tiktok URL [media|mp3]` (v4.4 — no-watermark TikTok into cwd; a photo post
  saves images to a subfolder), `--remove-bg FILE [TIER]`
  (transparent PNG next to the source; TIER = Flash/Mid/Omega, default Mid),
  `--upscale FILE [TARGET]` (1080p/2K/4K, default 2K), `--detect FILE`,
  `--extract-text FILE [TIER]` (Fast/Max, prints the OCR'd text),
  `--identify-font FILE` (prints the top-5 font matches),
  `--split-stems FILE` (saves the 4 stem WAVs next to the source), and the v4.2
  Nexus flags — `--qr "TEXT" [OUTFILE]` (PNG, or `.svg` by extension),
  `--convert-units "100 km to mi"`, `--convert-currency AMT SRC DST`,
  `--convert-tz "<datetime>" SRC DST`, plus the v4.3 Marquee flags —
  `--image-prompt FILE [Concise|Detailed]` (prints the prompt) and
  `--ascii FILE [WIDTH]` (prints the ASCII art) — run
  headless; extra positional args are rejected with a clear `parser.error`.
  (**Note:** the file converter already owns `--convert FILE FORMAT`, so the unit
  converter is `--convert-units`, not an overload of `--convert`.)
  No flags → GUI; a **bare file argument** (e.g. a file dragged onto the exe)
  opens the GUI with the Converter preloaded. All of these double as the way to
  smoke-test the frozen exe.
- **Branding/assets:** `resource_path()` resolves bundled files in dev and in
  the frozen exe (`sys._MEIPASS`). Window + exe icon = `AppLogo.ico`; in-app
  logo (sidebar header + Home banner) = `DashboardLogo.png` loaded via
  `_load_logo()` → `CTkImage`. Both must be passed to PyInstaller (`--icon` +
  `--add-data`) or they won't appear in the exe.
- **Theme:** logo-derived red palette in `bud3eij_theme.json` (a recolored
  CustomTkinter theme) loaded via `set_default_color_theme(resource_path(...))`;
  appearance defaults to **Dark**. Palette constants (`RED`, `RED_HOVER`,
  `SIDEBAR_FG`, `DROP_BORDER`, `SUCCESS`, `ERROR`, `WARNING`, `MUTED`) sit at the top of
  the GUI section for targeted accents (active nav, drop-zone border + drag hover,
  section titles). The theme file must be bundled (`--add-data`). Regenerate
  the palette from the logo with `extract_palette` approach if the logo changes.
- **Contrast / WCAG AA (enhancement pass):** status colours are **(light, dark)
  tuples** tuned to ≥4.5:1 (normal) on the light cards/frames in light mode AND the
  dark surfaces in dark mode: `SUCCESS=("#0E6E39","#3DD17F")`,
  `ERROR=("#B30F16","#FF5C61")`, `WARNING=("#8A4500","#F2A65A")` (use `WARNING` for
  warning text — **never `"orange"`**, which fails contrast), `MUTED=("#595155",…)`.
  The **`CTkSegmentedButton`** theme uses a dark unselected fill (`#5C5457`) in light
  mode so its **white text isn't invisible** on a light gray (the old bug — selected
  stays brand red, white 4.87:1). When adding coloured text or a coloured chip, check
  fg/bg both ways with the WCAG formula (a throwaway `_contrast_audit.py` was used) —
  white-on-saturated-colour and grey-on-grey are the usual failures.
- **Installer (`installer/`, shipped since v4.3.2; reworked in v4.5 — A9-01…07,
  A9-10).** Releases are an Inno Setup wizard (`bud3eij.iss`) that lays down a
  relocatable standalone CPython 3.11 plus the app source, then runs
  `bootstrap.py`. See `installer/README.md` and `docs/DISTRIBUTION.md`.
  - **Pip order (`plan_install`):**
    1. **Core** (`base.txt`), so a failed torch download can't leave the app
       without its GUI deps.
    2. **"Downloaders"**: `pip install -U "yt-dlp[default,deno]"` on every run,
       the only step without `-c constraints.txt`.
    3. The **torch-free groups** (Vanguard), so a dropped multi-GB torch download
       can't take them down too.
    4. The **torch file**, only if Marquee or Sonara is selected.
    5. The **torch groups**, constrained by the torch file as a second `-c`.

    Every pip call gets `--no-cache-dir`, which avoids leaving ~2.5 GB of wheels
    behind.
  - **GPU mapping (`pick_torch`, `--torch auto|cpu|cuda|cu126|cu130`):** it reads
    `nvidia-smi --query-gpu=name,compute_cap,driver_version --format=csv,noheader`,
    and the GPU with the highest compute capability decides.
    - cc ≥ 10.0 (Blackwell) → **cu130**, which needs driver ≥ **580**.
    - Anything lower → **cu126**, which needs driver ≥ **527.41**.
    - A driver below the floor, no nvidia-smi, or unparseable output → **cpu**,
      with the reason printed and logged. When a GPU was found but its driver is
      too old, the reason is repeated after "All set" and the window stays open
      20 s.
    - `cuda` forces a GPU build and skips the driver check.
    - The WMI fallback is gone: without a compute capability there's no safe
      choice.

    The .iss GPU page offers Automatic (default) / CPU only / NVIDIA GPU, and
    `--detect-gpu` prints the choice.
  - **Logging and failure:**
    - `--log FILE` rewrites `{app}\install.log` with bootstrap's own lines (python,
      features, the torch decision, each step, the result), and pip appends its
      verbose log (tens of MB is normal).
    - On a non-zero exit the .iss sets `BootstrapOK` false. It shows a
      `SuppressibleMsgBox` naming install.log, hides the "Launch" [Run] entry
      (`Check: ComponentsInstalled`), rewrites the Finished text, and
      `GetCustomSetupExitCode` returns 1, so `/SILENT` deployments see the
      failure.
  - **Components:** core / vanguard / **`ai`** ("PyTorch AI engine", the parent of
    `ai\marquee` and `ai\sonara`, so torch's ~4.5 GB counts once). Each has an
    `ExtraDiskSpaceRequired` from measured sizes. The `ai` figure omits ~2.5 GB of
    temporary wheel space. Upgrade quirk: Custom-setup users from ≤ 4.4.0 see
    Marquee/Sonara unchecked.
  - **Uninstall:** `[UninstallDelete]` removes `{app}\python`, `_cache`,
    `__pycache__` and `install.log`. `CurUninstallStepChanged(usPostUninstall)` asks
    (interactive only, default **No**) whether to also delete `~/.bud3eij`,
    `~/.u2net` and `%LOCALAPPDATA%\Bu D3eij`.
  - The `.iss` `AppVersion` must equal `app.APP_VERSION` (test_installer checks it).
  - Known rough edges: a requirements file missing from staging logs only "pip
    exit code 1", and a Kepler card is told to update its driver, which can't
    help. The wizard and uninstaller have **not** been run on a clean VM for
    v4.5.0. ISCC compile only.

## Conventions & gotchas
- Match the existing style: type hints, lazy converter imports, small focused
  methods, `# noqa: BLE001` on the broad `except` blocks that intentionally
  catch-all (fallbacks / UI safety).
- **CTk + tkinterdnd2:** the root subclasses both `ctk.CTk` and
  `TkinterDnD.DnDWrapper` and calls `TkinterDnD._require(self)` in `__init__`.
  Drop targets are registered on widgets via `_register_drop`; dropped paths
  are parsed with `self.tk.splitlist(event.data)` (handles `{spaced paths}`).
- **Office COM (rules tightened in v3.1):** both paths `pythoncom.CoInitialize()`
  on the worker thread. `_docx_to_pdf_word` drives Word **directly**:
  `DisplayAlerts = 0`, `Documents.Open(path, ConfirmConversions=False,
  ReadOnly=True, AddToRecentFiles=False, PasswordDocument="\x01", Visible=False,
  NoEncodingDialog=True)` → `SaveAs(FileFormat=17)` → `doc.Close(0)` in a
  `finally`, `word.Quit()` in a `finally`, then the `doc`/`word` proxies are set to
  `None` **before** `CoUninitialize`. **Why the Open args (v4.5, A6-19):** a dummy
  password makes an encrypted file *fail fast* instead of hanging forever on an
  invisible password prompt in the hidden instance (test_com_paths checks it fails
  within 90 s with no WINWORD leak). `AddToRecentFiles=False` keeps every
  conversion out of the user's Word Recent list. Word is **multi-instance** COM,
  so Dispatch always creates our own instance and Quit is safe. `_pptx_to_pdf_powerpoint` is the opposite case: **PowerPoint is
  single-instance** COM — `Dispatch` attaches to a running PowerPoint and
  `Quit()` would close the user's open presentations — so it tries
  `GetActiveObject` first and only Quits when it `owned` (started) the
  instance. Preserve both patterns when touching these.
- **Markdown converters:** `pdf_to_md` uses pymupdf4llm (rides on PyMuPDF) and
  falls back to `_pdf_text` (plain PyMuPDF text); `docx_to_md` goes DOCX→HTML
  (mammoth) → MD (markdownify); `pptx_to_md` builds MD by hand from python-pptx
  (`## ` per slide, bullets by paragraph level, tables via `_pptx_table_to_md`,
  speaker notes, grouped shapes via `_iter_shapes`). `md` is output-only — no
  `md` key in `CONVERSIONS`.
- **External processes (ffmpeg, pip):** call them with `subprocess.run`, **real
  ffmpeg flags as list items**, absolute paths, `stdin=DEVNULL`/`-nostdin`, and
  `creationflags=CREATE_NO_WINDOW`. The installed app runs under `pythonw`, where
  any console child pops its own console window. ffmpeg-python (last release 2019)
  is gone; don't bring back a wrapper.
- **Images:** open stills with `formats.open_image` (never a bare `Image.open` +
  `convert`), and `flatten` before anything that needs RGB. For analysis tools that
  must *see* light content on transparency, use `flatten(im, contrast_bg(im))`.
  Animated sources keep animation when the target supports it
  (gif/webp/tiff/png, `save_all=True`) and must not go through `open_image`.
- **Torch device + memory:** never choose a device with a bare
  `torch.cuda.is_available()`. Call **`bud3eij.device.pick_device()`** (v4.5,
  A9-01). An RTX 50 on a cu126 build reports CUDA available but has no kernels,
  so every op fails with "no kernel image is available". `pick_device` returns
  `"cuda"` only when the GPU's capability is covered by
  `torch.cuda.get_arch_list()` (a same-major `sm_XY` with equal-or-lower minor,
  or a `compute_XY` PTX entry at or below the card) **and** a tiny CUDA op
  succeeds. Any CUDA failure, including lazy init, gives a cached `"cpu"` plus a
  one-time `[device]` stderr warning; CPU-only PCs stay silent. Torch is
  imported lazily. Run inference under `torch.inference_mode()` and call
  **`free_cuda()`** in a `finally` on CUDA (A7-06). `free_cuda(collect=True)` is
  for `unload_models()`; it no-ops if torch was never imported. Use
  `from_pretrained(dtype=…)`, not the deprecated `torch_dtype=`. A heavy tool
  gets its device from **`hardware.require(tool)`** instead (it calls
  `pick_device()` and enforces the RAM limit; see "Hardware gating").
- **A new heavy AI tool:** measure its peak RAM/VRAM (GPU and CPU), add a
  `hardware.NEEDS` entry, call `require()` where its model loads (re-raise
  `ConversionError` before any catch-all), add it to `app.heavy_ai_tools()`, and
  call `_hw_blocked()` in its start handler.
- **Cancellation:** raise `formats.Cancelled` from a progress/cancel callback.
  Any `except Exception` fallback (Lanczos, hdplay→play, a retry loop) must put
  `except Cancelled: raise` (or `except ConversionError: raise`) **before** it.
  The last cancel point must come before the output file is written, so a
  cancelled job writes nothing.
- **Text in Tk widgets:** never map Python string offsets onto Tk text indices
  (they disagree on astral chars such as emoji). Insert tagged segments instead
  (A4-03).
- **PyInstaller (legacy build only):** contrib hooks already cover pymupdf/fitz, pywin32,
  tkinterdnd2, customtkinter, cv2, etc. The 1.1 deps need
  explicit collectors in the build command: `--collect-all pptx mammoth
  markdownify bs4` (python-pptx ships a default template; markdownify→bs4 needs
  its submodules) and `--collect-submodules pymupdf4llm --hidden-import tabulate`.
  **yt-dlp** loads its ~1800 extractors lazily, so static analysis misses them —
  use `--collect-all yt_dlp` (this enlarges the exe but is required for downloads
  to work). ffmpeg is NOT bundled (`ensure_ffmpeg()` downloads it on demand;
  yt-dlp mp3/mp4 both need it). The deno binary isn't collected either.
- **pymupdf4llm + the `pymupdf.layout` trap (PDF→MD):** pymupdf4llm's
  `__init__` tries `import pymupdf.layout` and, if it succeeds, calls
  `pymupdf.layout.activate()` at **import time**. `pymupdf.layout` is a separate
  ~20 MB ONNX-model feature needing `onnxruntime`; when PyInstaller bundles its
  Python but not the models/runtime, `activate()` raises a *non-ImportError* and
  the whole `import pymupdf4llm` dies (PDF→MD then silently falls back to flat
  `_pdf_text`). Fix: `--exclude-module pymupdf.layout --exclude-module
  onnxruntime --exclude-module rapidocr_onnxruntime` so the import cleanly
  `ImportError`s → classic text engine (which gives great Markdown and is what we
  want). `pdf_to_md` also calls `use_layout(False)` defensively and logs the
  reason on any fallback. **Do not remove these excludes** — they keep the exe
  lean and PDF→MD structure-aware. The harmless "Consider using the
  pymupdf_layout package…" stderr line is expected.

## Layout
```
app.py            GUI (App + views) + Recent-history store + CLI + entry point;
                  re-exports the bud3eij functions for headless use
bud3eij\          pure, GUI-free logic (importable/testable without the GUI):
  __init__.py
  formats.py      format model, helpers, ConversionError + Cancelled, and the shared
                  image helpers open_image / flatten / has_alpha / contrast_bg (v4.5)
  device.py       pick_device + free_cuda - torch device choice that is safe on
                  RTX 50 / broken CUDA, and CUDA cache release (v4.5)
  hardware.py     scan / assess / require + NEEDS - the PC scan and the per-tool
                  RAM / VRAM / disk limits that gate the heavy AI tools (v4.5)
  converters.py   convert_file + all document/image/AV converters
  youtube.py      download_youtube + update_downloader (yt-dlp + deno)
  tiktok.py       download_tiktok - SnapTik-style no-watermark downloader
                  (tikwm resolver primary + yt-dlp fallback) (TikTok page, v4.4)
  ffmpeg.py       ensure_ffmpeg - on-demand static ffmpeg download (launch prep)
  background.py   remove_background + BG_MODELS (Marquee bg remover)
  upscale.py      upscale_image + TARGETS (Marquee upscaler, UltraSharp V2 via spandrel)
  vanguard.py     detect_ai_text + CONFIDENCE_TIERS (Vanguard AI text detector)
  ocr.py          extract_text (Vanguard Text Extraction, RapidOCR)
  fontid.py       identify_font + FONTID_FILES (Vanguard What's The Font)
  sonara.py       split_stems + save_stem + STEMS (Sonara stem splitter, Demucs)
  stemplayer.py   StemPlayer (real-time 4-stem mixer on sounddevice)
  nexus.py        currency/units/timezone converters + QR builders (Nexus, v4.2)
  imageprompt.py  image_to_prompt + PROMPT_MODES (Marquee Image → Prompt, Qwen2-VL, v4.3)
  asciiart.py     image_to_ascii + save_ascii (Marquee ASCII Art, pure PIL/numpy, v4.3)
  features.py     feature-group availability detection (find_spec) for the
                  installer feature-gating — hides a nav section whose deps
                  aren't installed (launch prep, 2026-06-15); Marquee per tool
                  via marquee_tools() / bg_tiers() (v4.5)
requirements.txt  dev "everything" install: -c constraints.txt + all groups
requirements/     per-feature dependency split the installer composes — see
                  requirements/README.md:
  base.txt / marquee.txt / vanguard.txt / sonara.txt   feature groups
  torch-cpu.txt / torch-cuda.txt (CUDA 12.6) / torch-cu130.txt (CUDA 13.0,
                  RTX 50 / Blackwell, v4.5) - pinned +cpu/+cu126/+cu130 builds
  constraints.txt the tested lock (pip -c), every installer step but yt-dlp (v4.5)
installer\        the feature-selective installer: bootstrap.py (pip plan, GPU ->
                  torch pick, --log), bud3eij.iss (Inno Setup), build.ps1 (stages
                  the standalone Python + VC++ DLLs), test-sandbox.ps1 — see
                  installer/README.md
docs/DISTRIBUTION.md  the public-launch distribution architecture (installer-builds-env)
docs/AUDIT_2026-12.md the Dec 2026 multi-agent audit (finding IDs A1-01 … A9-17)
docs/OVERHAUL_PLAN.md the v5 plan (Phase 0 = the v4.5 hotfix, done; Phase 1 next)
CHANGELOG.md      user-facing patch notes
PHASES.md         public-launch phase tracker (companion to PROGRESS.md)
THIRD_PARTY.md    third-party library + model license notices (incl. PyMuPDF /
                  pymupdf-layout AGPL, UltraSharp CC-BY-NC-SA on both tiers, the
                  unclear Demucs weights licence); LICENSE is MIT;
                  SYSTEM_REQUIREMENTS.md (GPU/driver matrix, installed sizes)
README.md         user-facing docs
CLAUDE.md         this file
PROGRESS.md       running work log
AppLogo.png       source square logo -> exe/window icon
AppLogo.ico       generated multi-size icon (from AppLogo.png)
DashboardLogo.png in-app branding (sidebar header + Home banner)
bud3eij_theme.json logo-derived red CustomTkinter theme (must be bundled)
assets\filetypes\ colored file-type icons (vscode-icons, MIT) — must be bundled
assets\ui\        monochrome nav/UI icons (lucide, ISC), tinted at runtime
assets\fonts\     bundled Inter TTFs (Regular/Medium/SemiBold/Bold, OFL) — the UI font
assets\data\      rates_seed.json — bundled ECB currency snapshot (Nexus offline seed)
assets\LICENSES.md icon attributions; regenerate via tools\fetch_icons.py (dev)
tools\fetch_icons.py  dev-only icon generator (Iconify -> PNG; not bundled)
tests\            verification scripts (v3.1): test_headless.py,
                  test_gui_smoke.py, test_com_paths.py, test_installer.py —
                  plain scripts, venv python
Bu D3eij.spec     LEGACY PyInstaller spec (unused by releases; see Commands)
.venv\            Python 3.11 venv, an overlay (--system-site-packages) on the
                  installed app's standalone Python (v4.5)
dist\Bu D3eij\    legacy PyInstaller output, if built (keep the folder together)
```
`build\` (PyInstaller intermediates) is disposable and not kept.
