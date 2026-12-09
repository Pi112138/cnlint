"""Apply explicit, verified requirements without changing paragraph content."""

import json
from math import isfinite

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from format_profile import _resolve_size_for_paragraph
from requirements import SCRIPT_FIELDS, _equal, _format_runs, _paragraphs, check_requirements

ALIGNMENTS = {name: getattr(WD_ALIGN_PARAGRAPH, name.upper())
              for name in ("left", "center", "right", "justify")}
SPACING_FIELDS = {"space_before", "space_after"}
TABLE_FIELDS = {"outer_border_pt", "header_border_pt"}
WRAPS = {"square": "wrapSquare", "top_and_bottom": "wrapTopAndBottom",
         "behind_text": "wrapNone", "in_front_of_text": "wrapNone"}


def _key(item):
    return (item.get("paragraph"), item.get("table"), item.get("image"), item["role"], item["field"],
            json.dumps(item["expected"], sort_keys=True))


def _between(value, minimum, maximum):
    return type(value) in (float, int) and isfinite(value) and minimum <= value <= maximum


def repairable(item):
    if item["status"] != "mismatch":
        return False
    field, value = item["field"], item["expected"]
    if item.get("table"):
        if field in TABLE_FIELDS:
            return _between(value, 0.25, 12) and abs(value * 8 - round(value * 8)) < 0.0001
        if field == "column_widths_cm":
            return (isinstance(value, list) and isinstance(item["actual"], list)
                    and len(value) == len(item["actual"]) and bool(value)
                    and all(_between(width, 0.2, 50) for width in value) and sum(value) <= 80)
        return field in ("repeat_header", "allow_row_split") and isinstance(value, bool)
    if item.get("image"):
        if field in ("width_cm", "height_cm"):
            return _between(value, 0.2, 60)
        return (field == "wrap" and isinstance(value, str) and value in WRAPS
                and item["placement"] == "floating")
    if not item.get("paragraph"):
        return False
    if field == "alignment":
        return isinstance(value, str) and value in ALIGNMENTS
    if field in ("font_name", "font_name_latin"):
        return isinstance(value, str) and 1 <= len(value.strip()) <= 100 and value == value.strip()
    if field == "font_size":
        return _between(value, 1, 1638) and abs(value * 2 - round(value * 2)) < 0.0001
    if field == "bold":
        return isinstance(value, bool)
    if field == "line_spacing" and isinstance(value, dict):
        mode, points = value.get("mode"), value.get("value")
        return (mode in ("exact", "minimum") and _between(points, 0.05, 200)
                or mode == "multiple" and _between(points, 0.1, 10))
    if field == "first_line_indent":
        return _between(value, -12, 12) and abs(value * 100 - round(value * 100)) < 0.0001
    return field in SPACING_FIELDS and _between(value, 0, 140)


def _change_runs(paragraph, field, value):
    for run, current in _format_runs(paragraph, field):
        if _equal(current, value):
            continue
        if field == "font_size":
            run.font.size = Pt(value)
        elif field == "bold":
            run.font.bold = value
        else:
            fonts = run._r.get_or_add_rPr().get_or_add_rFonts()
            scripts = ("eastAsia",) if field == "font_name" else ("ascii", "hAnsi")
            for script in scripts:
                fonts.set(qn("w:" + script), value)
                fonts.attrib.pop(qn("w:" + script + "Theme"), None)


def _change_indent(paragraph, value):
    indent = paragraph._p.get_or_add_pPr().get_or_add_ind()
    for key in ("firstLine", "firstLineChars", "hanging", "hangingChars"):
        indent.attrib.pop(qn("w:" + key), None)
    property_name = "hanging" if value < 0 else "firstLine"
    indent.set(qn("w:" + property_name + "Chars"), str(round(abs(value) * 100)))
    size = _resolve_size_for_paragraph(paragraph)
    if size is not None:
        indent.set(qn("w:" + property_name), str(round(abs(value) * size * 20)))


def _change_paragraph(paragraph, field, value):
    if field in SCRIPT_FIELDS:
        _change_runs(paragraph, field, value)
    elif field == "alignment":
        paragraph.alignment = ALIGNMENTS[value]
    elif field == "first_line_indent":
        _change_indent(paragraph, value)
    elif field == "line_spacing":
        formatting = paragraph.paragraph_format
        spacing = float(value["value"])
        formatting.line_spacing = Pt(spacing) if value["mode"] != "multiple" else spacing
        if value["mode"] == "minimum":
            formatting.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
    else:
        setattr(paragraph.paragraph_format, field, Pt(value))


def _child(parent, tag, successors=()):
    child = parent.find(qn(tag))
    if child is None:
        child = OxmlElement(tag)
        following = {qn(name) for name in successors}
        target = next((element for element in parent if element.tag in following), None)
        if target is None:
            parent.append(child)
        else:
            target.addprevious(child)
    return child


def _line(borders, side, width):
    line = _child(borders, f"w:{side}")
    line.set(qn("w:val"), "single")
    line.set(qn("w:sz"), str(round(width * 8)))
    if line.get(qn("w:color")) is None:
        line.set(qn("w:color"), "auto")


def _change_table(table, field, value):
    if field == "outer_border_pt":
        borders = _child(table.tblPr, "w:tblBorders", ("w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook"))
        for side in ("top", "bottom"):
            _line(borders, side, value)
    elif field == "header_border_pt":
        first = table.find(qn("w:tr"))
        for cell in first.findall(qn("w:tc")) if first is not None else []:
            properties = cell.get_or_add_tcPr()
            borders = _child(properties, "w:tcBorders", ("w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:vAlign"))
            _line(borders, "bottom", value)
    elif field == "column_widths_cm":
        widths = [Cm(width).twips for width in value]
        grid = table.tblGrid.findall(qn("w:gridCol"))
        for column, width in zip(grid, widths):
            column.set(qn("w:w"), str(width))
        preferred = _child(table.tblPr, "w:tblW", ("w:jc", "w:tblBorders", "w:tblLayout", "w:tblLook"))
        preferred.set(qn("w:type"), "dxa")
        preferred.set(qn("w:w"), str(sum(widths)))
        kind = _child(table.tblPr, "w:tblLayout", ("w:tblCellMar", "w:tblLook"))
        kind.set(qn("w:type"), "fixed")
        for row in table.findall(qn("w:tr")):
            col = int(next(iter(row.xpath("./w:trPr/w:gridBefore/@w:val")), 0))
            for cell in row.findall(qn("w:tc")):
                span = cell.grid_span
                cell.get_or_add_tcPr().get_or_add_tcW().width = Pt(sum(widths[col:col + span]) / 20)
                col += span
    else:
        tag = "w:tblHeader" if field == "repeat_header" else "w:cantSplit"
        rows = table.findall(qn("w:tr"))
        if field == "repeat_header":
            rows = rows[:1]
        for row in rows:
            properties = row.get_or_add_trPr()
            element = _child(properties, tag, ("w:trHeight", "w:tblHeader") if field == "allow_row_split" else ())
            element.set(qn("w:val"), "1" if value == (field == "repeat_header") else "0")


def _picture_containers(paragraphs):
    for paragraph in paragraphs:
        for picture in paragraph._p.xpath(".//*[local-name()='blip' or local-name()='imagedata'][not(ancestor::w:txbxContent)]"):
            yield next((element for element in picture.iterancestors()
                        if element.tag in (qn("wp:inline"), qn("wp:anchor"))), None)


def _change_picture(picture, changes):
    width = changes.get("width_cm")
    height = changes.get("height_cm")
    if width is not None or height is not None:
        size = picture.find(qn("wp:extent"))
        original_width, original_height = (int(size.get(axis)) for axis in ("cx", "cy"))
        new_width = round(Cm(width)) if width is not None else round(Cm(height) * original_width / original_height)
        new_height = round(Cm(height)) if height is not None else round(Cm(width) * original_height / original_width)
        for element in (size, *picture.xpath(".//a:xfrm/a:ext")):
            element.set("cx", str(new_width))
            element.set("cy", str(new_height))
    if "wrap" in changes:
        mode = changes["wrap"]
        wrapping = OxmlElement("wp:" + WRAPS[mode])
        existing = next((el for el in picture if el.tag.split("}")[-1].startswith("wrap")), None)
        if existing is not None:
            existing.addprevious(wrapping)
            picture.remove(existing)
        else:
            picture.find(qn("wp:docPr")).addprevious(wrapping)
        if mode == "square":
            wrapping.set("wrapText", "bothSides")
        picture.set("behindDoc", "1" if mode == "behind_text" else "0")


def _audit_key(item):
    return _key(item) + (item["status"],)


def repair_requirements(source, destination, rules, baseline, selected):
    """Save a candidate only if all chosen edits pass and no new findings appear."""
    if not selected or not all(repairable(item) for item in selected):
        raise ValueError("请选择支持自动修订的明确校规差异。")
    document = Document(source)
    paragraphs = list(_paragraphs(document))
    tables = list(document.element.body.iter(qn("w:tbl")))
    changes = {}
    for item in selected:
        kind = "image" if item.get("image") else "table" if item.get("table") else "paragraph"
        key = kind, item[kind], item["field"]
        if key in changes and changes[key] != item["expected"]:
            raise ValueError("所选要求互相冲突，请改选其中一条。")
        changes[key] = item["expected"]
    # Character-based indentation uses the final font size for its point fallback.
    image_changes = {}
    for key, expected in sorted(changes.items(), key=lambda kv: kv[0][2] == "first_line_indent"):
        kind, index, field = key
        if kind == "paragraph":
            _change_paragraph(paragraphs[index - 1], field, expected)
        elif kind == "table":
            _change_table(tables[index - 1], field, expected)
        else:
            image_changes.setdefault(index, {})[field] = expected
    if image_changes:
        pictures = list(_picture_containers(paragraphs))
        for index, fields in image_changes.items():
            _change_picture(pictures[index - 1], fields)
    document.save(destination)
    report = check_requirements(destination, rules)
    previous = {_audit_key(item) for item in baseline}
    compensated = []
    for item in report["findings"]:
        index = item.get("paragraph")
        # When a first-run size changes, a point-based indent changes its character measure.
        if (item["field"] == "first_line_indent" and _audit_key(item) not in previous
                and ("paragraph", index, "font_size") in changes
                and ("paragraph", index, "first_line_indent") not in changes and repairable(item)):
            _change_indent(paragraphs[index - 1], item["expected"])
            compensated.append(index)
    if compensated:
        document.save(destination)
        report = check_requirements(destination, rules)
    remaining = {_audit_key(item) for item in report["findings"]}
    remaining_properties = {_key(item) for item in report["findings"]}
    if remaining - previous or any(_key(item) in remaining_properties for item in selected):
        raise ValueError("所选改动复检未全部通过，或引入了新问题，未生成修订稿。")
    report["dependent_indent_adjustments"] = sorted(set(compensated))
    return report
