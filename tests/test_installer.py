"""Installer bootstrap logic tests — plan composition, GPU -> torch build choice,
the pinned requirements files, and that every file the plan references exists.
No network, no pip runs.

Run with the venv python: .\\.venv\\Scripts\\python tests\\test_installer.py
"""
import contextlib
import io
import re
import sys
from pathlib import Path

from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parent.parent
REQS = ROOT / "requirements"
sys.path.insert(0, str(ROOT / "installer"))

import bootstrap as b  # noqa: E402

PASS, FAIL = 0, 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  OK   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}  {detail}")


def files(plan):
    """The -r file of each step (or the yt-dlp spec for the upgrade step)."""
    return [args[args.index("-r") + 1] if "-r" in args else args[-1] for _, args in plan]


C = ["-c", "constraints.txt"]

print("[1] plan_install order: Core first, then yt-dlp, then torch, then groups")
check("core-only: Core + the yt-dlp upgrade, no torch",
      b.plan_install([]) == [("Core", ["-r", "base.txt", *C]),
                             ("Downloaders", ["-U", "yt-dlp[default,deno]"])])
check("vanguard only: no torch step",
      files(b.plan_install(["vanguard"])) == ["base.txt", "yt-dlp[default,deno]", "vanguard.txt"])
check("marquee (cpu): Core, yt-dlp, torch-cpu, marquee",
      files(b.plan_install(["marquee"])) ==
      ["base.txt", "yt-dlp[default,deno]", "torch-cpu.txt", "marquee.txt"])
allp = b.plan_install(["all"], "cu126")
check("'all' + cu126: torch-free Vanguard before torch, torch groups after",
      files(allp) == ["base.txt", "yt-dlp[default,deno]", "vanguard.txt",
                      "torch-cuda.txt", "marquee.txt", "sonara.txt"])
check("cu130 variant uses torch-cu130.txt",
      b.plan_install(["sonara"], "cu130")[2] ==
      ("PyTorch (CUDA 13.0)", ["-r", "torch-cu130.txt", *C]))
check("every step but the yt-dlp upgrade is constrained by constraints.txt",
      all(("-c" in a and "constraints.txt" in a) == (lbl != "Downloaders") for lbl, a in allp))
check("yt-dlp step always upgrades and is unconstrained",
      allp[1] == ("Downloaders", ["-U", "yt-dlp[default,deno]"]))
check("groups after torch are also constrained by the torch file",
      all(a[-2:] == ["-c", "torch-cuda.txt"] for _, a in allp[4:]))
check("no torch features -> no torch constraint anywhere",
      all("torch-cpu.txt" not in a for _, a in b.plan_install(["vanguard"])))

print("\n[2] normalization + bad input")
check("unknown features dropped", b.normalize_features(["bogus", "vanguard"]) == ["vanguard"])
check("canonical order regardless of input order",
      b.normalize_features(["sonara", "marquee"]) == ["marquee", "sonara"])
for bad in ("bogus", "cuda", "auto"):  # plan_install takes a resolved build only
    try:
        b.plan_install(["marquee"], bad)
        check(f"unresolved torch variant {bad!r} raises", False)
    except ValueError:
        check(f"unresolved torch variant {bad!r} raises", True)

print("\n[3] pick_torch from nvidia-smi output (name, compute_cap, driver_version)")
cases = [
    ("no nvidia-smi", None, False, "cpu"),
    ("empty output", "", False, "cpu"),
    ("RTX 3070 Ti (8.6) -> cu126", "NVIDIA GeForce RTX 3070 Ti, 8.6, 621.24\n", False, "cu126"),
    ("RTX 5090 (12.0) -> cu130", "NVIDIA GeForce RTX 5090, 12.0, 581.57\n", False, "cu130"),
    ("B200 (10.0) -> cu130", "NVIDIA B200, 10.0, 590.10", False, "cu130"),
    ("RTX 5070 on driver 572 -> cpu", "NVIDIA GeForce RTX 5070, 12.0, 572.83", False, "cpu"),
    ("... unless the GPU build is forced", "NVIDIA GeForce RTX 5070, 12.0, 572.83", True, "cu130"),
    ("GTX 1080 on driver 512 -> cpu", "NVIDIA GeForce GTX 1080, 6.1, 512.15", False, "cpu"),
    ("GTX 1080 on driver 527.41 -> cu126", "NVIDIA GeForce GTX 1080, 6.1, 527.41", False, "cu126"),
    ("mixed GPUs: the newest decides", "NVIDIA GeForce GTX 1080, 6.1, 591.44\n"
                                       "NVIDIA GeForce RTX 5090, 12.0, 591.44", False, "cu130"),
    ("unparseable line -> cpu", "[N/A], [N/A], [N/A]", False, "cpu"),
    ("forced with no GPU details -> cu126", None, True, "cu126"),
]
for name, smi, force, want in cases:
    got, why = b.pick_torch(smi, force_gpu=force)
    check(name, got == want and bool(why), f"got {got!r} ({why})")
check("explicit build skips detection", b.resolve_torch("cu130")[0] == "cu130")
got, why = b.resolve_torch("auto")  # real nvidia-smi probe on this PC (best-effort)
check("auto-detect on this PC returns a known build", got in b.TORCH_REQ, f"{got!r} {why}")


def pins(path):
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        m = re.match(r"([A-Za-z0-9_.\-\[\],]+)\s*==\s*(\S+)$", line)
        if m:
            out[re.sub(r"[-_.]+", "-", m.group(1)).lower()] = m.group(2)
    return out


print("\n[4] torch files: local-label pins, same versions, PyPI stays visible")
label = {"cpu": "cpu", "cu126": "cu126", "cu130": "cu130"}
base_versions = set()
for variant, fname in b.TORCH_REQ.items():
    text = (REQS / fname).read_text(encoding="utf-8")
    p = pins(REQS / fname)
    check(f"{fname}: torch/torchvision/torchaudio pinned +{label[variant]}",
          set(p) == {"torch", "torchvision", "torchaudio"}
          and all(v.endswith("+" + label[variant]) for v in p.values()), str(p))
    check(f"{fname}: --extra-index-url (an --index-url would hide PyPI in -c steps)",
          "--extra-index-url" in text and not re.search(r"^--index-url", text, re.M))
    base_versions.add(tuple(sorted((k, v.split("+")[0]) for k, v in p.items())))
check("all torch builds pin the same torch/vision/audio versions", len(base_versions) == 1,
      str(base_versions))
check("a +cu126 pin is not 'already satisfied' by a +cpu install",
      not SpecifierSet("==" + pins(REQS / "torch-cuda.txt")["torch"]).contains(
          pins(REQS / "torch-cpu.txt")["torch"]))

print("\n[5] constraints.txt + base.txt")
cons = pins(REQS / "constraints.txt")
check("no torch / yt-dlp pins in the lock",
      not {"torch", "torchvision", "torchaudio", "yt-dlp", "yt-dlp-ejs", "deno"} & set(cons))
check("pymupdf / pymupdf4llm / pymupdf-layout pinned to one version",
      len({cons.get("pymupdf"), cons.get("pymupdf4llm"), cons.get("pymupdf-layout")}) == 1
      and cons.get("pymupdf"), str([cons.get(k) for k in ("pymupdf", "pymupdf4llm",
                                                           "pymupdf-layout")]))
check("opencv-python and opencv-python-headless pinned together",
      cons.get("opencv-python") and cons.get("opencv-python") == cons.get("opencv-python-headless"))
check("customtkinter and rapidocr pinned", "customtkinter" in cons and "rapidocr" in cons)
base = (REQS / "base.txt").read_text(encoding="utf-8")
check("base.txt installs yt-dlp[default,deno]", "yt-dlp[default,deno]" in base)
check("base.txt dropped pdfplumber, ffmpeg-python and reportlab",
      not re.search(r"^(pdfplumber|ffmpeg-python|reportlab)", base, re.M | re.I))

print("\n[6] referenced files exist + dry run end to end")
referenced = {f for v in b.TORCH_REQ for _, a in b.plan_install(["all"], v)
              for i, f in enumerate(a) if i and a[i - 1] in ("-r", "-c")}
missing = [f for f in referenced if not (REQS / f).exists()]
check("every -r/-c file in every plan exists", not missing, str(missing))
for feats, torch in (("", "auto"), ("vanguard", "auto"), ("all", "cpu"),
                     ("marquee,sonara", "cu126"), ("all", "cu130")):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = b.main(["--features", feats, "--torch", torch, "--dry-run", "--log", "x.log",
                     "--reqs-dir", str(REQS)])
    cmds = [ln for ln in out.getvalue().splitlines() if ln.startswith(">>")]
    check(f"dry run --features {feats or '(core)'} --torch {torch}",
          rc == 0 and cmds and all("--no-cache-dir" in c and "--log x.log" in c for c in cmds),
          out.getvalue()[-300:])

# A GPU whose driver is too old: the reason must be the last thing shown (pip's output
# scrolls the first mention away) and the window must stay up long enough to read it.
saved = b._pip_install, b.time.sleep, b.nvidia_smi_csv
for smi, want_note in (("NVIDIA GeForce RTX 5070, 12.0, 576.88", True),
                       ("NVIDIA GeForce RTX 3070 Ti, 8.6, 621.24", False), (None, False)):
    sleeps, out = [], io.StringIO()
    b._pip_install = lambda *a, **k: 0
    b.time.sleep = sleeps.append
    b.nvidia_smi_csv = lambda smi=smi: smi
    try:
        with contextlib.redirect_stdout(out):
            rc = b.run(["marquee"], "auto", str(REQS))
    finally:
        b._pip_install, b.time.sleep, b.nvidia_smi_csv = saved
    tail = out.getvalue().split("All set!")[-1]
    check(f"closing block {'repeats' if want_note else 'has no'} driver note ({smi})",
          rc == 0 and ("NOTE:" in tail and "580+" in tail) == want_note
          and sleeps == [20 if want_note else 3], f"{sleeps} {tail!r}")

print("\n[7] Inno script wiring")
iss = (ROOT / "installer" / "bud3eij.iss").read_text(encoding="utf-8")
app = (ROOT / "app.py").read_text(encoding="utf-8")
iss_ver = re.search(r'#define AppVersion "([^"]+)"', iss)
app_ver = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"', app, re.M)
check("installer AppVersion == app APP_VERSION",
      iss_ver and app_ver and iss_ver.group(1) == app_ver.group(1),
      f"{iss_ver and iss_ver.group(1)} vs {app_ver and app_ver.group(1)}")
check(".iss passes --torch and --log to bootstrap", "--torch " in iss and "--log" in iss)
check(".iss hides Launch when the components failed", "Check: ComponentsInstalled" in iss)
check(".iss uninstall removes the pip-built python dir",
      re.search(r'\[UninstallDelete\][^\[]*\{app\}\\python"', iss) is not None)

print(f"\n==== {PASS} passed, {FAIL} failed ====")
sys.exit(1 if FAIL else 0)
