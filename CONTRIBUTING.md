# Contributing to Md2PaperCC

Thank you for helping make academic formatting less painful for university students and researchers!

## Contribute a University YAML Template in 3 Minutes

One of the most valuable contributions to `Md2PaperCC` is adding clean, verified YAML presets for specific universities, faculties, or academic disciplines.

1. Export an existing template as your starting point:
   ```bash
   md2papercc templates --export cn-general -o src/md2papercc/templates/<template-id>.yaml
   ```
2. Update the `id`, `name`, `description`, `page` margins, `fonts`, `typography`, `headings`, and `footnotes` fields according to your institution's official formatting manual.
3. Verify your template against the sample paper and test suite:
   ```bash
   md2papercc build examples/sample_law_paper.md -t <template-id> -o output/test.docx
   ruff check src tests
   pytest -v
   ```
4. Open a Pull Request describing the institution or academic style guide your template follows (please do **not** include personal student IDs or copyrighted unpublished manuscripts in sample files).

## Code Contributions

- Target Python **3.10+**.
- Keep dependencies minimal and pure-Python / prebuilt-wheel friendly (`python-docx`, `lxml`, `markdown-it-py`, `pydantic`, `typer`, `fastapi`).
- Ensure `ruff check src tests` passes with zero warnings and add OpenXML assertions in `tests/` for any Word generation change.
