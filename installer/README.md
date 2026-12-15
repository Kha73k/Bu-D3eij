# installer/ — the feature-selective installer (Phase 2)

Builds the **feature-selective installer that sets up a managed Python environment**
(the Phase 1 decision — see [`docs/DISTRIBUTION.md`](../docs/DISTRIBUTION.md)). The
user picks feature groups + a PyTorch build (Automatic / CPU / NVIDIA GPU); the
installer lays down a relocatable Python + the app source, then runs `bootstrap.py`
to pip-install exactly what was chosen.

## Base Python — `python-build-standalone` (NOT the embeddable package)
The installer ships a **relocatable standalone CPython 3.11** from
[`python-build-standalone`](https://github.com/astral-sh/python-build-standalone).
Why not the official Windows *embeddable* zip: it **omits tkinter / Tcl-Tk**, which
the entire CustomTkinter GUI depends on, and it has no `pip`/`venv` out of the box.
The standalone build includes tkinter, pip and venv, and is designed to be moved/
unpacked anywhere — exactly what an installer-built env needs.

## Components
| File | Role | Status |
|------|------|--------|
| `bootstrap.py` | Feature → pip plan; picks the torch build from `nvidia-smi` (compute capability + driver); installs Core, the latest yt-dlp, torch, then the selected groups, pinned by `requirements/constraints.txt`; logs to `--log`. Also `--detect-gpu`. | ✅ done + tested |
| `build.ps1` | Staging: downloads the standalone Python + copies the app source into `build/` (the Inno Setup input). | ✅ verified (Py 3.11.15 + tkinter + pip) |
| `bud3eij.iss` | Inno Setup script: components (PyTorch as the shared parent of Marquee + Sonara, realistic disk sizes), PyTorch page, copy Python + app source, run bootstrap, shortcuts; on failure an error naming `install.log` and no "Launch"; uninstall cleanup. | ✅ compiles (ISCC 6.7); install flow not yet run on a clean VM |
| Launcher | The shortcut runs `{app}\python\pythonw.exe {app}\app.py` directly (no console window) — created by the `.iss`; no separate file. | ✅ in the `.iss` |

## bootstrap.py
Pure-logic core (`plan_install`, `pick_torch`) is unit-tested in
[`tests/test_installer.py`](../tests/test_installer.py). Install order (matching
`requirements/README.md`):
1. **Core** (`base.txt`) first — it needs no torch, so a failed multi-GB torch
   download can't leave the app without its GUI deps.
2. **yt-dlp** — `pip install -U "yt-dlp[default,deno]"` on every run, unconstrained
   (re-running setup is how users refresh a stale downloader).
3. **Torch-free groups** (Vanguard), so a failed torch download can't take them down.
4. **PyTorch**, only if Marquee or Sonara is selected.
5. The torch groups (Marquee, Sonara), also constrained by the chosen torch file.

Every pip call uses `--no-cache-dir` (no multi-GB wheel left behind) and, except
step 2, `-c constraints.txt`; steps after torch also get `-c <torch file>` so no
group can swap the build. `--log FILE` rewrites FILE with bootstrap's own lines
(including the GPU decision) and pip appends its verbose log to it.

`--torch auto` (default) runs `nvidia-smi --query-gpu=name,compute_cap,driver_version`;
the GPU with the highest compute capability decides: **≥ 10.0 (Blackwell, RTX 50) →
`cu130`** (needs driver ≥ 580), otherwise **`cu126`** (driver ≥ 527.41). No
nvidia-smi, or an older driver → **`cpu`**, with the reason printed and logged. When
a GPU was found but its driver is too old, the reason is repeated after "All set"
and the window stays open 20 s so it can be read.
`--torch cuda` forces a GPU build (same cu126/cu130 choice, driver check skipped);
`cpu`, `cu126` and `cu130` are explicit.

```powershell
# Preview the plan (no install)
python installer\bootstrap.py --features all --torch auto --dry-run

# GPU detection only
python installer\bootstrap.py --detect-gpu        # -> cpu | cu126 | cu130 (reason on stderr)

# Real install into a target Python (the installer passes the standalone python)
python installer\bootstrap.py --features marquee,sonara --torch auto `
    --reqs-dir <installdir>\requirements --python <installdir>\python\python.exe `
    --log <installdir>\install.log
```

## Building the installer
Prereq: [Inno Setup 6](https://jrsoftware.org/isinfo.php) (free) on the build PC.
1. `pwsh installer\build.ps1` — downloads the standalone Python + stages the app
   source into `installer\build\`. (Verify/update `-PyRelease` against the
   python-build-standalone releases page.)
2. Compile `installer\bud3eij.iss` with Inno Setup (open in the IDE → Build, or
   `ISCC.exe installer\bud3eij.iss`) → `installer\dist\BuD3eij-Setup.exe`.
3. Test on a **clean Windows VM** (no Python, no `~/.bud3eij` model cache): run
   setup, pick a feature subset, confirm the env builds and the app launches with
   only the chosen sections visible (feature-gating). Easiest: `test-sandbox.ps1`
   opens the compiled installer in a fresh **Windows Sandbox** (enable it once via
   Windows Features). Note: Sandbox has no CUDA and no ffmpeg, so test the CPU path
   and doc/image/AI tools there (A/V + YouTube need a separate ffmpeg install).

`installer\build\` and `installer\dist\` are git-ignored (build artifacts).

## Install flow (implemented in `bud3eij.iss`)
1. Welcome → license (MIT).
2. Component page: **Core** (forced) + optional **Vanguard** + **PyTorch AI engine**,
   the parent of **Marquee** and **Sonara** (so its size is counted once). Every
   component has an `ExtraDiskSpaceRequired` for what pip will install (numbers in
   `SYSTEM_REQUIREMENTS.md`), so Inno's disk-space check is realistic.
3. PyTorch page (only if Marquee or Sonara is picked): **Automatic** (default,
   `--torch auto`), **CPU only** (`cpu`) or **NVIDIA GPU** (`cuda`).
4. Copy the standalone Python + the app source (`app.py`, `bud3eij/`, `assets/`,
   `bud3eij_theme.json`, `requirements/`) into the install dir; create shortcuts.
5. Run `bootstrap.py` (progress window) with `--log "{app}\install.log"`. On a
   non-zero exit: an error naming `install.log` (common causes: network, disk
   space, antivirus), the Finished page says setup did not complete, and the
   "Launch Bu D3eij" checkbox is hidden.
6. Uninstall removes `{app}\python` (pip's packages), `__pycache__`, `_cache` and
   `install.log`. An interactive uninstall asks (default **No**) whether to also
   delete `%USERPROFILE%\.bud3eij`, `%USERPROFILE%\.u2net` and
   `%LOCALAPPDATA%\Bu D3eij` (models, caches, history); a silent uninstall keeps them.

## Remaining Phase 2 work
- **Smoke-test the `.iss`** on a clean VM — it compiles, but the install flow, the
  failure path and the uninstall prompt have not been run.
- Upgrading from ≤ 4.4.0 with the **Custom** setup type: Marquee/Sonara moved under
  the new `ai` parent component, so their previous checkboxes aren't restored.
- Confirm the `python-build-standalone` release tag in `build.ps1` is current.
- UI feature-gating already lands in the app (`bud3eij/features.py`), so an env
  missing a group hides that section automatically.
- Publishing a release: see **Releasing** below (manual for now — the CI workflow in
  `.github/workflows/release.yml` is dormant while the account's Actions billing is locked).

## Releasing (manual)
1. `pwsh installer\build.ps1` — re-stage the latest app source + Python.
2. Run `python tests\test_installer.py` (checks the plan, the pins, and that the
   installer's AppVersion matches the app's `APP_VERSION`).
3. Compile `installer\bud3eij.iss` in Inno Setup (F9) → `installer\dist\BuD3eij-Setup.exe`.
4. On GitHub: **Releases → Draft a new release** → create a tag (e.g. `v4.5.0`), add
   notes, **attach `BuD3eij-Setup.exe`**, then Publish. The website's Download button
   points at the repo's Releases page, so this is all it needs.

When Actions billing is restored, `release.yml` can do these steps on a `v*` tag —
re-add its `push: tags: ['v*']` trigger.
