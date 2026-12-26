# Md2PaperCC

**面向中文高校课程论文与学位论文的声明式 Markdown → Word (`.docx`) 排版工具**

[English](README.md) | 简体中文

`Md2PaperCC` 用于将使用 Markdown 撰写的中文学术论文直接编译为符合高校排版规范的 Word（`.docx`）文档，无需安装 Pandoc 或 LaTeX。工具直接操作底层 OpenXML 结构，针对中文学术写作中最常见的排版痛点做了专门处理：中英混排字体分离、真正的 Word 原生脚注（`word/footnotes.xml`）、标准学术三线表、精确到字符宽度的首行缩进，以及全角标点与引号体检。

## 核心特性

- **严格的中西文字体分离**：分别写入 OpenXML 的 `w:eastAsia`（如宋体、等线）与 `w:ascii` / `w:hAnsi` / `w:cs`（如 Times New Roman），在 Word、WPS 与 LibreOffice 中打开均不会出现中英混排字体串味。
- **真正的 Word 原生脚注**：将 Markdown 中的 `[^1]` 编译为 `word/footnotes.xml` 原生脚注对象而非普通上标文本，支持配置阿拉伯数字（`1, 2, 3`）或法学常用的带圈数字（`①②③`），并支持全文连续编号或每页重新编号。
- **标准学术三线表、带底线页眉与 GB/T 7714 悬挂缩进参考文献**：自动将 Markdown 表格转换为无竖线三线表（顶底线 `1.5 pt`、表头分隔线 `0.75 pt`），自动识别「参考文献」章节并切换为五号字 2 字符悬挂缩进（`w:hangingChars="200"`），支持通过 YAML 或文稿头信息配置带细底线的居中页眉。
- **中文学术细节控制**：
  - 使用 `w:firstLineChars="200"` 实现严格的中文首行缩进 2 字符。
  - 支持全文强制禁用斜体（`forbid_italic: true`），即使原稿误用斜体语法也会在生成 Word 时自动转为正体。
  - 自动清理中文全角标点后的多余半角空格，同时完整保留行内代码与代码块的原始内容。
- **转换前排版体检（Linter）**：自动检查未闭合或未配对的中文引号（`“”`、`‘’`）、中文正文中混用的英文直双引号（`CJK003`）、中文脚注末尾缺失句号（`CIT001`）、引用未定义或定义未引用的脚注、跳级标题以及全角标点后空格。
- **批量目录转换与极简本地工作台**：既支持 `md2papercc build` 单篇转换与 `md2papercc batch` 整目录批量转换，也自带零前端构建依赖的极简本地拖拽工作台（`md2papercc ui`）。

![Md2PaperCC 本地网页工作台](docs/studio-preview.png)

## 安装方法

环境要求：**Python 3.10 及以上版本**。

```bash
git clone https://github.com/HFZL4444/Md2PaperCC.git
cd Md2PaperCC
pip install -e .
```

## 快速上手

### 1. 命令行一键生成 Word 论文

```bash
# 使用内置中文法学学术论文模板（cn-law）转换
md2papercc build examples/sample_law_paper.md -t cn-law -o output/paper.docx

# 使用通用中文高校课程论文模板（cn-general）转换
md2papercc build examples/sample_law_paper.md -t cn-general

# 递归批量转换整个目录下的论文文稿
md2papercc batch ./papers -o ./docx_out -t cn-thesis --recursive
```

### 2. 单独运行排版与引注结构体检

```bash
md2papercc lint examples/sample_law_paper.md -t cn-law
```

### 3. 启动本地拖拽网页工作台

```bash
md2papercc ui
```

浏览器打开 `http://127.0.0.1:8765`，拖入 `.md` 论文文稿即可查看体检结果、在线微调 YAML 模板参数并导出 `.docx` 文档。

### 4. 定制你所在高校的 YAML 模板

无需改动 Python 代码，导出一份内置模板即可按学校教务或学院要求修改页边距、字体、行距与各级标题字号：

```bash
md2papercc templates --export cn-law -o my-school.yaml
md2papercc build paper.md -t my-school.yaml
```

## 内置预设模板一览

| 模板 ID | 适用场景 | 默认中西文字体 | 正文字号与行距 | 脚注体例 |
| :--- | :--- | :--- | :--- | :--- |
| `cn-general` | 通用中文高校课程论文 | 宋体 + Times New Roman（黑体标题） | 小四（12 pt），1.5 倍行距 | `1, 2, 3` 全文连续编号 |
| `cn-law` | 中文法学学术论文 | 等线 + Times New Roman | 小四（12 pt），固定值 22 磅 | `①②③` 每页重新编号 |
| `cn-thesis` | 中文高校本科/硕士学位论文 | 宋体 + Times New Roman（黑体居中章标题） | 小四（12 pt），固定值 20 磅 + 页眉 | `1, 2, 3` 每页重新编号 |
| `cn-humanities` | 中文人文社科期刊论文 | 宋体 + Times New Roman（黑体标题） | 小四（12 pt），1.5 倍行距 | `①②③` 每页重新编号 |
| `cn-clean` | 现代简洁读书报告与文献综述 | 等线 + Times New Roman | 11 pt，1.5 倍行距，无首行缩进 | `1, 2, 3` 全文连续编号 |

## 开发与自动化测试

```bash
pip install -e ".[dev]"
ruff check src tests
pytest -v
```

## 参与贡献

非常欢迎提交各高校、各学科的 YAML 预设模板或改进建议，具体步骤请参考 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 开源许可

本项目基于 [MIT License](LICENSE) 开源发布。
