"""Unit tests for CJK normalization, YAML frontmatter parsing, and academic linting."""

from __future__ import annotations

from md2papercc.config import load_template
from md2papercc.linter import lint_markdown
from md2papercc.parser import ParagraphBlock, parse_markdown


def test_cjk_punctuation_space_cleanup_preserves_code() -> None:
    md = "在数字交易中， 平台应当提示条款。 代码示例：`print('你好， 世界')` 不受影响。\n"
    parsed = parse_markdown(md, strip_cjk_punct_space=True)
    assert len(parsed.blocks) == 1
    para = parsed.blocks[0]
    assert isinstance(para, ParagraphBlock)
    texts = [(r.kind, r.text) for r in para.runs]
    assert ("text", "在数字交易中，平台应当提示条款。代码示例：") in texts
    assert ("code", "print('你好， 世界')") in texts


def test_frontmatter_and_footnotes_parsed() -> None:
    md = """---
title: 测试论文标题
author: 李明
keywords: 民法典；格式条款；提示义务
---

正文第一段引用脚注[^a]。

[^a]: 参见测试文献，第12页。
"""
    parsed = parse_markdown(md)
    assert parsed.metadata.title == "测试论文标题"
    assert parsed.metadata.author == "李明"
    assert parsed.metadata.keywords == ["民法典", "格式条款", "提示义务"]
    assert len(parsed.footnotes) == 1
    assert parsed.footnotes[0].footnote_id == 1
    assert parsed.footnotes[0].label == "a"


def test_linter_catches_quotes_spaces_italic_and_footnotes() -> None:
    tmpl = load_template("cn-law")
    md = """# 一级标题

### 跳级三级标题

这里有中文标点后空格， 还有*斜体文字*以及“未闭合左引号，并引用了不存在的脚注[^missing]。

[^unused]: 这是一条未被正文引用的悬空脚注。
"""
    issues = lint_markdown(md, template=tmpl)
    codes = {i.code for i in issues}
    assert "HDG001" in codes
    assert "CJK001" in codes
    assert "TYP001" in codes
    assert "CJK002" in codes
    assert "FTN001" in codes
    assert "FTN002" in codes


def test_linter_catches_straight_cjk_quotes_and_footnote_ending() -> None:
    tmpl = load_template("cn-law")
    md = """# 一、引注测试

这里混用了英文直双引号"格式条款"并引用脚注[^1]。

[^1]: 参见示例著作，第10页
"""
    issues = lint_markdown(md, template=tmpl)
    codes = {i.code for i in issues}
    assert "CJK003" in codes
    assert "CIT001" in codes

