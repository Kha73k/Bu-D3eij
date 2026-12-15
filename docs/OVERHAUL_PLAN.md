# Bu D3eij v5: overhaul plan

Written 2026-12-03 from a multi-agent audit of the codebase and five research sweeps covering models, dependencies, the Rust GUI and packaging, Rust crates, and Rust ML.

- Every bug finding cites its ID. The full list, with the failure scenario, the fix and the verifier's reasoning for each, is in [`AUDIT_2026-12.md`](AUDIT_2026-12.md).
- Effort figures are rough full-time-equivalent estimates for one developer working with AI help. Roughly double them for part-time work.

## The short version

1. **The code is in decent shape, but eight real bugs hurt users today.**
   - Sonara's Split button can get stuck until restart.
   - Sonara's replay is silent after the song ends.
   - YouTube downloads with Arabic titles overwrite each other.
   - Phone photos come out sideways.
   - TXT→PDF prints Arabic and Chinese as black boxes.
   - Omega crashes on every CPU-only machine.
   - Every torch tool crashes on RTX 50-series GPUs.
   - yt-dlp is frozen at its install-day version and runs without the JavaScript runtime YouTube now requires.

   All eight are small fixes. In total the audit kept 152 findings: 9 high, 41 medium, 70 low, and 32 "a Rust port must keep this behaviour" notes.
2. **Several models are outdated, and some licences matter for a public app.**
   - Outdated: bg-remover Flash and Mid (2020 and 2022 models) and Image→Prompt (Qwen2-VL, 2024).
   - The OCR tiers silently changed underneath the app.
   - Licences:
     - **Both** UltraSharp tiers are CC BY-NC-SA, not just Max.
     - The Demucs author now calls the weights licence "not clear".
     - The installed `pymupdf-layout` 1.28.0 is **Polyform Noncommercial**, and it isn't listed in THIRD_PARTY.md.
3. **Rust is the right move, but not as a big-bang rewrite.**
   - First ship a new **Tauri 2** UI over the existing `bud3eij/` Python logic, which runs as a sidecar process. That release is v5.0.
   - Then move the logic into Rust one module at a time, each one gated by golden-output tests.
   - The research found an ONNX or GGUF path for every model (via `ort` and llama.cpp), so the app can eventually run **without Python or the ~4 GB of torch**. The only unsolved item is PDF→DOCX without Word.
4. **Rust Anything** (`erkamyaman/rust-anything`) fits as the parity checker for the pure-logic modules and the CLI. It does not write the Rust for you. See the section below.

## Decisions you need to make

These change the plan; everything else has a sensible default.

| # | Decision | Recommendation | Why it matters |
|---|---|---|---|
| D1 | GUI framework | **Tauri 2 + Svelte 5 + Tailwind** (reuse the website's glass design tokens) | It is the only option that fully covers Explorer drag-and-drop with real paths, animated visuals, accessibility and text highlighting. Slint can't take file drops from Explorer yet and requires attribution under its free licence. egui and iced look tool-like and have weak accessibility. |
| D2 | Migration style | **Strangler-fig**: new UI over the Python sidecar first | A big-bang rewrite means 4–6+ months with nothing shipped, while re-learning every fix recorded in CLAUDE.md. |
| D3 | Upscaler licence | A/B test **4xNomos2** (CC-BY-4.0, same architectures, published as ONNX) against UltraSharp V2. Switch if it comes within ~0.3 dB | Both current tiers are non-commercial. That's fine while the app is free, but it blocks any future monetisation. |
| D4 | PDF→DOCX without Word | Use **Word COM** when Word is installed; hide the option otherwise | pdf2docx has no Rust equivalent, and keeping it means keeping PyMuPDF's AGPL. |
| D5 | Code signing | **Microsoft Store** (free, Microsoft signs the package, no SmartScreen warning) plus **SignPath Foundation** (free for open source; needs working CI) or **Certum Open Source** (~€69/yr) for the direct download | Azure Artifact Signing is open to individuals only in the US and Canada. Windows 11 Smart App Control already blocks unsigned executables, including today's `python.exe`. |
| D6 | Windows 10 support | Keep it (DirectML GPU path); add Windows ML later | Windows ML's downloadable GPU providers need Windows 11 24H2, and your dev machine is Windows 10. |

---

## Phase 0: v4.5 hotfix (Python, ~1–2 weeks) — DONE 2026-12-03

> **Status:** released as **v4.5.0** on 2026-12-16. All 13 must-fix rows and every cheap win except the model swaps are in, plus a hardware check that refuses heavy AI tools a PC can't run (added 2026-12-06). The suites pass: test_installer 55/55, test_gui_smoke 134/134, test_com_paths 7/7, test_headless 204/204. Details are in `CHANGELOG.md` (v4.5.0) and `PROGRESS.md` (2026-12-03, 2026-12-06).
>
> **Done differently from the table:**
> - #3: playlist and channel links are **rejected** with a message (`_probe_single`), not trimmed with `playlist_items: "1"`.
> - #12: there is one `requirements/constraints.txt`, taken from a `pip freeze` of the tested env, plus per-build `torch-*.txt` pins with local labels. There is no per-variant `uv pip compile` and no hashes; those can come later. `--only-binary` was dropped because demucs 4.0.1 and several of its dependencies ship only as sdists.
> - OCR Max is the bundled PP-OCRv6 small detector plus the PP-OCRv5 English mobile recogniser (~8 MB). PP-OCRv6 medium was measured and rejected: ~8× slower, with a worse word error rate.
>
> **Deferred:**
> - The "cheap wins" model swaps were **not** done, because each needs an A/B test first: BG Flash/Mid → `birefnet-general-lite`/`birefnet-general`, and Image→Prompt → Qwen3-VL-2B. The `torch_dtype=` → `dtype=` rename did ship.
> - #6's CPU RAM warning for Omega became a hardware gate (2026-12-06): `bud3eij/hardware.py` scans the PC and refuses heavy AI tools it can't run (Omega on CPU needs 24 GB; measured peak 17.3 GB).
>
> **Known limitations still open after v4.5.0:**
> - Dropping a new file on a busy Upscaler or Sonara panel cancels the run silently.
> - 16-bit greyscale PNG/TIFF → PNG/TIFF is reduced to 8-bit.
> - Animated GIF→WebP is still lossy q80 (A6-14).
> - TXT→PDF takes ~24 s for a 200 KB line with no spaces.
> - The installer's `ai` disk estimate omits ~2.5 GB of temporary wheel space.
> - A requirements file missing from a build logs only "pip exit code 1".
> - Kepler GPUs are told to update their driver, which never helps.
> - Without a GPU, Omega needs 24 GB of RAM and Image→Prompt 16 GB (fp32 on the CPU; measured peaks 17.3 / 13.0 GB). A lower CPU resolution/precision could bring them to 8 GB PCs.
> - Existing installs keep reportlab/pdfplumber/ffmpeg-python until the app is uninstalled and installed fresh (installing over an existing copy keeps them). They are unused and harmless.
> - The installer compiles (ISCC 6), but its wizard, failure path and uninstaller have **not** been run on a clean VM yet.

**Rule for this phase:** fix things in `bud3eij/`, because that code becomes the v5.0 sidecar, so those fixes carry forward. In `app.py` (CustomTkinter, which v5 replaces), only fix one-liners. Do not migrate the Python environment to Python 3.13, rebuild on torch 2.15, or redo the UI; the rewrite replaces all of that.

### Must-fix

| # | Problem | IDs | Fix | Effort |
|---|---|---|---|---|
| 1 | Sonara: Clear during a split leaves Split stuck busy until restart; the split can't be cancelled; other panels show stale results after Clear | A4-01/A8-02, A8-03, A2-01, A4-05 | In the shared `_reset_image_tool`: call `button.stop_busy()` and `_fill_stop(progress)`, and give each panel a generation token. `split_stems(cancel=…)` checked inside `_CountingPool` stops a split within ~8 s of audio. | S–M |
| 2 | Sonara: Play after the song ends is silent | A8-01/A4-02 | Add `if not s.active: s.stop()` before `start()` in `StemPlayer.play` | S |
| 3 | YouTube: non-Latin titles all become `_`, so a later download returns the old file or overwrites it; playlist URLs download every video; no JavaScript runtime; yt-dlp never updates; warnings are hidden; "MP4" downloads are AV1 | A6-01, A6-08, A3-07/A6-09/A9-03, A6-10 | Use outtmpl `%(title).150B [%(id)s].%(ext)s` without `restrictfilenames`, and return `requested_downloads[-1].filepath`. Set `playlist_items: "1"`. Change the requirement to `yt-dlp[default,deno]`. Add a separate always-run `pip install -U` step and a Tools **Update downloaders** button. Send warnings to the log. Add a "Compatible (H.264)" format option. | M |
| 4 | Images: EXIF orientation is ignored (sideways phone photos in the Converter, Omega, Upscaler, OCR Max, Font ID, ASCII and Image→Prompt); transparency turns black; CMYK and 16-bit images crash or come out white | A6-02, A6-03, A7-02, A7-03, A7-04 | Add **one** `open_image()` helper in `formats.py`: `exif_transpose` → composite alpha onto white → CMYK to RGB → I;16 to 8-bit. Use it everywhere a tool calls `Image.open` today. | S |
| 5 | TXT→PDF (and the reportlab fallbacks) render Arabic and CJK as black boxes and collapse whitespace; `.txt` files with a BOM, UTF-16 or cp1256 encoding decode wrongly | A6-04, A6-05 | Render with PyMuPDF `insert_htmlbox`/Story (already installed; HarfBuzz shaping and right-to-left). In `_read_text`, detect the BOM first, then try the locale codepage, then cp1252. | M |
| 6 | Omega crashes on every CPU-only machine (fp16 weights, fp32 input) | A7-01 | Pass `dtype=torch.float32` when running on CPU. Warn that 2048² on CPU needs ~10 GB of RAM. | S |
| 7 | RTX 50-series (Blackwell) GPUs get cu126 torch, which has no kernels for them, so every torch tool crashes. Switching between CPU and CUDA builds on reinstall does nothing. | A9-01, A9-04 | Add a runtime `pick_device()` that only returns `cuda` when the GPU's architecture is in `torch.cuda.get_arch_list()`. In the installer, choose the CUDA build from `nvidia-smi --query-gpu=compute_cap`. Pin the `+cu…`/`+cpu` labels so a variant change forces a reinstall. | M |
| 8 | A save path whose suffix gets rewritten skips the overwrite check, so it can replace an unconfirmed file, including the source | A3-05, A8-12, A4-11 | If the suffix was rewritten, run `unique_path` again (one line per module) | S |
| 9 | Time zone "Now" uses the PC's clock but labels it as the From zone (default Dubai), so the result is wrong out of the box; the CLI has the same bug | A5-01/A8-04 | Treat "now" as an aware instant, and default From to the system time zone | S |
| 10 | Every A/V conversion pops up a console window under the installed `pythonw` launcher | A6-06 | Replace ffmpeg-python (last released 2019) with `subprocess.run(..., creationflags=CREATE_NO_WINDOW)` | S |
| 11 | AI Detector highlights shift right by one character for each emoji before them | A4-03 | Insert the text as tagged segments instead of computing offsets | S |
| 12 | Supply chain: no lock file and `>=`-only floors | A9-07, A7-10, A9-08, A6-21 | Use `uv pip compile` constraints per torch variant, passed with `-c` and `--only-binary` on every pip call. **Pin rapidocr** and set the PP-OCRv6 tiers explicitly. Pin `customtkinter==6.0.0`. Pin pymupdf/pymupdf4llm/pymupdf-layout to **1.28.2** (AGPL instead of Polyform NC) and add them to THIRD_PARTY.md. Pin the opencv package pair to the same version. | M |
| 13 | Installer: a failed pip run still produces a "successful" install that won't launch; no log; disk check ignores the GB-sized pip payload; 2.5 GB pip cache left behind; uninstall leaves ~5 GB plus model caches | A9-02, A9-10, A9-06, A9-05 | Install Core first. Skip "Launch" and show an error on failure. Add `pip --log`. Set `ExtraDiskSpaceRequired`. Add `--no-cache-dir`. Add `[UninstallDelete]` plus an "also delete models?" prompt. | M |

### Cheap wins to do alongside

- **Dead click:** GradientButton ignores the click after a job if the pointer never left it (A1-02). One line.
- **Clipped pages:** ScrollArea doesn't re-sync after a height-only resize, so pages are clipped with no scrollbar (A1-01). One line.
- **Unload freeze:** "Unload AI models" imports torch on the UI thread, freezing it 3–10 s and *adding* ~0.5 GB (A2-04). One `if 'torch' in sys.modules` check.
- **PDF→TXT speed:** it's 61–93× slower than the PyMuPDF that's already installed (A6-11).
- **Lost document content:** DOCX→TXT drops tables (A6-12); PPTX→MD crashes on decks without a notes placeholder and drops text in grouped shapes (A6-13).
- **ASCII Art missing in Core installs:** the installer advertises it, but the Marquee gate hides it (A6-18).
- **Word COM:** it can hang on password-protected files, and it adds every converted file to Word's Recent list (A6-19).
- **Upscaler waste:** the second ×4 pass ignores `_SR_MIN_GAIN`, so it does 14× the work for a 1.1× gain (A7-09).
- **VRAM:** the CUDA cache is never trimmed, so one Omega run leaves 8.3 GB of an 8.6 GB card reserved (A7-06).
- **ASCII colour output is luminance-inverted** (A7-05).
- **First AI Detector run:** it silently downloads 1.7 GB behind "loading…", and Reset+Detect corrupts the download. Fix: a "downloading" message, a progress bar, and a module lock (A4-06, A7-12).
- **Batch has no run guard:** Clear or a new drop mid-run is overwritten, and a second batch can start (A2-02).
- **Models:** switch BG Flash/Mid to `birefnet-general-lite`/`birefnet-general` (ONNX models already shipped in the installed rembg; Flash's download grows from 5 MB to 224 MB, so check speed). Image→Prompt can move to **Qwen3-VL-2B-Instruct**, which is built into the installed transformers 5.13; this also fixes the ~9 GB fp32 CPU load (A7-13). Rename `torch_dtype=` to `dtype=`.
- **Docs:** update CLAUDE.md, which is stale on the OCR tiers (now PP-OCRv6), "Demucs is best", "Real-ESRGAN" mentions, and the UltraSharp licence.

---

## Phase 1: groundwork for the rewrite (~1–2 weeks)

1. **`bud3eij/rpc.py`**: a long-lived sidecar that speaks one JSON object per line over stdio. Methods map 1:1 onto the existing `bud3eij` functions, with progress events, cooperative cancel (progress callbacks raise `Cancelled`), and large data passed as files.
   - `sys.stdout` must be redirected to stderr, because demucs and yt-dlp print to stdout.
   - Return Vanguard results as **text segments**, not offsets. Python, Rust and JavaScript count string positions differently, which is the bug behind A4-03.
2. **Golden tests:** turn `tests/test_headless.py` fixtures into recorded input/output pairs, and record the CLI with Rust Anything `app record`. Close the test gaps: TikTok, the CLI, and most converters have no tests, and some existing tests pass through silent fallbacks (A9-12, A9-13).
3. **Port contracts:** collect the 32 `rust-port-note` findings into a test list. Examples: the `unique_path` naming rules, Font ID's white padding, the Demucs segment math, the COM instance rules, the history.json schema, and the cache locations (so users don't re-download GBs).
4. **Model export tooling:** one `tools/export_*.py` per model that writes ONNX/GGUF plus golden fixtures. Self-host every artifact on your Hugging Face account, pinned by SHA-256 and exact size. Do the DeBERTa fp16 recipe here: ORT's `convert_float_to_float16(keep_io_types=True)`, then `auto_convert_mixed_precision` if parity fails.
5. **Release safety:** fix the Actions billing lock (SignPath needs CI), or keep a local release script that runs the tests and checks the staged Python (A9-11).

## Phase 2: v5.0, new shell over Python (~5–7 weeks)

- **Repo layout:** a Cargo workspace with `crates/core` (no GUI), `crates/cli` (a separate console exe, because a windowed Tauri exe has no console), and `crates/app` (Tauri), plus `ui/` (Svelte) and `python/` (today's `bud3eij/` + `rpc.py`).
- **Pages:** rebuild every page. GradientButton becomes CSS plus a small canvas particle layer. Theme, glass and fonts come from `website/`. Add `prefers-reduced-motion`.
- **Jobs:** a job id plus a cancellation token plus a Tauri `ipc::Channel` for progress. Job ids replace the generation counters, and **every job gets Cancel**.
- **Single instance, settings and logs:** `tauri-plugin-single-instance`; `settings.json`; history.json **kept in the same schema, written atomically** (A1-03); `tracing` logs plus a panic hook.
- **Installer:** a Tauri NSIS per-user installer of ~10–15 MB. Feature choice moves from the installer into the app as on-demand **packs** (the Python pack, models, ffmpeg/yt-dlp/deno). Updates via `tauri-plugin-updater`. **Back up the updater signing key**: if it's lost, existing users can never update again.
- **Ship v5.0.** Users get the new UI immediately, with the same logic underneath.

## Phase 3: Rust core, so the Core install needs no Python (~3–5 weeks)

| Module | Rust choice |
|---|---|
| formats, `unique_path` (with `create_new`, which fixes the A6-20 race), history, CLI | std, serde, clap |
| Image conversion | `image`, `png` (APNG), `webpx` (animated and lossy WebP), `tiff`; add AVIF/JXL |
| Nexus | `jiff` (time zones; 598 zones bundled), `fend-core` (units; spike verified temperatures), `qrcode` (PNG and SVG), **Frankfurter v2** (it covers the Gulf currency pegs, so `USD_PEGGED` can be deleted) |
| ASCII Art | `image` + `fontdue` |
| A/V, YouTube, TikTok | Pinned, SHA-256-checked **ffmpeg** (bump from 8.1.1 to 9.1), **yt-dlp.exe** (self-updates, ships EJS) and **deno.exe** run as separate processes, with progress read from JSON lines. TikTok via `ureq` against tikwm, with yt-dlp as fallback. **Remove the watermarked `wmplay` fallback, and tell the user that links go to tikwm.com** (A6-16, A6-17). |
| HTTPS | `ureq`/`reqwest` with `rustls-platform-verifier`, which uses the Windows certificate store, so the `truststore` workaround goes away. Link the C runtime statically with `+crt-static`. |

Gate each module on its golden outputs, using Rust Anything `diff`/`gate` for the pure ones.

## Phase 4: ONNX tools, documents and the player in Rust (~4–6 weeks)

- **ONNX Runtime via `ort` (2.0 release candidate, `load-dynamic`):**
  - CPU and **DirectML** ship by default (~25 MB; works on any DX12 GPU from NVIDIA, AMD or Intel on Windows 10 and 11).
  - An optional **TensorRT-RTX** add-on (~105 MB) for RTX 30-series and newer.
  - **No CUDA or torch to download.** Today's `torch/lib` alone is 3.9 GB.
- **Easy ports:**
  - Font ID.
  - rembg tiers (use `putalpha` everywhere for consistent edges).
  - **UltraSharp:** the official ONNX files are in the same Hugging Face repo, and parity with the current model was verified locally (max difference 5.8e-6, and faster).
  - DeBERTa detector with the `tokenizers` crate (the same Rust library the Python package wraps).
  - OCR via **`oar-ocr`** (PP-OCRv4–v6); self-host its models, which otherwise come from ModelScope.
- **One shared resumable downloader** (HTTP Range, exact size and SHA-256 check) replaces the three slightly different ones in today's code.
- **Owned model cache:** a single app-owned cache with `unload()`, and only one heavy GPU job at a time (A3-06, A7-06).
- **Documents:**
  - `pdf_oxide` for PDF→TXT/MD (MIT/Apache, **removes the AGPL**).
  - `office_oxide`/`undoc` for DOCX/PPTX reading, plus speaker notes via `zip` + `quick-xml`.
  - `docx-rs` for writing DOCX.
  - **Typst** for TXT→PDF; the spike showed correctly shaped right-to-left Arabic, and CJK needs a fallback font.
  - Office COM through a ~150-line IDispatch helper. Keep the Word multi-instance and PowerPoint owned-instance rules.
  - A/B the document output on a real corpus first, the same way the upscaler models were compared.
- **Sonara player:**
  - `cpal` with lock-free atomic gains.
  - `rubato` to resample once, because WASAPI rejects 44.1 kHz on 48 kHz devices.
  - `symphonia` for decoding, with ffmpeg as fallback; `hound` for WAV; MP3 via ffmpeg.

## Phase 5: heavy models off torch (~6–12 weeks, each gated on a measured A/B)

| Tool | Target | Risk |
|---|---|---|
| Omega | BiRefNet_HR official ONNX (1 GB fp32, ~0.5 GB fp16) | DirectML has no `DeformConv`. Measure the decomposed export on AMD and Intel; fall back to **BEN2** (MIT, 223 MB ONNX). |
| Stems | htdemucs_ft ONNX (MIT export, parity 7.4e-4), with demucs' segment/overlap/shift math ported. Later, a single **BS-RoFormer** 4-stem model (higher SDR, one model instead of a bag of 4). | The Demucs weights licence is unclear. The Mel-Band RoFormer vocal model's licence is unconfirmed: the HF card says MIT, but the GitHub repo has no LICENSE. |
| Image→Prompt | **Qwen3-VL-2B** GGUF via `llama-cpp-2` (Vulkan; ~2 GB at Q4 vs 4.4 GB bf16 today). A/B Qwen3.5-2B/4B. | Qwen3.5's Vulkan kernels are young. Whisper and llama.cpp each bundle their own copy of ggml, so they must either share one build or run as separate processes. |

After this phase, Python exists only as dev-time export tooling. Make "zero Python" a per-tool outcome, not a deadline.

## Phase 6: new features

The model-based features come from the model research; all of them are ungated, and their licences allow download-on-demand. The last two need no new model.

| Feature | Model/tool | Licence | Section |
|---|---|---|---|
| Speech-to-text and SRT/VTT subtitles (Arabic included) | whisper.cpp large-v3-turbo (574 MB q5) | MIT | Sonara |
| Object eraser (click to select) | MI-GAN (ONNX) + SAM 2.1 tiny | MIT / Apache-2.0 | Marquee |
| Karaoke / vocals-only fast mode | Mel-Band or BS-RoFormer vocals | confirm licence first | Sonara |
| Voice cleanup / denoise | DeepFilterNet3 (Rust-native runtime) | MIT/Apache | Sonara |
| Translate text, or OCR then translate | reuse the Phase 5 VLM (Qwen3.5-4B covers 201 languages) | Apache-2.0 | Vanguard |
| Scanned PDF or photo → Markdown | PaddleOCR-VL-1.5 (0.9B, llama.cpp) | Apache-2.0 | Converter |
| Arabic OCR tier | PP-OCRv5 Arabic recogniser (already listed in rapidocr) | Apache-2.0 | Vanguard |
| Portrait blur | reuse the bg-remover's mask (no new model) | — | Marquee |
| AVIF / JPEG XL formats | `ravif`, `jxl-oxide` | BSD / MIT | Converter |

---

## Model status

| Tool | Today | Status | Recommendation |
|---|---|---|---|
| BG Flash / Mid | u2netp (2020) / isnet (2022) | **Outdated** | BiRefNet lite / general, as ONNX (already inside rembg) |
| BG Omega | BiRefNet_HR (torch) | Current; **crashes on CPU** (A7-01) | Keep it; move to ONNX in Phase 5 |
| Upscaler | UltraSharp V2 Lite / full | Quality current; **both tiers are NC** | A/B 4xNomos2 (CC-BY) (D3) |
| Image→Prompt | Qwen2-VL-2B (Sep 2024) | **Outdated** | Qwen3-VL-2B now; GGUF via llama.cpp later; A/B Qwen3.5 |
| AI Detector | desklib v1.01 (1.7 GB fp32) | Aging, no updates since early 2025 | A/B `tabularisai/ai-text-detection` (ModernBERT 149M, MIT; its RAID numbers are self-reported) |
| OCR | Documented as PP-OCRv4; actually **PP-OCRv6**, because rapidocr is unpinned. Max's English recogniser no longer exists, and Max re-downloads models from modelscope.cn | **Docs stale, tiers broken** (A7-10) | Pin it; Fast = v6 small, Max = v6 medium; add an Arabic tier |
| Font ID | storia font-classify | Current | Keep it; auto-crop the largest text line first |
| Stems | htdemucs_ft, demucs 4.0.1 (source-only package, archived upstream) | Aging; weights licence unclear | demucs 4.1.0 now (has a wheel, no torchaudio needed); ONNX, then BS-RoFormer |

## Dependency and platform risks

| Item | Risk | Action |
|---|---|---|
| torch cu126 | High | cu126 is a "legacy" build with no Blackwell kernels, and the line ends at torch 2.14.1. See must-fix #7. |
| yt-dlp | High | Needs a JS runtime (Deno) and needs to self-update. See must-fix #3. |
| No lock file | High | CustomTkinter 6.0, rapidocr with PP-OCRv6, and pymupdf-layout all arrived without anyone choosing them. A fresh install today would pull **PyMuPDF 2.2**, which pdf2docx hasn't been tested against. |
| pymupdf-layout | Med (licence) | 1.28.0 is Polyform NC and is pulled into Core along with onnxruntime. Pin 1.28.2 (AGPL). |
| torchaudio | Med | `torchaudio.load` now needs TorchCodec, so Sonara's fallback decoder is dead code. demucs 4.1.0 drops torchaudio. |
| CustomTkinter 6.0 | Med-Low | The internals the app uses still work. New: the mouse wheel moves sliders (and scrolls the page at the same time) (A4-08). |
| opencv | Med-Low | `opencv-python` and `opencv-python-headless` share one `cv2` folder. Pin both to the same version. |
| Python 3.11 | Med | End of life 2027-10, and numpy 2.5 needs ≥3.12. **Don't fix this in Python; the rewrite removes it.** |
| Frankfurter v1 | Low | Deprecated; v2 covers the Gulf currencies. |
| ffmpeg 8.1.1 | Low | 9.1 is out. Bump the pin and its SHA-256. |

## Where Rust Anything fits

- **Use it for:** recording today's behaviour of the pure modules (Nexus math, QR payloads, formats and `unique_path`, ASCII, Vanguard chunking, StemPlayer mix math) and of the **CLI** (`app record`), then `gate` each Rust port against those recordings.
- **Don't use it for:** the UI (it handles CLIs and servers, not GUIs) or the ML models (different runtimes never produce bit-identical floats; use our own tolerance-based parity checks, like the UltraSharp test).
- **Caveats:**
  - It's about 2 weeks old (v5.1.1) and changing fast.
  - Its recording sandbox is macOS/Linux only, and recording runs your real code, so run it on a copy of the repo.
  - It needs the MSVC toolchain plus Visual Studio Build Tools ("Desktop development with C++").

## Risks of the rewrite

1. **New models reach Rust slowly.** Python supports a new model the day it comes out; in Rust, each torch→ONNX port is its own research task with an A/B test.
2. **Document conversion quality is the weakest area of the Rust ecosystem.** Gate it on a real corpus.
3. **Three toolchains** (TypeScript, Rust, Python) during the transition, while CI is currently blocked.
4. **WebView2 uses ~100–200 MB of RAM.** Large data has to move as files, not over IPC.
5. **The VC++ runtime issue comes back** with `onnxruntime.dll` and `pdfium.dll`. Re-test on a clean Windows Sandbox.
6. **Scope creep.** Ship Phase 2 as v5.0 before porting any logic.

## Unverified claims (check before relying on them)

These came from research or from vendors, not from local tests:

- The driver floor and GPU list for the cu13x torch wheels.
- How pdf2docx behaves with PyMuPDF 2.x.
- tikwm's operator, terms and rate limits.
- tabularisai's RAID numbers (self-reported).
- Nomos2 vs UltraSharp quality (no published A/B).
- BiRefNet's decomposed deformable convolution on DirectML.
- The htdemucs and BS-RoFormer ONNX exports running on DirectML.
- Qwen3.5 speed on Vulkan.
- DeBERTa fp16 staying within parity tolerance.
- Whether `DisplayAlerts=0` suppresses Word's PDF-conversion prompt.
- Microsoft Store acceptance of an app that downloads packs at runtime.
