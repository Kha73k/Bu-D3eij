"""Feature-group availability detection for Bu D3eij.

The app is delivered by a feature-selective installer (see `docs/DISTRIBUTION.md`):
a Core-only install won't have the heavy optional dependencies. Every tool already
imports its deps lazily, so `app.py` launches regardless — but the GUI should hide
a section whose dependencies aren't installed instead of letting a lazy import fail
when the user clicks it.

This module reports which feature groups are available by probing sentinel packages
with `importlib.util.find_spec`, which locates a module **without importing it** —
so checking for `torch` etc. is fast and doesn't load the heavy library. The set of
installed packages *is* the source of truth (the installer pip-installs exactly the
chosen groups), so no separate manifest is needed.
"""
from __future__ import annotations

import importlib.util

# Feature group -> sentinel modules (ALL must be importable for the group to count
# as installed). Each sentinel is unique to that group's requirements/<group>.txt
# (see requirements/README.md). onnxruntime is deliberately NOT used as a sentinel
# because it is shared by marquee + vanguard.
FEATURE_SENTINELS: dict[str, tuple[str, ...]] = {
    "marquee": ("rembg", "spandrel", "torch"),
    "vanguard": ("tokenizers", "rapidocr"),
    "sonara": ("demucs", "sounddevice", "torch"),
}

# Nav-section label -> feature group. Sections not listed here are Core (the File
# Converter, Recent, Batch, YouTube, Nexus, Tools, Home) and are always available.
# Marquee is gated per TOOL instead (see below), so it isn't listed here.
SECTION_FEATURE: dict[str, str] = {
    "Vanguard": "vanguard",
    "Sonara": "sonara",
}

# Marquee tools are gated one by one: ASCII Art needs only Core (Pillow/numpy), so
# a Core-only install still gets it. The Background Remover shows when any of its
# quality tiers is available. Keys are the GUI's labels, in switcher order.
BG_TIER_SENTINELS: dict[str, tuple[str, ...]] = {
    "Flash": ("rembg", "onnxruntime"),
    "Mid": ("rembg", "onnxruntime"),
    # remove_background imports rembg on every tier, so Omega needs it too.
    "Omega": ("rembg", "transformers", "torch"),
}
MARQUEE_TOOL_SENTINELS: dict[str, tuple[str, ...]] = {
    "Upscaler": ("spandrel", "torch"),
    "Image → Prompt": ("transformers", "torch"),
    "ASCII Art": ("PIL", "numpy"),
}


def _installed(module: str) -> bool:
    """True if `module` can be located on sys.path without importing it."""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):  # missing parent package / bad name
        return False


def feature_available(group: str) -> bool:
    """True if every sentinel package for `group` is installed.

    An unknown/empty group (i.e. Core) is always available.
    """
    sentinels = FEATURE_SENTINELS.get(group)
    if not sentinels:
        return True
    return all(_installed(m) for m in sentinels)


def bg_tiers() -> list[str]:
    """Background Remover quality tiers whose dependencies are installed."""
    return [t for t, mods in BG_TIER_SENTINELS.items()
            if all(_installed(m) for m in mods)]


def marquee_tools() -> list[str]:
    """Marquee tools whose dependencies are installed, in switcher order."""
    tools = ["Background Remover"] if bg_tiers() else []
    return tools + [t for t, mods in MARQUEE_TOOL_SENTINELS.items()
                    if all(_installed(m) for m in mods)]


def section_available(section: str) -> bool:
    """True if a nav section's feature group is installed (Core -> always True).

    Marquee counts as available when any one of its tools is.
    """
    if section == "Marquee":
        return bool(marquee_tools())
    return feature_available(SECTION_FEATURE.get(section, ""))


def available_features() -> dict[str, bool]:
    """Map each optional feature group -> whether it's installed."""
    return {group: feature_available(group) for group in FEATURE_SENTINELS}
