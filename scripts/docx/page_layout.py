"""Inspect rendered Word pages for large vertical gaps adjacent to pictures."""

from pathlib import Path
import tempfile
from contextlib import contextmanager


def _blank_bands(rectangles, top, bottom):
    cursor = top
    for start, end in sorted((max(top, box.y0), min(bottom, box.y1)) for box in rectangles):
        if end <= start:
            continue
        if start > cursor:
            yield cursor, start
        cursor = max(cursor, end)
    if cursor < bottom:
        yield cursor, bottom


def inspect_pages(path, threshold, screenshots=None):
    with _open_word(path) as (document, fitz), tempfile.TemporaryDirectory(prefix="cnlint-pages-") as directory:
        return _report(document, Path(directory) / "render.pdf", threshold, fitz, screenshots)


@contextmanager
def _open_word(path):
    try:
        import pymupdf
        from pywintypes import com_error
        from win32com.client import DispatchEx
    except ImportError as error:
        raise ValueError("Page layout dependencies: python -m pip install pymupdf pywin32") from error

    try:
        with _word_document(DispatchEx, Path(path).resolve()) as document:
            yield document, pymupdf
    except com_error as error:
        raise ValueError(f"Microsoft Word could not process the document: {error}") from error


def _report(document, pdf, threshold, fitz, screenshots=None):
    bounds = _export(document, pdf)
    with fitz.open(pdf) as rendered:
        if len(bounds) != len(rendered):
            raise ValueError("Word and the exported PDF disagree on page count")
        pages = [_inspect_page(page, margin, threshold, fitz) for page, margin in zip(rendered, bounds)]
        for details in pages[:-1]:
            if any(abs(band["bottom_pt"] - details["body_bottom_pt"]) < 0.1
                   for band in details["large_blank_bands"]):
                details["next_page_start"] = _describe_page_start(document, details["page"] + 1)
        if screenshots is not None:
            _save_screenshots(rendered, pages, Path(screenshots).resolve(), fitz)
    return {"renderer": "Microsoft Word", "blank_threshold": threshold, "unit": "pt", "pages": pages,
            "noncompliant_pages": [page["page"] for page in pages if page["noncompliant"]]}


def _describe_page_start(document, page):
    start = document.GoTo(1, 1, page)
    paragraph = document.Range(start.Start, start.Start).Paragraphs.Item(1)
    content = paragraph.Range
    formatting = paragraph.Format
    return {
        "page": page,
        "starts_mid_paragraph": content.Start < start.Start,
        "starts_in_table": bool(content.Tables.Count),
        "inline_picture_count": content.InlineShapes.Count,
        "outline_level": None if paragraph.OutlineLevel == 10 else paragraph.OutlineLevel,
        "page_break_before": formatting.PageBreakBefore == -1,
        "keep_with_next": formatting.KeepWithNext == -1,
        "keep_together": formatting.KeepTogether == -1,
        "sample_text": content.Text.strip()[:100],
    }


def _save_screenshots(rendered, pages, destination, fitz):
    flagged = [details for details in pages if details["noncompliant"]]
    if not flagged:
        return
    destination.mkdir(parents=True, exist_ok=True)
    paths = [destination / f"page-{details['page']}.png" for details in flagged]
    if any(path.exists() for path in paths):
        raise ValueError("Choose a screenshot directory without existing page images")
    for details, path in zip(flagged, paths):
        page = rendered[details["page"] - 1]
        for band in details["large_blank_bands"]:
            box = fitz.Rect(18, band["top_pt"], page.rect.width - 18, band["bottom_pt"])
            page.draw_rect(box, color=(0.75, 0.16, 0.16), fill=(1, 0.83, 0.83), fill_opacity=0.35,
                           width=1.5, dashes="[5 3]")
            page.insert_text((box.x0 + 8, box.y0 + 14), f"{band['body_height_ratio']:.2%} of body height",
                             fontsize=10, color=(0.65, 0.12, 0.12))
        with path.open("xb") as image:
            image.write(page.get_pixmap(matrix=fitz.Matrix(1.8, 1.8), alpha=False).tobytes("png"))
        details["screenshot"] = str(path)


def _render_word(dispatch, source, pdf):
    with _word_document(dispatch, source) as document:
        return _export(document, pdf)


@contextmanager
def _word_document(dispatch, source):
    word = dispatch("Word.Application")
    try:
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3  # msoAutomationSecurityForceDisable
        document = word.Documents.Open(str(source), False, True, False)
        try:
            yield document
        finally:
            document.Close(0)
    finally:
        word.Quit(0)


def _export(document, pdf):
    document.Repaginate()
    document.ExportAsFixedFormat(str(pdf), 17)  # wdExportFormatPDF
    bounds = []
    for page in range(1, document.ComputeStatistics(2) + 1):  # wdStatisticPages
        setup = document.GoTo(1, 1, page).Sections.Item(1).PageSetup
        bounds.append({"top": setup.TopMargin, "bottom": setup.BottomMargin})
    return bounds


def _inspect_page(page, margin, threshold, fitz):
    top, bottom = margin["top"], page.rect.height - margin["bottom"]
    height = bottom - top
    if height <= 0:
        raise ValueError(f"Invalid body area on page {page.number + 1}")
    pictures = [fitz.Rect(info["bbox"]) for info in page.get_image_info()
                if top <= (info["bbox"][1] + info["bbox"][3]) / 2 <= bottom]
    occupied = list(pictures)
    for block in page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            if any(span["text"].strip() for span in line["spans"]):
                occupied.append(fitz.Rect(line["bbox"]))
    for drawing in page.get_drawings():
        rectangle = drawing["rect"]
        if rectangle.width * rectangle.height < page.rect.width * page.rect.height * 0.9:
            occupied.append(rectangle)

    bands = []
    if pictures:
        # Check page-wide gaps immediately above or below a picture or its nearby caption.
        for start, end in _blank_bands(occupied, top, bottom):
            adjacent = [index for index, box in enumerate(pictures, 1)
                        if 0 <= start - box.y1 <= 36 or 0 <= box.y0 - end <= 36]
            ratio = (end - start) / height
            if adjacent and ratio >= threshold:
                bands.append({"top_pt": round(start, 2), "bottom_pt": round(end, 2),
                              "body_height_ratio": round(ratio, 4), "pictures": adjacent})
    return {"page": page.number + 1, "body_top_pt": round(top, 2), "body_bottom_pt": round(bottom, 2),
            "pictures": [{"index_on_page": index,
                          "bbox_pt": [round(value, 2) for value in box]}
                         for index, box in enumerate(pictures, 1)],
            "large_blank_bands": bands, "noncompliant": bool(bands)}
