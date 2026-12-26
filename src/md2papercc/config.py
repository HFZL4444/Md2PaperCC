"""Declarative YAML template configuration and loader for Md2PaperCC."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


class PageConfig(BaseModel):
    width_cm: float = Field(default=21.0, gt=5.0, le=60.0)
    height_cm: float = Field(default=29.7, gt=5.0, le=100.0)
    margin_top_cm: float = Field(default=2.54, ge=0.5, le=10.0)
    margin_bottom_cm: float = Field(default=2.54, ge=0.5, le=10.0)
    margin_left_cm: float = Field(default=3.18, ge=0.5, le=10.0)
    margin_right_cm: float = Field(default=3.18, ge=0.5, le=10.0)
    show_page_numbers: bool = True
    header_text: str | None = None
    header_size_pt: float = Field(default=9.0, gt=5.0, le=20.0)
    header_border: bool = True


class FontConfig(BaseModel):
    cjk: str = "宋体"
    latin: str = "Times New Roman"
    mono: str = "Consolas"
    heading_cjk: str | None = None


class TypographyConfig(BaseModel):
    forbid_italic: bool = True
    strip_cjk_punct_space: bool = True
    body_size_pt: float = Field(default=12.0, gt=5.0, le=72.0)
    first_line_indent_chars: float = Field(default=2.0, ge=0.0, le=8.0)
    line_spacing_mode: Literal["multiple", "exact"] = "multiple"
    line_spacing_value: float = Field(default=1.5, gt=0.5, le=72.0)
    space_before_pt: float = Field(default=0.0, ge=0.0, le=72.0)
    space_after_pt: float = Field(default=0.0, ge=0.0, le=72.0)
    justify: bool = True


class TitleBlockConfig(BaseModel):
    title_size_pt: float = Field(default=18.0, gt=6.0, le=72.0)
    title_bold: bool = True
    title_cjk_font: str | None = None
    subtitle_size_pt: float = Field(default=14.0, gt=6.0, le=72.0)
    meta_size_pt: float = Field(default=10.5, gt=6.0, le=48.0)
    abstract_size_pt: float = Field(default=10.5, gt=6.0, le=48.0)


class HeadingLevelConfig(BaseModel):
    size_pt: float = Field(default=14.0, gt=6.0, le=72.0)
    bold: bool = True
    align: Literal["left", "center"] = "left"
    indent_chars: float = Field(default=0.0, ge=0.0, le=8.0)
    space_before_pt: float = Field(default=6.0, ge=0.0, le=72.0)
    space_after_pt: float = Field(default=6.0, ge=0.0, le=72.0)
    cjk_font: str | None = None


def _default_headings() -> dict[int, HeadingLevelConfig]:
    return {
        1: HeadingLevelConfig(size_pt=15.0, bold=True, space_before_pt=12.0, space_after_pt=6.0),
        2: HeadingLevelConfig(size_pt=14.0, bold=True, space_before_pt=8.0, space_after_pt=4.0),
        3: HeadingLevelConfig(size_pt=12.0, bold=True, space_before_pt=6.0, space_after_pt=3.0),
        4: HeadingLevelConfig(size_pt=12.0, bold=False, indent_chars=2.0, space_before_pt=3.0, space_after_pt=2.0),
    }


class FootnoteConfig(BaseModel):
    size_pt: float = Field(default=9.0, gt=5.0, le=24.0)
    line_spacing_multiple: float = Field(default=1.15, gt=0.8, le=3.0)
    number_format: Literal["decimal", "enclosed_circle"] = "decimal"
    restart: Literal["continuous", "each_page"] = "continuous"


class TableConfig(BaseModel):
    three_line: bool = True
    top_border_pt: float = Field(default=1.5, gt=0.1, le=6.0)
    header_border_pt: float = Field(default=0.75, gt=0.1, le=6.0)
    bottom_border_pt: float = Field(default=1.5, gt=0.1, le=6.0)
    font_size_pt: float = Field(default=10.5, gt=5.0, le=36.0)
    single_line_cells: bool = True


class ReferenceConfig(BaseModel):
    size_pt: float = Field(default=10.5, gt=5.0, le=24.0)
    hanging_indent_chars: float = Field(default=2.0, ge=0.0, le=8.0)
    line_spacing_multiple: float = Field(default=1.25, gt=0.8, le=3.0)
    space_after_pt: float = Field(default=2.0, ge=0.0, le=24.0)


class PaperTemplate(BaseModel):
    id: str = "cn-general"
    name: str = "通用中文高校课程论文"
    description: str = "标准 A4 页面、宋体配 Times New Roman、小四 1.5 倍行距、三线表与原生脚注"
    page: PageConfig = Field(default_factory=PageConfig)
    fonts: FontConfig = Field(default_factory=FontConfig)
    typography: TypographyConfig = Field(default_factory=TypographyConfig)
    title_block: TitleBlockConfig = Field(default_factory=TitleBlockConfig)
    headings: dict[int, HeadingLevelConfig] = Field(default_factory=_default_headings)
    footnotes: FootnoteConfig = Field(default_factory=FootnoteConfig)
    tables: TableConfig = Field(default_factory=TableConfig)
    references: ReferenceConfig = Field(default_factory=ReferenceConfig)

    @field_validator("headings", mode="before")
    @classmethod
    def _coerce_heading_keys(cls, value: object) -> object:
        if isinstance(value, dict):
            return {int(k): v for k, v in value.items()}
        return value

    def heading_for(self, level: int) -> HeadingLevelConfig:
        clamped = max(1, min(4, level))
        if clamped in self.headings:
            return self.headings[clamped]
        return _default_headings()[clamped]


def list_builtin_templates() -> list[PaperTemplate]:
    """Return all built-in templates sorted by ID."""
    templates: list[PaperTemplate] = []
    for path in sorted(TEMPLATES_DIR.glob("*.yaml")):
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        raw.setdefault("id", path.stem)
        templates.append(PaperTemplate.model_validate(raw))
    return templates


def load_template(name_or_path: str = "cn-general") -> PaperTemplate:
    """Load a built-in template by ID (e.g. 'cn-law') or a custom YAML file path."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        raw = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
        raw.setdefault("id", candidate.stem)
        return PaperTemplate.model_validate(raw)

    builtin = TEMPLATES_DIR / f"{name_or_path}.yaml"
    if builtin.is_file():
        raw = yaml.safe_load(builtin.read_text(encoding="utf-8")) or {}
        raw.setdefault("id", name_or_path)
        return PaperTemplate.model_validate(raw)

    available = ", ".join(p.stem for p in sorted(TEMPLATES_DIR.glob("*.yaml")))
    raise FileNotFoundError(
        f"Template '{name_or_path}' not found. Built-in templates: {available}"
    )


def load_template_from_yaml_text(yaml_text: str, fallback_id: str = "custom") -> PaperTemplate:
    """Parse and validate a YAML template directly from text."""
    raw = yaml.safe_load(yaml_text)
    if not isinstance(raw, dict):
        raise ValueError("Custom template YAML must define a mapping object.")
    raw.setdefault("id", fallback_id)
    return PaperTemplate.model_validate(raw)
