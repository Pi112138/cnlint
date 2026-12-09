"""Locate thesis sections and objects in Word's main document body."""

import re
import unicodedata
from dataclasses import asdict

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from format_profile import _outline_level, describe_line_spacing, describe_paragraph
from object_format import describe_picture, describe_table


SECTION_TITLES = {
    "摘要": "abstract", "中文摘要": "abstract",
    "abstract": "abstract_en", "英文摘要": "abstract_en",
    "目录": "toc", "contents": "toc", "tableofcontents": "toc",
    "正文": "body", "绪论": "body", "引言": "body", "introduction": "body",
    "参考文献": "references", "主要参考文献": "references", "参考资料": "references",
    "references": "references", "bibliography": "references",
    "致谢": "acknowledgments", "acknowledgments": "acknowledgments",
    "结论": "conclusion", "conclusion": "conclusion",
}
PRIMARY_SECTIONS = ("abstract", "toc", "body", "references")
CHAPTER = re.compile(r"^(?:第[一二三四五六七八九十百0-9]+章|chapter\s+\d+\b)", re.I)
CAPTION = re.compile(r"^(?P<label>图|表|figure|table)\s*\d+(?:\s*[.\-–]\s*\d+)*\s*(?:[:：.]\s*)?\S", re.I)
TOC_FIELD = re.compile(r"^\s*TOC(?:\s|$)", re.I)
CHINESE_NUMBER = r"[一二三四五六七八九十百]+"
NUMBERED_HEADING = re.compile(rf"^(?:{CHINESE_NUMBER}[、.]\s*|\d{{1,2}}[、.](?!\d)\s*|\d{{1,2}}\s+)")
SUBHEADING = re.compile(rf"^\((?:{CHINESE_NUMBER}|\d+)\)\s*")
MANUAL_TOC_ENTRY = re.compile(r"(?:\t|[.·…]{2,}\s*)(?:\d+|[ivxlcdm]+)\s*$", re.I)
DOTTED_HEADING = re.compile(r"^\d+(?:\.\d+){1,8}(?=\s|□|[^\d.])")


def section_kind(text):
    key = re.sub(r"[\s□]", "", text).casefold().rstrip(":")
    if re.fullmatch(r"(?:附录|appendix)[a-z0-9一二三四五六七八九十]*", key):
        return "appendix"
    return SECTION_TITLES.get(key)


def _is_toc_paragraph(paragraph):
    style = paragraph.find(qn("w:pPr"))
    style = style.find(qn("w:pStyle")) if style is not None else None
    return style is not None and bool(re.fullmatch(r"(?:TOC|目录)\s*\d+", style.get(qn("w:val"), ""), re.I))


def inspect_thesis(path, *, document=None):
    if document is None:
        document = Document(path)
    body = document.element.body
    sections, headings, tables, images, captions = [], [], [], [], []
    format_groups = {"before_sections": {}}
    current = None
    paragraph_number = 0
    for node in body.iter():
        if node.tag == qn("w:tbl"):
            tables.append({"index": len(tables) + 1, "after_paragraph": paragraph_number,
                           "section": current, **describe_table(node, document._body)})
            continue
        if node.tag != qn("w:p") or next(node.iterancestors(qn("w:txbxContent")), None) is not None:
            continue
        paragraph_number += 1
        in_table = next(node.iterancestors(qn("w:tbl")), None) is not None
        paragraph = Paragraph(node, document._body)
        content = paragraph.text.strip()
        normalized = unicodedata.normalize("NFKC", content)
        role = "table_cell" if in_table else "paragraph"
        if not in_table:
            heading = NUMBERED_HEADING.sub("", normalized)
            kind = section_kind(heading)
            instructions = node.xpath("./w:r/w:instrText/text() | ./w:fldSimple/@w:instr")
            toc_entry = (_is_toc_paragraph(node) or MANUAL_TOC_ENTRY.search(normalized)
                         or (current == "toc" and re.search(r"\tn\s*$", normalized, re.I))
                         or node.xpath("./w:hyperlink[starts-with(@w:anchor, '_Toc')]"))
            level = None
            if TOC_FIELD.match("".join(instructions)):
                kind = "toc"
            elif toc_entry:
                kind = None
            elif normalized:
                outline = _outline_level(paragraph)
                if outline is not None and 0 <= outline <= 8:
                    level = outline + 1
                elif len(normalized) <= 100 and not re.search(r"[。！？；]", normalized):
                    numbered = DOTTED_HEADING.match(normalized)
                    if numbered:
                        level = numbered[0].count(".") + 1
                    elif CHAPTER.match(normalized) or (NUMBERED_HEADING.match(normalized) and heading):
                        level = 1
                    elif SUBHEADING.match(normalized):
                        level = 2
                starts_body = current in ("abstract", "abstract_en", "toc") or (
                    current is None and (CHAPTER.match(normalized) or NUMBERED_HEADING.match(normalized))
                )
                if kind is None and level == 1 and starts_body:
                    kind = "body"
            if kind and kind != current:
                if sections:
                    sections[-1]["end_paragraph"] = paragraph_number - 1
                current = kind
                sections.append({"type": kind, "start_paragraph": paragraph_number, "title": content or "Word TOC"})
                format_groups[paragraph_number] = {}
                role = "section_title"
            elif toc_entry:
                role = "toc_entry"
            elif level is not None:
                role = f"heading_{level}"
            if level is not None:
                headings.append({"level": level, "paragraph": paragraph_number,
                                 "text": content, "section": current})
            caption = CAPTION.match(normalized)
            if caption and current != "toc" and not toc_entry:
                label = caption["label"].lower()
                role = "table_caption" if label in ("表", "table") else "figure_caption"
                captions.append({"type": "table" if label in ("表", "table") else "figure",
                                 "paragraph": paragraph_number, "text": content, "section": current})
        pictures = node.xpath(".//*[local-name()='blip' or local-name()='imagedata'][not(ancestor::w:txbxContent)]")
        if content:
            profile = asdict(describe_paragraph(paragraph, paragraph_number))
            for key in ("index", "text", "outline_level", "is_heading"):
                del profile[key]
            profile.update(describe_line_spacing(paragraph))
            group_key = sections[-1]["start_paragraph"] if sections else "before_sections"
            formats = format_groups[group_key]
            key = (role, *profile.values())
            group = formats.setdefault(key, {"role": role, **profile, "paragraphs": []})
            group["paragraphs"].append(paragraph_number)
        for picture in pictures:
            images.append({"index": len(images) + 1, "paragraph": paragraph_number,
                           "section": current, "in_table": in_table, **describe_picture(picture)})
    if sections:
        sections[-1]["end_paragraph"] = paragraph_number
    found = {section["type"] for section in sections}
    if "abstract_en" in found:
        found.add("abstract")
    for section in sections:
        section["paragraph_formats"] = _format_summary(format_groups[section["start_paragraph"]])
    return {"paragraphs": paragraph_number, "sections": sections, "headings": headings, "tables": tables,
            "images": images, "captions": captions,
            "before_sections_formats": _format_summary(format_groups["before_sections"]),
            "unrecognized_sections": [kind for kind in PRIMARY_SECTIONS if kind not in found]}


def _format_summary(groups):
    return [{**group, "count": len(group["paragraphs"])} for group in sorted(
        groups.values(), key=lambda group: -len(group["paragraphs"]))]
