"""What this PC can run: a one-time hardware scan + per-tool requirements.

`scan()` reads the PC once (RAM, processor, NVIDIA GPUs via nvidia-smi, the
installed torch build) without importing torch. `assess(tool)` predicts the
device a heavy AI tool would use and says why this PC can't run it, if it
can't. The tools call `require(tool)` when they load their model: it picks the
device and raises ConversionError when the PC can't run the tool, so the CLI is
gated as well as the GUI.

A usable GPU with less video memory than a tool wants still runs it: since
driver 536.40 NVIDIA's Windows driver moves the overflow into shared system
memory ("CUDA - Sysmem Fallback Policy"). That is slower than a bigger card but
far lighter than the CPU path (Omega needs 17 GB of RAM there). Measured: a
9.1 GB peak ran fine on the 8 GB dev card.

A scan that fails (no nvidia-smi, an odd registry) never blocks a tool: an
unknown amount of RAM or disk counts as enough.
"""
from __future__ import annotations

import ctypes
import math
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from .formats import ConversionError

MODELS_DIR = Path.home() / ".bud3eij"  # where first-run model downloads land
_SLACK_GB = 0.5  # Windows reports a little less than the installed RAM/VRAM


@dataclass(frozen=True)
class Need:
    label: str
    cpu_ram: float          # GB of installed RAM to run on the processor
    gpu_vram: float = 0.0   # GB of video memory for full GPU speed (0 = CPU-only tool)
    gpu_ram: float = 0.0    # GB of installed RAM while it runs on the GPU
    download: float = 0.0   # GB fetched on first use (free-disk check)


# Thresholds = the measured peak process memory + ~3 GB for Windows and the app,
# rounded to a common RAM size. Measured Dec 2026 on an i5-12400F / 32 GB /
# RTX 3070 Ti (peak working set; GPU = peak torch allocation):
#   Omega            GPU 5.0 GB VRAM, 2.9 GB RAM   CPU 17.3 GB RAM (2048x2048 fp32)
#   Image -> Prompt  GPU 4.3 GB VRAM, 4.7 GB RAM   CPU 13.0 GB RAM (fp32)
#   Upscaler Fast    GPU 0.2 GB VRAM, 2.0 GB RAM   CPU 1.7 GB RAM  (to 4K, two passes)
#   Upscaler Max     GPU 1.4 GB VRAM, 2.6 GB RAM   CPU 2.9 GB RAM  (to 1080p)
#   Stem Splitter    GPU 1.0 GB VRAM, 2.0 / 3.0 GB RAM (1 / 4 min)  CPU 2.4 GB (1 min)
#   AI Text Detector CPU only, 2.3 GB RAM
# Stem Splitter RAM grows ~0.33 GB per minute of audio; its entry covers a
# 10-minute song and split_stems adds the rest (`extra_gb`). Tools not listed
# (Flash/Mid, OCR, font ID, ASCII, converters) peak near 1 GB and run anywhere.
NEEDS: dict[str, Need] = {
    "omega": Need("Omega background removal", cpu_ram=24, gpu_vram=6, gpu_ram=8),
    "imageprompt": Need("Image → Prompt", cpu_ram=16, gpu_vram=6, gpu_ram=8,
                        download=4.5),
    "upscale_fast": Need("Upscaler (Fast)", cpu_ram=4, gpu_vram=2, gpu_ram=4),
    "upscale_max": Need("Upscaler (Max)", cpu_ram=8, gpu_vram=3, gpu_ram=6),
    "sonara": Need("Stem Splitter", cpu_ram=8, gpu_vram=2, gpu_ram=8),
    "vanguard": Need("AI Text Detector", cpu_ram=6, download=1.8),
}

_SCAN: dict | None = None
_LOCK = threading.Lock()


def _ram_gb() -> float | None:
    """Installed (visible) physical RAM in GB, or None if it can't be read."""
    try:
        class _MemStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        status = _MemStatus()
        status.dwLength = ctypes.sizeof(_MemStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullTotalPhys / 2**30
    except Exception:  # noqa: BLE001 - non-Windows / odd host: unknown
        pass
    return None


def _cpu_name() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return " ".join(str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).split())
    except Exception:  # noqa: BLE001
        import platform

        return platform.processor() or "Unknown processor"


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.strip().split(".") if p.isdigit())


def parse_gpus(csv: str | None) -> list[dict]:
    """nvidia-smi `name,memory.total,compute_cap,driver_version` (noheader,
    nounits) -> [{"name", "vram_gb", "cc", "driver"}]. Bad lines are skipped."""
    gpus = []
    for line in (csv or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 4:
            continue
        name, mib, cc, driver = parts
        try:
            gpus.append({"name": name, "vram_gb": float(mib) / 1024,
                         "cc": _version(cc), "driver": _version(driver)})
        except ValueError:
            continue
    return gpus


def _nvidia_gpus() -> list[dict]:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return []
    try:
        r = subprocess.run(
            [smi, "--query-gpu=name,memory.total,compute_cap,driver_version",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:  # noqa: BLE001 - detection is best-effort
        return []
    return parse_gpus(r.stdout) if r.returncode == 0 else []


def torch_build() -> str | None:
    """The installed torch wheel's build ("cu126", "cu130", "cpu"), or None."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        local = version("torch").partition("+")[2]
    except PackageNotFoundError:
        return None
    return local or "cpu"  # PyPI's unlabelled Windows wheel is the CPU build


def scan() -> dict:
    """{"ram_gb", "cpu", "threads", "gpus", "torch"} for this PC (read once)."""
    global _SCAN
    with _LOCK:
        if _SCAN is None:
            _SCAN = {"ram_gb": _ram_gb(), "cpu": _cpu_name(),
                     "threads": os.cpu_count() or 0, "gpus": _nvidia_gpus(),
                     "torch": torch_build()}
        return _SCAN


def disk_free_gb(path: Path = MODELS_DIR) -> float | None:
    """Free GB on the drive that holds `path` (its nearest existing parent)."""
    for p in (path, *path.parents):
        if p.exists():
            try:
                return shutil.disk_usage(p).free / 2**30
            except OSError:
                return None
    return None


def gpu_usable(gpu: dict, build: str | None) -> bool:
    """Can this torch build run on this GPU? (Mirrors installer/bootstrap.py.)"""
    if build == "cu126":  # CUDA 12.6: Maxwell..Hopper, driver >= 527.41
        return (5, 0) <= gpu["cc"] < (10, 0) and gpu["driver"] >= (527, 41)
    if build == "cu130":  # CUDA 13.0: Turing..Blackwell, driver >= 580
        return gpu["cc"] >= (7, 5) and gpu["driver"] >= (580,)
    return False


def _usable_gpus(info: dict) -> list[dict]:
    from . import device

    if device._DEVICE == "cpu":  # the real torch probe already ran and said no
        return []
    return [g for g in info["gpus"] if gpu_usable(g, info["torch"])]


def assess(tool: str, device: str | None = None, *, cached: bool = True,
           extra_gb: float = 0.0) -> tuple[str, str | None]:
    """(device the tool runs on, why this PC can't run it — or None).

    `device` is the real torch device when known; otherwise it's predicted from
    the scan. `cached=False` adds the free-disk check for the first download.
    `extra_gb` is RAM on top of the usual need for an unusually large input.
    """
    need, info = NEEDS[tool], scan()
    if device is None:
        device = "cuda" if need.gpu_vram and _usable_gpus(info) else "cpu"
    base = need.gpu_ram if device == "cuda" else need.cpu_ram
    ram, ram_need = info["ram_gb"], math.ceil(base + extra_gb)
    if ram is not None and ram + _SLACK_GB < ram_need:
        if ram + _SLACK_GB >= base:  # only this big input is the problem
            return device, (f"{need.label} needs about {ram_need} GB of RAM for a file "
                            f"this long — this PC has {ram:.0f} GB. Try a shorter file.")
        return device, _ram_reason(need, ram, ram_need, device, info)
    if not cached and need.download:
        free = disk_free_gb()
        if free is not None and free < need.download + 1:
            return device, (f"{need.label} needs about {need.download + 1:.0f} GB of free "
                            f"disk space for its one-time download — only {free:.1f} GB "
                            f"is free on {MODELS_DIR.anchor or 'the drive'}.")
    return device, None


def _ram_reason(need: Need, ram: float, ram_need: float, device: str,
                info: dict) -> str:
    where = "" if device == "cuda" or not need.gpu_vram else " without a GPU"
    text = (f"{need.label} needs {ram_need:g} GB of RAM{where} — this PC has "
            f"{ram:.0f} GB.")
    if device == "cuda" or not need.gpu_vram:
        return text
    if info["gpus"]:  # an NVIDIA card this install can't use (CPU build / old driver)
        fix = ("reinstall Bu D3eij and pick the NVIDIA GPU option"
               if info["torch"] in (None, "cpu")
               else "update the NVIDIA driver, then reinstall Bu D3eij")
        return text + f" To run it on your {info['gpus'][0]['name']}, {fix}."
    return text + (f" A PC with an NVIDIA GPU (ideally {need.gpu_vram:g} GB or more of "
                   "video memory) would also run it.")


def require(tool: str, *, cached: bool = True, extra_gb: float = 0.0) -> str:
    """Pick the device for `tool`; raise ConversionError if this PC can't run it."""
    need = NEEDS[tool]
    if need.gpu_vram:
        from .device import pick_device

        device = pick_device()
    else:
        device = "cpu"
    _, reason = assess(tool, device, cached=cached, extra_gb=extra_gb)
    if reason:
        raise ConversionError(reason)
    return device


def explain(exc: BaseException) -> str:
    """Short, actionable text for out-of-memory errors; str(exc) otherwise."""
    text = str(exc)
    low = text.lower()
    if type(exc).__name__ == "OutOfMemoryError" or "cuda out of memory" in low:
        return ("the graphics card ran out of memory. Click Unload AI models on the "
                "Tools page or close GPU-heavy apps, then try again. If it keeps "
                "happening, set \"CUDA - Sysmem Fallback Policy\" to \"Prefer Sysmem "
                "Fallback\" in the NVIDIA Control Panel.")
    if isinstance(exc, MemoryError) or any(s in low for s in (
            "not enough memory", "unable to allocate", "failed to allocate",
            "bad allocation")):
        return "this PC ran out of memory — close other apps and try again."
    return text


def verdict(tool: str) -> tuple[bool, str]:
    """(can this PC run it, one-line verdict) for the Tools page and --hardware."""
    device, reason = assess(tool)
    need = NEEDS[tool]
    if reason:
        return False, reason
    if device == "cpu":
        return True, ("Runs on the processor (slower than a GPU)" if need.gpu_vram
                      else "Runs on the processor")
    vram = max(g["vram_gb"] for g in _usable_gpus(scan()))
    if vram + _SLACK_GB < need.gpu_vram:
        return True, (f"Runs on the GPU, slower: it wants {need.gpu_vram:g} GB of video "
                      "memory, so part of it uses shared system memory")
    return True, "Runs on the GPU"


def report() -> list[tuple[str, str]]:
    """(label, value) rows describing this PC, for the Tools page and the CLI."""
    info = scan()
    ram = info["ram_gb"]
    free = disk_free_gb()
    gpus = info["gpus"]
    return [
        ("Processor", f"{info['cpu']} · {info['threads']} threads"),
        ("Memory", f"{ram:.1f} GB" if ram is not None else "Unknown"),
        ("Graphics", " + ".join(f"{g['name']} · {g['vram_gb']:.0f} GB" for g in gpus)
         or "No NVIDIA GPU (AI tools run on the processor)"),
        ("Free disk", f"{free:.0f} GB on {MODELS_DIR.anchor}" if free is not None
         else "Unknown"),
    ]

