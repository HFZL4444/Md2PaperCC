"""Command-line interface for Md2PaperCC."""

from __future__ import annotations

import json
import webbrowser
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

from md2papercc import __version__
from md2papercc.config import TEMPLATES_DIR, list_builtin_templates, load_template
from md2papercc.docx_builder import convert_markdown_file
from md2papercc.linter import lint_markdown
from md2papercc.parser import parse_markdown

app = typer.Typer(
    name="md2papercc",
    help="Md2PaperCC: Declarative Markdown-to-DOCX formatter for Chinese university academic papers.",
    add_completion=False,
    no_args_is_help=True,
)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"Md2PaperCC v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool | None,
        typer.Option("--version", "-V", callback=_version_callback, is_eager=True, help="Show version and exit."),
    ] = None,
) -> None:
    """Md2PaperCC CLI entrypoint."""


@app.command("build")
def build_cmd(
    input_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True, help="Input Markdown (.md) file.")],
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Output Word (.docx) file path.")] = None,
    template: Annotated[str, typer.Option("--template", "-t", help="Built-in template ID (e.g. cn-general, cn-law) or path to YAML.")] = "cn-general",
    strict: Annotated[bool, typer.Option("--strict", help="Abort conversion if any lint error is detected.")] = False,
) -> None:
    """Convert an academic Markdown paper into a formatted Word (.docx) document."""
    try:
        tmpl = load_template(template)
    except Exception as exc:
        typer.secho(f"Error loading template: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc

    md_text = input_file.read_text(encoding="utf-8")
    issues = lint_markdown(md_text, template=tmpl)
    errors = [i for i in issues if i.severity == "error"]

    for issue in issues:
        color = typer.colors.RED if issue.severity == "error" else typer.colors.YELLOW
        typer.secho(
            f"[{issue.severity.upper()}] L{issue.line} ({issue.code}): {issue.message}",
            fg=color,
        )

    if strict and errors:
        typer.secho(
            f"Aborted due to {len(errors)} lint error(s) in --strict mode.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    out_path = convert_markdown_file(input_file, output_path=output, template=tmpl)
    parsed = parse_markdown(md_text, strip_cjk_punct_space=tmpl.typography.strip_cjk_punct_space)
    typer.secho(
        f"Built {out_path}  (template={tmpl.id}, blocks={len(parsed.blocks)}, footnotes={len(parsed.footnotes)})",
        fg=typer.colors.GREEN,
    )


@app.command("lint")
def lint_cmd(
    input_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True, help="Input Markdown (.md) file.")],
    template: Annotated[str, typer.Option("--template", "-t", help="Template ID or YAML path.")] = "cn-general",
    as_json: Annotated[bool, typer.Option("--json", help="Output lint results as JSON.")] = False,
) -> None:
    """Check Markdown source for CJK punctuation, quote pairing, and footnote issues."""
    try:
        tmpl = load_template(template)
    except Exception as exc:
        typer.secho(f"Error loading template: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc

    md_text = input_file.read_text(encoding="utf-8")
    issues = lint_markdown(md_text, template=tmpl)

    if as_json:
        typer.echo(json.dumps([i.to_dict() for i in issues], ensure_ascii=False, indent=2))
    elif not issues:
        typer.secho("No typography or citation structure issues found.", fg=typer.colors.GREEN)
    else:
        for issue in issues:
            color = typer.colors.RED if issue.severity == "error" else typer.colors.YELLOW
            typer.secho(
                f"[{issue.severity.upper()}] L{issue.line} ({issue.code}): {issue.message}",
                fg=color,
            )

    if any(i.severity == "error" for i in issues):
        raise typer.Exit(code=1)


@app.command("templates")
def templates_cmd(
    export_id: Annotated[str | None, typer.Option("--export", "-e", help="Export a built-in template YAML to customize.")] = None,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Destination YAML path when using --export.")] = None,
) -> None:
    """List built-in academic templates or export a starter YAML template."""
    if export_id:
        src_yaml = TEMPLATES_DIR / f"{export_id}.yaml"
        if not src_yaml.is_file():
            typer.secho(f"Built-in template '{export_id}' not found.", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=2)
        content = src_yaml.read_text(encoding="utf-8")
        if output:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(content, encoding="utf-8")
            typer.secho(f"Exported template '{export_id}' -> {output}", fg=typer.colors.GREEN)
        else:
            typer.echo(content)
        return

    for tmpl in list_builtin_templates():
        typer.echo(f"{tmpl.id:<12}  {tmpl.name}")
        typer.echo(f"              {tmpl.description}")


@app.command("batch")
def batch_cmd(
    input_dir: Annotated[Path, typer.Argument(exists=True, file_okay=False, readable=True, help="Directory containing Markdown (.md) papers.")],
    output_dir: Annotated[Path | None, typer.Option("--output-dir", "-o", help="Output directory for generated .docx files.")] = None,
    template: Annotated[str, typer.Option("--template", "-t", help="Built-in template ID or path to YAML.")] = "cn-general",
    recursive: Annotated[bool, typer.Option("--recursive", "-r", help="Recursively convert .md files in subdirectories.")] = False,
    strict: Annotated[bool, typer.Option("--strict", help="Skip files with lint errors and exit non-zero if any fail.")] = False,
) -> None:
    """Batch-convert all Markdown papers in a directory into formatted Word (.docx) files."""
    try:
        tmpl = load_template(template)
    except Exception as exc:
        typer.secho(f"Error loading template: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc

    pattern = "**/*.md" if recursive else "*.md"
    md_files = sorted(
        p for p in input_dir.glob(pattern)
        if p.is_file() and p.name.upper() not in {"README.MD", "CONTRIBUTING.MD", "CHANGELOG.MD"}
    )
    if not md_files:
        typer.secho(f"No Markdown paper files found in {input_dir}.", fg=typer.colors.YELLOW)
        return

    target_root = output_dir if output_dir is not None else input_dir
    built = 0
    failed = 0

    for md_file in md_files:
        rel = md_file.relative_to(input_dir)
        out_path = (target_root / rel).with_suffix(".docx")
        md_text = md_file.read_text(encoding="utf-8")
        issues = lint_markdown(md_text, template=tmpl)
        errors = [i for i in issues if i.severity == "error"]

        if strict and errors:
            failed += 1
            typer.secho(
                f"[SKIP] {rel}: {len(errors)} lint error(s) in --strict mode",
                fg=typer.colors.RED,
            )
            continue

        convert_markdown_file(md_file, output_path=out_path, template=tmpl)
        built += 1
        typer.secho(f"[OK] {rel} -> {out_path}", fg=typer.colors.GREEN)

    typer.echo(f"Batch complete: {built} converted, {failed} skipped (template={tmpl.id}).")
    if strict and failed > 0:
        raise typer.Exit(code=1)


@app.command("ui")
def ui_cmd(
    host: Annotated[str, typer.Option("--host", help="Bind host address.")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", "-p", help="Bind port.")] = 8765,
    no_open: Annotated[bool, typer.Option("--no-open", help="Do not open browser automatically.")] = False,
) -> None:
    """Launch the minimalist local drag-and-drop Web Studio."""
    url = f"http://{host}:{port}"
    typer.secho(f"Md2PaperCC Studio running at {url}", fg=typer.colors.GREEN)
    if not no_open:
        webbrowser.open(url)
    uvicorn.run("md2papercc.web.app:app", host=host, port=port, log_level="warning")
