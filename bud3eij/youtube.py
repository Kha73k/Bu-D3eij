"""YouTube (yt-dlp) download helper for Bu D3eij."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .formats import ConversionError


# --------------------------------------------------------------------------- #
# YouTube download (yt-dlp + ffmpeg)
# --------------------------------------------------------------------------- #
YT_FORMATS = ("mp3", "mp4")
# What "Update downloaders" installs: yt-dlp + the deno JS runtime YouTube needs.
YTDLP_SPEC = "yt-dlp[default,deno]"


class _Log:
    """yt-dlp logger: drop progress chatter, send warnings/errors to stderr
    (which lands in app.log), instead of hiding them with no_warnings."""

    def debug(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        print(f"yt-dlp WARNING: {msg}", file=sys.stderr)

    def error(self, msg: str) -> None:
        print(f"yt-dlp {msg}", file=sys.stderr)


def _base_opts(ffmpeg_dir) -> dict:
    """yt-dlp options shared by YouTube and the TikTok fallback."""
    opts: dict = {"ffmpeg_location": ffmpeg_dir, "quiet": True, "logger": _Log()}
    try:  # the pip `deno` package ships the binary; without it YouTube drops formats
        import deno

        opts["js_runtimes"] = {"deno": {"path": deno.find_deno_bin()}}
    except Exception:  # noqa: BLE001 - not installed: yt-dlp's own lookup (PATH)
        pass
    return opts


def _saved_path(ydl, info: dict, suffix: str) -> Path:
    """The file yt-dlp actually wrote (after post-processing)."""
    produced = Path(ydl.prepare_filename(info))
    candidates = [produced.with_suffix(suffix), produced]  # fallback guesses
    done = info.get("requested_downloads") or []
    if done and done[-1].get("filepath"):
        candidates.insert(0, Path(done[-1]["filepath"]))
    for path in candidates:
        if path.exists():
            return path
    raise ConversionError("Download finished but the output file was not found.")


def _probe_single(ydl, url: str) -> dict:
    """Extract without processing; refuse playlists/channels.

    `noplaylist` only covers watch?v=..&list=.. links, a pure playlist or
    channel URL would otherwise download every video in it.
    """
    top = info = ydl.extract_info(url, download=False, process=False)
    transparent = False
    for _ in range(3):  # follow redirects (e.g. watch?list=.. -> the playlist)
        if info.get("_type") not in ("url", "url_transparent"):
            break
        transparent |= info["_type"] == "url_transparent"
        info = ydl.extract_info(info["url"], download=False, process=False,
                                ie_key=info.get("ie_key"))
    if info.get("_type") in ("playlist", "multi_video"):
        raise ConversionError(
            "That link is a playlist or channel. Paste the link of a single video.")
    # url_transparent carries outer metadata (clip section_start/end, embed title)
    # that process_ie_result merges itself; returning the inner dict would drop it.
    return top if transparent else info


def download_youtube(url: str, fmt: str, out_dir, progress_hook=None,
                     compatible: bool = False) -> Path:
    """Download a YouTube (or other yt-dlp-supported) URL as mp3 or mp4.

    `fmt` is "mp3" (192 kbps audio) or "mp4" (best video+audio, merged).
    `compatible` (mp4 only) prefers H.264 + AAC, which plays everywhere.
    Saves into `out_dir` and returns the saved file path. Needs ffmpeg.
    """
    import yt_dlp

    fmt = fmt.lower().lstrip(".")
    if fmt not in YT_FORMATS:
        raise ConversionError(f"Unsupported download format: {fmt}")
    url = (url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ConversionError("Enter a valid video URL (must start with http:// or https://).")
    from .ffmpeg import ensure_ffmpeg

    ffmpeg_dir = ensure_ffmpeg()  # system ffmpeg, or download a static build on demand

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    opts: dict = {
        **_base_opts(ffmpeg_dir),
        # The id keeps two videos with the same (or an all-non-Latin) title apart;
        # yt-dlp still swaps out Windows-illegal characters.
        "outtmpl": str(out_dir / "%(title).150B [%(id)s].%(ext)s"),
        "noplaylist": True,  # a single video, even if the URL has a list= param
    }
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]
    if fmt == "mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]
    else:  # mp4
        opts["format"] = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"
        opts["merge_output_format"] = "mp4"
        if compatible:
            # "best codec no better than H.264": AV1/VP9 only when there's no H.264.
            opts["format_sort"] = ["vcodec:h264", "res", "acodec:aac"]
        # merge_output_format only applies when streams are merged; a single-file
        # non-mp4 download (e.g. only webm available) would land as-is. The
        # remuxer stream-copies it into an mp4 container so the user always gets
        # the format they picked. (No-op when the file is already mp4.)
        opts["postprocessors"] = [{
            "key": "FFmpegVideoRemuxer",
            "preferedformat": "mp4",  # yt-dlp's spelling
        }]

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.process_ie_result(_probe_single(ydl, url), download=True)
            return _saved_path(ydl, info, f".{fmt}")
    except ConversionError:
        raise
    except Exception as exc:  # noqa: BLE001 - DownloadError and friends
        raise ConversionError(f"Download failed: {exc}") from exc


def update_downloader() -> str:
    """Upgrade yt-dlp (+ deno) in the app's own Python env; return a short message.

    Blocking (a pip run): call it from a worker thread. The new version is only
    picked up after a restart. Raises ConversionError on failure.
    """
    import importlib.metadata as md

    if getattr(sys, "frozen", False):
        raise ConversionError("This build bundles yt-dlp, so it can't update it in place.")
    exe = Path(sys.executable)
    py = exe.with_name("python.exe")  # pythonw.exe has no console streams for pip
    if not py.exists():
        py = exe
    try:
        old = md.version("yt-dlp")
    except md.PackageNotFoundError:
        old = None
    try:
        res = subprocess.run(
            [str(py), "-m", "pip", "install", "-U", YTDLP_SPEC,
             "--disable-pip-version-check", "--no-cache-dir"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            errors="replace", timeout=900,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:  # noqa: BLE001 - timeout / pip missing
        raise ConversionError(f"Couldn't run the updater: {exc}") from exc
    if res.returncode != 0:
        print(res.stdout, res.stderr, sep="\n", file=sys.stderr)  # full log -> app.log
        tail = " ".join((res.stderr or res.stdout or "").strip().splitlines()[-3:])
        raise ConversionError(f"Update failed: {tail[:400]}")
    new = md.version("yt-dlp")
    if new == old:
        return f"yt-dlp is already up to date ({new})."
    return f"yt-dlp updated to {new}. Restart Bu D3eij to use it."
