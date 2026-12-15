# requirements/ — per-feature dependency split

The app is delivered by a **feature-selective installer that builds a managed
Python environment** (see [`docs/DISTRIBUTION.md`](../docs/DISTRIBUTION.md)). This
folder is the **feature → dependency contract** the installer composes from.

| File | Feature group | Tools | torch? |
|------|---------------|-------|--------|
| `base.txt` | **Core** (always) | File Converter · Nexus · YouTube / TikTok · ASCII Art | no |
| `marquee.txt` | Marquee | Background Remover · Upscaler · Image → Prompt | **yes** |
| `vanguard.txt` | Vanguard | AI Text Detector · Text Extraction · What's The Font | no |
| `sonara.txt` | Sonara | Audio Stem Splitter | **yes** |
| `torch-cpu.txt` | PyTorch, CPU build | any PC | — |
| `torch-cuda.txt` | PyTorch, CUDA 12.6 build | NVIDIA compute capability 5.0–9.0 (GTX 900 … RTX 40), driver ≥ 527.41 | — |
| `torch-cu130.txt` | PyTorch, CUDA 13.0 build | Blackwell, compute capability ≥ 10.0 (RTX 50 series), driver ≥ 580 | — |
| `constraints.txt` | **the tested lock** (pip `-c`) | pins the tested stack (torch, yt-dlp and its deps are exempt — see Notes) | — |

## Install order (what `installer/bootstrap.py` runs)
```powershell
# 1. Core FIRST - it needs no torch, so a failed torch download can't break the GUI
pip install --no-cache-dir -r requirements/base.txt -c requirements/constraints.txt
# 2. yt-dlp must track YouTube: ALWAYS upgraded, never constrained
pip install --no-cache-dir -U "yt-dlp[default,deno]"
# 3. Torch-free groups first, so a failed torch download can't take them down
pip install --no-cache-dir -r requirements/vanguard.txt -c requirements/constraints.txt
# 4. One PyTorch build, only if Marquee and/or Sonara is selected
pip install --no-cache-dir -r requirements/torch-cuda.txt -c requirements/constraints.txt
# 5. The torch groups, also constrained by the chosen torch file
pip install --no-cache-dir -r requirements/marquee.txt -c requirements/constraints.txt -c requirements/torch-cuda.txt
pip install --no-cache-dir -r requirements/sonara.txt -c requirements/constraints.txt -c requirements/torch-cuda.txt
```
The installer picks the torch file from `nvidia-smi --query-gpu=name,compute_cap,driver_version`
(`bootstrap.py --detect-gpu` prints its choice). The root
[`requirements.txt`](../requirements.txt) composes **all** groups with the lock — the
dev "everything" install.

## Notes
- **`constraints.txt`** started from `pip freeze` of the tested env. Bump a pin
  deliberately and re-run `tests/` before shipping. It leaves out torch/torchvision/
  torchaudio (pinned per build in `torch-*.txt`), yt-dlp + yt-dlp-ejs + deno (always
  upgraded), and certifi/requests/urllib3 (yt-dlp keeps raising their floors).
  Deliberate pins: pymupdf / pymupdf4llm / pymupdf-layout **1.28.2** (1.28.0's
  pymupdf-layout was Polyform Noncommercial; 1.28.2 is AGPL-3.0, see
  [`THIRD_PARTY.md`](../THIRD_PARTY.md)), customtkinter 6.0.0, rapidocr 3.9.1, and
  opencv-python == opencv-python-headless (they share one `cv2` folder).
- **torch pins carry the local label** (`torch==2.12.0+cu126`, `+cpu`, `+cu130`): a
  bare `==2.12.0` is "already satisfied" by any build, so switching CPU ↔ GPU on
  reinstall would silently do nothing. Passing the torch file as a second `-c` to
  the later steps makes any group that wants a different torch fail loudly instead
  of swapping in PyPI's CPU build.
- The torch files use **`--extra-index-url`**, not `--index-url`: pip honours index
  options inside `-c` files, and an `--index-url` there would hide PyPI from the
  group steps.
- **CUDA 13.0 for Blackwell:** it is the lowest CUDA tag with sm_100/sm_120 kernels
  that has this exact torch 2.12.0 / torchvision 0.27.0 / torchaudio 2.11.0 on
  cp311 win_amd64 (cu128 stops before torch 2.12.0). cu130 drops Maxwell/Pascal/
  Volta, so older GPUs stay on cu126.
- `onnxruntime` appears in `marquee.txt` and `vanguard.txt`, and Core also gets it via
  pymupdf-layout; pip de-duplicates.
- ML model **weights** are not pip deps — they download on first tool use into
  `~/.bud3eij/models/` (and `~/.u2net/`).
