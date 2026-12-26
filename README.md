# Md2PaperCC

**Declarative Markdown-to-DOCX Academic Paper Formatter for Chinese University Papers**

English | [简体中文](README.zh-CN.md)

`Md2PaperCC` converts academic papers written in Markdown into strict, submission-ready Microsoft Word (`.docx`) documents without requiring Pandoc or LaTeX. It manipulates Word OpenXML directly to enforce Chinese university formatting conventions: CJK/Latin font separation, true OpenXML footnotes (`word/footnotes.xml`), academic three-line tables, exact character-level first-line indentation, and CJK punctuation hygiene.

## Key Capabilities

- **True CJK & Latin Font Separation**: Sets `w:eastAsia` (e.g. `宋体` or `等线`) independently from `w:ascii` / `w:hAnsi` / `w:cs` (e.g. `Times New Roman`), so mixed Chinese and English citations render cleanly in Word, WPS Office, and LibreOffice.
- **Genuine Word Footnotes (`word/footnotes.xml`)**: Converts `[^1]` into native Word footnote objects rather than plain superscript text, with configurable numbering (`1, 2, 3` or enclosed circled numerals `①②③`) and continuous or per-page restart (`w:numRestart`).
- **Academic Three-Line Tables & GB/T 7714 Hanging-Indent References**: Automatically styles Markdown tables into standard publication three-line tables (`1.5 pt` top/bottom rules, `0.75 pt` header rule, zero vertical borders), detects `参考文献` / `References` sections for 2-character hanging indentation (`w:hangingChars="200"`), and supports configurable running headers with a bottom hairline rule.
- **Strict Academic Typography Hygiene**:
  - Enforces two-character first-line indentation via OpenXML `w:firstLineChars="200"`.
  - Optionally forbids italic formatting across body text and footnotes (`forbid_italic: true`).
  - Automatically strips accidental spaces after full-width Chinese punctuation (`，。；：！？、）》】”’`) while leaving inline code and fenced code blocks untouched.
- **Pre-flight Academic Linter**: Detects unpaired Chinese quotation marks (`“”` / `‘’`), straight ASCII quotes around Chinese text (`CJK003`), footnotes missing terminal punctuation (`CIT001`), undefined or unused footnotes, skipped heading levels, and trailing spaces after full-width punctuation.
- **Batch Conversion & Minimalist Local Web Studio**: Convert entire folders with `md2papercc batch`, switch university templates via YAML files, or launch a zero-build drag-and-drop local Web UI with `md2papercc ui`.

![Md2PaperCC Local Web Studio](docs/studio-preview.png)

## Installation

Requires **Python 3.10+**.

```bash
git clone https://github.com/HFZL4444/Md2PaperCC.git
cd Md2PaperCC
pip install -e .
```

## Quick Start

### 1. Convert a Markdown Paper via CLI

```bash
# Convert using the built-in Chinese Legal Paper template (cn-law)
md2papercc build examples/sample_law_paper.md -t cn-law -o output/paper.docx

# Convert using the General Chinese University Paper template (cn-general)
md2papercc build examples/sample_law_paper.md -t cn-general

# Batch-convert an entire folder of Markdown papers (recursively)
md2papercc batch ./papers -o ./docx_out -t cn-thesis --recursive
```

### 2. Run Typography & Citation Structure Checks

```bash
md2papercc lint examples/sample_law_paper.md -t cn-law
```

### 3. Launch the Local Drag-and-Drop Web Studio

```bash
md2papercc ui
```

Open `http://127.0.0.1:8765` to drag in `.md` files, inspect pre-flight lint warnings, live-edit YAML template parameters, and download `.docx` files directly.

### 4. Customize Your University's YAML Template

Export any built-in template and tailor margins, fonts, heading sizes, or footnote rules:

```bash
md2papercc templates --export cn-general -o my-university.yaml
md2papercc build paper.md -t my-university.yaml
```

## Built-in Templates

| Template ID | Target Style | Fonts (CJK / Latin) | Body Line Spacing | Footnote Style |
| :--- | :--- | :--- | :--- | :--- |
| `cn-general` | General Chinese University Course Paper | 宋体 / Times New Roman (黑体 headings) | 12 pt, 1.5x multiple | `1, 2, 3` continuous |
| `cn-law` | Chinese Legal Academic Paper | 等线 / Times New Roman | 12 pt, exact 22 pt | `①②③` restart each page |
| `cn-thesis` | Undergraduate / Master's Thesis Draft | 宋体 / Times New Roman (centered 黑体 chapters) | 12 pt, exact 20 pt + header | `1, 2, 3` restart each page |
| `cn-humanities` | Chinese Humanities & Social Science Paper | 宋体 / Times New Roman (黑体 headings) | 12 pt, 1.5x multiple | `①②③` restart each page |
| `cn-clean` | Clean Reading Report & Literature Review | 等线 / Times New Roman | 11 pt, 1.5x, block paragraphs | `1, 2, 3` continuous |

## YAML Frontmatter Metadata

`Md2PaperCC` renders optional YAML frontmatter into a centered title block and bilingual abstract/keywords section:

```markdown
---
title: 数字时代格式条款提示说明义务的规范构造
subtitle: 以平台交易场景为中心
author: 张明远
affiliation: 法学院 2025 级
date: 2026年12月
abstract: 本文从规范目的出发……
keywords:
  - 格式条款
  - 提示说明义务
---
```

## Development & Testing

```bash
pip install -e ".[dev]"
ruff check src tests
pytest -v
```

## Contributing

Contributions—especially university-specific YAML templates—are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for a 3-minute template contribution guide.

## License

Released under the [MIT License](LICENSE).
