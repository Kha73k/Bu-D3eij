# System Requirements

Bu D3eij is a **Windows-only** desktop application. Everything runs **locally** —
no account and no internet for the core converters. The AI tools download their
models once, on first use, then work offline.

## Minimum
- **OS:** Windows 10 64-bit (build 1903+) or Windows 11
- **CPU:** any modern x64 processor
- **RAM:** 8 GB
- **Disk:** ~1 GB for the app + Core components; each optional feature adds its
  libraries at install time and its AI models on first use (tables below)
- **GPU:** none required — the AI tools fall back to CPU automatically

## Recommended (for the AI tools)
- **GPU:** NVIDIA with CUDA support, ~8 GB VRAM. Setup picks the PyTorch build
  automatically from the GPU and driver (`nvidia-smi`):
  - GTX 900 series through RTX 40 series: CUDA 12.6 build, driver **527.41+**
  - RTX 50 series and other Blackwell GPUs: CUDA 13.0 build, driver **580+**
  - Older driver, or no NVIDIA GPU: the CPU build (update the driver and re-run
    setup to switch). The PyTorch page in setup can also force CPU or GPU.
  - With a CUDA GPU, stem splitting, upscaling, image captioning, and HR
    background removal run in seconds.
  - CPU-only: the same tools work but are far slower (stem splitting ~20×).
- **RAM:** 16 GB

## What each heavy AI tool needs (checked by the app)
The app reads this PC's RAM, NVIDIA GPU and free disk space. A tool this PC can't
run refuses to start and says why. **Tools → This PC** (or `app.py --hardware`)
lists the verdict for every tool. Limits are measured peaks plus room for Windows.

| Tool | With an NVIDIA GPU | Without a GPU |
|------|--------------------|---------------|
| Background Remover · Omega | 8 GB RAM (6 GB+ VRAM for full speed) | **24 GB RAM** |
| Image → Prompt | 8 GB RAM (6 GB+ VRAM) | **16 GB RAM** |
| Upscaler · Fast / Max | 4 / 6 GB RAM (2 / 3 GB+ VRAM) | 4 / 8 GB RAM |
| Stem Splitter | 8 GB RAM (2 GB+ VRAM) | 8 GB RAM |
| AI Text Detector | runs on the processor | 6 GB RAM |

- The Stem Splitter limits cover a song of up to 10 minutes. Longer audio needs
  about 1 GB more for every 3 minutes.
- Image → Prompt and the AI Text Detector also need about 5.5 GB and 3 GB of free
  disk space for their one-time download.
- A GPU with less video memory than listed still runs the tool, more slowly: the
  NVIDIA driver (536.40+) puts the overflow in shared system memory. If that
  setting ("CUDA - Sysmem Fallback Policy") is turned off, a small card can run
  out of memory instead.
- Every other tool (Flash/Mid background removal, OCR, font ID, ASCII art, the
  converters and downloaders) peaks around 1 GB and runs on any PC.

## Optional
- **Microsoft Word / PowerPoint** — high-fidelity DOCX/PPTX → PDF (a text-only
  fallback is used when they're absent).
- **FFmpeg** — needed for audio/video conversion and YouTube downloads. **No
  manual install required**: the app uses a system ffmpeg if present, otherwise
  downloads a pinned static build (~109 MB) on first A/V use into
  `~/.bud3eij/ffmpeg/`.

## AI model downloads (on first use)

| Feature | Approx. model download |
|---------|------------------------|
| File Converter · Nexus utilities | none |
| Marquee · Background Remover | 5 MB (Flash) – ~450 MB (Omega / BiRefNet_HR) |
| Marquee · Image Upscaler | 28 MB (Fast) – 133 MB (Max) |
| Marquee · Image → Prompt | ~4.4 GB (Qwen2-VL-2B) |
| Vanguard · AI Text Detector | ~1.7 GB |
| Vanguard · Text Extraction (OCR) | ~15–30 MB |
| Vanguard · What's The Font | ~64 MB |
| Sonara · Stem Splitter | ~320 MB |

## Disk usage by feature (libraries installed by setup)

| Feature | Approx. installed size |
|---------|------------------------|
| Core (always) | ~0.6 GB |
| Vanguard | ~0.25 GB |
| Marquee | ~0.4 GB + PyTorch |
| Sonara | ~0.05 GB + PyTorch |
| PyTorch (shared by Marquee and Sonara) | ~0.5 GB CPU build · ~4 GB NVIDIA GPU build |

Setup also needs a **temporary** download of up to ~2.5 GB while it installs the
GPU build of PyTorch, and writes a log to `install.log` in the install folder.
The lightweight tools (File Converter, Nexus, OCR, font ID, AI Text Detector,
basic background removal) do **not** need PyTorch.
