"""Extract written requirements from Word text and verify them by thesis role."""

import re
from dataclasses import asdict

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from format_profile import (
    _outline_level, _resolve_bold, _resolve_eastasia_font, _resolve_latin_font,
    _resolve_size, _style_chain, describe_line_spacing, describe_paragraph,
)
from thesis_structure import inspect_thesis, section_kind

SCHEMA = "cnlint/requirements-v1"
SIZE = {"一": 26, "小一": 24, "二": 22, "小二": 18, "三": 16, "小三": 15,
        "四": 14, "小四": 12, "五": 10.5, "小五": 9}
FONTS = r"黑体|宋体|仿宋(?:_GB2312)?|楷体(?:_GB2312)?"
LATIN = r"Times\s+New\s+Roman|Arial|Calibri|Cambria"
ALIGNMENT = {"居中": "center", "正中": "center", "左对齐": "left",
             "右对齐": "right", "两端对齐": "justify"}
CHINESE_NUMBER = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5}
SECTION_HEADINGS = {"abstract", "abstract_en", "toc", "references", "acknowledgments", "appendix"}
LABELS = {
    "正文": "body", "摘要正文": "abstract_body", "中文摘要正文": "abstract_body",
    "英文摘要正文": "abstract_en_body", "参考文献正文": "references_body",
    "一级标题": "heading_1", "二级标题": "heading_2", "三级标题": "heading_3",
    "图题": "figure_caption", "表题": "table_caption", "表格": "table",
    "表内文字": "table_cell", "表格单元格": "table_cell", "表注": "table_note",
    "图片": "image", "插图": "image",
}
SCRIPT_FIELDS = {
    "font_name": (re.compile(r"[\u3400-\u9fff]"), _resolve_eastasia_font),
    "font_name_latin": (re.compile(r"[A-Za-z0-9]"), _resolve_latin_font),
    "font_size": (None, _resolve_size), "bold": (None, _resolve_bold),
}
FORMAT_CUE = re.compile(r"采用|须|应|字号|行距|间距|对齐|缩进|编号|黑体|宋体|磅|\bpt\b", re.I)


def _paragraphs(document):
    for node in document.element.body.iter(qn("w:p")):
        if next(node.iterancestors(qn("w:txbxContent")), None) is None:
            yield Paragraph(node, document._body)


def _notes(paragraph):
    for box in paragraph._p.xpath(".//w:txbxContent"):
        lines = ["".join(node.text or "" for node in line.iter(qn("w:t")))
                 for line in box.iter(qn("w:p"))]
        if any(line.strip() for line in lines):
            yield "textbox", "\n".join(line.strip() for line in lines if line.strip())
    if paragraph.text.strip():
        yield "paragraph", paragraph.text.strip()


def _role(text, kind, level):
    label = re.match(r"^([^：:\n]{1,16})[：:]", text)
    if label and label[1] in LABELS:
        return LABELS[label[1]]
    if kind == "abstract_en":
        if re.search(r"^内容(?:部分)?采用", text):
            return "abstract_en_body"
        if re.search(LATIN, text, re.I) and re.search(r"段前|段后", text):
            return "abstract_en_heading"
    if re.search(r"^内容部分采用", text) and "宋体" in text:
        return "abstract_body"
    if re.search(r"[“「\"]摘要[”」\"]两个字", text):
        return "abstract_heading"
    if re.search(r"[“「\"]目录[”」\"]两个字", text):
        return "toc_heading"
    if kind in SECTION_HEADINGS and re.search(r"段前|段后", text):
        return f"{kind}_heading"
    if re.search(r"^一级标题(?:序号|采用|使用|为|应)", text):
        return "heading_1"
    if level in (2, 3) and re.search(r"标题序号|数字和字母.*格式", text):
        return f"heading_{level}"
    if "汉字用" in text and "首行缩进" in text:
        return "body"
    if re.search(r"^图题|图序与图名置于", text):
        return "figure_caption"
    if re.search(r"^表题|表题在表格", text):
        return "table_caption"
    if re.search(r"^表注", text):
        return "table_note"
    return None


def _number(match):
    raw = match[1]
    return CHINESE_NUMBER[raw] if raw in CHINESE_NUMBER else float(raw)


def _fields(text):
    fields = {}
    font = re.search(FONTS, text)
    latin = re.search(LATIN, text, re.I)
    nominal = re.search(r"(小?[一二三四五])号", text)
    numeric = re.search(rf"(?:字号(?:为|采用|用)?|(?:{FONTS}|{LATIN})(?:字体|字)?)"
                        r"\s*(\d+(?:\.\d+)?)\s*(?:pt|磅)", text, re.I)
    if numeric is None:
        numeric = re.search(rf"(\d+(?:\.\d+)?)\s*(?:pt|磅)\s*(?:{FONTS}|{LATIN})", text, re.I)
    if font:
        fields["font_name"] = font[0]
    if latin:
        fields["font_name_latin"] = " ".join(latin[0].split())
    if nominal:
        fields["font_size"] = SIZE[nominal[1]]
    elif numeric:
        fields["font_size"] = float(numeric[1])
    if "加粗" in text:
        fields["bold"] = not bool(re.search(r"不加粗|无需加粗", text))
    align = re.search("|".join(ALIGNMENT), text)
    if align:
        fields["alignment"] = ALIGNMENT[align[0]]
    fixed = re.search(r"行(?:间)?距(?:为|用|采用)?\s*(?:固定值?)?\s*(\d+(?:\.\d+)?)\s*(?:pt|磅)", text, re.I)
    multiple = re.search(r"(\d+(?:\.\d+)?)\s*倍行距", text)
    if fixed:
        fields["line_spacing"] = {"mode": "exact", "value": float(fixed[1])}
    elif multiple or "单倍行距" in text or "单倍行间距" in text:
        fields["line_spacing"] = {"mode": "multiple", "value": float(multiple[1]) if multiple else 1}
    for pattern, names in (
        (r"段前后(?:空|为)?\s*(\d+(?:\.\d+)?)\s*(?:pt|磅)", ("space_before", "space_after")),
        (r"(?:段前|行前)(?:空|为)?\s*(\d+(?:\.\d+)?)\s*(?:pt|磅)", ("space_before",)),
        (r"(?:段后|行后)(?:空|为)?\s*(\d+(?:\.\d+)?)\s*(?:pt|磅)", ("space_after",)),
        (r"首行缩进\s*([一二两三四五]|\d+(?:\.\d+)?)\s*个?字符", ("first_line_indent",)),
    ):
        match = re.search(pattern, text, re.I)
        if match:
            fields.update(dict.fromkeys(names, _number(match)))
    if "顶格" in text:
        fields["first_line_indent"] = 0
    return fields


def _object_fields(role, text):
    fields = {}
    if role == "table":
        widths = re.search(r"列宽(?:分别)?(?:为|设为)\s*((?:\d+(?:\.\d+)?\s*(?:[、，,]\s*|(?=厘米|cm)))+)(?:厘米|cm)", text, re.I)
        if widths:
            fields["column_widths_cm"] = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", widths[1])]
        if re.search(r"跨页(?:时)?(?:须|应)?重复表头|跨页重复标题行", text):
            fields["repeat_header"] = True
        if re.search(r"禁止跨页断行|不允许跨页断行", text):
            fields["allow_row_split"] = False
    if role == "image":
        for name, attribute in (("宽", "width_cm"), ("高", "height_cm")):
            match = re.search(rf"(?:^|[：:，,。；;])\s*(?:图片)?{name}(?:度)?(?:为|设为)\s*(\d+(?:\.\d+)?)\s*(?:厘米|cm)", text, re.I)
            if match:
                fields[attribute] = float(match[1])
        for name, mode in (("四周型", "square"), ("上下型", "top_and_bottom"),
                           ("嵌入型", "inline"), ("衬于文字下方", "behind_text"),
                           ("浮于文字上方", "in_front_of_text")):
            if name in text:
                fields["wrap"] = mode
                break
    return fields


def extract_requirements(path):
    document = Document(path)
    rules, manual, seen = {}, [], set()
    level = None

    def add(role, text, source, *, fields=None, condition=None):
        fields = _fields(text) if fields is None else fields
        if fields:
            rules.setdefault(role, []).append({"fields": fields, "source": source,
                                                **({"condition": condition} if condition else {})})

    for index, paragraph in enumerate(_paragraphs(document), 1):
        text = paragraph.text.strip()
        kind = section_kind(text)
        outline = _outline_level(paragraph)
        if outline is not None and text:
            level = outline + 1
        for origin, note in _notes(paragraph):
            normalized = re.sub(r"\s+", "", note)
            # Word may store the same annotation in both Choice and Fallback.
            if normalized in seen:
                continue
            seen.add(normalized)
            source = {"paragraph": index, "kind": origin, "text": note}
            role = _role(note, kind, level)
            if "目录从一级标题开始" in note:
                first, _, other = note.partition("其他级节标题")
                add("toc_level_1", first, source)
                add("toc_other", other, source)
            elif "三线表" in note:
                weights = re.findall(r"(?:线粗|粗细)(?:为)?\s*(\d+(?:\.\d+)?)\s*(?:pt|磅)", note, re.I)
                if weights:
                    add("table", note, source, fields={"outer_border_pt": float(weights[0]),
                        **({"header_border_pt": float(weights[1])} if len(weights) > 1 else {})},
                        condition="三线表适用性需人工确认" if re.search(r"无法|必要|其他格式", note) else None)
                if "表单元格" in note:
                    add("table_cell", note.split("表单元格", 1)[1], source)
            elif role:
                fields = _object_fields(role, note) if role in ("table", "image") else None
                add(role, note, source, fields=fields,
                    condition="含数学表达式时行距可按需设置" if "数学表达式" in note else None)
            if (not role and FORMAT_CUE.search(note) and origin == "textbox") or re.search(
                r"分页|单独成页|图序|表序|按章编号|其他格式|目录从|标题序号|字之间|关键词|副标题|标点符号", note
            ):
                manual.append(source)
    return {"schema": SCHEMA, "template": path.name, "rules": rules, "manual_review": manual}


def _role_for(section, role, paragraph):
    text = paragraph.text
    kind = section["type"] if section else None
    if role == "section_title":
        if kind in SECTION_HEADINGS:
            return f"{kind}_heading"
        return "heading_1"
    if role == "toc_entry":
        nested = re.match(r"^[\s□]*\d+\.\d+", text)
        style = paragraph.style.style_id if paragraph.style is not None else ""
        return "toc_other" if nested or re.fullmatch(r"(?:TOC|目录)\s*[2-9]", style, re.I) else "toc_level_1"
    if role == "paragraph":
        if re.match(r"^(?:关键词|Key\s*words?)\s*[:：]", text, re.I):
            return "keywords"
        if re.match(r"^\*?\s*(?:表注|示例表注)", text):
            return "table_note"
        return f"{kind}_body" if kind and kind != "body" else kind
    return role


def _format_runs(paragraph, field):
    regex, resolve = SCRIPT_FIELDS[field]
    chain = _style_chain(paragraph)
    for run in paragraph.runs:
        if run.text.strip() and (regex is None or regex.search(run.text)):
            character_style = run.style
            styles = ([character_style] if character_style is not None
                      and character_style.style_id != "DefaultParagraphFont" else [])
            yield run, resolve(run, styles + chain)


def _format_values(paragraph, field, profile):
    if field in SCRIPT_FIELDS:
        return [(actual, run.text[:60]) for run, actual in _format_runs(paragraph, field)]
    if field == "line_spacing":
        spacing = describe_line_spacing(paragraph)
        mode = spacing["line_spacing_rule"]
        if mode in ("exactly", "at_least"):
            return [({"mode": "exact" if mode == "exactly" else "minimum",
                      "value": spacing["line_spacing_pt"]}, None)]
        return [({"mode": "multiple", "value": profile[field]}, None)] if mode else [(None, None)]
    actual = profile[field]
    if actual is None and field == "alignment":
        actual = "left"
    if actual is None and field in ("space_before", "space_after"):
        actual = 0
    if field == "first_line_indent":
        for element in (paragraph._p, *(style.element for style in _style_chain(paragraph))):
            for indent in element.xpath("./w:pPr/w:ind"):
                for key, sign, divisor in (("firstLineChars", 1, 100), ("hangingChars", -1, 100)):
                    value = indent.get(qn(f"w:{key}"))
                    if value is not None:
                        return [(sign * int(value) / divisor, None)]
                if indent.get(qn("w:hanging")) is not None:
                    return [("hanging", None)]
                if indent.get(qn("w:firstLine")) is not None:
                    return [(actual, None)]
        actual = 0
    return [(actual, None)]


def _equal(actual, expected):
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(_equal(a, b) for a, b in zip(actual, expected)))
    if isinstance(expected, dict):
        return isinstance(actual, dict) and actual.get("mode") == expected["mode"] and _equal(actual.get("value"), expected["value"])
    if isinstance(expected, bool):
        return actual is not None and bool(actual) == expected
    if isinstance(expected, (int, float)):
        return isinstance(actual, (int, float)) and abs(actual - expected) <= 0.05
    return isinstance(actual, str) and actual.casefold() == expected.casefold()


def _table_value(table, field):
    def size(edge):
        if edge.get("val") == "single" and str(edge.get("sz", "")).isdigit():
            return int(edge["sz"]) / 8
        return 0 if edge else None

    if field not in ("outer_border_pt", "header_border_pt"):
        return table.get(field)
    edges = table["borders"]
    if field == "outer_border_pt":
        return [size(edges.get(key, {})) for key in ("top", "bottom")]
    candidates = [size(cell["borders"]["bottom"]) for cell in table["cell_border_overrides"]
                  if cell["row"] == 1 and "bottom" in cell["borders"]]
    return candidates or [size(edges.get("insideH", {}))]


def check_requirements(path, requirements):
    if not isinstance(requirements, dict) or requirements.get("schema") != SCHEMA or not requirements.get("rules"):
        raise ValueError("没有可执行的校规规则")
    document = Document(path)
    structure = inspect_thesis(path, document=document)
    paragraphs = dict(enumerate(_paragraphs(document), 1))
    rules = requirements["rules"]
    findings, applied = [], {}
    for section in [None, *structure["sections"]]:
        groups = section["paragraph_formats"] if section else structure["before_sections_formats"]
        for group in groups:
            for index in group["paragraphs"]:
                paragraph = paragraphs[index]
                role = _role_for(section, group["role"], paragraph)
                if role not in rules:
                    continue
                profile = asdict(describe_paragraph(paragraph, index))
                applied[role] = applied.get(role, 0) + 1
                for rule in rules[role]:
                    for field, expected in rule["fields"].items():
                        if field == "line_spacing" and rule.get("condition") and paragraph._p.xpath(".//m:oMath"):
                            continue
                        mismatches = [(actual, text) for actual, text in _format_values(paragraph, field, profile)
                                      if not _equal(actual, expected)]
                        if mismatches:
                            actual, text = next((pair for pair in mismatches if pair[0] is not None), mismatches[0])
                            findings.append({"paragraph": index, "role": role, "field": field,
                                             "expected": expected, "actual": actual,
                                             "text": text or paragraph.text[:60], "source": rule["source"],
                                             "status": "review" if actual is None else "mismatch"})
    for table in structure["tables"]:
        for rule in rules.get("table", []):
            applied["table"] = applied.get("table", 0) + 1
            for field, expected in rule["fields"].items():
                values = _table_value(table, field)
                is_border = field in ("outer_border_pt", "header_border_pt")
                per_edge = is_border or field == "allow_row_split"
                matches = all(_equal(value, expected) for value in values) if per_edge else _equal(values, expected)
                unknown = None in values if is_border else values is None
                if not matches:
                    findings.append({"table": table["index"], "role": "table", "field": field,
                                     "expected": expected, "actual": values, "source": rule["source"],
                                     "status": "review" if rule.get("condition") or unknown else "mismatch"})
    for picture in structure["images"]:
        if picture["section"] is None:
            continue
        for rule in rules.get("image", []):
            applied["image"] = applied.get("image", 0) + 1
            for field, expected in rule["fields"].items():
                actual = picture.get(field)
                if not _equal(actual, expected):
                    findings.append({"image": picture["index"], "paragraph": picture["paragraph"],
                                     "placement": picture["placement"],
                                     "role": "image", "field": field, "expected": expected, "actual": actual,
                                     "source": rule["source"],
                                     "status": "review" if rule.get("condition") or actual is None else "mismatch"})
    return {"document": path.name, "template": requirements["template"], "checked_items": applied,
            "objects": {"tables": len(structure["tables"]), "images": len(structure["images"])},
            "findings": findings, "unmatched_rule_roles": sorted(rules.keys() - applied.keys()),
            "manual_review": requirements.get("manual_review", [])}
