"""Bu D3eij installer bootstrap — sets up the managed Python environment.

Run BY the target (relocatable / standalone) Python during installation: it
pip-installs the Core dependencies plus whichever optional feature groups the user
selected, with the PyTorch build that fits this PC. The feature -> requirements
mapping mirrors `requirements/` (see requirements/README.md + docs/DISTRIBUTION.md).
Every step except the yt-dlp upgrade is pinned by requirements/constraints.txt.

The Inno Setup installer (see installer/README.md) invokes this with the target
python after laying down the app source:

    python bootstrap.py --features marquee,vanguard --torch auto --log <file>
    python bootstrap.py --features marquee,sonara  --torch cpu --reqs-dir <dir>
    python bootstrap.py --features all --torch cu130 --dry-run    # print the plan
    python bootstrap.py --detect-gpu              # -> "cpu" | "cu126" | "cu130"

--torch: auto (GPU build only if nvidia-smi reports a supported GPU + driver, else
CPU), cpu, cuda (a GPU build regardless of the driver check), or cu126/cu130.

Exit code 0 on success; the failing step's pip exit code otherwise.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import textwrap
import time
from pathlib import Path

# Optional feature groups (Core is always installed). Canonical display order.
OPTIONAL_FEATURES = ("marquee", "vanguard", "sonara")
# Groups that pull PyTorch — if any is selected, a torch build is installed for them.
TORCH_FEATURES = {"marquee", "sonara"}

# group -> its requirements/<file> (Core == base.txt, always included).
REQ_FILES = {
    "core": "base.txt",
    "marquee": "marquee.txt",
    "vanguard": "vanguard.txt",
    "sonara": "sonara.txt",
}
# The tested lock, passed with -c to every step except the yt-dlp upgrade.
CONSTRAINTS = "constraints.txt"
# yt-dlp must keep up with YouTube: always upgraded, never constrained.
YTDLP = "yt-dlp[default,deno]"

# torch build -> requirements file. Each pins torch/torchvision/torchaudio with the
# local label (+cpu/+cu126/+cu130) so switching builds on reinstall really reinstalls.
TORCH_REQ = {"cpu": "torch-cpu.txt", "cu126": "torch-cuda.txt", "cu130": "torch-cu130.txt"}
TORCH_LABEL = {"cpu": "PyTorch (CPU)", "cu126": "PyTorch (CUDA 12.6)",
               "cu130": "PyTorch (CUDA 13.0)"}
# Lowest NVIDIA driver each GPU build runs on (CUDA 12.x / 13.x minor-version
# compatibility; Windows driver numbers).
MIN_DRIVER = {"cu126": (527, 41), "cu130": (580,)}
# cu126 has kernels for sm_50..sm_90 only; Blackwell (compute capability >= 10.0,
# e.g. the RTX 50-series) needs the CUDA 13.0 build (sm_75..sm_120).
BLACKWELL_CC = (10, 0)


def normalize_features(features) -> list[str]:
    """Expand 'all', drop unknowns, return the selected optional groups in order."""
    wanted = set(features)
    if "all" in wanted:
        return list(OPTIONAL_FEATURES)
    return [f for f in OPTIONAL_FEATURES if f in wanted]


def plan_install(features, torch_variant: str = "cpu") -> list[tuple[str, list[str]]]:
    """Ordered list of (label, pip install args); file names are relative to reqs_dir.

    Core goes FIRST (it needs no torch, so a failed multi-GB torch download can't
    leave the app without its GUI deps), then the always-upgrading yt-dlp step, then
    the torch-free groups, then the torch build (only if a selected group needs it),
    then the torch groups. Every step but yt-dlp is pinned by constraints.txt; the groups after torch are
    also constrained by the torch file so none of them can swap the build. Raises
    ValueError on an unknown torch variant.
    """
    selected = normalize_features(features)
    pins = ["-c", CONSTRAINTS]
    plan = [("Core", ["-r", REQ_FILES["core"], *pins]),
            ("Downloaders", ["-U", YTDLP])]
    # Torch-free groups (Vanguard) go before the multi-GB torch download, so a
    # failed torch step can't take them down with it.
    plan += [(f.capitalize(), ["-r", REQ_FILES[f], *pins])
             for f in selected if f not in TORCH_FEATURES]
    if TORCH_FEATURES & set(selected):
        if torch_variant not in TORCH_REQ:
            raise ValueError(f"unknown torch variant: {torch_variant!r}")
        torch_file = TORCH_REQ[torch_variant]
        plan.append((TORCH_LABEL[torch_variant], ["-r", torch_file, *pins]))
        pins = [*pins, "-c", torch_file]
        plan += [(f.capitalize(), ["-r", REQ_FILES[f], *pins])
                 for f in selected if f in TORCH_FEATURES]
    return plan


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.strip().split("."))


def pick_torch(smi_csv: str | None, force_gpu: bool = False) -> tuple[str, str]:
    """Choose the torch build from `nvidia-smi --query-gpu=name,compute_cap,
    driver_version --format=csv,noheader` output. Returns (variant, reason).

    The GPU with the highest compute capability decides (CUDA lists the fastest GPU
    first). A driver below the build's floor means CPU, unless force_gpu.
    """
    gpus = []
    for line in (smi_csv or "").splitlines():
        try:
            name, cc, driver = (p.strip() for p in line.rsplit(",", 2))
            gpus.append((_version(cc), _version(driver), name))
        except ValueError:  # blank / "[N/A]" / unexpected line
            continue
    if not gpus:
        if force_gpu:
            return "cu126", "GPU build requested but nvidia-smi gave no GPU details: CUDA 12.6"
        return "cpu", "No NVIDIA GPU found (nvidia-smi missing or too old): CPU build"
    cc, driver, name = max(gpus)
    variant = "cu130" if cc >= BLACKWELL_CC else "cu126"
    gpu = f"{name} (compute {'.'.join(map(str, cc))}, driver {'.'.join(map(str, driver))})"
    if driver >= MIN_DRIVER[variant]:
        return variant, f"{gpu}: {TORCH_LABEL[variant]}"
    old = (f"{gpu}: the {TORCH_LABEL[variant]} build needs driver "
           f"{'.'.join(map(str, MIN_DRIVER[variant]))}+")
    if force_gpu:
        return variant, old + "; installing it anyway (the app uses the CPU until the driver is updated)"
    return "cpu", old + ("; installing the CPU build. Update the NVIDIA driver and run "
                         "setup again to use the GPU")


def nvidia_smi_csv() -> str | None:
    """Best-effort nvidia-smi GPU query (name, compute_cap, driver_version)."""
    import shutil

    smi = shutil.which("nvidia-smi")
    if not smi:
        return None
    try:
        r = subprocess.run([smi, "--query-gpu=name,compute_cap,driver_version",
                            "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=15)
    except Exception:  # noqa: BLE001 - detection is best-effort
        return None
    return r.stdout if r.returncode == 0 else None


def resolve_torch(choice: str) -> tuple[str, str]:
    """--torch value -> (variant, reason). auto/cuda run the GPU detection."""
    if choice in TORCH_REQ:
        return choice, f"{TORCH_LABEL[choice]} chosen explicitly"
    return pick_torch(nvidia_smi_csv(), force_gpu=choice == "cuda")


def _note(log: str | None, msg: str, mode: str = "a") -> None:
    """Print a line and keep it in the install log (pip appends there too)."""
    print(msg, flush=True)
    if log:
        try:
            with open(log, mode, encoding="utf-8") as f:
                f.write(msg + "\n")
        except OSError:
            pass


def _pip_install(python: str, reqs_dir, args: list[str], log: str | None = None,
                 dry_run: bool = False) -> int:
    resolved, prev = [], ""
    for a in args:  # requirement / constraint file names live in reqs_dir
        if prev in ("-r", "-c"):
            a = str(Path(reqs_dir) / a)
            if not Path(a).exists():
                print(f"  missing requirements file: {a}", file=sys.stderr)
                return 1
        resolved.append(a)
        prev = a
    # --no-warn-script-location: the app imports these as modules and never calls
    # the installed console scripts, so pip's "not on PATH" notices are just noise.
    # --no-cache-dir: the installer never reuses pip's cache; it would keep a
    # multi-GB torch wheel around forever.
    cmd = [python, "-m", "pip", "install", "--no-input", "--no-warn-script-location",
           "--disable-pip-version-check", "--no-cache-dir"]
    if log:
        cmd += ["--log", log]
    cmd += resolved
    if dry_run:
        print(">>", " ".join(cmd), flush=True)
        return 0
    return subprocess.call(cmd)


# Plan label -> a plain-English description shown in the setup window.
_FRIENDLY = {
    "Core": "the core app (file converter, utilities, downloaders)",
    "Downloaders": "the latest YouTube / TikTok downloader (yt-dlp)",
    "Marquee": "the image tools (background remover, upscaler, image-to-prompt)",
    "Vanguard": "the text tools (AI detector, text extraction, font ID)",
    "Sonara": "the audio tools (stem splitter)",
}

_BANNER = (
    "\n" + "=" * 66 + "\n"
    "   Bu D3eij  -  Setup\n\n"
    "   Almost there! This window is installing the parts you chose.\n"
    "   It downloads the libraries the app needs and sets them up on\n"
    "   THIS computer - nothing of yours is uploaded anywhere.\n\n"
    "   Depending on what you picked and your internet speed this can\n"
    "   take from under a minute to several minutes. Please leave this\n"
    "   window open until it says \"All set\".\n"
    + "=" * 66 + "\n"
)


def _set_console_title(title: str) -> None:
    """Name the setup console so it's clearly Bu D3eij's, not a stray terminal."""
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(title)
    except Exception:  # noqa: BLE001 - cosmetic only
        pass


def _friendly_label(label: str) -> str:
    if label.startswith("PyTorch"):
        backend = "GPU" if "CUDA" in label else "CPU"
        return f"the AI engine (PyTorch, {backend} build)"
    return _FRIENDLY.get(label, label)


def run(features, torch_choice: str, reqs_dir, python: str | None = None,
        dry_run: bool = False, log: str | None = None) -> int:
    python = python or sys.executable
    variant, why = "cpu", ""
    if TORCH_FEATURES & set(normalize_features(features)):
        variant, why = resolve_torch(torch_choice)
    plan = plan_install(features, variant)

    if dry_run:  # terse output for the dev / CLI dry run
        print(f"Target Python: {python}")
        print(f"Requirements:  {reqs_dir}")
        if why:
            print(f"PyTorch:       {why}")
        for i, (label, args) in enumerate(plan, 1):
            print(f"\n[{i}/{len(plan)}] {label}", flush=True)
            if _pip_install(python, reqs_dir, args, log, dry_run=True):
                return 1
        print("\nPlan OK (dry run).", flush=True)
        return 0

    # Friendly, self-explaining setup console (this is what the user watches).
    _set_console_title("Bu D3eij  -  Setup")
    print(_BANNER, flush=True)
    _note(log, f"Bu D3eij setup {time.strftime('%Y-%m-%d %H:%M:%S')}  python={python}  "
               f"features={','.join(normalize_features(features)) or 'core'}", mode="w")
    if why:
        _note(log, f"  PyTorch: {why}")
    total = len(plan)
    for i, (label, args) in enumerate(plan, 1):
        friendly = _friendly_label(label)
        print("\n" + "-" * 66, flush=True)
        _note(log, f"  Step {i} of {total}:  installing {friendly}")
        if label.startswith("PyTorch") and "CPU" not in label:
            print("  This is the big one. It can take several minutes to download\n"
                  "  and install - that is completely normal. Please keep this\n"
                  "  window open; it is working even when it looks quiet.", flush=True)
        print("-" * 66, flush=True)
        code = _pip_install(python, reqs_dir, args, log)
        if code != 0:
            _note(log, f"\n  Sorry - installing {friendly} did not finish (pip exit code {code}).")
            print("  Common causes: no internet connection, not enough disk space,\n"
                  "  or antivirus blocking the download."
                  + (f"\n  Details: {log}" if log else ""), file=sys.stderr)
            print("  Fix the cause and run the installer again.", file=sys.stderr)
            time.sleep(8)
            return code

    _note(log, "\n  All set! Bu D3eij is ready to use.")
    # pick_torch found a GPU whose driver is too old: repeat that last (pip's output
    # scrolled the first mention away) and leave time to read it.
    old_driver = "needs driver" in why
    if old_driver:
        _note(log, textwrap.fill(f"{why}.", 66, initial_indent="\n  NOTE: ",
                                 subsequent_indent="  "))
    print("   You can close this window - it will close on its own in a moment.", flush=True)
    time.sleep(20 if old_driver else 3)  # let the user read it before the window closes
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Bu D3eij installer bootstrap")
    p.add_argument("--features", default="",
                   help="comma-separated optional groups: marquee,vanguard,sonara (or 'all')")
    p.add_argument("--torch", default="auto", choices=["auto", "cpu", "cuda", *TORCH_REQ],
                   help="PyTorch build for the torch features (default: auto-detect)")
    p.add_argument("--reqs-dir",
                   default=str(Path(__file__).resolve().parent.parent / "requirements"),
                   help="path to the requirements/ directory")
    p.add_argument("--python", default=None,
                   help="target python exe to install into (default: this interpreter)")
    p.add_argument("--log", default=None,
                   help="install log file (rewritten each run; pip appends its details)")
    p.add_argument("--dry-run", action="store_true",
                   help="print the install plan without running pip")
    p.add_argument("--detect-gpu", action="store_true",
                   help="print the auto-detected build (cpu | cu126 | cu130), then exit")
    a = p.parse_args(argv)
    if a.detect_gpu:
        variant, why = resolve_torch("auto")
        print(variant)
        print(why, file=sys.stderr)
        return 0
    features = [f.strip().lower() for f in a.features.split(",") if f.strip()]
    return run(features, a.torch, a.reqs_dir, python=a.python, dry_run=a.dry_run,
               log=a.log)


if __name__ == "__main__":
    raise SystemExit(main())
