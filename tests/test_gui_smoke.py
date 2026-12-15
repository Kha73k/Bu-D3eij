"""GUI smoke test: builds the app, switches every frame, checks the v3.1
widgets/state, exercises set_file / clear / reset, then exits.

Run with the venv python: .\\.venv\\Scripts\\python tests\\test_gui_smoke.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:  # the "Image → Prompt" label has a non-cp1252 char; keep prints safe
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

import app  # noqa: E402

app.HISTORY_FILE = Path(tempfile.mkdtemp(prefix="guihist_")) / "history.json"  # never the real one

PASS, FAIL = 0, 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  OK   {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}  {detail}")


a = app.App()
a.update()

# all frames build + switch
for name in app.NAV_ITEMS:
    a.show_frame(name)
    a.update()
check("all 10 frames switch", True)
check("_current_frame tracks", a._current_frame == app.NAV_ITEMS[-1], a._current_frame)

# scroll area: fills the viewport when large (no scrollbar), scrolls when small
a.minsize(400, 300)
a.geometry("1100x820")
a.update()
a.show_frame("Converter")
a.update()
a._scroll_area._sync()
a.update()
check("scrollbar hidden when content fits",
      a._scroll_area._sb.winfo_manager() != "grid",
      a._scroll_area._sb.winfo_manager())
a.geometry("900x340")
a.update()
a.show_frame("Nexus")
a.update()
a.nx_tool.set("QR Code")
a._show_nx_tool("QR Code")
a._show_nxq_type("vCard")
a.update()
a._scroll_area._sync()
a.update()
check("scrollbar shows when window too small",
      a._scroll_area._sb.winfo_manager() == "grid",
      a._scroll_area._sb.winfo_manager())
a.geometry("1100x820")
a.update()

# theme toggle: only the page on screen recolours; hidden built pages are
# detached from CustomTkinter's redraw and refreshed lazily on their next show
# (the fix for the toggle that crept to ~320 ms once every page was built)
from customtkinter.windows.widgets.appearance_mode.appearance_mode_tracker import (  # noqa: E402
    AppearanceModeTracker)
a.show_frame("Converter")
a.update()
_before_mode = a.appearance_mode
_n_callbacks = len(AppearanceModeTracker.callback_list)
a._toggle_appearance()
a.update()
check("appearance mode flips", a.appearance_mode != _before_mode, a.appearance_mode)
check("hidden pages marked stale, visible one is not",
      "Nexus" in a._appearance_stale and "Converter" not in a._appearance_stale,
      sorted(a._appearance_stale))
check("appearance callbacks restored (no leak) after toggle",
      len(AppearanceModeTracker.callback_list) == _n_callbacks,
      len(AppearanceModeTracker.callback_list))
a.show_frame("Nexus")  # showing a stale page refreshes it
a.update()
check("stale page refreshed on show", "Nexus" not in a._appearance_stale,
      sorted(a._appearance_stale))
a._toggle_appearance()  # back to the original mode for the rest of the run
a.update()
a.show_frame("Converter")
a.update()

# new widgets exist
check("upscaler FIT selector", hasattr(a, "up_fit") and a.up_fit.get() == "Pad")
check("batch status label", hasattr(a, "batch_status"))
check("batch export label", hasattr(a, "batch_export_label"))
check("tools value labels (status + This PC + heavy AI tools)",
      hasattr(a, "tools_values")
      and len(a.tools_values) == 3 + 4 + len(app.heavy_ai_tools()), str(len(a.tools_values)))
check("tools note label", hasattr(a, "tools_note"))
check("vg_out_text accessor", hasattr(a, "vg_out_text"))

# tools refresh reflects history count
a._refresh_tools()
check("tools history text", str(len(a.history)) in a.tools_values["History"].cget("text"))

# batch log is read-only (read state from the underlying tk.Text)
state = str(a.batch_list._textbox.cget("state"))
check("batch log read-only", state == "disabled", state)
a._batch_log("test line")
check("batch log still read-only after write",
      str(a.batch_list._textbox.cget("state")) == "disabled")
check("batch log received the line",
      "test line" in a.batch_list.get("1.0", "end"))

# converter: set a real file, then clear mid-"run" (generation counter)
tmp = Path(tempfile.mkdtemp(prefix="guicheck_"))
f = tmp / "doc.txt"
f.write_text("hello", encoding="utf-8")
a.show_frame("Converter")
a.update()
a.set_file(f)
check("set_file accepts txt", a.selected_file == f)
check("targets offered", a.to_menu.get() in ("pdf", "docx", "md"), a.to_menu.get())
run_before = a._convert_run
a.clear_converter()
check("clear bumps generation", a._convert_run == run_before + 1)
check("clear resets selection", a.selected_file is None)

# folder-drop copy
a.set_file(tmp)
check("folder drop message", "folder" in a.status.cget("text").lower(),
      a.status.cget("text"))

# vanguard reset bumps generation + clears
a.show_frame("Vanguard")
a.update()
a.vg_input.insert("1.0", "some text to clear")
vg_before = a._vg_run
a.reset_vanguard()
check("vanguard reset bumps generation", a._vg_run == vg_before + 1)
check("vanguard input cleared", a.vg_input.get("1.0", "end").strip() == "")

# job guard counters
a._job_started()
check("active jobs counted", a._active_jobs == 1)
a._job_finished()
check("active jobs released", a._active_jobs == 0)

# unload models button logic (no jobs running -> success note)
a._unload_models()
check("unload note set", "unloaded" in a.tools_note.cget("text"))

# GradientButton idle pause attributes
check("convert button idle pause wired", hasattr(a.convert_btn, "_idle_ms"))

# v3.2: Vanguard is a multi-tool page (AI Detector / Text Extraction / Font ID)
a.show_frame("Vanguard")
a.update()
check("vg_tool switcher exists", hasattr(a, "vg_tool"))
check("vg_tool has 3 tools", set(a.vg_panels) ==
      {"AI Detector", "Text Extraction", "What's The Font"}, str(set(a.vg_panels)))
a._show_vg_tool("Text Extraction")
a.update()
check("ocr panel shown", a.vg_panels["Text Extraction"].winfo_manager() == "grid")
check("detector panel hidden", a.vg_panels["AI Detector"].winfo_manager() == "")
a._show_vg_tool("What's The Font")
a.update()
check("font panel shown", a.vg_panels["What's The Font"].winfo_manager() == "grid")
a._show_vg_tool("AI Detector")
check("ocr results read-only",
      str(a.vgo_out._textbox.cget("state")) == "disabled")
check("ocr copy button exists", hasattr(a, "vgo_copy_btn"))
check("ocr QUALITY selector", hasattr(a, "vgo_model") and a.vgo_model.get() == "Fast")
a._on_vgo_model_change("Max")
check("ocr tier caption updates",
      "English" in a.vgo_model_caption.cget("text"))
check("font has 5 result rows", len(a.vgf_rows) == 5)

# v4.3: Marquee is a 4-tool page (BG Remover / Upscaler / Image → Prompt / ASCII)
a.show_frame("Marquee")
a.update()
check("mq_tool has 4 tools",
      set(a.mq_panels) == {"Background Remover", "Upscaler", "Image → Prompt",
                           "ASCII Art"}, str(set(a.mq_panels)))
a._show_mq_tool("Image → Prompt")
a.update()
check("image-prompt panel shown",
      a.mq_panels["Image → Prompt"].winfo_manager() == "grid")
check("bg-remover panel hidden",
      a.mq_panels["Background Remover"].winfo_manager() == "")
check("image-prompt DETAIL selector",
      hasattr(a, "ip_mode") and a.ip_mode.get() == app.DEFAULT_PROMPT_MODE)
a._on_ip_mode_change("Concise")
check("image-prompt mode caption updates",
      "short" in a.ip_mode_caption.cget("text").lower())
check("image-prompt copy button + read-only output",
      hasattr(a, "ip_copy_btn") and str(a.ip_out._textbox.cget("state")) == "disabled")
a._show_mq_tool("ASCII Art")
a.update()
check("ascii panel shown", a.mq_panels["ASCII Art"].winfo_manager() == "grid")
check("ascii WIDTH selector", hasattr(a, "asc_width") and a.asc_width.get() == "120")
check("ascii invert + colour switches",
      hasattr(a, "asc_invert") and hasattr(a, "asc_color"))
check("ascii copy + save buttons",
      hasattr(a, "asc_copy_btn") and hasattr(a, "asc_save_btn"))
a._show_mq_tool("Background Remover")
a.update()

# v4.0: Sonara page — stem rows, hidden player card, stub-player toggles
import numpy as np  # noqa: E402

a.show_frame("Sonara")
a.update()
check("sonara nav present", "Sonara" in app.NAV_ITEMS)
check("sonara player card hidden initially",
      a.sn_player_card.winfo_manager() == "")
check("sonara 4 stem rows", set(a.sn_rows) == set(app.STEMS), str(set(a.sn_rows)))
check("sonara rows complete",
      all({"mute", "solo", "volume", "save"} <= set(r) for r in a.sn_rows.values()))
stub = {s: np.zeros((1000, 2), dtype=np.float32) for s in app.STEMS}
a.sonara_player = app.StemPlayer(stub, 44100)
a._sn_toggle_mute("drums")
check("mute toggles player state", a.sonara_player.muted["drums"])
a._sn_toggle_solo("vocals")
check("solo toggles player state", a.sonara_player.soloed["vocals"])
a._sn_set_volume("bass", 50)
check("volume slider maps 0-100 to 0-1", a.sonara_player.volume["bass"] == 0.5)
check("time formatter", app.App._fmt_time(83) == "1:23", app.App._fmt_time(83))
a.sonara_player.close()
a.sonara_player = None

# non-audio file rejected by the Sonara drop
a.set_sonara_file(f)  # the txt from the converter check
check("sonara rejects non-audio",
      "Unsupported" in a.sn_status.cget("text"), a.sn_status.cget("text"))

# v4.2: Nexus — Converter (currency / units / timezone) + QR Code
a.show_frame("Nexus")
a.update()
check("nexus nav present", "Nexus" in app.NAV_ITEMS)
check("nx_tool has both tools", set(a.nx_panels) == {"Converter", "QR Code"},
      str(set(a.nx_panels)))
# converter category swap shows the right inputs
a.nx_tool.set("Converter")
a._show_nx_tool("Converter")
a._show_nxc_cat("Currency")
a.update()
check("currency inputs shown", a.nxc_frames["Currency"].winfo_manager() == "grid")
check("units inputs hidden", a.nxc_frames["Units"].winfo_manager() == "")
# live currency conversion produces a result
a.nxc_amount.delete(0, "end")
a.nxc_amount.insert(0, "100")
a.nxc_from.set("USD")
a.nxc_to.set("EUR")
a._nxc_compute()
a.update()
check("live currency result", a.nxc_result.cget("text") not in ("", "—"),
      a.nxc_result.cget("text"))
# units category + live temperature conversion (100 C -> 212 F)
a._show_nxc_cat("Units")
a._nxc_unit_cat_change("Temperature")
a.nxc_unit_from.set("Celsius")
a.nxc_unit_to.set("Fahrenheit")
a.nxc_value.delete(0, "end")
a.nxc_value.insert(0, "100")
a._nxc_compute()
a.update()
check("live units result 212", a.nxc_result.cget("text").startswith("212"),
      a.nxc_result.cget("text"))
a._nxc_swap()
a.update()
check("converter swap works", a.nxc_unit_from.get() == "Fahrenheit",
      a.nxc_unit_from.get())
# currency dropdown shows full-name labels incl. the pegged BHD
a._show_nxc_cat("Currency")
a.update()
check("currency labels show full names",
      any("Bahraini" in v for v in a.nxc_from.cget("values")),
      str(a.nxc_from.cget("values")[:3]))
# typeahead filtering narrows the dropdown (focus the entry, then KeyRelease)
ce = a.nxc_from._entry
ce.delete(0, "end")
ce.insert(0, "dinar")
ce.focus_force()
a.update()
ce.event_generate("<KeyRelease>", when="now")
a.update()
check("currency search filters", a.nxc_from.cget("values") == ["BHD (Bahraini Dinar)"],
      str(a.nxc_from.cget("values")))
# timezone tab + world clock + searchable zones
a._show_nxc_cat("Time Zone")
a.update()
check("timezone inputs shown", a.nxc_frames["Time Zone"].winfo_manager() == "grid")
check("world clock rows", len(a.nxc_world_rows) == len(app.WORLD_CLOCK_ZONES))
check("timezone default list is curated (not all ~600)",
      len(a.nxc_tz_from.cget("values")) == len(a._nxc_tz_common) < 60,
      str(len(a.nxc_tz_from.cget("values"))))
te = a.nxc_tz_from._entry
te.delete(0, "end")
te.insert(0, "dubai")
te.focus_force()
a.update()
te.event_generate("<KeyRelease>", when="now")
a.update()
check("timezone search filters to match", a.nxc_tz_from.cget("values") == ["Asia/Dubai"],
      str(a.nxc_tz_from.cget("values")))
# QR tool: 7 content types, GradientButton, live render
a.nx_tool.set("QR Code")
a._show_nx_tool("QR Code")
check("qr has 7 content types", len(a.nxq_groups) == 7, str(len(a.nxq_groups)))
check("qr save is a GradientButton", isinstance(a.nxq_btn, app.GradientButton))
a._show_nxq_type("Text / URL")
a.update()
check("qr text group shown", a.nxq_groups["Text / URL"].winfo_manager() == "grid")
check("qr wifi group hidden", a.nxq_groups["Wi-Fi"].winfo_manager() == "")
check("qr save disabled when empty", not a.nxq_btn._enabled)
a.nxq_fields["Text / URL"]["text"].insert("1.0", "https://example.com")
a._nxq_compute()
a.update()
check("qr live render + save enabled",
      a.nx_qr_image is not None and a.nxq_btn._enabled)
a._show_nxq_type("Wi-Fi")  # type swap (image -> placeholder, no CTkImage crash)
a.update()
check("qr wifi group now shown", a.nxq_groups["Wi-Fi"].winfo_manager() == "grid")

# v4.2.1: Clear/Reset buttons on the tool pages that lacked them
a.show_frame("YouTube")
a.update()
a.yt_url.insert(0, "https://example.com/watch")
a.reset_youtube()
check("youtube reset clears url", a.yt_url.get() == "")
a.show_frame("Batch Convert")
a.update()
a.batch_files = [Path("x")]
a.batch_primary.configure(text="3 file(s)")
a.reset_batch()
check("batch reset clears files",
      a.batch_files == [] and "Drop multiple" in a.batch_primary.cget("text"))
a.show_frame("Marquee")
a.update()
a.marquee_file = Path("x.png")
a.mq_btn.configure(state="normal")
a.reset_marquee()
check("marquee reset disables run + clears file",
      a.marquee_file is None and not a.mq_btn._enabled)
a._show_mq_tool("Image → Prompt")
a.update()
a.iprompt_file = Path("x.png")
a.ip_btn.configure(state="normal")
a.ip_results.grid()
a.reset_imageprompt()
check("image-prompt reset clears file + hides results",
      a.iprompt_file is None and not a.ip_btn._enabled
      and a.ip_results.winfo_manager() == "")
a._show_mq_tool("ASCII Art")
a.update()
a.ascii_file = Path("x.png")
a.asc_btn.configure(state="normal")
a.asc_results.grid()
a.asc_invert.select()
a.reset_ascii()
check("ascii reset clears file + options + hides results",
      a.ascii_file is None and not a.asc_btn._enabled
      and not a.asc_invert.get() and a.asc_results.winfo_manager() == "")
a.show_frame("Vanguard")
a.update()
a.vg_font_file = Path("x.png")
a.vgf_results.grid()
a.reset_vg_font()
check("font reset hides results", a.vgf_results.winfo_manager() == "")
a.show_frame("Nexus")
a.update()
a._show_nx_tool("Converter")
a._show_nxc_cat("Currency")
a.nxc_amount.delete(0, "end")
a.nxc_amount.insert(0, "999")
a.reset_nxc()
check("nexus converter reset restores amount", a.nxc_amount.get() == "1")
a._show_nx_tool("QR Code")
a._show_nxq_type("Wi-Fi")
a.nxq_fields["Wi-Fi"]["ssid"].insert(0, "Net")
a.nxq_scale.set(20)
a.reset_nxq()
check("qr reset clears fields + options",
      a.nxq_fields["Wi-Fi"]["ssid"].get() == "" and int(a.nxq_scale.get()) == 10)

# v3.1.5..v4.3: all eleven action buttons share the animated GradientButton design
for name, btn, busy in [("convert", a.convert_btn, "Converting"),
                        ("youtube", a.yt_btn, "Downloading"),
                        ("bg-remover", a.mq_btn, "Removing"),
                        ("upscaler", a.up_btn, "Upscaling"),
                        ("image-prompt", a.ip_btn, "Describing"),
                        ("ascii", a.asc_btn, "Converting"),
                        ("vanguard", a.vg_btn, "Detecting"),
                        ("vg-ocr", a.vgo_btn, "Extracting"),
                        ("vg-font", a.vgf_btn, "Identifying"),
                        ("sonara", a.sn_btn, "Splitting"),
                        ("nexus-qr", a.nxq_btn, "Generating")]:
    check(f"{name} button is a GradientButton",
          isinstance(btn, app.GradientButton))
    check(f"{name} busy text", getattr(btn, "_busy_text", "") == busy,
          getattr(btn, "_busy_text", ""))
a.vg_btn._celebrate()
check("celebration spawns confetti", len(a.vg_btn._particles) > 0)

# v4.5.0 hotfix: run tokens (Clear / stale completions), run guards, detector
# highlights with emoji, Time Zone defaults. Workers post back with after(), so
# pump a real mainloop instead of update() loops.
import threading  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

from PIL import Image  # noqa: E402

from bud3eij import nexus as _nexus  # noqa: E402


def pump(cond, timeout=5.0):
    end = time.monotonic() + timeout

    def poll():
        if cond() or time.monotonic() > end:
            a.quit()
        else:
            a.after(10, poll)

    a.after(10, poll)
    a.mainloop()
    a.update()
    return cond()


img_a, img_b = tmp / "a.png", tmp / "b.png"
Image.new("RGB", (64, 48), "white").save(img_a)
Image.new("RGB", (64, 48), "black").save(img_b)
_real = {n: getattr(app, n) for n in ("remove_background", "image_to_prompt", "convert_file",
                                       "split_stems", "download_youtube")}
a._ask_save = lambda key, **kw: str(tmp / "nobg.png")
try:
    # Background remover: Clear mid-run frees the button; the late result is recorded
    # in history but never painted over the cleared panel.
    gate = threading.Event()

    def _fake_rm(src, out, model, overwrite=False):
        gate.wait(5)
        Path(out).write_bytes(b"png")
        return Path(out)

    app.remove_background = _fake_rm
    a.show_frame("Marquee")
    a._show_mq_tool("Background Remover")
    a.update()
    a.set_marquee_file(img_a)
    a.on_marquee_remove()
    was_busy = a.mq_btn._busy
    a.reset_marquee()
    check("reset clears a busy button (bg remover)",
          was_busy and not a.mq_btn._busy and not a.mq_progress.winfo_ismapped())
    hist = len(a.history)
    gate.set()
    pump(lambda: a._active_jobs == 0)
    check("stale completion dropped (status untouched, output still in history)",
          a.mq_status.cget("text") == "Drop an image to begin." and len(a.history) == hist + 1,
          a.mq_status.cget("text"))

    # Image -> Prompt: a new run waits while the abandoned one is still finishing
    gate2, ip_calls = threading.Event(), []

    def _fake_ip(src, mode="Detailed", progress=None):
        ip_calls.append(src)
        gate2.wait(5)
        return "a prompt"

    app.image_to_prompt = _fake_ip
    a._show_mq_tool("Image → Prompt")
    a.set_ip_file(img_a)
    a.on_ip_run()
    pump(lambda: ip_calls)
    a.reset_imageprompt()
    a.set_ip_file(img_b)
    a.on_ip_run()
    check("a re-run waits for the abandoned run (one worker per panel)",
          len(ip_calls) == 1 and "finishing" in a.ip_status.cget("text").lower()
          and not a.ip_btn._busy, a.ip_status.cget("text"))
    gate2.set()
    pump(lambda: a._active_jobs == 0 and not a._inflight)
    check("abandoned run ends: job slot + in-flight mark released",
          a._active_jobs == 0 and not a._inflight
          and "finished" in a.ip_status.cget("text"), a.ip_status.cget("text"))

    # Batch: the drop zone / browse are locked while a batch runs; summary at the end
    files = []
    for i in range(6):
        p = tmp / f"f{i}.png"
        Image.new("RGB", (4, 4)).save(p)
        files.append(p)

    def _fake_convert(p, target, out_dir=None):
        time.sleep(0.05)
        if p.name == "f2.png":
            raise app.ConversionError("bad file")
        return p.with_suffix("." + target)

    app.convert_file = _fake_convert
    asked = []
    a._ask_open_multiple = lambda *a_, **k: asked.append(1) or []
    a.show_frame("Batch Convert")
    a.update()
    a.set_batch(files)
    a.on_batch_convert()
    check("batch: Convert All becomes Cancel while running", "Cancel" in a.batch_btn.cget("text"))
    a.browse_batch()
    check("batch: browse refused while a batch runs",
          not asked and "running" in a.batch_status.cget("text"), a.batch_status.cget("text"))
    pump(lambda: a._batch_cancel is None)
    check("batch: summary counts converted + failed",
          a.batch_status.cget("text") == "Done: 5 converted, 1 failed",
          a.batch_status.cget("text"))

    # Sonara: Clear mid-split cancels the worker (silent stop, slot released)
    import wave  # noqa: E402

    song = tmp / "song.wav"
    with wave.open(str(song), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
        w.writeframes(b"\0\0" * 800)
    seen = []

    def _fake_split(src, progress=None, cancel=None):
        for _ in range(500):
            if cancel and cancel():
                seen.append("cancel")
                raise app.Cancelled("stop")
            progress and progress(0.1)
            time.sleep(0.01)
        raise AssertionError("never cancelled")

    app.split_stems = _fake_split
    a.show_frame("Sonara")
    a.update()
    a.set_sonara_file(song)
    a.on_sonara_split()
    pump(lambda: a.sn_progress.get() > 0)
    a.reset_sonara()
    pump(lambda: a._active_jobs == 0 and not a._inflight)
    check("sonara: Clear cancels the running split and frees the button",
          seen == ["cancel"] and not a.sn_btn._busy and a._active_jobs == 0,
          f"{seen} busy={a.sn_btn._busy} jobs={a._active_jobs}")

    # YouTube: Enter in the URL field can't start a second download
    gate3, dirs = threading.Event(), []

    def _fake_yt(url, fmt, out_dir, progress_hook=None, compatible=False):
        gate3.wait(5)
        return Path(out_dir) / "v.mp4"

    app.download_youtube = _fake_yt
    a._ask_dir = lambda *a_, **k: dirs.append(1) or str(tmp)
    a.show_frame("YouTube")
    a.update()
    a.yt_url.insert(0, "https://example.com/watch?v=x")
    a.on_youtube_download()
    a.on_youtube_download()  # what Enter in the URL field calls
    check("youtube: Enter while downloading starts nothing", dirs == [1], str(dirs))
    gate3.set()
    pump(lambda: a._active_jobs == 0 and not a._inflight)
finally:
    for _n, _f in _real.items():
        setattr(app, _n, _f)
    del a._ask_save
    for _n in ("_ask_open_multiple", "_ask_dir"):
        a.__dict__.pop(_n, None)
    a.reset_batch()
    a.reset_youtube()

# AI Detector: flagged span highlighted exactly, even after astral chars (emoji)
a.show_frame("Vanguard")
a._show_vg_tool("AI Detector")
a.update()
emoji_text = "Intro \U0001F600\U0001F600\U0001F600 here. Emoji \U0001F642 here. Target sentence."
s0 = emoji_text.index("Target")
a._render_vanguard_result({
    "score": 90, "tier": "AI", "text": emoji_text, "too_short": False, "model": "m",
    "spans": [{"start": 0, "end": s0 - 1, "p_ai": 0.1},
              {"start": s0, "end": len(emoji_text), "p_ai": 0.95}]})
rng = a.vg_out_text.tag_ranges("ai")
got = a.vg_out_text.get(rng[0], rng[1]) if rng else ""
check("detector highlight exact after emoji", got == "Target sentence.", repr(got))
check("detector renders the full text", a.vg_out_text.get("1.0", "end-1c") == emoji_text)
a.reset_vanguard()

# Time Zone: From = this PC's zone, To differs, Now = the From zone's wall clock
a.show_frame("Nexus")
a._show_nx_tool("Converter")
a._show_nxc_cat("Time Zone")
a.reset_nxc()
a.update()
want = _nexus.system_timezone()
want = want if want in a._nxc_tz_list else "UTC"
check("Time Zone From defaults to this PC's zone", a.nxc_tz_from.get() == want,
      f"{a.nxc_tz_from.get()} vs {want}")
check("Time Zone To default differs from From", a.nxc_tz_to.get() != a.nxc_tz_from.get(),
      a.nxc_tz_to.get())
a.nxc_tz_from.set("America/Los_Angeles")
a._nxc_set_now()
la = datetime.now(ZoneInfo("America/Los_Angeles")).replace(tzinfo=None)
got_dt = datetime.strptime(a.nxc_dt.get(), "%Y-%m-%d %H:%M")
check("Time Zone Now is the From zone's clock", abs((got_dt - la).total_seconds()) <= 61,
      f"{got_dt} vs {la}")
a.reset_nxc()

a.update()
a.after(200, a.destroy)
a.mainloop()

# launch prep: feature-gating hides a section whose deps aren't installed.
# Hardware gating: on an 8 GB PC without an NVIDIA GPU the heavy tools say so
# up front and refuse to start.
from bud3eij import device as _dev, hardware as _hw  # noqa: E402

_saved_hw = (_hw._SCAN, _dev._DEVICE)
_hw._SCAN = {"ram_gb": 7.8, "cpu": "Test CPU", "threads": 4, "gpus": [], "torch": "cu126"}
_dev._DEVICE = None
try:
    d = app.App()
    d.update()
    d.show_frame("Tools")
    d.update()
    check("This PC card shows the scanned RAM",
          d.tools_values["Memory"].cget("text") == "7.8 GB",
          d.tools_values["Memory"].cget("text"))
    omega_label = _hw.NEEDS["omega"].label
    check("This PC card: Omega can't run here",
          d.tools_values[omega_label].cget("text").startswith("✕"),
          d.tools_values[omega_label].cget("text"))
    d.show_frame("Marquee")
    d._show_mq_tool("Background Remover")
    d.mq_model.set("Omega")
    d._on_mq_model_change("Omega")
    check("picking Omega shows why in its caption",
          d.mq_model_caption.cget("text").startswith("⚠"), d.mq_model_caption.cget("text"))
    d.mq_model.set("Mid")
    d._on_mq_model_change("Mid")
    check("Mid's caption is its normal blurb",
          d.mq_model_caption.cget("text") == app.BG_MODELS["Mid"][1])
    d._show_mq_tool("Image → Prompt")
    d.update()
    check("Image → Prompt says up front that this PC can't run it",
          d.ip_status.cget("text").startswith("✕"), d.ip_status.cget("text"))
    img = Path(tempfile.mkdtemp(prefix="hwgui_")) / "p.png"
    from PIL import Image  # noqa: E402

    Image.new("RGB", (64, 64), (10, 120, 200)).save(img)
    d.set_ip_file(img)
    d.on_ip_run()
    check("Describe Image is refused (no run started)",
          "_ip_run" not in d._inflight and not d.ip_btn._busy
          and d.ip_status.cget("text").startswith("✕"), d.ip_status.cget("text"))
    d.after(150, d.destroy)
    d.mainloop()
finally:
    _hw._SCAN, _dev._DEVICE = _saved_hw

_real_section = app.section_available
app.section_available = lambda s: False if s == "Sonara" else _real_section(s)
try:
    b = app.App()
    b.update()
    check("gating hides unavailable nav section", "Sonara" not in b.nav_buttons,
          sorted(b.nav_buttons))
    check("gating keeps core + available sections",
          {"Converter", "Marquee", "Vanguard", "Nexus", "Tools"} <= set(b.nav_buttons))
    b.show_frame("Sonara")
    check("show_frame no-ops on a gated section", "Sonara" not in b.frames)
    b.after(150, b.destroy)
    b.mainloop()
finally:
    app.section_available = _real_section

# v4.5.0 (A6-18): a Core-only install (no Marquee ML deps) still offers ASCII Art.
import bud3eij.features as _F  # noqa: E402

_real_inst = _F._installed
_F._installed = lambda m: m in ("PIL", "numpy")
try:
    c = app.App()
    c.update()
    check("Core-only install: Marquee stays in the nav", "Marquee" in c.nav_buttons,
          sorted(c.nav_buttons))
    c.show_frame("Marquee")
    c.update()
    check("Core-only install: Marquee offers ASCII Art only",
          list(c.mq_panels) == ["ASCII Art"], str(list(c.mq_panels)))
    c.after(150, c.destroy)
    c.mainloop()
finally:
    _F._installed = _real_inst

print(f"\n==== {PASS} passed, {FAIL} failed ====")
raise SystemExit(1 if FAIL else 0)
