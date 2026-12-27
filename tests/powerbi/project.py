"""Copies of the Power BI project, and the errors the tests plant in them."""

import json
import shutil
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
MODEL = "powerbi/commercial-kpi.SemanticModel/definition"
PAGES = "powerbi/commercial-kpi.Report/definition/pages"
PAGE = f"{PAGES}/936448cf28084890a71f"
CARD = f"{PAGE}/visuals/bd4764462b104940b2fc/visual.json"
TABLE_VISUAL = f"{PAGE}/visuals/b070ab3df9d94640a03e/visual.json"
TABLE = f"{MODEL}/tables/dim_product.tmdl"
EXPRESSIONS = f"{MODEL}/expressions.tmdl"


def copy_project(folder: Path) -> Path:
    shutil.copytree(REPOSITORY / "powerbi", folder / "powerbi", ignore=shutil.ignore_patterns("__pycache__", ".pbi"))
    return folder


def write(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))


def read(root: Path, name: str) -> str:
    return (root / name).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def replace(root: Path, name: str, old: str, new: str) -> None:
    text = read(root, name)
    assert old in text, f"{old!r} is not in {name}"
    write(root, name, text.replace(old, new, 1))


def change_json(root: Path, name: str, change) -> None:
    data = json.loads(read(root, name))
    change(data)
    write(root, name, json.dumps(data, indent=2))


def add_to_table(root: Path, block: str) -> None:
    """Puts TMDL objects, indented with tabs, before the first column of dim_product."""
    replace(root, TABLE, "\tcolumn product_code\n", f"{block}\n\tcolumn product_code\n")


def add_relationship(root: Path, from_column: str, to_column: str) -> None:
    append_relationships(root, f"relationship planted\n\tfromColumn: {from_column}\n\ttoColumn: {to_column}\n")


def append_relationships(root: Path, block: str) -> None:
    """Adds relationships after those of the project, which stay."""
    name = f"{MODEL}/relationships.tmdl"
    present = read(root, name) + "\n" if (root / name).exists() else ""
    write(root, name, present + block)


def add_page(root: Path, folder: str, display_name: str) -> None:
    page = json.loads(read(root, f"{PAGE}/page.json")) | {"name": folder, "displayName": display_name}
    write(root, f"{PAGES}/{folder}/page.json", json.dumps(page, indent=2))
    change_json(root, f"{PAGES}/pages.json", lambda data: data["pageOrder"].append(folder))
