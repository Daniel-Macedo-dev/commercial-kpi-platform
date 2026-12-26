"""The simulator knows nothing about the code that reads its files."""

import ast

from tests.simulator.helpers import ROOT

FORBIDDEN = {"pipeline", "src"}


def imported_packages(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module.split(".")[0]


def test_simulator_imports_nothing_from_pipeline_or_src():
    files = sorted((ROOT / "simulator").rglob("*.py"))

    assert {"__main__.py", "build.py", "world.py"} <= {path.name for path in files}
    for path in files:
        assert not FORBIDDEN & set(imported_packages(path)), path.name
