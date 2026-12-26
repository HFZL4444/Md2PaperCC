"""Markdown AST parser, YAML frontmatter extractor, and CJK punctuation normalizer."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token
from mdit_py_plugins.footnote import footnote_plugin

_SPACE_AFTER_FULLWIDTH_RE = re.compile(r"([，。；：！？、）》】”’])[ \t]+")
_SPACE_BEFORE_OPEN_FULLWIDTH_RE = re.compile(r"(?<=[\u4e00-\u9fff])[ \t]+([（《【“‘])")


@dataclass(slots=True)
class PaperMetadata:
    title: str | None = None
    subtitle: str | None = None
    author: str | None = None
    affiliation: str | None = None
    date: str | None = None
    header: str | None = None
    abstract: str | None = None
    keywords: list[str] = field(default_factory=list)
    abstract_en: str | None = None
    keywords_en: list[str] = field(default_factory=list)


@dataclass(slots=True)
class InlineRun:
    kind: Literal["text", "code", "footnote_ref", "linebreak"] = "text"
    text: str = ""
    bold: bool = False
    italic: bool = False
    footnote_id: int | None = None


@dataclass(slots=True)
class FootnoteDef:
    footnote_id: int
    label: str
    paragraphs: list[list[InlineRun]]


@dataclass(slots=True)
class HeadingBlock:
    level: int
    runs: list[InlineRun]


@dataclass(slots=True)
class ParagraphBlock:
    runs: list[InlineRun]


@dataclass(slots=True)
class BlockquoteBlock:
    paragraphs: list[list[InlineRun]]


@dataclass(slots=True)
class ListBlock:
    ordered: bool
    items: list[list[InlineRun]]
    start: int = 1


@dataclass(slots=True)
class CodeBlock:
    language: str
    code: str


@dataclass(slots=True)
class TableBlock:
    headers: list[list[InlineRun]]
    rows: list[list[list[InlineRun]]]
    aligns: list[str]


@dataclass(slots=True)
class HorizontalRuleBlock:
    pass


Block = (
    HeadingBlock
    | ParagraphBlock
    | BlockquoteBlock
    | ListBlock
    | CodeBlock
    | TableBlock
    | HorizontalRuleBlock
)


@dataclass(slots=True)
class ParsedPaper:
    metadata: PaperMetadata
    blocks: list[Block]
    footnotes: list[FootnoteDef]


def normalize_cjk_text(text: str) -> str:
    """Remove extraneous horizontal spaces after Chinese full-width punctuation."""
    cleaned = _SPACE_AFTER_FULLWIDTH_RE.sub(r"\1", text)
    cleaned = _SPACE_BEFORE_OPEN_FULLWIDTH_RE.sub(r"\1", cleaned)
    return cleaned


def _split_frontmatter(md_text: str) -> tuple[PaperMetadata, str]:
    lines = md_text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return PaperMetadata(), md_text

    end_idx = -1
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            end_idx = idx
            break

    if end_idx == -1:
        return PaperMetadata(), md_text

    fm_raw = "".join(lines[1:end_idx])
    body = "".join(lines[end_idx + 1 :])
    try:
        data = yaml.safe_load(fm_raw)
    except yaml.YAMLError:
        return PaperMetadata(), md_text

    if not isinstance(data, dict):
        return PaperMetadata(), body

    def _to_keywords(val: object) -> list[str]:
        if isinstance(val, list):
            return [str(x).strip() for x in val if str(x).strip()]
        if isinstance(val, str):
            return [s.strip() for s in re.split(r"[；;,、]", val) if s.strip()]
        return []

    meta = PaperMetadata(
        title=str(data["title"]).strip() if data.get("title") else None,
        subtitle=str(data["subtitle"]).strip() if data.get("subtitle") else None,
        author=str(data["author"]).strip() if data.get("author") else None,
        affiliation=str(data["affiliation"]).strip() if data.get("affiliation") else None,
        date=str(data["date"]).strip() if data.get("date") else None,
        header=str(data["header"]).strip() if data.get("header") else None,
        abstract=str(data["abstract"]).strip() if data.get("abstract") else None,
        keywords=_to_keywords(data.get("keywords")),
        abstract_en=str(data["abstract_en"]).strip() if data.get("abstract_en") else None,
        keywords_en=_to_keywords(data.get("keywords_en")),
    )
    return meta, body


def _parse_inline_children(
    children: list[Token] | None,
    *,
    strip_punct_space: bool,
    single_line: bool = False,
) -> list[InlineRun]:
    if not children:
        return []

    runs: list[InlineRun] = []
    bold_depth = 0
    italic_depth = 0

    for tok in children:
        t = tok.type
        if t == "strong_open":
            bold_depth += 1
        elif t == "strong_close":
            bold_depth = max(0, bold_depth - 1)
        elif t == "em_open":
            italic_depth += 1
        elif t == "em_close":
            italic_depth = max(0, italic_depth - 1)
        elif t == "text":
            content = normalize_cjk_text(tok.content) if strip_punct_space else tok.content
            if content:
                runs.append(
                    InlineRun(
                        kind="text",
                        text=content,
                        bold=bold_depth > 0,
                        italic=italic_depth > 0,
                    )
                )
        elif t == "code_inline":
            runs.append(
                InlineRun(
                    kind="code",
                    text=tok.content,
                    bold=bold_depth > 0,
                    italic=italic_depth > 0,
                )
            )
        elif t == "softbreak":
            if single_line:
                if runs and runs[-1].kind == "text" and runs[-1].text:
                    last_ch = runs[-1].text[-1]
                    if ord(last_ch) < 128 and not last_ch.isspace():
                        runs.append(InlineRun(kind="text", text=" "))
            else:
                if runs and runs[-1].kind == "text" and runs[-1].text:
                    last_ch = runs[-1].text[-1]
                    if ord(last_ch) < 128 and not last_ch.isspace():
                        runs.append(InlineRun(kind="text", text=" "))
        elif t == "hardbreak":
            if single_line:
                runs.append(InlineRun(kind="text", text=" "))
            else:
                runs.append(InlineRun(kind="linebreak"))
        elif t == "footnote_ref":
            fn_zero_id = int(tok.meta.get("id", 0))
            runs.append(
                InlineRun(
                    kind="footnote_ref",
                    footnote_id=fn_zero_id + 1,
                )
            )
        elif t == "footnote_anchor":
            continue
        elif t == "image":
            alt = tok.content or (tok.attrs or {}).get("alt", "")
            if alt:
                runs.append(InlineRun(kind="text", text=f"[图：{alt}]"))

    if strip_punct_space and len(runs) > 1:
        for idx in range(len(runs) - 1):
            cur = runs[idx]
            nxt = runs[idx + 1]
            if (
                cur.kind == "text"
                and nxt.kind == "text"
                and cur.text
                and cur.text[-1] in "，。；：！？、）》】”’"
                and nxt.text.startswith((" ", "\t"))
            ):
                nxt.text = nxt.text.lstrip(" \t")

    return [r for r in runs if r.kind != "text" or r.text != ""]


def _extract_align(token: Token) -> str:
    style = (token.attrs or {}).get("style", "")
    if isinstance(style, str) and "text-align" in style:
        if "center" in style:
            return "center"
        if "right" in style:
            return "right"
    return "left"


def parse_markdown(
    md_text: str,
    *,
    strip_cjk_punct_space: bool = True,
    single_line_table_cells: bool = True,
) -> ParsedPaper:
    """Parse academic Markdown (with optional YAML frontmatter) into a clean AST."""
    metadata, body = _split_frontmatter(md_text)
    md = MarkdownIt("commonmark").enable("table").use(footnote_plugin)
    tokens = md.parse(body)

    blocks: list[Block] = []
    footnotes: list[FootnoteDef] = []

    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        t = tok.type

        if t == "heading_open":
            level = int(tok.tag[1]) if tok.tag.startswith("h") else 1
            inline_tok = tokens[i + 1]
            runs = _parse_inline_children(
                inline_tok.children, strip_punct_space=strip_cjk_punct_space
            )
            blocks.append(HeadingBlock(level=level, runs=runs))
            i += 3
            continue

        if t == "paragraph_open":
            inline_tok = tokens[i + 1]
            runs = _parse_inline_children(
                inline_tok.children, strip_punct_space=strip_cjk_punct_space
            )
            blocks.append(ParagraphBlock(runs=runs))
            i += 3
            continue

        if t == "fence" or t == "code_block":
            lang = (tok.info or "").strip().split()[0] if tok.info else ""
            blocks.append(CodeBlock(language=lang, code=tok.content.rstrip("\n")))
            i += 1
            continue

        if t == "hr":
            blocks.append(HorizontalRuleBlock())
            i += 1
            continue

        if t == "blockquote_open":
            i += 1
            bq_paras: list[list[InlineRun]] = []
            depth = 1
            while i < n and depth > 0:
                sub = tokens[i]
                if sub.type == "blockquote_open":
                    depth += 1
                elif sub.type == "blockquote_close":
                    depth -= 1
                elif sub.type == "inline":
                    bq_paras.append(
                        _parse_inline_children(
                            sub.children, strip_punct_space=strip_cjk_punct_space
                        )
                    )
                i += 1
            blocks.append(BlockquoteBlock(paragraphs=bq_paras))
            continue

        if t in ("bullet_list_open", "ordered_list_open"):
            ordered = t == "ordered_list_open"
            start_attr = (tok.attrs or {}).get("start", 1)
            start_num = int(start_attr) if str(start_attr).isdigit() else 1
            list_type_close = "ordered_list_close" if ordered else "bullet_list_close"
            i += 1
            depth = 1
            items: list[list[InlineRun]] = []
            current_item_runs: list[InlineRun] | None = None

            while i < n and depth > 0:
                sub = tokens[i]
                if sub.type == t:
                    depth += 1
                elif sub.type == list_type_close:
                    depth -= 1
                    if depth == 0:
                        if current_item_runs is not None:
                            items.append(current_item_runs)
                            current_item_runs = None
                        i += 1
                        break
                elif sub.type == "list_item_open" and depth == 1:
                    if current_item_runs is not None:
                        items.append(current_item_runs)
                    current_item_runs = []
                elif sub.type == "inline" and current_item_runs is not None:
                    if current_item_runs:
                        current_item_runs.append(InlineRun(kind="linebreak"))
                    current_item_runs.extend(
                        _parse_inline_children(
                            sub.children, strip_punct_space=strip_cjk_punct_space
                        )
                    )
                i += 1

            blocks.append(ListBlock(ordered=ordered, items=items, start=start_num))
            continue

        if t == "table_open":
            i += 1
            in_thead = False
            headers: list[list[InlineRun]] = []
            aligns: list[str] = []
            rows: list[list[list[InlineRun]]] = []
            current_row: list[list[InlineRun]] = []
            pending_align = "left"

            while i < n and tokens[i].type != "table_close":
                sub = tokens[i]
                if sub.type == "thead_open":
                    in_thead = True
                elif sub.type == "thead_close":
                    in_thead = False
                elif sub.type == "tr_open":
                    current_row = []
                elif sub.type in ("th_open", "td_open"):
                    pending_align = _extract_align(sub)
                    if in_thead:
                        aligns.append(pending_align)
                elif sub.type == "inline":
                    cell_runs = _parse_inline_children(
                        sub.children,
                        strip_punct_space=strip_cjk_punct_space,
                        single_line=single_line_table_cells,
                    )
                    current_row.append(cell_runs)
                elif sub.type == "tr_close":
                    if in_thead:
                        headers = current_row
                    else:
                        rows.append(current_row)
                i += 1

            i += 1
            blocks.append(TableBlock(headers=headers, rows=rows, aligns=aligns))
            continue

        if t == "footnote_block_open":
            i += 1
            while i < n and tokens[i].type != "footnote_block_close":
                if tokens[i].type == "footnote_open":
                    fn_id = int(tokens[i].meta.get("id", 0)) + 1
                    fn_label = str(tokens[i].meta.get("label", fn_id))
                    i += 1
                    fn_paras: list[list[InlineRun]] = []
                    while i < n and tokens[i].type != "footnote_close":
                        if tokens[i].type == "inline":
                            fn_paras.append(
                                _parse_inline_children(
                                    tokens[i].children,
                                    strip_punct_space=strip_cjk_punct_space,
                                )
                            )
                        i += 1
                    footnotes.append(
                        FootnoteDef(
                            footnote_id=fn_id,
                            label=fn_label,
                            paragraphs=fn_paras or [[]],
                        )
                    )
                i += 1
            i += 1
            continue

        i += 1

    return ParsedPaper(metadata=metadata, blocks=blocks, footnotes=footnotes)
