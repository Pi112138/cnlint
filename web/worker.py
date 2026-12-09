"""Local preview and verified repair for the web workbench."""

import json
import re
import sys
import unicodedata
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "docx"))
from requirements import _paragraphs, check_requirements, extract_requirements

from requirements_repair import _audit_key, repair_requirements, repairable
from blank_policy import DEFAULT_REVIEW_RATIO


def _fold(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def _locate(pdf, paragraphs):
    pages = [_fold(page.get_text()) for page in pdf]
    positions = {}
    previous = 0
    for paragraph in paragraphs:
        needle = _fold(paragraph["text"])
        if not needle:
            continue
        for length in dict.fromkeys((min(60, len(needle)), min(26, len(needle)), min(12, len(needle)))):
            matches = [i for i, text in enumerate(pages) if needle[:length] in text]
            if len(matches) == 1:
                previous = matches[0]
                positions[paragraph["index"]] = previous + 1
                break
            if length >= 20 and matches:
                previous = min(matches, key=lambda i: (i < previous, abs(i - previous)))
                positions[paragraph["index"]] = previous + 1
                break
    return positions


def preview(path, directory, variant, render=True, *, threshold=DEFAULT_REVIEW_RATIO, school_limit=None):
    doc = Document(path)
    paragraphs = [{"index": i, "text": p.text.strip(),
                   "heading": bool(p.style and p.style.name.startswith(("Heading", "标题")))}
                  for i, p in enumerate(_paragraphs(doc), 1) if p.text.strip()]
    if not render or sys.platform != "win32":
        return {"kind": "structure", "paragraphs": paragraphs, "pages": 0, "positions": {}}
    try:
        import pymupdf
        from win32com.client import DispatchEx
        from page_layout import _export, _word_document, describe_image_whitespace
        pdf = directory / (variant + ".pdf")
        with _word_document(DispatchEx, path.resolve()) as word:
            bounds = _export(word, pdf)
            with pymupdf.open(pdf) as document:
                _, whitespace = describe_image_whitespace(word, document, bounds, threshold, school_limit)
        with pymupdf.open(pdf) as document:
            if len(document) > 100 or len(document) != len(bounds):
                raise ValueError("preview above page limit")
            positions = _locate(document, paragraphs)
            gaps = []
            for index, page in enumerate(document, 1):
                page.get_pixmap(matrix=pymupdf.Matrix(1.08, 1.08), alpha=False).save(directory / f"{variant}-{index}.png")
                margin = bounds[index - 1]
                top, bottom = margin["top"], page.rect.height - margin["bottom"]
                body = pymupdf.Rect(0, top, page.rect.width, bottom)
                if (not page.get_text(clip=body).strip()
                        and not any(body.intersects(pymupdf.Rect(image["bbox"])) for image in page.get_image_info())
                        and not any(body.intersects(drawing["rect"]) for drawing in page.get_drawings())):
                    gaps.append(index)
            return {"kind": "word", "paragraphs": paragraphs, "pages": len(document),
                    "positions": positions, "blank_pages": gaps, "image_whitespace": whitespace,
                    "blank_threshold": threshold, "school_limit": school_limit}
    except Exception:
        return {"kind": "structure", "paragraphs": paragraphs, "pages": 0, "positions": {}}


def check(directory, suffix, demo, threshold=DEFAULT_REVIEW_RATIO, school_limit=None):
    paper = directory / "paper.docx"
    policy = directory / ("policy" + suffix)
    rules = extract_requirements(policy) if suffix == ".docx" else json.loads(policy.read_text(encoding="utf-8-sig"))
    if suffix == ".docx":
        rules["template"] = "导入的校规模板"
    report = check_requirements(paper, rules)
    view = preview(paper, directory, "before", render=not demo,
                   threshold=threshold, school_limit=school_limit)
    for i, item in enumerate(report["findings"]):
        item.update(id=i, repairable=repairable(item), page=view["positions"].get(item.get("paragraph")))
    (directory / "rules.json").write_text(json.dumps(rules, ensure_ascii=False), encoding="utf-8")
    (directory / "baseline.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    (directory / "preview.json").write_text(json.dumps(view, ensure_ascii=False), encoding="utf-8")
    return {"report": report, "preview": view, "demo": demo}


def _try_remove_new_blank(candidate, folder, rules, report, before, after):
    if not after.get("blank_pages") or before.get("kind") != "word":
        return candidate, report, after, []
    newly_blank = set(after["blank_pages"]) - set(before.get("blank_pages", []))
    if len(newly_blank) != 1:
        return candidate, report, after, []
    blank = next(iter(newly_blank))
    document = Document(candidate)
    paragraphs = list(_paragraphs(document))
    for index, paragraph in enumerate(paragraphs[:-1], 1):
        node = paragraph._p
        target = paragraphs[index]
        if (node.getparent() != document.element.body or node.getnext() != target._p
                or not target.text.strip() or after["positions"].get(index + 1) != blank + 1
                or len(node.xpath('./w:r/w:br[@w:type="page"]')) != 1
                or node.xpath("./w:pPr/w:sectPr") or paragraph.text.strip()
                or any(child.tag not in (qn("w:br"), qn("w:rPr"), qn("w:lastRenderedPageBreak"))
                       for child in node.xpath("./w:r/*"))
                or any(child.tag not in (qn("w:pPr"), qn("w:r")) for child in node)):
            continue
        target.paragraph_format.page_break_before = True
        node.getparent().remove(node)
        alternate = folder / "pagination.docx"
        document.save(alternate)
        audited = check_requirements(alternate, rules)
        previous = {_audit_key(item) for item in report["findings"]}
        remapped = {_audit_key({**item, "paragraph": item["paragraph"] + 1})
                    if item.get("paragraph", 0) >= index else _audit_key(item) for item in audited["findings"]}
        if remapped != previous:
            break
        trial = preview(alternate, folder, "pagination", threshold=after.get("blank_threshold", DEFAULT_REVIEW_RATIO),
                        school_limit=after.get("school_limit"))
        if (trial.get("kind") == "word" and trial["pages"] == after["pages"] - 1
                and len(trial["blank_pages"]) < len(after["blank_pages"])
                and trial["positions"].get(index) == blank):
            audited["dependent_indent_adjustments"] = report.get("dependent_indent_adjustments", [])
            return alternate, audited, trial, [{"page": blank, "action": "move_standalone_page_break"}]
        break
    return candidate, report, after, []


def _refresh_word_fields(candidate, folder, rules, report):
    """Refresh only existing Word TOCs and local REF/PAGEREF fields."""
    from win32com.client import DispatchEx
    from page_layout import _word_document

    alternate = folder / "fields.docx"
    with _word_document(DispatchEx, candidate.resolve()) as document:
        document.Repaginate()
        updated = 0
        for toc in document.TablesOfContents:
            toc.UpdatePageNumbers()
            updated += 1
        for field in document.Fields:
            if field.Type in (3, 37) and re.fullmatch(
                r"\s*(?:PAGE)?REF\s+\w+(?:\s+\\\*\s+MERGEFORMAT)?\s*", field.Code.Text, re.I
            ):
                if field.Update():
                    updated += 1
        if not updated:
            return candidate, report, 0
        document.SaveAs2(str(alternate.resolve()), 12)
    refreshed = check_requirements(alternate, rules)
    if {_audit_key(item) for item in refreshed["findings"]} - {_audit_key(item) for item in report["findings"]}:
        raise ValueError("更新目录或交叉引用后出现新的格式差异。")
    refreshed["dependent_indent_adjustments"] = report.get("dependent_indent_adjustments", [])
    return alternate, refreshed, updated


def repair(directory, ids, refresh_fields=False):
    rules = json.loads((directory / "rules.json").read_text(encoding="utf-8"))
    baseline = json.loads((directory / "baseline.json").read_text(encoding="utf-8"))["findings"]
    selected = [item for item in baseline if item["id"] in ids]
    if len(selected) != len(set(ids)):
        raise ValueError("所选问题已失效，请重新检测。")
    output = directory / "revision.docx"
    with TemporaryDirectory(prefix="trial-", dir=directory) as scratch:
        folder = Path(scratch)
        candidate = folder / "candidate.docx"
        source = directory / "paper.docx"
        if selected:
            report = repair_requirements(source, candidate, rules, baseline, selected)
        else:
            candidate = source
            report = check_requirements(source, rules)
        saved_preview = directory / "preview.json"
        original = (json.loads(saved_preview.read_text(encoding="utf-8")) if saved_preview.exists()
                    else {"kind": "word" if (directory / "before.pdf").exists() else "structure"})
        refreshed_fields, field_note = 0, None
        if refresh_fields:
            if original["kind"] != "word":
                raise ValueError("更新目录和交叉引用需要 Windows 桌面版 Word。")
            try:
                candidate, report, refreshed_fields = _refresh_word_fields(candidate, folder, rules, report)
                if not refreshed_fields:
                    field_note = "文档没有可更新的 Word 自动目录或受支持的交叉引用。"
            except Exception:
                field_note = "目录与交叉引用更新未通过复检，已保留可验证的格式修订。"
        if not selected and not refreshed_fields:
            raise ValueError(field_note or "请选择支持自动修订的明确校规差异。")
        after = preview(candidate, folder, "after", render=original["kind"] == "word",
                        threshold=original.get("blank_threshold", DEFAULT_REVIEW_RATIO),
                        school_limit=original.get("school_limit"))
        candidate, report, after, layout_changes = (_try_remove_new_blank(candidate, folder, rules, report, original, after)
                                                   if saved_preview.exists() else (candidate, report, after, []))
        variant = "pagination" if layout_changes else "after"
        for page in range(1, after["pages"] + 1):
            (folder / f"{variant}-{page}.png").replace(directory / f"after-{page}.png")
        candidate.replace(output)
    report["document"] = output.name
    return {"applied": len(selected), "remaining": len(report["findings"]), "items": selected,
            "report": report, "preview": after, "layout_changes": layout_changes,
            "refreshed_fields": refreshed_fields, "field_note": field_note}



if __name__ == "__main__":
    try:
        mode, root, *options = sys.argv[1:]
        directory = Path(root)
        if mode == "check":
            review = float(options[2]) if len(options) > 2 else DEFAULT_REVIEW_RATIO
            limit = float(options[3]) if len(options) > 3 and options[3] else None
            result = check(directory, options[0], options[1] == "demo", review, limit)
        else:
            result = repair(directory, json.loads(options[0]), len(options) > 1 and options[1] == "fields")
        print(json.dumps(result, ensure_ascii=False))
    except Exception as error:
        sys.exit(str(error))
