"""OpenXML structural verification tests for generated `.docx` documents."""

from __future__ import annotations

import zipfile
from io import BytesIO

from lxml import etree

from md2papercc.docx_builder import convert_markdown_to_docx_bytes

W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def test_docx_openxml_fonts_no_italic_footnotes_and_three_line_table() -> None:
    md = """---
title: 格式条款审查研究
abstract: 本文讨论格式条款的规范构造。
keywords:
  - 格式条款
  - 民法典
---

# 一、核心命题

正文包含中文与 English mixed text，以及原本带 *斜体* 和 _强调_ 的语句[^1]。

| 维度 | 标准 |
| :--- | :---: |
| 形式审查 | 显著提示 |
| 实质审查 | 可理解性 |

[^1]: 李永军主编：《中国民法学·总则卷》，中国民主法制出版社2022年版， *第39页*。
"""
    docx_bytes = convert_markdown_to_docx_bytes(md, template="cn-law")

    with zipfile.ZipFile(BytesIO(docx_bytes)) as zf:
        names = set(zf.namelist())
        assert "word/document.xml" in names
        assert "word/footnotes.xml" in names

        doc_xml = etree.fromstring(zf.read("word/document.xml"))
        fn_xml = etree.fromstring(zf.read("word/footnotes.xml"))
        rels_xml = zf.read("word/_rels/document.xml.rels").decode("utf-8")
        ct_xml = zf.read("[Content_Types].xml").decode("utf-8")

    # 1. Genuine footnotes relationship and content type
    assert "relationships/footnotes" in rels_xml
    assert "wordprocessingml.footnotes+xml" in ct_xml

    # 2. Footnote reference in document & definition in footnotes.xml
    fn_refs = doc_xml.xpath("//w:footnoteReference[@w:id='1']", namespaces=W_NS)
    assert len(fn_refs) == 1
    fn_defs = fn_xml.xpath("//w:footnote[@w:id='1']", namespaces=W_NS)
    assert len(fn_defs) == 1
    fn_text = "".join(fn_defs[0].xpath(".//w:t/text()", namespaces=W_NS))
    assert "中国民法学·总则卷" in fn_text

    # 3. Enclosed circle numbering & per-page restart on cn-law
    num_fmt = doc_xml.xpath("//w:sectPr/w:footnotePr/w:numFmt/@w:val", namespaces=W_NS)
    num_restart = doc_xml.xpath("//w:sectPr/w:footnotePr/w:numRestart/@w:val", namespaces=W_NS)
    assert num_fmt == ["decimalEnclosedCircle"]
    assert num_restart == ["eachPage"]

    # 4. Strict CJK / Latin font separation
    east_asia_fonts = set(doc_xml.xpath("//w:rPr/w:rFonts/@w:eastAsia", namespaces=W_NS))
    ascii_fonts = set(doc_xml.xpath("//w:rPr/w:rFonts/@w:ascii", namespaces=W_NS))
    assert "等线" in east_asia_fonts
    assert "Times New Roman" in ascii_fonts

    # 5. Zero italic elements anywhere in document.xml or footnotes.xml
    assert doc_xml.xpath("//w:rPr/w:i", namespaces=W_NS) == []
    assert fn_xml.xpath("//w:rPr/w:i", namespaces=W_NS) == []

    # 6. Exact 2-character first-line indent on body paragraph
    first_line_chars = doc_xml.xpath("//w:pPr/w:ind/@w:firstLineChars", namespaces=W_NS)
    assert "200" in first_line_chars

    # 7. Academic three-line table borders (top & bottom present, vertical borders none)
    vertical_left = set(doc_xml.xpath("//w:tcBorders/w:left/@w:val", namespaces=W_NS))
    top_borders = set(doc_xml.xpath("//w:tcBorders/w:top/@w:val", namespaces=W_NS))
    assert vertical_left == {"none"}
    assert "single" in top_borders


def test_thesis_running_header_and_hanging_indent_references() -> None:
    md = """---
title: 本科毕业论文测试
header: 本科毕业论文 · 2026
---

# 第一章 引言

正文第一段内容。

# 参考文献

[1] 张三. 学术写作规范[M]. 北京: 示例出版社, 2024.

[2] 李四. 中文排版研究[J]. 示例期刊, 2025(2).
"""
    docx_bytes = convert_markdown_to_docx_bytes(md, template="cn-thesis")
    with zipfile.ZipFile(BytesIO(docx_bytes)) as zf:
        names = set(zf.namelist())
        doc_xml = etree.fromstring(zf.read("word/document.xml"))
        header_files = [n for n in names if n.startswith("word/header") and n.endswith(".xml")]
        assert header_files, "Expected a generated word/header*.xml part"
        header_xml = etree.fromstring(zf.read(header_files[0]))

    header_text = "".join(header_xml.xpath(".//w:t/text()", namespaces=W_NS))
    assert "本科毕业论文 · 2026" in header_text
    assert header_xml.xpath("//w:pBdr/w:bottom[@w:val='single']", namespaces=W_NS)

    hanging_chars = doc_xml.xpath("//w:pPr/w:ind/@w:hangingChars", namespaces=W_NS)
    assert "200" in hanging_chars

