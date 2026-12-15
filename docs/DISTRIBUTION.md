# Distribution architecture (Phase 1)

**Decided 2026-06-15; updated for v4.5.0 (2026-12-03).** The product is a
**feature-selective installer that builds a managed Python environment** — *not* a
monolithic frozen `.exe`. Dependencies install on demand; the **PyTorch build is
picked from the user's GPU** (CPU / CUDA 12.6 / CUDA 13.0); **Windows only**.
Implementation details live in [`installer/README.md`](../installer/README.md) and
[`requirements/README.md`](../requirements/README.md).

## Why this shape
Bundling all of PyTorch into one PyInstaller exe is ~6 GB and forces every user to
download everything. The installer-builds-env model lets a user install only the
feature groups they want, with the right torch build for their hardware, while the
heavy ML **model weights keep downloading on demand** (already how the app works).
The old PyInstaller command/spec (`Bu D3eij.spec`) is legacy: no release uses it.

## What the installer assembles
1. **Relocatable standalone CPython 3.11** from `python-build-standalone`, shipped
   inside the installer (NOT the Windows *embeddable* zip — that omits tkinter,
   which the GUI needs, and has no pip/venv). `installer/build.ps1` also stages the
   VC++ C++ runtime DLLs (`msvcp140*`, `vcomp140`, `concrt140`) next to `python.exe`
   for onnxruntime, and `bud3eij/__init__.py` registers that folder with
   `os.add_dll_directory` and routes SSL through the OS trust store (`truststore`)
   because the standalone build ships no CA bundle.
2. **App source** — the `bud3eij/` package + `app.py` + `assets/` + theme + fonts +
   `requirements/` (small; copied into the install dir).
3. **Selected feature dependencies** — pip-installed from `requirements/` per the
   user's choices, every step pinned by `requirements/constraints.txt` (see below).
4. **PyTorch** — from the PyTorch index, only when a torch-dependent feature
   (Marquee / Sonara) is chosen. The build is pinned with its local label
   (`torch==2.12.0+cpu` / `+cu126` / `+cu130`), so switching builds on reinstall
   really reinstalls.
5. **Shortcuts** (Start menu / desktop) that run `{app}\python\pythonw.exe
   {app}\app.py` (no console window).

ML model **weights are not installed here** — they download on first use of each
tool into `~/.bud3eij/models/` (and `~/.u2net/` for rembg; Vanguard is self-hosted
on Hugging Face; the rest from their authors). ffmpeg (~109 MB) also downloads on
first A/V use into `~/.bud3eij/ffmpeg/` unless one is on PATH.

## Feature groups → dependencies
See [`requirements/README.md`](../requirements/README.md) for the file-level split.

| Group | Tools | requirements | torch |
|-------|-------|--------------|-------|
| **Core** (always) | File Converter, Batch, Nexus, YouTube, TikTok, ASCII Art | `base.txt` | no |
| **Vanguard** | AI Text Detector, Text Extraction, What's The Font | `vanguard.txt` | no |
| **Marquee** | Background Remover, Upscaler, Image → Prompt | `marquee.txt` | yes (Omega, Upscaler, Image → Prompt; Flash/Mid run on onnxruntime) |
| **Sonara** | Audio Stem Splitter | `sonara.txt` | yes |

One PyTorch file installs if Marquee or Sonara is selected:

| File | Build | For |
|------|-------|-----|
| `torch-cpu.txt` | CPU | any PC (default when no usable NVIDIA GPU) |
| `torch-cuda.txt` | CUDA 12.6 | NVIDIA compute capability 5.0–9.0 (GTX 900 … RTX 40), driver ≥ 527.41 |
| `torch-cu130.txt` | CUDA 13.0 | Blackwell, compute capability ≥ 10.0 (RTX 50), driver ≥ 580 |

The app also checks at runtime (`bud3eij/device.py` `pick_device()`): if the
installed torch build has no kernels for the GPU, or CUDA fails to initialise, the
AI tools run on the CPU instead of crashing. The UI hides what isn't installed
(`bud3eij/features.py`): Vanguard and Sonara per group, and Marquee **per tool**,
so a Core-only install still shows ASCII Art.

## Install flow (`installer/bud3eij.iss` + `installer/bootstrap.py`)
1. Welcome → license (MIT, with the AGPL/PyMuPDF + CC-BY-NC-SA/UltraSharp notices).
   (Windows SmartScreen may warn before setup starts — the build is unsigned; the
   website/README explain it.)
2. Components: **Core** (forced), optional **Vanguard**, and a **PyTorch AI
   engine** parent holding **Marquee** and **Sonara** (so torch's size counts
   once). Each has an `ExtraDiskSpaceRequired` from measured installed sizes.
3. PyTorch page (only if Marquee or Sonara is picked): **Automatic** (default —
   `nvidia-smi --query-gpu=name,compute_cap,driver_version` picks cpu / cu126 /
   cu130), **CPU only**, or **NVIDIA GPU** (forces a GPU build, skips the driver
   check).
4. Lay down the standalone Python + app source.
5. `bootstrap.py --log "{app}\install.log"` runs pip in this order:
   1. **Core** (`base.txt`) — first, so a failed torch download can't leave the
      app without its GUI deps;
   2. **`pip install -U "yt-dlp[default,deno]"`** — every run, the only
      unconstrained step (yt-dlp must track YouTube);
   3. **torch-free groups** (Vanguard);
   4. **the PyTorch file**, if needed;
   5. **the torch groups** (Marquee, Sonara), also constrained by the torch file so
      none can swap the build.

   Every pip call uses `--no-cache-dir`; every step except yt-dlp passes
   `-c constraints.txt`. A GPU found with too old a driver gets the CPU build, and
   the reason is repeated at the end of the console.
6. On failure: an error naming `install.log`, no "Launch" checkbox, a Finished page
   that says setup did not complete, and a non-zero setup exit code (for `/SILENT`).
   The shortcuts exist either way (if Core installed, the app starts with what's
   there; if not, it shows a "components are missing" message). Models download
   on first tool use.
7. Uninstall removes `{app}\python`, caches and `install.log`, then asks (default
   **No**, interactive only) whether to also delete `~/.bud3eij`, `~/.u2net` and
   `%LOCALAPPDATA%\Bu D3eij` (models, caches, history).

## Decisions baked in
- **PyMuPDF (AGPL-3.0)** is kept (it now also does TXT→PDF and PDF→TXT; reportlab,
  pdfplumber and ffmpeg-python were dropped in v4.5.0). MIT covers our source; the
  distributed environment is conveyed under AGPL, which the public GitHub source
  satisfies. pymupdf / pymupdf4llm / **pymupdf-layout are pinned to 1.28.2** —
  pymupdf-layout 1.28.0 was Polyform Noncommercial, 1.28.2 is AGPL. License screen
  lists it. (See `THIRD_PARTY.md`.)
- **UltraSharp V2 (CC-BY-NC-SA, both tiers)** stays download-on-demand +
  attributed; fine for a free build.
- **One lock for every install** (`constraints.txt`, from a `pip freeze` of the
  tested env). Deliberately unpinned: torch (pinned per build in `torch-*.txt`),
  yt-dlp / yt-dlp-ejs / deno (always upgraded), certifi / requests / urllib3
  (yt-dlp keeps raising their floors). No hashes yet, and no `--only-binary`
  (demucs 4.0.1 and some of its deps ship only as sdists).

## Open items
- **Clean-VM run of the v4.5.0 installer:** it compiles (ISCC 6), but the wizard,
  the failure path and the uninstall prompt have not been run on a pristine
  machine. `installer/test-sandbox.ps1` opens it in Windows Sandbox.
- **Upgrade quirk:** Custom-setup users coming from ≤ 4.4.0 see Marquee/Sonara
  unchecked (they moved under the new `ai` parent component).
- **Disk estimate:** the `ai` component's figure omits ~2.5 GB of temporary wheel
  space that pip needs while installing torch.
- **Offline / repair**; an optional "pre-download models" step for air-gapped
  machines.
- **CI**: matrix-test that each feature group installs and its tools import
  (`release.yml` is dormant while Actions billing is locked).
