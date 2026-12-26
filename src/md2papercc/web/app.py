"""FastAPI application powering Md2PaperCC's local drag-and-drop Web Studio."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from md2papercc import __version__
from md2papercc.config import (
    TEMPLATES_DIR,
    PaperTemplate,
    list_builtin_templates,
    load_template,
    load_template_from_yaml_text,
)
from md2papercc.docx_builder import convert_markdown_to_docx_bytes
from md2papercc.linter import lint_markdown
from md2papercc.parser import HeadingBlock, ParagraphBlock, TableBlock, parse_markdown

STATIC_DIR = Path(__file__).resolve().parent / "static"

SAMPLE_MARKDOWN = """---
title: 数字时代格式条款提示说明义务的规范构造
subtitle: 以平台交易场景为中心
author: 张明远
affiliation: 法学院 2025 级民商法学方向
date: 2026年12月
abstract: 数字平台交易中格式条款呈现高频交互与嵌套跳转特征，传统纸质缔约模式下的显著提示标准面临适用困境。本文从规范目的出发，梳理提示说明义务的履行层次与判断基准，提出以可感知性与可理解性为核心的双阶审查框架。
keywords:
  - 格式条款
  - 提示说明义务
  - 平台交易
  - 体系解释
---

# 一、问题的提出

在现代数字交易环境中，点击合同与浏览合同已成为消费者缔约的常态形态。根据《中华人民共和国民法典》第496条第2款之规定，提供格式条款的一方应当遵循公平原则确定当事人之间的权利和义务，并采取合理的方式提示对方注意免除或者减轻其责任等与对方有重大利害关系的条款[^1]。然而在移动端界面受限的条件下，“合理方式”的司法认定标准仍存在较大分歧。

## （一）实践中的典型争议

实践中常见争议集中于两类情形：其一，平台以默认勾选或折叠链接方式展示《用户服务协议》；其二，条款虽采用加粗黑体标注，但嵌套于数万字冗长文本之中，普通理性人难以在正常缔约流程中有效识别[^2]。

## （二）不同提示方式的规范效力对比

| 提示呈现方式 | 视觉显著程度 | 交互确认机制 | 司法认定倾向 |
| :--- | :---: | :---: | :--- |
| 弹窗单独展示并强制阅读倒计时 | 高 | 主动点击确认 | 通常认定已履行提示义务 |
| 仅在注册页底部放置浅色超链接 | 低 | 默认勾选同意 | 通常认定未尽合理提示义务 |
| 全文大段加粗但无专门摘要指引 | 中 | 一步式勾选 | 结合条款异常程度个案审查 |

# 二、提示说明义务的双阶审查路径

在解释论层面，应当将形式上的“可感知性”与实质上的“可理解性”予以区分考察。形式维度聚焦排版字号、色彩对比与弹窗时机，而实质维度则关注专业术语是否转化为交易相对人能够把握的日常表达[^3]。

[^1]: 参见李永军主编：《中国民法学·总则卷》，中国民主法制出版社2022年版，第39页。
[^2]: 参见王利明：《合同法研究》（第一卷），中国人民大学出版社2015年版，第392页。
[^3]: 关于体系解释方法在私法规范适用中的展开，参见李永军：《婚姻属性的民法典体系解释》，载《环球法律评论》2021年第5期。
"""

app = FastAPI(title="Md2PaperCC Web Studio", version=__version__)


class LintRequest(BaseModel):
    markdown: str = Field(default="")
    template: str = Field(default="cn-general")
    custom_yaml: str | None = Field(default=None)


class ConvertRequest(BaseModel):
    markdown: str = Field(default="")
    template: str = Field(default="cn-general")
    custom_yaml: str | None = Field(default=None)
    filename: str = Field(default="paper.docx")


def _resolve_request_template(template_id: str, custom_yaml: str | None) -> PaperTemplate:
    if custom_yaml and custom_yaml.strip():
        try:
            return load_template_from_yaml_text(custom_yaml, fallback_id="custom")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"YAML 模板格式有误：{exc}") from exc
    try:
        return load_template(template_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"模板加载失败：{exc}") from exc


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/templates")
def get_templates() -> dict[str, object]:
    items = []
    for tmpl in list_builtin_templates():
        yaml_path = TEMPLATES_DIR / f"{tmpl.id}.yaml"
        items.append(
            {
                "id": tmpl.id,
                "name": tmpl.name,
                "description": tmpl.description,
                "spec": tmpl.model_dump(),
                "yaml": yaml_path.read_text(encoding="utf-8") if yaml_path.is_file() else "",
            }
        )
    return {"version": __version__, "templates": items}


@app.get("/api/sample")
def get_sample() -> dict[str, str]:
    return {"markdown": SAMPLE_MARKDOWN}


@app.post("/api/lint")
def api_lint(req: LintRequest) -> dict[str, object]:
    tmpl = _resolve_request_template(req.template, req.custom_yaml)
    issues = lint_markdown(req.markdown, template=tmpl)
    parsed = parse_markdown(
        req.markdown,
        strip_cjk_punct_space=tmpl.typography.strip_cjk_punct_space,
        single_line_table_cells=tmpl.tables.single_line_cells,
    )
    headings = sum(1 for b in parsed.blocks if isinstance(b, HeadingBlock))
    paragraphs = sum(1 for b in parsed.blocks if isinstance(b, ParagraphBlock))
    tables = sum(1 for b in parsed.blocks if isinstance(b, TableBlock))
    errors = sum(1 for i in issues if i.severity == "error")
    warnings = sum(1 for i in issues if i.severity == "warning")

    return {
        "template": tmpl.model_dump(),
        "issues": [i.to_dict() for i in issues],
        "counts": {"error": errors, "warning": warnings},
        "stats": {
            "title": parsed.metadata.title or "",
            "headings": headings,
            "paragraphs": paragraphs,
            "tables": tables,
            "footnotes": len(parsed.footnotes),
        },
    }


@app.post("/api/convert")
def api_convert(req: ConvertRequest) -> Response:
    if not req.markdown.strip():
        raise HTTPException(status_code=400, detail="Markdown 内容不能为空。")
    tmpl = _resolve_request_template(req.template, req.custom_yaml)
    docx_bytes = convert_markdown_to_docx_bytes(req.markdown, template=tmpl)

    clean_name = Path(req.filename or "paper.docx").stem.strip() or "paper"
    out_name = f"{clean_name}.docx"
    ascii_fallback = "paper.docx"
    encoded = quote(out_name)

    headers = {
        "Content-Disposition": f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"
    }
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers=headers,
    )
