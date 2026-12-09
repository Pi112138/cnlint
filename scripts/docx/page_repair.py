"""Try bounded layout edits and keep only changes verified by Word pagination."""

from pathlib import Path
import shutil
import tempfile

from page_layout import _open_word, _report
from thesis_structure import CAPTION


def repair_pages(source, output, threshold, *, school_limit=None, allow_resize=False):
    output = Path(output).resolve() if output is not None else None
    if output is not None and (output.suffix.lower() != ".docx" or output.exists()):
        raise ValueError("Choose a new .docx output file")
    with tempfile.TemporaryDirectory(prefix="cnlint-repair-") as directory:
        pdf = Path(directory) / "render.pdf"
        candidate = Path(directory) / "repaired.docx"
        repairs = []
        with _open_word(source) as (document, fitz):
            baseline = _report(document, pdf, threshold, fitz, school_limit=school_limit)
            current = baseline
            for page in baseline["action_pages"]:
                if page not in current["action_pages"]:
                    continue
                current, change = _repair_page(document, pdf, fitz, current, page, allow_resize)
                if change:
                    repairs.append(change)
            if repairs:
                for toc in document.TablesOfContents:
                    toc.UpdatePageNumbers()
                final = _report(document, pdf, threshold, fitz, school_limit=school_limit)
                if not set(final["action_pages"]) <= set(current["action_pages"]):
                    raise ValueError("Updating the table of contents introduced new layout warnings")
                current = final
                if output is not None:
                    document.SaveAs2(str(candidate), 12)  # wdFormatXMLDocument
        if repairs and output is not None:
            with candidate.open("rb") as source_file, output.open("xb") as target_file:
                shutil.copyfileobj(source_file, target_file)
    return current, {"output": str(output) if repairs and output is not None else None,
                     "preview": output is None, "changes": repairs,
                     "previous_noncompliant_pages": baseline["noncompliant_pages"],
                     "previous_action_pages": baseline["action_pages"]}


def _repair_page(document, pdf, fitz, report, page, allow_resize):
    if page >= len(report["pages"]):
        return report, None
    layout = report["pages"][page - 1]
    if not any(abs(band["bottom_pt"] - layout["body_bottom_pt"]) < 0.1
               and band["status"] in ("review", "noncompliant") and band["context"] != "section_start"
               for band in layout["image_blank_advisories"]):
        return report, None
    start = document.GoTo(1, 1, page).Start
    following = document.GoTo(1, 1, page + 1).Start
    next_paragraph = document.Range(following, following).Paragraphs.Item(1)
    if next_paragraph.Range.Start != following:
        return report, None

    for change, apply, undo, pairs in _candidates(document, start, following, next_paragraph):
        if not allow_resize and change["action"] == "scale_inline_figures":
            continue
        accepted = False
        try:
            apply()
            candidate = _report(document, pdf, report["blank_threshold"], fitz,
                                school_limit=report["school_limit"])
            remaining = set(candidate["action_pages"])
            accepted = (page not in remaining and remaining <= set(report["action_pages"])
                        and len(candidate["pages"]) <= len(report["pages"])
                        and _page_at(document, following) == page
                        and all(_page_at(document, picture) == _page_at(document, caption)
                                for picture, caption in pairs))
            if accepted:
                return candidate, {"page": page, **change}
        finally:
            if not accepted:
                undo()
                document.Repaginate()
    return report, None


def _page_at(document, position):
    return document.Range(position, position).Information(3)  # wdActiveEndPageNumber


def _figure_group(paragraph):
    shapes = paragraph.Range.InlineShapes
    if shapes.Count != 1 or paragraph.Range.Tables.Count or paragraph.Format.KeepWithNext != -1:
        return None
    if paragraph.Range.Text.strip() not in ("\x01", "/"):
        return None
    next_paragraph = paragraph.Next()
    if next_paragraph is None:
        return None
    caption = next_paragraph.Range.Text.strip()
    match = CAPTION.match(caption)
    shape = shapes.Item(1)
    if not match or match["label"].lower() not in ("图", "figure") or shape.Type != 3:
        return None
    return shape, (paragraph.Range.Start, next_paragraph.Range.Start), caption


def _candidates(document, start, following, next_paragraph):
    if (next_paragraph.Format.PageBreakBefore == -1 and next_paragraph.OutlineLevel == 10
            and next_paragraph.Range.Tables.Count == 0 and not next_paragraph.Range.InlineShapes.Count
            and next_paragraph.Range.Text.strip() and next_paragraph.Range.Sections.Count == 1
            and document.Range(start, following).Sections.Item(1).Index == next_paragraph.Range.Sections.Item(1).Index):
        formatting = next_paragraph.Format
        yield ({"action": "clear_paragraph_page_break"},
               lambda: setattr(formatting, "PageBreakBefore", 0),
               lambda: setattr(formatting, "PageBreakBefore", -1), [])

    following_group = _figure_group(next_paragraph)
    if following_group is None:
        return
    groups = [group for paragraph in document.Range(start, following).Paragraphs
              if paragraph.Range.Start < following and (group := _figure_group(paragraph)) is not None]
    groups.append(following_group)
    originals = [(shape, shape.Width, shape.Height, shape.LockAspectRatio) for shape, _, _ in groups]
    pairs = [pair for _, pair, _ in groups]

    def resize(scale):
        for shape, width, height, locked in originals:
            shape.LockAspectRatio = 0
            shape.Width = width * scale
            shape.Height = height * scale
            shape.LockAspectRatio = locked

    for scale in (0.95, 0.92, 0.90, 0.88, 0.86, 0.84):
        yield ({"action": "scale_inline_figures", "scale": scale,
                "captions": [caption for _, _, caption in groups]},
               lambda scale=scale: resize(scale), lambda: resize(1), pairs)
