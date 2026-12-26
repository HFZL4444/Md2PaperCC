"""Integration tests for the Typer CLI and FastAPI Web Studio endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from md2papercc.cli import app as cli_app
from md2papercc.web.app import app as web_app

runner = CliRunner()
client = TestClient(web_app)


def test_cli_templates_lint_and_build(tmp_path: Path) -> None:
    res_list = runner.invoke(cli_app, ["templates"])
    assert res_list.exit_code == 0
    assert "cn-general" in res_list.stdout
    assert "cn-law" in res_list.stdout

    exported_yaml = tmp_path / "my-school.yaml"
    res_exp = runner.invoke(
        cli_app, ["templates", "--export", "cn-law", "--output", str(exported_yaml)]
    )
    assert res_exp.exit_code == 0
    assert exported_yaml.is_file()

    md_file = tmp_path / "paper.md"
    md_file.write_text(
        "# 一、导言\n\n正文段落引用[^1]。\n\n[^1]: 测试引注来源。\n",
        encoding="utf-8",
    )

    res_lint = runner.invoke(cli_app, ["lint", str(md_file), "-t", "cn-law"])
    assert res_lint.exit_code == 0

    out_docx = tmp_path / "paper.docx"
    res_build = runner.invoke(
        cli_app, ["build", str(md_file), "-t", str(exported_yaml), "-o", str(out_docx)]
    )
    assert res_build.exit_code == 0
    assert out_docx.is_file()
    assert out_docx.stat().st_size > 2000

    # Test batch directory conversion
    batch_in = tmp_path / "papers"
    batch_out = tmp_path / "docx_out"
    (batch_in / "sub").mkdir(parents=True)
    (batch_in / "README.md").write_text("# Ignore me\n", encoding="utf-8")
    (batch_in / "ch1.md").write_text("# 一、第一章\n\n正文一。\n", encoding="utf-8")
    (batch_in / "sub" / "ch2.md").write_text("# 二、第二章\n\n正文二。\n", encoding="utf-8")

    res_batch = runner.invoke(
        cli_app,
        ["batch", str(batch_in), "-o", str(batch_out), "-t", "cn-thesis", "--recursive"],
    )
    assert res_batch.exit_code == 0
    assert (batch_out / "ch1.docx").is_file()
    assert (batch_out / "sub" / "ch2.docx").is_file()
    assert not (batch_out / "README.docx").exists()


def test_web_studio_endpoints() -> None:
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "Md2PaperCC" in r_home.text

    r_tmpls = client.get("/api/templates")
    assert r_tmpls.status_code == 200
    tmpl_ids = {t["id"] for t in r_tmpls.json()["templates"]}
    assert {"cn-general", "cn-law", "cn-clean"}.issubset(tmpl_ids)

    r_sample = client.get("/api/sample")
    assert r_sample.status_code == 200
    sample_md = r_sample.json()["markdown"]

    r_lint = client.post(
        "/api/lint", json={"markdown": sample_md, "template": "cn-law"}
    )
    assert r_lint.status_code == 200
    lint_data = r_lint.json()
    assert lint_data["counts"]["error"] == 0
    assert lint_data["stats"]["footnotes"] == 3
    assert lint_data["stats"]["tables"] == 1

    r_conv = client.post(
        "/api/convert",
        json={
            "markdown": sample_md,
            "template": "cn-law",
            "filename": "示例论文.docx",
        },
    )
    assert r_conv.status_code == 200
    assert r_conv.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert r_conv.content[:2] == b"PK"
