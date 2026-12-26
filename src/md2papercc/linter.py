"""Academic Markdown & CJK typography linter for Md2PaperCC."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Literal

from md2papercc.config import PaperTemplate

_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
_INLINE_CODE_RE = re.compile(r"`[^`]+`")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:\s*(.*)$")
_FOOTNOTE_REF_RE = re.compile(r"(?<!^)\[\^([^\]]+)\](?!:)")
_CJK_PUNCT_SPACE_RE = re.compile(r"([，。；：！？、）》】”’])[ \t]+(?=\S)")
_ITALIC_STAR_RE = re.compile(r"(?<!\*)\*(?!\*|\s)([^*\n]+?)(?<!\s)\*(?!\*)")
_ITALIC_UNDER_RE = re.compile(r"(?<![A-Za-z0-9_])_(?!_|\s)([^_\n]+?)(?<!\s)_(?![A-Za-z0-9_])")
_STRAIGHT_QUOTE_CJK_RE = re.compile(r'"[^"\n]*[\u4e00-\u9fff][^"\n]*"')
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")


@dataclass(slots=True)
class LintIssue:
    line: int
    code: str
    severity: Literal["warning", "error"]
    message: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _strip_frontmatter_lines(lines: list[str]) -> int:
    """Return the line index after YAML frontmatter if present, else 0."""
    if not lines or lines[0].strip() != "---":
        return 0
    for idx in range(1, len(lines)):
        if lines[idx].strip() in ("---", "..."):
            return idx + 1
    return 0


def lint_markdown(md_text: str, template: PaperTemplate | None = None) -> list[LintIssue]:
    """Inspect Markdown source for common Chinese academic formatting issues."""
    forbid_italic = True if template is None else template.typography.forbid_italic
    check_punct_space = True if template is None else template.typography.strip_cjk_punct_space

    lines = md_text.splitlines()
    start_idx = _strip_frontmatter_lines(lines)

    issues: list[LintIssue] = []
    in_fence = False
    fence_marker = ""
    last_heading_level = 0

    defined_footnotes: dict[str, int] = {}
    referenced_footnotes: dict[str, list[int]] = {}

    double_quote_balance = 0
    double_quote_open_line = 0
    single_quote_balance = 0
    single_quote_open_line = 0

    for idx in range(start_idx, len(lines)):
        lineno = idx + 1
        raw_line = lines[idx]

        fence_match = _FENCE_RE.match(raw_line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_marker = marker[0]
            elif marker[0] == fence_marker:
                in_fence = False
                fence_marker = ""
            continue

        if in_fence:
            continue

        scrubbed = _INLINE_CODE_RE.sub("", raw_line)

        def_match = _FOOTNOTE_DEF_RE.match(scrubbed)
        if def_match:
            label = def_match.group(1).strip()
            if label in defined_footnotes:
                issues.append(
                    LintIssue(
                        line=lineno,
                        code="FTN003",
                        severity="warning",
                        message=f"脚注 [^{label}] 存在重复定义（首次定义于第 {defined_footnotes[label]} 行）。",
                    )
                )
            else:
                defined_footnotes[label] = lineno
            fn_body = def_match.group(2)
            stripped_fn = fn_body.strip()
            if (
                stripped_fn
                and _CJK_CHAR_RE.search(stripped_fn)
                and stripped_fn[-1] not in "。.！？!?》”’）)"
            ):
                issues.append(
                    LintIssue(
                        line=lineno,
                        code="CIT001",
                        severity="warning",
                        message=f"中文脚注 [^{label}] 末尾缺少句号或终止标点。",
                    )
                )
            prose_for_checks = fn_body
        else:
            prose_for_checks = scrubbed
            for ref_match in re.finditer(r"\[\^([^\]]+)\](?!:)", scrubbed):
                label = ref_match.group(1).strip()
                referenced_footnotes.setdefault(label, []).append(lineno)

        heading_match = _HEADING_RE.match(scrubbed)
        if heading_match:
            level = len(heading_match.group(1))
            if last_heading_level > 0 and level > last_heading_level + 1:
                issues.append(
                    LintIssue(
                        line=lineno,
                        code="HDG001",
                        severity="warning",
                        message=f"标题层级跳级：从 H{last_heading_level} 直接跳至 H{level}。",
                    )
                )
            last_heading_level = level

        is_table_row = prose_for_checks.lstrip().startswith("|")
        if check_punct_space and not is_table_row:
            punct_match = _CJK_PUNCT_SPACE_RE.search(prose_for_checks)
            if punct_match:
                punct = punct_match.group(1)
                issues.append(
                    LintIssue(
                        line=lineno,
                        code="CJK001",
                        severity="warning",
                        message=f"中文全角标点“{punct}”后存在多余空格（导出时将自动清理）。",
                    )
                )

        if forbid_italic:
            stripped_list = re.sub(r"^\s*\*\s+", "", prose_for_checks)
            if _ITALIC_STAR_RE.search(stripped_list) or _ITALIC_UNDER_RE.search(stripped_list):
                issues.append(
                    LintIssue(
                        line=lineno,
                        code="TYP001",
                        severity="warning",
                        message="检测到 Markdown 斜体语法；当前模板禁用斜体，导出 Word 时将自动转为正体。",
                    )
                )

        if not is_table_row and _STRAIGHT_QUOTE_CJK_RE.search(prose_for_checks):
            issues.append(
                LintIssue(
                    line=lineno,
                    code="CJK003",
                    severity="warning",
                    message="中文正文检测到英文直双引号（\"\"），建议改用中文弯双引号（“”）。",
                )
            )

        for ch in prose_for_checks:
            if ch == "“":
                if double_quote_balance == 0:
                    double_quote_open_line = lineno
                double_quote_balance += 1
            elif ch == "”":
                if double_quote_balance > 0:
                    double_quote_balance -= 1
                else:
                    issues.append(
                        LintIssue(
                            line=lineno,
                            code="CJK002",
                            severity="warning",
                            message="检测到未配对的中文右双引号（”）。",
                        )
                    )
            elif ch == "‘":
                if single_quote_balance == 0:
                    single_quote_open_line = lineno
                single_quote_balance += 1
            elif ch == "’":
                if single_quote_balance > 0:
                    single_quote_balance -= 1
                else:
                    issues.append(
                        LintIssue(
                            line=lineno,
                            code="CJK002",
                            severity="warning",
                            message="检测到未配对的中文右单引号（’）。",
                        )
                    )

    if double_quote_balance > 0:
        issues.append(
            LintIssue(
                line=double_quote_open_line,
                code="CJK002",
                severity="warning",
                message="检测到未闭合的中文左双引号（“）。",
            )
        )
    if single_quote_balance > 0:
        issues.append(
            LintIssue(
                line=single_quote_open_line,
                code="CJK002",
                severity="warning",
                message="检测到未闭合的中文左单引号（‘）。",
            )
        )

    for label, ref_lines in referenced_footnotes.items():
        if label not in defined_footnotes:
            issues.append(
                LintIssue(
                    line=ref_lines[0],
                    code="FTN001",
                    severity="error",
                    message=f"正文引用了脚注 [^{label}]，但未找到对应的脚注定义。",
                )
            )

    for label, def_line in defined_footnotes.items():
        if label not in referenced_footnotes:
            issues.append(
                LintIssue(
                    line=def_line,
                    code="FTN002",
                    severity="warning",
                    message=f"定义了脚注 [^{label}]，但正文中从未引用。",
                )
            )

    issues.sort(key=lambda item: (item.line, item.code))
    return issues
