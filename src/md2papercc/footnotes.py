"""Genuine Word OpenXML footnotes (`word/footnotes.xml`) injector for python-docx."""

from __future__ import annotations

from docx.document import Document as DocxDocument
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.text.paragraph import Paragraph
from lxml import etree

from md2papercc.config import PaperTemplate
from md2papercc.parser import FootnoteDef

FOOTNOTES_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
)

_BASE_FOOTNOTES_XML = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:footnotes {nsdecls("w")}>
  <w:footnote w:type="separator" w:id="-1">
    <w:p>
      <w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>
      <w:r><w:separator/></w:r>
    </w:p>
  </w:footnote>
  <w:footnote w:type="continuationSeparator" w:id="0">
    <w:p>
      <w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>
      <w:r><w:continuationSeparator/></w:r>
    </w:p>
  </w:footnote>
</w:footnotes>
""".encode()


def _build_rpr_element(
    *,
    cjk_font: str,
    latin_font: str,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    superscript: bool = False,
) -> OxmlElement:
    rpr = OxmlElement("w:rPr")
    rfonts = OxmlElement("w:rFonts")
    rfonts.set(qn("w:ascii"), latin_font)
    rfonts.set(qn("w:hAnsi"), latin_font)
    rfonts.set(qn("w:cs"), latin_font)
    rfonts.set(qn("w:eastAsia"), cjk_font)
    rpr.append(rfonts)

    if bold:
        rpr.append(OxmlElement("w:b"))
        rpr.append(OxmlElement("w:bCs"))
    if italic:
        rpr.append(OxmlElement("w:i"))
        rpr.append(OxmlElement("w:iCs"))

    half_pts = str(int(round(size_pt * 2)))
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), half_pts)
    sz_cs = OxmlElement("w:szCs")
    sz_cs.set(qn("w:val"), half_pts)
    rpr.append(sz)
    rpr.append(sz_cs)

    if superscript:
        va = OxmlElement("w:vertAlign")
        va.set(qn("w:val"), "superscript")
        rpr.append(va)

    return rpr


def append_footnote_reference(
    paragraph: Paragraph,
    footnote_id: int,
    template: PaperTemplate,
    *,
    size_pt: float | None = None,
) -> None:
    """Append a genuine superscript `<w:footnoteReference w:id='N'/>` run to a paragraph."""
    ref_size = size_pt if size_pt is not None else template.typography.body_size_pt
    r = OxmlElement("w:r")
    r.append(
        _build_rpr_element(
            cjk_font=template.fonts.cjk,
            latin_font=template.fonts.latin,
            size_pt=ref_size,
            superscript=True,
        )
    )
    fn_ref = OxmlElement("w:footnoteReference")
    fn_ref.set(qn("w:id"), str(footnote_id))
    r.append(fn_ref)
    paragraph._p.append(r)


def configure_section_footnote_properties(doc: DocxDocument, template: PaperTemplate) -> None:
    """Configure footnote numbering format (1,2,3 or ①②③) and page restart in `<w:sectPr>`."""
    num_fmt_val = (
        "decimalEnclosedCircle"
        if template.footnotes.number_format == "enclosed_circle"
        else "decimal"
    )
    restart_val = (
        "eachPage" if template.footnotes.restart == "each_page" else "continuous"
    )

    for section in doc.sections:
        sect_pr = section._sectPr
        for existing in sect_pr.findall(qn("w:footnotePr")):
            sect_pr.remove(existing)

        fn_pr = OxmlElement("w:footnotePr")
        num_fmt = OxmlElement("w:numFmt")
        num_fmt.set(qn("w:val"), num_fmt_val)
        fn_pr.append(num_fmt)

        num_restart = OxmlElement("w:numRestart")
        num_restart.set(qn("w:val"), restart_val)
        fn_pr.append(num_restart)

        pg_sz = sect_pr.find(qn("w:pgSz"))
        if pg_sz is not None:
            pg_sz.addprevious(fn_pr)
        else:
            sect_pr.insert(0, fn_pr)


def attach_footnotes_part(
    doc: DocxDocument,
    footnotes: list[FootnoteDef],
    template: PaperTemplate,
) -> None:
    """Build and attach `word/footnotes.xml` with all footnote definitions."""
    if not footnotes:
        return

    configure_section_footnote_properties(doc, template)

    root = parse_xml(_BASE_FOOTNOTES_XML)
    fn_size = template.footnotes.size_pt
    line_val = str(int(round(template.footnotes.line_spacing_multiple * 240)))
    forbid_italic = template.typography.forbid_italic

    for fn in footnotes:
        fn_el = OxmlElement("w:footnote")
        fn_el.set(qn("w:id"), str(fn.footnote_id))

        for p_idx, runs in enumerate(fn.paragraphs):
            p_el = OxmlElement("w:p")
            ppr = OxmlElement("w:pPr")
            spacing = OxmlElement("w:spacing")
            spacing.set(qn("w:before"), "0")
            spacing.set(qn("w:after"), "0")
            spacing.set(qn("w:line"), line_val)
            spacing.set(qn("w:lineRule"), "auto")
            ppr.append(spacing)

            jc = OxmlElement("w:jc")
            jc.set(qn("w:val"), "both")
            ppr.append(jc)
            p_el.append(ppr)

            if p_idx == 0:
                ref_r = OxmlElement("w:r")
                ref_r.append(
                    _build_rpr_element(
                        cjk_font=template.fonts.cjk,
                        latin_font=template.fonts.latin,
                        size_pt=fn_size,
                        superscript=True,
                    )
                )
                ref_r.append(OxmlElement("w:footnoteRef"))
                p_el.append(ref_r)

                sp_r = OxmlElement("w:r")
                sp_r.append(
                    _build_rpr_element(
                        cjk_font=template.fonts.cjk,
                        latin_font=template.fonts.latin,
                        size_pt=fn_size,
                    )
                )
                sp_t = OxmlElement("w:t")
                sp_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                sp_t.text = " "
                sp_r.append(sp_t)
                p_el.append(sp_r)

            for run in runs:
                if run.kind == "linebreak":
                    br_r = OxmlElement("w:r")
                    br_r.append(OxmlElement("w:br"))
                    p_el.append(br_r)
                    continue
                if run.kind == "footnote_ref":
                    continue

                latin = template.fonts.mono if run.kind == "code" else template.fonts.latin
                use_italic = False if forbid_italic else run.italic

                r_el = OxmlElement("w:r")
                r_el.append(
                    _build_rpr_element(
                        cjk_font=template.fonts.cjk,
                        latin_font=latin,
                        size_pt=fn_size,
                        bold=run.bold,
                        italic=use_italic,
                    )
                )
                t_el = OxmlElement("w:t")
                if run.text.startswith(" ") or run.text.endswith(" "):
                    t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                t_el.text = run.text
                r_el.append(t_el)
                p_el.append(r_el)

            fn_el.append(p_el)

        root.append(fn_el)

    xml_bytes = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone="yes"
    )

    existing_part = None
    for rel in doc.part.rels.values():
        if rel.reltype == RT.FOOTNOTES:
            existing_part = rel.target_part
            break

    if existing_part is not None:
        if hasattr(existing_part, "_element"):
            existing_part._element = root
        else:
            existing_part._blob = xml_bytes
    else:
        part = Part(
            PackURI("/word/footnotes.xml"),
            FOOTNOTES_CONTENT_TYPE,
            xml_bytes,
            doc.part.package,
        )
        doc.part.relate_to(part, RT.FOOTNOTES)
