"""File converters for Bu D3eij (documents, images, audio/video).

Each converter imports its heavy dependencies lazily for fast startup. Pure
logic — no GUI; ``convert_file`` is the dispatch entry point.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

from .formats import (
    AV_EXTS,
    ConversionError,
    IMAGE_EXTS,
    PILLOW_FORMAT,
    compatible_targets,
    flatten,
    has_alpha,
    open_image,
    unique_path,
)

_LOSSLESS_EXTS = {"png", "bmp", "gif", "tiff", "tif"}  # sources that get lossless WebP
# Characters XML 1.0 forbids; python-docx/lxml refuse any string containing one.
_XML_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_ARABIC_RUN = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]+")
_WIN_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"


# --------------------------------------------------------------------------- #
# Converters (each imports its heavy deps lazily for fast startup)
# --------------------------------------------------------------------------- #
def convert_image(src: Path, out: Path, target_ext: str) -> None:
    from PIL import Image

    target_ext = target_ext.lower()
    fmt = PILLOW_FORMAT.get(target_ext)
    if not fmt:
        raise ConversionError(f"Unsupported image target: {target_ext}")
    with Image.open(str(src)) as img:
        # Keep animation when both sides support it (GIF/WEBP/TIFF/APNG);
        # otherwise only the first frame survives the conversion.
        animated = getattr(img, "n_frames", 1) > 1
        if animated and target_ext in ("gif", "webp", "tiff", "png"):
            img.save(str(out), fmt, save_all=True)
            return
    img = open_image(src)  # upright, 8-bit (CMYK/16-bit normalised), alpha kept
    # pop, not get: PNG/TIFF savers fall back to info["icc_profile"] when opts has none
    icc = img.info.pop("icc_profile", None)
    if target_ext in ("jpg", "jpeg", "bmp") and img.mode not in ("RGB", "L"):
        img = flatten(img)  # no alpha channel: composite onto white, not black
    elif target_ext == "gif" and has_alpha(img):
        img = _gif_ready(img)
    elif target_ext == "tiff" and img.mode == "P" and has_alpha(img):
        img = img.convert("RGBA")  # TIFF drops a palette's transparency index
    opts: dict = {}
    # Keep the colour profile, but only when it describes the pixels we write
    # (a CMYK source's profile must not ride along on the RGB result).
    if icc and icc[16:20] == (b"GRAY" if img.mode in ("1", "L", "LA") else b"RGB "):
        opts["icc_profile"] = icc
    if fmt == "JPEG":
        opts["quality"] = 92
    elif fmt == "WEBP":
        if src.suffix.lower().lstrip(".") in _LOSSLESS_EXTS:
            opts["lossless"] = True
        else:
            opts["quality"] = 90
    img.save(str(out), fmt, **opts)


def _gif_ready(img):
    """GIF has 1-bit transparency: keep hard-edged alpha, flatten soft alpha onto white."""
    alpha = img.convert("RGBA").getchannel("A")
    if sum(alpha.histogram()[1:255]):  # semi-transparent pixels can't survive GIF
        return flatten(img)
    pal = img.convert("RGB").quantize(255)  # index 255 stays free for "transparent"
    pal.paste(255, mask=alpha.point(lambda v: 255 if v == 0 else 0))
    pal.info["transparency"] = 255
    return pal


def _pdf_text(src: Path) -> str:
    """Plain text of every page (PyMuPDF — far faster than pdfplumber)."""
    import pymupdf

    with pymupdf.open(str(src)) as doc:
        return "\n\n".join(page.get_text().rstrip("\n") for page in doc)


def pdf_to_txt(src: Path, out: Path) -> None:
    out.write_text(_pdf_text(src), encoding="utf-8")


def pdf_to_md(src: Path, out: Path) -> None:
    """PDF -> Markdown. Uses pymupdf4llm (structure-aware); falls back to plain text."""
    try:
        import pymupdf4llm

        # Force the classic text-based engine: the optional "layout" path pulls in
        # 20 MB of ONNX models + onnxruntime that we deliberately don't bundle.
        if getattr(pymupdf4llm, "_use_layout", False):
            pymupdf4llm.use_layout(False)
        md = pymupdf4llm.to_markdown(str(src))
    except Exception as exc:  # noqa: BLE001 - fall back to flat text extraction
        print(f"[pdf_to_md] pymupdf4llm unavailable, using text fallback: {exc!r}",
              file=sys.stderr)
        md = _pdf_text(src)
    out.write_text(md, encoding="utf-8")


def pdf_to_docx(src: Path, out: Path) -> None:
    from pdf2docx import Converter

    cv = Converter(str(src))
    try:
        cv.convert(str(out))  # all pages, layout-aware
    finally:
        cv.close()


def _docx_text(src: Path) -> str:
    """Body text in document order; each table row becomes one tab-separated line."""
    import docx

    return "\n".join(_block_lines(docx.Document(str(src)).iter_inner_content()))


def _block_lines(blocks) -> list[str]:
    """Paragraph/table blocks -> lines; recurses into nested tables (cell.text skips them)."""
    from docx.table import Table

    lines: list[str] = []
    for block in blocks:
        if isinstance(block, Table):
            lines += ["\t".join("\n".join(_block_lines(cell.iter_inner_content()))
                                for cell in row.cells) for row in block.rows]
        else:
            lines.append(block.text)
    return lines


def docx_to_txt(src: Path, out: Path) -> None:
    out.write_text(_docx_text(src), encoding="utf-8")


def docx_to_md(src: Path, out: Path) -> None:
    """DOCX -> Markdown via mammoth (DOCX->HTML) + markdownify (HTML->MD)."""
    import mammoth
    from markdownify import markdownify

    with open(src, "rb") as fh:
        html = mammoth.convert_to_html(fh).value
    md = markdownify(html, heading_style="ATX").strip()
    out.write_text(md + "\n", encoding="utf-8")


def docx_to_pdf(src: Path, out: Path) -> None:
    """High-fidelity via MS Word (COM); falls back to a text-only PDF."""
    try:
        _docx_to_pdf_word(src, out)
    except Exception as word_err:  # noqa: BLE001 - want to fall back on anything
        try:
            _write_text_pdf(out, [("", _docx_text(src))])
        except Exception as fb_err:  # noqa: BLE001
            raise ConversionError(
                f"DOCX -> PDF failed.\nWord path: {word_err}\nFallback: {fb_err}"
            ) from fb_err


def _docx_to_pdf_word(src: Path, out: Path) -> None:
    # Word is driven through COM directly (not docx2pdf, which only Quit()s Word
    # on success — any failure leaked a hidden WINWORD.EXE per attempt). COM must
    # be initialised on the current (possibly worker) thread. Word.Application is
    # multi-instance, so Dispatch always gives us our own instance to Quit.
    com_ready = False
    try:
        import pythoncom  # provided by pywin32

        pythoncom.CoInitialize()
        com_ready = True
    except Exception:  # noqa: BLE001
        pass
    word = None
    try:
        import win32com.client

        word = win32com.client.Dispatch("Word.Application")
        try:
            word.DisplayAlerts = 0  # never block on dialogs from a hidden instance
        except Exception:  # noqa: BLE001
            pass
        # A dummy password makes an encrypted file fail fast instead of blocking
        # on an invisible password prompt; no conversion/encoding dialogs, and
        # nothing added to the user's Word recent-files list.
        doc = word.Documents.Open(
            str(src.resolve()), ConfirmConversions=False, ReadOnly=True,
            AddToRecentFiles=False, PasswordDocument="\x01", Visible=False,
            NoEncodingDialog=True,
        )
        try:
            doc.SaveAs(str(out.resolve()), FileFormat=17)  # 17 = wdFormatPDF
        finally:
            doc.Close(0)  # 0 = wdDoNotSaveChanges
            doc = None
    finally:
        if word is not None:
            try:
                word.Quit()
            except Exception:  # noqa: BLE001
                pass
            word = None  # release the COM proxy before CoUninitialize
        if com_ready:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:  # noqa: BLE001
                pass
    if not out.exists():
        raise ConversionError("Word produced no output (is Microsoft Word installed?)")


def _write_text_pdf(out: Path, sections: list[tuple[str, str]], mono: bool = False) -> None:
    """Text-only PDF through PyMuPDF's HTML engine: HarfBuzz shaping, bidi, and
    MuPDF's built-in Noto/Droid fallback fonts, so Arabic, CJK, etc. render as
    real glyphs. Each (title, body) section starts on a new page; whitespace in
    the body is kept (pre-wrap) and over-long words wrap instead of running off."""
    import html
    import io

    import pymupdf

    css = (f"body {{font-family: {'monospace' if mono else 'sans-serif'}; font-size: 10.5pt;}}"
           " h2 {font-size: 15pt;} p {white-space: pre-wrap; overflow-wrap: break-word; margin: 0;}")
    archive = None
    if (_WIN_FONTS / "tahoma.ttf").is_file():
        # MuPDF's built-in Arabic font renders fine but maps several letter forms
        # (lam, lam-alef) to wrong code points, so copy/search of the PDF breaks;
        # basic Arabic letters round-trip with Tahoma (some ligatures and extended
        # letters still may not). Only the letters are wrapped: spaces stay in the
        # main font (Tahoma's would extract as NBSP).
        archive = pymupdf.Archive(str(_WIN_FONTS))
        css += " @font-face {font-family: ar; src: url(tahoma.ttf);} .ar {font-family: ar;}"

    def markup(text: str) -> str:
        text = html.escape(_XML_ILLEGAL.sub("", text.expandtabs(8)))
        if archive is None:
            return text
        return _ARABIC_RUN.sub(lambda m: f'<span class="ar">{m.group()}</span>', text)

    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    page = pymupdf.paper_rect("letter")
    where = page + (72, 72, -72, -72)  # 1-inch margins
    for title, body in sections:
        # One <p> per line so each line picks its own direction (an Arabic line
        # right-aligns, an English one doesn't); &#160; keeps blank lines' height.
        html_doc = f'<h2 dir="auto">{markup(title)}</h2>' if title else ""
        html_doc += "".join(f'<p dir="auto">{markup(line) or "&#160;"}</p>'
                            for line in body.splitlines())
        story = pymupdf.Story(html_doc, user_css=css, archive=archive)
        more = True
        while more:
            device = writer.begin_page(page)
            more, _ = story.place(where)
            story.draw(device)
            writer.end_page()
    writer.close()
    with pymupdf.open("pdf", buf.getvalue()) as doc:
        doc.subset_fonts()  # embed only the used glyphs (the CJK fallback alone is ~4 MB)
        doc.save(str(out), garbage=3, deflate=True)


def _read_text(src: Path) -> str:
    """Decode a text file: a BOM (UTF-8/UTF-16) wins, then UTF-8, then this PC's
    ANSI codepage (e.g. cp1256 on Arabic Windows), then cp1252. Newlines -> LF."""
    import codecs
    import locale

    raw = src.read_bytes()
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = raw.decode("utf-16", "replace")
    else:
        for enc in ("utf-8-sig", locale.getpreferredencoding(False)):
            try:
                text = raw.decode(enc)
                break
            except (UnicodeDecodeError, LookupError):
                continue
        else:
            text = raw.decode("cp1252", "replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def txt_to_md(src: Path, out: Path) -> None:
    """TXT -> Markdown. Plain text is already valid Markdown, so copy it verbatim."""
    out.write_text(_read_text(src), encoding="utf-8")


def txt_to_docx(src: Path, out: Path) -> None:
    """TXT -> DOCX: one paragraph per line (blank lines preserved)."""
    import docx

    document = docx.Document()
    for line in _read_text(src).splitlines():
        document.add_paragraph(_XML_ILLEGAL.sub("", line))  # lxml rejects control chars
    document.save(str(out))


def txt_to_pdf(src: Path, out: Path) -> None:
    """TXT -> PDF: monospace, text-only, whitespace kept, long lines wrap."""
    _write_text_pdf(out, [("", _read_text(src))], mono=True)


def _pptx_table_to_md(table) -> str:
    """Render a python-pptx table as a GitHub-flavoured Markdown table."""
    def _cell(text: str) -> str:
        # Escape pipes and collapse newlines so cells can't break the table.
        return text.strip().replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")

    rows = [[_cell(cell.text) for cell in row.cells] for row in table.rows]
    if not rows:
        return ""
    header, *body = rows
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r in body]
    return "\n".join(lines)


def _iter_shapes(shapes):
    """Every shape, descending into groups (grouped text is otherwise skipped)."""
    from pptx.shapes.group import GroupShape

    for shape in shapes:
        if isinstance(shape, GroupShape):
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def _slide_title(slide, index: int) -> tuple[str, object]:
    """(title text or 'Slide N', shape_id of the title placeholder or None)."""
    shape = slide.shapes.title
    # python-pptx returns a soft line break (<a:br>) as "\v"; keep the words apart.
    text = shape.text.replace("\v", " ").strip() if shape is not None and shape.text else ""
    title = text or f"Slide {index}"
    return title, (shape.shape_id if shape is not None else None)


def _slide_text(slide, skip_id=None) -> list[str]:
    """Text of each shape (tables as tab-separated rows), groups included."""
    parts: list[str] = []
    for shape in _iter_shapes(slide.shapes):
        if skip_id is not None and shape.shape_id == skip_id:
            continue
        if shape.has_text_frame and shape.text_frame.text.strip():
            parts.append(shape.text_frame.text.strip())
        elif shape.has_table:
            for row in shape.table.rows:
                parts.append("\t".join(cell.text.strip() for cell in row.cells))
    return parts


def pptx_to_md(src: Path, out: Path) -> None:
    """PPTX -> Markdown: one '## Slide' section per slide (text, bullets, tables, notes)."""
    from pptx import Presentation

    prs = Presentation(str(src))
    blocks: list[str] = []
    for i, slide in enumerate(prs.slides, start=1):
        title, title_id = _slide_title(slide, i)
        lines = [f"## {title}", ""]
        for shape in _iter_shapes(slide.shapes):
            if title_id is not None and shape.shape_id == title_id:
                continue
            if shape.has_table:
                md_table = _pptx_table_to_md(shape.table)
                if md_table:
                    lines += [md_table, ""]
            elif shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    text = para.text.strip()
                    if text:
                        lines.append("  " * (para.level or 0) + f"- {text}")
                if shape.text_frame.text.strip():
                    lines.append("")
        notes = ""
        if slide.has_notes_slide:
            # None when the notes slide has no body placeholder (Keynote/Google exports)
            frame = slide.notes_slide.notes_text_frame
            notes = frame.text.strip() if frame is not None else ""
        if notes:
            lines += ["> **Notes:** " + notes.replace("\n", " "), ""]
        blocks.append("\n".join(lines).rstrip())
    out.write_text("\n\n---\n\n".join(blocks) + "\n", encoding="utf-8")


def pptx_to_txt(src: Path, out: Path) -> None:
    """PPTX -> plain text: all shape text per slide, blank line between slides."""
    from pptx import Presentation

    prs = Presentation(str(src))
    slides = ["\n".join(_slide_text(slide)) for slide in prs.slides]
    out.write_text("\n\n".join(slides), encoding="utf-8")


def pptx_to_pdf(src: Path, out: Path) -> None:
    """High-fidelity via MS PowerPoint (COM); falls back to a text-only PDF."""
    try:
        _pptx_to_pdf_powerpoint(src, out)
    except Exception as ppt_err:  # noqa: BLE001 - want to fall back on anything
        try:
            _pptx_to_pdf_text(src, out)
        except Exception as fb_err:  # noqa: BLE001
            raise ConversionError(
                f"PPTX -> PDF failed.\nPowerPoint path: {ppt_err}\nFallback: {fb_err}"
            ) from fb_err


def _pptx_to_pdf_powerpoint(src: Path, out: Path) -> None:
    # PowerPoint is driven through COM, which must be initialised on the current
    # (possibly worker) thread; PowerPoint also requires absolute paths.
    com_ready = False
    try:
        import pythoncom  # provided by pywin32

        pythoncom.CoInitialize()
        com_ready = True
    except Exception:  # noqa: BLE001
        pass
    powerpoint = None
    owned = False  # PowerPoint is single-instance COM: Dispatch attaches to a
    try:           # running PowerPoint, and Quit() would close the user's open
        import win32com.client  # presentations. Only Quit an instance we started.

        try:
            powerpoint = win32com.client.GetActiveObject("PowerPoint.Application")
        except Exception:  # noqa: BLE001 - not running -> start our own
            powerpoint = win32com.client.Dispatch("PowerPoint.Application")
            owned = True
        presentation = powerpoint.Presentations.Open(
            str(src.resolve()), ReadOnly=True, WithWindow=False
        )
        try:
            presentation.SaveAs(str(out.resolve()), 32)  # 32 = ppSaveAsPDF
        finally:
            presentation.Close()
    finally:
        if powerpoint is not None and owned:
            try:
                powerpoint.Quit()
            except Exception:  # noqa: BLE001
                pass
        if com_ready:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:  # noqa: BLE001
                pass
    if not out.exists():
        raise ConversionError(
            "PowerPoint produced no output (is Microsoft PowerPoint installed?)"
        )


def _pptx_to_pdf_text(src: Path, out: Path) -> None:
    """Text-only PDF fallback: one page per slide (title + shape text)."""
    from pptx import Presentation

    sections = []
    for i, slide in enumerate(Presentation(str(src)).slides, start=1):
        title, title_id = _slide_title(slide, i)
        sections.append((title, "\n".join(_slide_text(slide, title_id))))
    _write_text_pdf(out, sections or [("(empty presentation)", "")])


def convert_av(src: Path, out: Path, target_ext: str) -> None:
    import subprocess

    from .ffmpeg import ensure_ffmpeg

    # system ffmpeg, or download a pinned static build on demand
    exe = shutil.which("ffmpeg", path=ensure_ffmpeg()) or "ffmpeg"
    target_ext = target_ext.lower()
    args = [exe, "-hide_banner", "-nostdin", "-nostats", "-y", "-i", str(src.absolute())]
    if src.suffix.lower() == ".mp4":  # drop the video stream when extracting audio
        args.append("-vn")
    if target_ext == "mp3":
        args += ["-acodec", "libmp3lame", "-b:a", "192k"]
    elif target_ext == "wav":
        args += ["-acodec", "pcm_s16le"]
    args.append(str(out.absolute()))  # absolute: a "-name.mp3" must not parse as a flag

    # CREATE_NO_WINDOW: under the installer's pythonw launcher a console child
    # would otherwise pop up its own console window for the whole conversion.
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        proc = subprocess.run(args, capture_output=True, creationflags=flags)
    except OSError as exc:
        raise ConversionError(f"Could not run ffmpeg: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "ignore")
        # The full stderr can be many KB and would distort the status label;
        # keep the tail (where ffmpeg states the actual error) for the message.
        print(f"[convert_av] ffmpeg stderr:\n{detail}", file=sys.stderr)
        tail = [ln.strip() for ln in detail.strip().splitlines() if ln.strip()][-3:]
        short = " · ".join(tail)[:400] if tail else f"exit code {proc.returncode}"
        raise ConversionError(f"ffmpeg failed: {short}")


def convert_file(src, target_ext: str, out_dir=None) -> Path:
    """Convert `src` to `target_ext`. Saves to `out_dir` (or next to the source).

    Returns the output path. Never overwrites an existing file.
    """
    src = Path(src)
    if not src.is_file():
        raise ConversionError(f"File not found: {src}")
    src_ext = src.suffix.lower().lstrip(".")
    target_ext = target_ext.lower().lstrip(".")
    if target_ext not in compatible_targets(src_ext):
        raise ConversionError(f"Can't convert .{src_ext or '?'} to .{target_ext}")

    out_parent = src.parent
    if out_dir:
        out_parent = Path(out_dir)
        out_parent.mkdir(parents=True, exist_ok=True)
    out = unique_path(out_parent / f"{src.stem}.{target_ext}")
    if src_ext in IMAGE_EXTS:
        convert_image(src, out, target_ext)
    elif src_ext == "pdf" and target_ext == "docx":
        pdf_to_docx(src, out)
    elif src_ext == "pdf" and target_ext == "txt":
        pdf_to_txt(src, out)
    elif src_ext == "pdf" and target_ext == "md":
        pdf_to_md(src, out)
    elif src_ext == "docx" and target_ext == "pdf":
        docx_to_pdf(src, out)
    elif src_ext == "docx" and target_ext == "txt":
        docx_to_txt(src, out)
    elif src_ext == "docx" and target_ext == "md":
        docx_to_md(src, out)
    elif src_ext == "txt" and target_ext == "pdf":
        txt_to_pdf(src, out)
    elif src_ext == "txt" and target_ext == "docx":
        txt_to_docx(src, out)
    elif src_ext == "txt" and target_ext == "md":
        txt_to_md(src, out)
    elif src_ext == "pptx" and target_ext == "md":
        pptx_to_md(src, out)
    elif src_ext == "pptx" and target_ext == "txt":
        pptx_to_txt(src, out)
    elif src_ext == "pptx" and target_ext == "pdf":
        pptx_to_pdf(src, out)
    elif src_ext in AV_EXTS:
        convert_av(src, out, target_ext)
    else:
        raise ConversionError(f"No converter for .{src_ext} to .{target_ext}")
    return out
