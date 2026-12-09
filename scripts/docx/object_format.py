"""Read table and picture layout metadata from WordprocessingML."""

from docx.oxml.ns import qn
from docx.table import Table


def _border_set(nodes):
    borders = {}
    for node in nodes:
        for edge in node:
            name = edge.tag.rsplit("}", 1)[-1]
            borders.setdefault(name, {}).update({
                key.rsplit("}", 1)[-1]: value for key, value in edge.attrib.items()
            })
    return borders


def describe_table(node, parent):
    table = Table(node, parent)
    style = table.style
    style_name = style.name if style is not None else None
    styles = []
    seen = set()
    while style is not None and style.style_id not in seen:
        seen.add(style.style_id)
        styles.append(style.element)
        style = style.base_style
    inherited = [border for style in reversed(styles)
                 for border in style.xpath("./w:tblPr/w:tblBorders")]
    borders = _border_set(inherited + node.xpath("./w:tblPr/w:tblBorders"))
    cell_overrides = []
    row_exceptions = []
    for row_index, row in enumerate(node.xpath("./w:tr"), 1):
        row_borders = _border_set(row.xpath("./w:tblPrEx/w:tblBorders"))
        if row_borders:
            row_exceptions.append({"row": row_index, "borders": row_borders})
        for cell_index, cell in enumerate(row.xpath("./w:tc"), 1):
            overrides = _border_set(cell.xpath("./w:tcPr/w:tcBorders"))
            if overrides:
                cell_overrides.append({"row": row_index, "cell": cell_index, "borders": overrides})
    return {"style": style_name, "layout": {None: None, True: "autofit", False: "fixed"}[table.autofit]
            if node.xpath("./w:tblPr/w:tblLayout") else "autofit",
            "column_widths_cm": [round(column.width.cm, 3) if column.width is not None else None
                                 for column in table.columns],
            "repeat_header": bool(node.xpath("./w:tr[1]/w:trPr/w:tblHeader[not(@w:val='0' or @w:val='false' or @w:val='off')]")),
            "allow_row_split": [not bool(row.xpath("./w:trPr/w:cantSplit[not(@w:val='0' or @w:val='false' or @w:val='off')]"))
                                for row in node.xpath("./w:tr")],
            "borders": borders, "row_border_exceptions": row_exceptions,
            "cell_border_overrides": cell_overrides}


def describe_picture(picture):
    container = next((node for node in picture.iterancestors()
                      if node.tag in (qn("wp:inline"), qn("wp:anchor"))), None)
    result = {"placement": None, "wrap": None, "wrap_side": None, "width_cm": None, "height_cm": None}
    if container is None:
        return result
    extent = container.find(qn("wp:extent"))
    if extent is not None:
        for dimension, attribute in (("width_cm", "cx"), ("height_cm", "cy")):
            value = extent.get(attribute, "")
            if value.isdigit():
                result[dimension] = round(int(value) / 360000, 3)
    if container.tag == qn("wp:inline"):
        result.update(placement="inline", wrap="inline")
        return result
    result["placement"] = "floating"
    for tag, mode in (("wrapSquare", "square"), ("wrapTight", "tight"), ("wrapThrough", "through"),
                      ("wrapTopAndBottom", "top_and_bottom"), ("wrapNone", "none")):
        wrapping = container.find(qn(f"wp:{tag}"))
        if wrapping is not None:
            result["wrap"] = mode
            result["wrap_side"] = wrapping.get("wrapText")
            if mode == "none":
                result["wrap"] = "behind_text" if container.get("behindDoc") in ("1", "true") else "in_front_of_text"
            break
    return result
