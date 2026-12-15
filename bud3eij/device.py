"""Torch device choice + CUDA memory release shared by the torch tools.

`torch.cuda.is_available()` alone is not enough: a GPU newer than the installed
torch build (e.g. an RTX 50-series on the cu126 wheel, which has no sm_120
kernels) still reports True, and every op then fails with "no kernel image is
available". `pick_device()` only says "cuda" when the build can run on the card.
Nothing here imports torch at module import time.
"""
from __future__ import annotations

import sys

_DEVICE: str | None = None  # cached pick_device() answer (one probe per process)


def _arch_supported(cap: tuple[int, int], arch_list: list[str]) -> bool:
    """True if `arch_list` (torch.cuda.get_arch_list()) can run on capability `cap`.

    sm_XY cubins run on the same major with an equal-or-newer minor; compute_XY
    PTX can be JIT-compiled for any equal-or-newer GPU.
    """
    for arch in arch_list:
        kind, _, num = arch.partition("_")
        if not num.isdigit() or len(num) < 2:
            continue
        a = (int(num[:-1]), int(num[-1]))
        if kind == "sm" and a[0] == cap[0] and a[1] <= cap[1]:
            return True
        if kind == "compute" and a <= cap:
            return True
    return False


def pick_device() -> str:
    """Return "cuda" if torch can actually run on this machine's GPU, else "cpu"."""
    global _DEVICE
    if _DEVICE is None:
        import torch  # lazy: heavy

        device = "cpu"
        try:  # any CUDA failure (lazy init, driver, kernels) -> CPU, cached
            if torch.cuda.is_available():
                cap = torch.cuda.get_device_capability(0)
                name = torch.cuda.get_device_name(0)
                if not _arch_supported(cap, torch.cuda.get_arch_list()):
                    print(f"[device] {name} (sm_{cap[0]}{cap[1]}) is not supported by "
                          f"this torch build ({torch.version.cuda}); running AI tools "
                          "on the CPU.", file=sys.stderr)
                else:  # one tiny op: catches driver/kernel problems the arch list can't
                    (torch.zeros(1, device="cuda") + 1).item()
                    device = "cuda"
        except Exception as exc:  # noqa: BLE001
            print(f"[device] CUDA unusable ({exc}); running AI tools on the CPU.",
                  file=sys.stderr)
        _DEVICE = device
    return _DEVICE


def free_cuda(collect: bool = False) -> None:
    """Return cached CUDA blocks to the driver. No-op if torch was never imported."""
    torch = sys.modules.get("torch")
    if torch is None:
        return
    try:
        if collect:
            import gc

            gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001 - freeing memory must never raise
        pass
