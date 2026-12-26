"""Precision OpenXML DOCX builder with CJK/Latin font separation and academic three-line tables."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from md2papercc.config import PaperTemplate, load_template
from md2papercc.footnotes import append_footnote_reference, attach_footnotes_part
from md2papercc.parser import (
    BlockquoteBlock,
    CodeBlock,
    HeadingBlock,
    HorizontalRuleBlock,
    InlineRun,
    ListBlock,
    PaperMetadata,
    ParagraphBlock,
    ParsedPaper,
    TableBlock,
    parse_markdown,
)


def apply_run_typography(
    run: Run,
    *,
    cjk_font: str,
    latin_font: str,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    color_rgb: tuple[int, int, int] | None = None,
) -> None:
    """Apply strict CJK (`w:eastAsia`) and Latin (`w:ascii`/`w:hAnsi`/`w:cs`) font separation."""
    run.font.name = latin_font
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color_rgb is not None:
        run.font.color.rgb = RGBColor(*color_rgb)

    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), latin_font)
    rfonts.set(qn("w:hAnsi"), latin_font)
    rfonts.set(qn("w:cs"), latin_font)
    rfonts.set(qn("w:eastAsia"), cjk_font)

    if not italic:
        for tag in ("w:i", "w:iCs"):
            el = rpr.find(qn(tag))
            if el is not None:
                rpr.remove(el)


def _apply_paragraph_indent_and_spacing(
    paragraph: Paragraph,
    *,
    first_line_chars: float,
    left_indent_pt: float = 0.0,
    font_size_pt: float,
    line_spacing_mode: str,
    line_spacing_value: float,
    space_before_pt: float,
    space_after_pt: float,
    align: WD_ALIGN_PARAGRAPH,
) -> None:
    pf = paragraph.paragraph_format
    pf.alignment = align
    pf.space_before = Pt(space_before_pt)
    pf.space_after = Pt(space_after_pt)

    if left_indent_pt > 0:
        pf.left_indent = Pt(left_indent_pt)

    if line_spacing_mode == "exact":
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(line_spacing_value)
    else:
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        pf.line_spacing = line_spacing_value

    ppr = paragraph._p.get_or_add_pPr()
    ind = ppr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        ppr.append(ind)

    if first_line_chars > 0:
        ind.set(qn("w:firstLineChars"), str(int(round(first_line_chars * 100))))
        ind.set(qn("w:firstLine"), str(int(round(first_line_chars * font_size_pt * 20))))
    else:
        ind.set(qn("w:firstLineChars"), "0")
        ind.set(qn("w:firstLine"), "0")


def _render_inline_runs(
    paragraph: Paragraph,
    runs: list[InlineRun],
    template: PaperTemplate,
    *,
    cjk_font: str,
    size_pt: float,
    base_bold: bool = False,
    color_rgb: tuple[int, int, int] | None = None,
) -> None:
    forbid_italic = template.typography.forbid_italic
    for item in runs:
        if item.kind == "linebreak":
            paragraph.add_run().add_break()
            continue
        if item.kind == "footnote_ref" and item.footnote_id is not None:
            append_footnote_reference(
                paragraph, item.footnote_id, template, size_pt=size_pt
            )
            continue

        latin = template.fonts.mono if item.kind == "code" else template.fonts.latin
        use_italic = False if forbid_italic else item.italic
        use_bold = base_bold or item.bold

        r = paragraph.add_run(item.text)
        apply_run_typography(
            r,
            cjk_font=cjk_font,
            latin_font=latin,
            size_pt=size_pt,
            bold=use_bold,
            italic=use_italic,
            color_rgb=color_rgb,
        )


def _apply_hanging_indent_and_spacing(
    paragraph: Paragraph,
    *,
    hanging_chars: float,
    font_size_pt: float,
    line_spacing_multiple: float,
    space_after_pt: float,
) -> None:
    pf = paragraph.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.space_before = Pt(0.0)
    pf.space_after = Pt(space_after_pt)
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = line_spacing_multiple

    ppr = paragraph._p.get_or_add_pPr()
    ind = ppr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        ppr.append(ind)

    if hanging_chars > 0:
        chars_val = str(int(round(hanging_chars * 100)))
        twips_val = str(int(round(hanging_chars * font_size_pt * 20)))
        ind.set(qn("w:leftChars"), chars_val)
        ind.set(qn("w:hangingChars"), chars_val)
        ind.set(qn("w:left"), twips_val)
        ind.set(qn("w:hanging"), twips_val)


def _is_references_heading(runs: list[InlineRun]) -> bool:
    plain = "".join(r.text for r in runs if r.kind in ("text", "code")).strip()
    normalized = plain.lstrip("一二三四五六七八九十0123456789.、（）() ").lower()
    return normalized in {"参考文献", "主要参考文献", "references", "bibliography"}


def _configure_page_and_footer(
    doc: DocxDocument,
    template: PaperTemplate,
    *,
    header_override: str | None = None,
) -> None:
    normal_style = doc.styles["Normal"]
    normal_style.font.name = template.fonts.latin
    normal_style.font.size = Pt(template.typography.body_size_pt)
    rpr = normal_style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), template.fonts.latin)
    rfonts.set(qn("w:hAnsi"), template.fonts.latin)
    rfonts.set(qn("w:cs"), template.fonts.latin)
    rfonts.set(qn("w:eastAsia"), template.fonts.cjk)

    for section in doc.sections:
        section.page_width = Cm(template.page.width_cm)
        section.page_height = Cm(template.page.height_cm)
        section.top_margin = Cm(template.page.margin_top_cm)
        section.bottom_margin = Cm(template.page.margin_bottom_cm)
        section.left_margin = Cm(template.page.margin_left_cm)
        section.right_margin = Cm(template.page.margin_right_cm)

        running_header = header_override if header_override is not None else template.page.header_text
        if running_header:
            header = section.header
            header_p = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
            header_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            header_p.paragraph_format.space_before = Pt(0.0)
            header_p.paragraph_format.space_after = Pt(2.0)
            h_run = header_p.add_run(running_header)
            apply_run_typography(
                h_run,
                cjk_font=template.fonts.cjk,
                latin_font=template.fonts.latin,
                size_pt=template.page.header_size_pt,
            )
            if template.page.header_border:
                ppr = header_p._p.get_or_add_pPr()
                pbdr = OxmlElement("w:pBdr")
                bot = OxmlElement("w:bottom")
                bot.set(qn("w:val"), "single")
                bot.set(qn("w:sz"), "6")
                bot.set(qn("w:space"), "2")
                bot.set(qn("w:color"), "333333")
                pbdr.append(bot)
                ppr.append(pbdr)

        if template.page.show_page_numbers:
            footer = section.footer
            footer_p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
            footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER

            fld_begin = OxmlElement("w:fldChar")
            fld_begin.set(qn("w:fldCharType"), "begin")
            instr = OxmlElement("w:instrText")
            instr.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            instr.text = " PAGE "
            fld_end = OxmlElement("w:fldChar")
            fld_end.set(qn("w:fldCharType"), "end")

            run = footer_p.add_run()
            apply_run_typography(
                run,
                cjk_font=template.fonts.cjk,
                latin_font=template.fonts.latin,
                size_pt=9.0,
            )
            run._r.append(fld_begin)
            run._r.append(instr)
            run._r.append(fld_end)


def _render_metadata_header(
    doc: DocxDocument, meta: PaperMetadata, template: PaperTemplate
) -> None:
    tb = template.title_block
    title_font = tb.title_cjk_font or template.fonts.heading_cjk or template.fonts.cjk

    if meta.title:
        p = doc.add_paragraph()
        _apply_paragraph_indent_and_spacing(
            p,
            first_line_chars=0.0,
            font_size_pt=tb.title_size_pt,
            line_spacing_mode="multiple",
            line_spacing_value=1.25,
            space_before_pt=6.0,
            space_after_pt=4.0 if meta.subtitle else 10.0,
            align=WD_ALIGN_PARAGRAPH.CENTER,
        )
        r = p.add_run(meta.title)
        apply_run_typography(
            r,
            cjk_font=title_font,
            latin_font=template.fonts.latin,
            size_pt=tb.title_size_pt,
            bold=tb.title_bold,
        )

    if meta.subtitle:
        p = doc.add_paragraph()
        _apply_paragraph_indent_and_spacing(
            p,
            first_line_chars=0.0,
            font_size_pt=tb.subtitle_size_pt,
            line_spacing_mode="multiple",
            line_spacing_value=1.25,
            space_before_pt=0.0,
            space_after_pt=10.0,
            align=WD_ALIGN_PARAGRAPH.CENTER,
        )
        text = meta.subtitle if meta.subtitle.startswith("——") else f"——{meta.subtitle}"
        r = p.add_run(text)
        apply_run_typography(
            r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.subtitle_size_pt,
            bold=False,
        )

    meta_parts = [x for x in (meta.author, meta.affiliation, meta.date) if x]
    if meta_parts:
        p = doc.add_paragraph()
        _apply_paragraph_indent_and_spacing(
            p,
            first_line_chars=0.0,
            font_size_pt=tb.meta_size_pt,
            line_spacing_mode="multiple",
            line_spacing_value=1.35,
            space_before_pt=0.0,
            space_after_pt=12.0,
            align=WD_ALIGN_PARAGRAPH.CENTER,
        )
        r = p.add_run("  ".join(meta_parts))
        apply_run_typography(
            r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.meta_size_pt,
        )

    if meta.abstract:
        p = doc.add_paragraph()
        _apply_paragraph_indent_and_spacing(
            p,
            first_line_chars=2.0,
            font_size_pt=tb.abstract_size_pt,
            line_spacing_mode="multiple",
            line_spacing_value=1.35,
            space_before_pt=4.0,
            space_after_pt=4.0,
            align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        )
        label_r = p.add_run("摘  要：")
        apply_run_typography(
            label_r,
            cjk_font=title_font,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
            bold=True,
        )
        body_r = p.add_run(meta.abstract)
        apply_run_typography(
            body_r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
        )

    if meta.keywords:
        p = doc.add_paragraph()
        _apply_paragraph_indent_and_spacing(
            p,
            first_line_chars=2.0,
            font_size_pt=tb.abstract_size_pt,
            line_spacing_mode="multiple",
            line_spacing_value=1.35,
            space_before_pt=0.0,
            space_after_pt=12.0,
            align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        )
        label_r = p.add_run("关键词：")
        apply_run_typography(
            label_r,
            cjk_font=title_font,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
            bold=True,
        )
        kw_r = p.add_run("；".join(meta.keywords))
        apply_run_typography(
            kw_r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
        )

    if meta.abstract_en:
        p = doc.add_paragraph()
        _apply_paragraph_indent_and_spacing(
            p,
            first_line_chars=0.0,
            font_size_pt=tb.abstract_size_pt,
            line_spacing_mode="multiple",
            line_spacing_value=1.35,
            space_before_pt=4.0,
            space_after_pt=4.0,
            align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        )
        label_r = p.add_run("Abstract: ")
        apply_run_typography(
            label_r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
            bold=True,
        )
        body_r = p.add_run(meta.abstract_en)
        apply_run_typography(
            body_r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
        )

    if meta.keywords_en:
        p = doc.add_paragraph()
        _apply_paragraph_indent_and_spacing(
            p,
            first_line_chars=0.0,
            font_size_pt=tb.abstract_size_pt,
            line_spacing_mode="multiple",
            line_spacing_value=1.35,
            space_before_pt=0.0,
            space_after_pt=12.0,
            align=WD_ALIGN_PARAGRAPH.JUSTIFY,
        )
        label_r = p.add_run("Keywords: ")
        apply_run_typography(
            label_r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
            bold=True,
        )
        kw_r = p.add_run("; ".join(meta.keywords_en))
        apply_run_typography(
            kw_r,
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=tb.abstract_size_pt,
        )


def _set_cell_borders(
    cell: _Cell,
    *,
    top_pt: float | None = None,
    bottom_pt: float | None = None,
) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    existing = tc_pr.find(qn("w:tcBorders"))
    if existing is not None:
        tc_pr.remove(existing)

    borders = OxmlElement("w:tcBorders")
    for side in ("left", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        borders.append(el)

    top_el = OxmlElement("w:top")
    if top_pt is not None:
        top_el.set(qn("w:val"), "single")
        top_el.set(qn("w:sz"), str(max(2, int(round(top_pt * 8)))))
        top_el.set(qn("w:space"), "0")
        top_el.set(qn("w:color"), "000000")
    else:
        top_el.set(qn("w:val"), "none")
    borders.append(top_el)

    bot_el = OxmlElement("w:bottom")
    if bottom_pt is not None:
        bot_el.set(qn("w:val"), "single")
        bot_el.set(qn("w:sz"), str(max(2, int(round(bottom_pt * 8)))))
        bot_el.set(qn("w:space"), "0")
        bot_el.set(qn("w:color"), "000000")
    else:
        bot_el.set(qn("w:val"), "none")
    borders.append(bot_el)

    tc_pr.append(borders)


def _clear_table_global_borders(table: Table) -> None:
    tbl_pr = table._tbl.tblPr
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        borders.append(el)
    tbl_pr.append(borders)


def _render_table(doc: DocxDocument, block: TableBlock, template: PaperTemplate) -> None:
    col_count = max(
        len(block.headers),
        max((len(r) for r in block.rows), default=0),
    )
    if col_count == 0:
        return

    all_rows = ([block.headers] if block.headers else []) + block.rows
    if not all_rows:
        return

    table = doc.add_table(rows=len(all_rows), cols=col_count)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True

    if template.tables.three_line:
        _clear_table_global_borders(table)

    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
    }

    last_row_idx = len(all_rows) - 1
    has_header = bool(block.headers)

    for r_idx, row_cells in enumerate(all_rows):
        is_header = has_header and r_idx == 0
        is_last = r_idx == last_row_idx

        for c_idx in range(col_count):
            cell = table.cell(r_idx, c_idx)
            runs = row_cells[c_idx] if c_idx < len(row_cells) else []
            col_align_key = block.aligns[c_idx] if c_idx < len(block.aligns) else "left"
            p_align = (
                WD_ALIGN_PARAGRAPH.CENTER
                if is_header and col_align_key == "left"
                else align_map.get(col_align_key, WD_ALIGN_PARAGRAPH.LEFT)
            )

            p = cell.paragraphs[0]
            _apply_paragraph_indent_and_spacing(
                p,
                first_line_chars=0.0,
                font_size_pt=template.tables.font_size_pt,
                line_spacing_mode="multiple",
                line_spacing_value=1.2,
                space_before_pt=2.0,
                space_after_pt=2.0,
                align=p_align,
            )
            _render_inline_runs(
                p,
                runs,
                template,
                cjk_font=template.fonts.cjk,
                size_pt=template.tables.font_size_pt,
                base_bold=is_header,
            )

            if template.tables.three_line:
                top_b = template.tables.top_border_pt if r_idx == 0 else None
                if is_header and is_last:
                    bot_b: float | None = template.tables.bottom_border_pt
                elif is_header:
                    bot_b = template.tables.header_border_pt
                elif is_last:
                    bot_b = template.tables.bottom_border_pt
                else:
                    bot_b = None
                _set_cell_borders(cell, top_pt=top_b, bottom_pt=bot_b)


def _apply_paragraph_shading(paragraph: Paragraph, fill_hex: str) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill_hex)
    ppr.append(shd)


def build_docx_document(paper: ParsedPaper, template: PaperTemplate) -> DocxDocument:
    """Build an in-memory `docx.Document` from a `ParsedPaper` AST and `PaperTemplate`."""
    doc = Document()
    _configure_page_and_footer(doc, template, header_override=paper.metadata.header)
    _render_metadata_header(doc, paper.metadata, template)

    typo = template.typography
    ref_cfg = template.references
    body_align = WD_ALIGN_PARAGRAPH.JUSTIFY if typo.justify else WD_ALIGN_PARAGRAPH.LEFT
    in_references_section = False

    for block in paper.blocks:
        if isinstance(block, HeadingBlock):
            if _is_references_heading(block.runs):
                in_references_section = True
            elif block.level == 1:
                in_references_section = False
            hcfg = template.heading_for(block.level)
            h_font = hcfg.cjk_font or template.fonts.heading_cjk or template.fonts.cjk
            h_align = (
                WD_ALIGN_PARAGRAPH.CENTER
                if hcfg.align == "center"
                else WD_ALIGN_PARAGRAPH.LEFT
            )
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            _apply_paragraph_indent_and_spacing(
                p,
                first_line_chars=hcfg.indent_chars,
                font_size_pt=hcfg.size_pt,
                line_spacing_mode=typo.line_spacing_mode,
                line_spacing_value=typo.line_spacing_value,
                space_before_pt=hcfg.space_before_pt,
                space_after_pt=hcfg.space_after_pt,
                align=h_align,
            )
            _render_inline_runs(
                p,
                block.runs,
                template,
                cjk_font=h_font,
                size_pt=hcfg.size_pt,
                base_bold=hcfg.bold,
            )

        elif isinstance(block, ParagraphBlock):
            p = doc.add_paragraph()
            if in_references_section:
                _apply_hanging_indent_and_spacing(
                    p,
                    hanging_chars=ref_cfg.hanging_indent_chars,
                    font_size_pt=ref_cfg.size_pt,
                    line_spacing_multiple=ref_cfg.line_spacing_multiple,
                    space_after_pt=ref_cfg.space_after_pt,
                )
                _render_inline_runs(
                    p,
                    block.runs,
                    template,
                    cjk_font=template.fonts.cjk,
                    size_pt=ref_cfg.size_pt,
                )
            else:
                _apply_paragraph_indent_and_spacing(
                    p,
                    first_line_chars=typo.first_line_indent_chars,
                    font_size_pt=typo.body_size_pt,
                    line_spacing_mode=typo.line_spacing_mode,
                    line_spacing_value=typo.line_spacing_value,
                    space_before_pt=typo.space_before_pt,
                    space_after_pt=typo.space_after_pt,
                    align=body_align,
                )
                _render_inline_runs(
                    p,
                    block.runs,
                    template,
                    cjk_font=template.fonts.cjk,
                    size_pt=typo.body_size_pt,
                )

        elif isinstance(block, BlockquoteBlock):
            quote_size = max(9.0, typo.body_size_pt - 1.5)
            for runs in block.paragraphs:
                p = doc.add_paragraph()
                _apply_paragraph_indent_and_spacing(
                    p,
                    first_line_chars=0.0,
                    left_indent_pt=typo.body_size_pt * 2.0,
                    font_size_pt=quote_size,
                    line_spacing_mode="multiple",
                    line_spacing_value=1.35,
                    space_before_pt=2.0,
                    space_after_pt=2.0,
                    align=body_align,
                )
                p.paragraph_format.right_indent = Pt(typo.body_size_pt * 1.0)
                _render_inline_runs(
                    p,
                    runs,
                    template,
                    cjk_font=template.fonts.cjk,
                    size_pt=quote_size,
                    color_rgb=(60, 60, 60),
                )

        elif isinstance(block, ListBlock):
            for idx, item_runs in enumerate(block.items):
                p = doc.add_paragraph()
                if in_references_section:
                    _apply_hanging_indent_and_spacing(
                        p,
                        hanging_chars=ref_cfg.hanging_indent_chars,
                        font_size_pt=ref_cfg.size_pt,
                        line_spacing_multiple=ref_cfg.line_spacing_multiple,
                        space_after_pt=ref_cfg.space_after_pt,
                    )
                    if block.ordered:
                        prefix_r = p.add_run(f"[{block.start + idx}] ")
                        apply_run_typography(
                            prefix_r,
                            cjk_font=template.fonts.cjk,
                            latin_font=template.fonts.latin,
                            size_pt=ref_cfg.size_pt,
                        )
                    _render_inline_runs(
                        p,
                        item_runs,
                        template,
                        cjk_font=template.fonts.cjk,
                        size_pt=ref_cfg.size_pt,
                    )
                else:
                    _apply_paragraph_indent_and_spacing(
                        p,
                        first_line_chars=0.0,
                        left_indent_pt=typo.body_size_pt * 2.0,
                        font_size_pt=typo.body_size_pt,
                        line_spacing_mode=typo.line_spacing_mode,
                        line_spacing_value=typo.line_spacing_value,
                        space_before_pt=typo.space_before_pt,
                        space_after_pt=typo.space_after_pt,
                        align=body_align,
                    )
                    prefix = f"{block.start + idx}. " if block.ordered else "• "
                    prefix_r = p.add_run(prefix)
                    apply_run_typography(
                        prefix_r,
                        cjk_font=template.fonts.cjk,
                        latin_font=template.fonts.latin,
                        size_pt=typo.body_size_pt,
                    )
                    _render_inline_runs(
                        p,
                        item_runs,
                        template,
                        cjk_font=template.fonts.cjk,
                        size_pt=typo.body_size_pt,
                    )

        elif isinstance(block, CodeBlock):
            code_size = max(8.5, typo.body_size_pt - 2.0)
            p = doc.add_paragraph()
            _apply_paragraph_indent_and_spacing(
                p,
                first_line_chars=0.0,
                left_indent_pt=12.0,
                font_size_pt=code_size,
                line_spacing_mode="multiple",
                line_spacing_value=1.15,
                space_before_pt=4.0,
                space_after_pt=4.0,
                align=WD_ALIGN_PARAGRAPH.LEFT,
            )
            _apply_paragraph_shading(p, "F5F6F8")
            r = p.add_run(block.code)
            apply_run_typography(
                r,
                cjk_font=template.fonts.cjk,
                latin_font=template.fonts.mono,
                size_pt=code_size,
            )

        elif isinstance(block, TableBlock):
            _render_table(doc, block, template)

        elif isinstance(block, HorizontalRuleBlock):
            p = doc.add_paragraph()
            _apply_paragraph_indent_and_spacing(
                p,
                first_line_chars=0.0,
                font_size_pt=6.0,
                line_spacing_mode="multiple",
                line_spacing_value=1.0,
                space_before_pt=6.0,
                space_after_pt=6.0,
                align=WD_ALIGN_PARAGRAPH.CENTER,
            )

    attach_footnotes_part(doc, paper.footnotes, template)
    return doc


def convert_markdown_to_docx_bytes(
    md_text: str,
    template: PaperTemplate | str = "cn-general",
) -> bytes:
    """Convert Markdown text into `.docx` binary bytes."""
    tmpl = load_template(template) if isinstance(template, str) else template
    paper = parse_markdown(
        md_text,
        strip_cjk_punct_space=tmpl.typography.strip_cjk_punct_space,
        single_line_table_cells=tmpl.tables.single_line_cells,
    )
    doc = build_docx_document(paper, tmpl)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def convert_markdown_file(
    input_path: str | Path,
    output_path: str | Path | None = None,
    template: PaperTemplate | str = "cn-general",
) -> Path:
    """Convert a Markdown file on disk into a formatted `.docx` file."""
    src = Path(input_path)
    dst = Path(output_path) if output_path is not None else src.with_suffix(".docx")
    dst.parent.mkdir(parents=True, exist_ok=True)
    md_text = src.read_text(encoding="utf-8")
    docx_bytes = convert_markdown_to_docx_bytes(md_text, template=template)
    dst.write_bytes(docx_bytes)
    return dst
