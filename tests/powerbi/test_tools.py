"""The whole check, with its two tools. The planted errors run only with KPI_POWERBI_TOOLS=1."""

import importlib.util
import os
import shutil
import subprocess
import sys

import pytest

from tests.powerbi import project as p

spec = importlib.util.spec_from_file_location("powerbi_check", p.REPOSITORY / "powerbi" / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

with_tools = pytest.mark.skipif(os.environ.get("KPI_POWERBI_TOOLS") != "1", reason="KPI_POWERBI_TOOLS is not 1")


def test_a_wrong_zip_hash_stops_the_check(tmp_path, monkeypatch):
    folder = tmp_path / f"tabular-editor-{check.EDITOR_VERSION}"
    folder.mkdir()
    (folder / "TabularEditor.Portable.zip").write_bytes(b"not the release")

    def no_network(*arguments):
        raise AssertionError("nothing is downloaded when the zip is there")

    monkeypatch.setattr(check.urllib.request, "urlretrieve", no_network)
    with pytest.raises(RuntimeError, match="wrong SHA-256"):
        check.tabular_editor(tmp_path)
    assert not (folder / "program").exists()


WARNING = (
    "WARNING [PBIR_SCHEMA_UNREACHABLE] ×1\n"
    '  JSON Schema "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/{}/schema.json"'
    " could not be fetched\n"
)


@pytest.mark.parametrize(
    ("output", "clean"),
    [
        ("0 error(s), 0 warning(s); result=succeeded", True),
        (WARNING.format("3.5.0") + "0 error(s), 1 warning(s); result=succeededWithWarnings", True),
        (WARNING.format("9.9.9") + "0 error(s), 1 warning(s); result=succeededWithWarnings", False),
        ("WARNING [OTHER] ×1\n  x\n0 error(s), 1 warning(s)", False),
        (WARNING.format("3.5.0") + "WARNING [OTHER] ×1\n  x\n0 error(s), 2 warning(s)", False),
        ("1 error(s), 0 warning(s); result=failed", False),
        ("something else", False),
    ],
)
def test_only_the_accepted_warning_passes(output, clean):
    assert check.report_is_clean(output) is clean


def test_a_model_that_was_not_opened_never_passes():
    assert not check.model_was_analyzed("Loading model...\nError loading file: bad")
    assert not check.model_was_analyzed("")


def test_git_keeps_the_bytes_of_a_workbook():
    command = ["git", "check-attr", "text", "--", "powerbi/what_if_targets.xlsx"]
    done = subprocess.run(command, cwd=p.REPOSITORY, capture_output=True, text=True, check=True)
    assert done.stdout.strip().endswith(": text: unset"), done.stdout


def test_git_keeps_the_bytes_of_the_report_to_download():
    # The rule that gives the files of powerbi/ their line endings must not reach a .pbix.
    command = ["git", "check-attr", "text", "diff", "--", "powerbi/download/commercial-kpi.pbix"]
    done = subprocess.run(command, cwd=p.REPOSITORY, capture_output=True, text=True, check=True)
    text, diff = done.stdout.strip().splitlines()
    assert text.endswith(": text: unset") and diff.endswith(": diff: unset"), done.stdout


def test_a_copy_of_the_project_leaves_the_pbix_out(tmp_path, monkeypatch):
    # A test that plants a name differing only in case would overwrite a copied .pbix on Windows and keep its name.
    download = tmp_path / "source" / "powerbi" / "download"
    download.mkdir(parents=True)
    (download / "commercial-kpi.pbix").write_bytes(b"PK")
    (download / "kept.txt").write_bytes(b"kept")
    monkeypatch.setattr(p, "REPOSITORY", tmp_path / "source")
    copy = p.copy_project(tmp_path / "copy")
    assert [path.name for path in (copy / "powerbi" / "download").iterdir()] == ["kept.txt"]


@pytest.fixture
def root(tmp_path):
    return p.copy_project(tmp_path)


def full_check(root):
    command = [sys.executable, str(p.REPOSITORY / "powerbi" / "check.py"), "--root", str(root)]
    done = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=600)
    return done.returncode, done.stdout + done.stderr


def assert_fails(root, *words):
    code, out = full_check(root)
    assert code == 1, out
    for word in words:
        assert word in out, out


@with_tools
def test_the_unchanged_copy_passes(root):
    code, out = full_check(root)
    assert code == 0, out


@with_tools
def test_report_file_that_does_not_parse(root):
    p.write(root, p.CARD, p.read(root, p.CARD)[:-2])
    assert_fails(root, "report: FAILED", "visual.json: cannot be read as JSON")


@with_tools
def test_model_file_that_does_not_parse(root):
    p.replace(root, p.TABLE, "\tcolumn product_code\n", "\tcolum product_code\n")
    assert_fails(root, "model: FAILED", "Error loading", "dim_product")


@with_tools
def test_measure_with_a_missing_name(root):
    p.add_to_table(root, "\tmeasure Bad = [Ghost]\n\t\tformatString: 0\n")
    assert_fails(root, "references: FAILED", "measure 'Bad' uses a name that does not exist: '[Ghost]'")


@with_tools
def test_relationship_with_a_missing_name(root):
    p.add_relationship(root, "dim_product.ghost", "dim_product.name")
    assert_fails(root, "model: FAILED", "references: FAILED", "'dim_product.ghost'")


@with_tools
def test_visual_with_a_missing_name(root):
    p.replace(root, p.CARD, '"Property": "Year to Date"', '"Property": "Ghost"')
    assert_fails(root, "references: FAILED", "uses a measure that does not exist: 'Key Measures.Ghost'")


@with_tools
def test_missing_page(root):
    shutil.rmtree(root / p.PAGE)
    assert_fails(root, "report: FAILED", "missing page 'Resultado contra a meta'")


@with_tools
def test_extra_page(root):
    p.add_page(root, "extra", "Extra page")
    assert_fails(root, "references: FAILED", "unexpected page 'Extra page'")


@with_tools
def test_local_path(root):
    p.write(root, p.EXPRESSIONS, p.read(root, p.EXPRESSIONS) + '\nexpression File = "C:\\data\\a.csv"\n')
    assert_fails(root, "references: FAILED", "expressions.tmdl: holds a local path")


@with_tools
def test_another_server(root):
    p.replace(root, p.EXPRESSIONS, "127.0.0.1:36432", "db.example.com:5432")
    assert_fails(root, "references: FAILED", "names a server other than 127.0.0.1: 'db.example.com'")


@with_tools
def test_password(root):
    p.replace(root, p.TABLE, "Server, Database)", 'Server, Database, [Password="abc"])')
    assert_fails(root, "references: FAILED", "holds a password")


@with_tools
def test_a_rule_of_severity_3_stops_the_check(root):
    p.add_to_table(root, "\tmeasure Bad = COUNTA([name])\n\t\tformatString: 0\n")
    assert_fails(root, "model: FAILED", "Column references should be fully qualified")
