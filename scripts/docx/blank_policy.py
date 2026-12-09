"""Classify measured image whitespace and explain reasonable edits."""

DEFAULT_NOTICE_RATIO = 0.15
DEFAULT_REVIEW_RATIO = 0.25


def _option(code, text):
    return {"code": code, "text": text}


def _suggestions(context, start):
    if context in ("section_start", "end_of_document"):
        return [_option("keep_boundary", "章节另起一页或文档末页可以自然留白。先核对模板是否要求保留这个分页。")]
    options = []
    if start.get("page_break_before") and context == "prose":
        options.append(_option("review_page_break", "检查下一段的段前分页是否必要。若为多余设置，可解除后重新分页。"))
    if context == "prose":
        options.append(_option("reflow_text", "优先让下一页与本图相关的现有正文回流到图后，保持阅读顺序和图题同页。"))
    if context == "table":
        options.append(_option("review_table_split", "检查下一页表格是否被整表或整行锁在同页，再按校规决定是否允许跨页。"))
    options.append(_option("expand_explanation", "如果图的解读还不完整，可在引出图的段落或图后补充已有证据支持的解释。"))
    if context in ("figure", "prose", "table"):
        options.append(_option("condense_text", "如果下一组内容只差少量空间，精简图前重复说明或合并过短段落，试排看整组能否回流。"))
    options.append(_option("optional_resize", "也可按比例试调图片大小。复查图题同页、图片清晰度和相邻页布局后再采用。"))
    return options


def describe_image_gap(band, page, next_start, review_threshold, school_limit=None):
    ratio = band["body_height_ratio"]
    at_bottom = abs(band["bottom_pt"] - page["body_bottom_pt"]) < 0.1
    start = (next_start or {}) if at_bottom else {}
    if not at_bottom:
        context = "within_page"
    elif next_start is None:
        context = "end_of_document"
    elif start.get("starts_new_section") or (start.get("page_break_before") and start.get("outline_level") is not None):
        context = "section_start"
    elif start.get("starts_in_table"):
        context = "table"
    elif start.get("inline_picture_count"):
        context = "figure"
    else:
        context = "prose"
    if school_limit is not None and ratio > school_limit:
        status = "noncompliant"
    elif context in ("section_start", "end_of_document"):
        status = "expected"
    else:
        status = "review" if ratio >= review_threshold else "notice"
    return {**band, "page": page["page"], "status": status, "context": context,
            "height_cm": round((band["bottom_pt"] - band["top_pt"]) * 2.54 / 72, 2),
            "suggestions": _suggestions(context, start)}


def summarize_image_gaps(pages, review_threshold, school_limit=None):
    advisories = []
    for page in pages:
        next_start = page.get("next_page_start")
        page["image_blank_advisories"] = [
            describe_image_gap(band, page, next_start, review_threshold, school_limit)
            for band in page["large_blank_bands"]
            if (band["body_height_ratio"] >= min(DEFAULT_NOTICE_RATIO, review_threshold)
                or school_limit is not None and band["body_height_ratio"] > school_limit)
        ]
        page["noncompliant"] = any(item["status"] == "noncompliant" for item in page["image_blank_advisories"])
        advisories.extend(page["image_blank_advisories"])
    review_pages = sorted({item["page"] for item in advisories if item["status"] == "review"})
    noncompliant = sorted({item["page"] for item in advisories if item["status"] == "noncompliant"})
    return {"review_pages": review_pages, "noncompliant_pages": noncompliant,
            "action_pages": sorted(set(review_pages) | set(noncompliant)), "image_blank_advisories": advisories}
