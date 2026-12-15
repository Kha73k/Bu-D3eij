# Third-Party Licenses & Notices

Bu D3eij's own source code is licensed under the **MIT License** (see
[`LICENSE`](LICENSE)). The application depends on third-party libraries and
**downloads third-party AI models at runtime**. Those components are owned by
their respective authors and remain under their own licenses, summarized below.

Two of them carry obligations beyond a simple permissive license — read
**Important notices** first.

## Important notices

### PyMuPDF / pymupdf-layout — AGPL-3.0 (affects distributed binaries)
The **PDF→Markdown** and **PDF→DOCX** converters depend on **PyMuPDF** (via
`pymupdf4llm` and `pdf2docx`), which is dual-licensed **GNU AGPL-3.0 or an
Artifex commercial license**. `pymupdf4llm` 1.28+ also hard-requires
**pymupdf-layout** (it pulls `onnxruntime` + `networkx` into Core; the app turns
its layout engine off). pymupdf-layout **1.28.0 was "Polyform Noncommercial or
Artifex Commercial"**; the installer pins **1.28.2**, which is AGPL-3.0 or Artifex
commercial like PyMuPDF (`requirements/constraints.txt` — don't move it without
re-checking the licence). MIT covers Bu D3eij's own source, but any
**bundled binary** (the PyInstaller `.exe`) that includes PyMuPDF is a combined
work conveyed under the **AGPL-3.0**: whoever redistributes that binary must
provide the complete corresponding source (this repository) under
AGPL-compatible terms. This project is fully open-source, so publishing its
source here satisfies that obligation. A closed-source build would require an
Artifex commercial license, or removing the PyMuPDF-backed converters.

### UltraSharp V2 — CC-BY-NC-SA 4.0 (non-commercial)
**Both** image upscaler tiers — **Fast** (`4x-UltraSharpV2_Lite`) and **Max**
(`4x-UltraSharpV2`) — download Kim2091's **UltraSharp V2** models, licensed
**CC-BY-NC-SA 4.0** (non-commercial · attribution · share-alike). They
are **never bundled or re-hosted** — the app downloads them on demand from the
author's Hugging Face repository. Non-commercial use (a free tool) is permitted
with attribution. If Bu D3eij is ever monetized, swap the upscaler for a
permissively licensed model.

## AI / ML models (downloaded on demand, not bundled)

| Tool | Model | Author / Source | License |
|------|-------|-----------------|---------|
| Vanguard · AI Text Detector | ai-text-detector-v1.01 (ONNX export) | desklib | MIT |
| Vanguard · Text Extraction | RapidOCR / PP-OCRv6 | RapidAI / PaddlePaddle | Apache-2.0 |
| Vanguard · What's The Font | font-classify-onnx | Storia AI | MIT |
| Marquee · Background Remover (Flash/Mid) | u2netp · isnet-general-use (via rembg) | rembg / Qin et al. | MIT / Apache-2.0 |
| Marquee · Background Remover (Omega) | BiRefNet_HR | ZhengPeng7 | MIT |
| Marquee · Image Upscaler (Fast) | 4x-UltraSharpV2_Lite | Kim2091 | CC-BY-NC-SA 4.0 |
| Marquee · Image Upscaler (Max) | 4x-UltraSharpV2 | Kim2091 | CC-BY-NC-SA 4.0 |
| Marquee · Image → Prompt | Qwen2-VL-2B-Instruct | Alibaba / Qwen | Apache-2.0 |
| Sonara · Stem Splitter | Demucs htdemucs_ft | Meta AI (FAIR) | MIT code; weights unclear\* |

\* The Demucs code is MIT, but its author has described the licence of the
pretrained weights as unclear — treat them as research weights, not as MIT.

The Vanguard detector ONNX is a derivative of desklib's MIT-licensed model,
re-exported by this project and hosted for download. Every other model is pulled
from its author's own repository (Hugging Face / torch.hub) on first use.

## Python libraries

Permissive (MIT / BSD / Apache-2.0 / PSF / Unlicense / HPND):

- customtkinter (MIT), tkinterdnd2 (MIT), Pillow (HPND / MIT-CMU), truststore (MIT)
- python-docx (MIT), python-pptx (MIT), markdownify (MIT)
- mammoth (BSD-2-Clause), numpy (BSD-3-Clause)
- pint (BSD-3-Clause), qrcode (BSD-3-Clause)
- pdf2docx (Apache-2.0)†, transformers (Apache-2.0),
  timm (Apache-2.0), kornia (Apache-2.0), tokenizers (Apache-2.0),
  rapidocr (Apache-2.0), tzdata (Apache-2.0)
- onnxruntime (MIT), rembg (MIT), demucs (MIT), sounddevice (MIT), spandrel (MIT)
- torch · torchaudio · torchvision (BSD-3-Clause)
- pywin32 (PSF-2.0), yt-dlp (The Unlicense), yt-dlp-ejs (Unlicense AND MIT AND
  ISC — yt-dlp's YouTube challenge solver), deno (MIT — the JavaScript runtime
  yt-dlp-ejs runs on, shipped as a pip wheel), psutil (BSD-3-Clause)

Copyleft / dual-licensed:

- **pymupdf4llm / PyMuPDF / pymupdf-layout** — AGPL-3.0 or Artifex commercial
  (see Important notices).
- **mutagen** — GPL-2.0-or-later (audio tagging; pulled in by `yt-dlp[default]`).

† `pdf2docx` is Apache-2.0 but depends on PyMuPDF (AGPL-3.0).

## External tools (not bundled)

- **FFmpeg** — needed at runtime for audio/video conversion and YouTube downloads.
  Bu D3eij uses a system ffmpeg if present, otherwise **downloads a pinned static
  build on demand** (gyan.dev essentials via its GitHub mirror, SHA-256 + size
  verified) into `~/.bud3eij/ffmpeg/` on first A/V use. It is **not bundled or
  re-distributed** by us — the user fetches it from the original distributor (the
  essentials build is GPL/LGPL).
- **Microsoft Word / PowerPoint** — optional; used via COM for high-fidelity
  DOCX/PPTX → PDF when installed. Not distributed.

## Bundled assets

Icons (vscode-icons — MIT; Lucide — ISC) and the Inter font (SIL OFL 1.1) — see
[`assets/LICENSES.md`](assets/LICENSES.md).

The installer also bundles the **Microsoft Visual C++ runtime** DLLs (`msvcp140.dll`
etc.) next to the standalone Python — redistributable under Microsoft's Visual C++
redistributable terms, and required by `onnxruntime` on machines without the VC++
redistributable installed.

---

_License names above reflect each project's published license at the time of
writing; consult the upstream projects for full and current terms._
