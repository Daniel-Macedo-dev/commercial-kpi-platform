"""The code that loads the data knows nothing about the program that made it, nor about its answers."""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GENERATED = {"__pycache__", "target", "logs", "dbt_packages"}
FORBIDDEN = re.compile(r"simulator|truth", re.IGNORECASE)


def source_files():
    for folder in ("pipeline", "warehouse"):
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and not GENERATED & set(path.relative_to(ROOT).parts):
                yield path


def test_nothing_imports_the_simulator_or_names_its_truth_file():
    files = list(source_files())

    assert {"files.py", "parsing.py", "contracts.py", "schema.py", "dbt_project.yml"} <= {path.name for path in files}
    assert [path.name for path in files if FORBIDDEN.search(path.read_text(encoding="utf-8"))] == []


@pytest.mark.parametrize(
    "line",
    [
        "import simulator",
        "from simulator.world import World",
        'importlib.import_module("simulator.truth")',
        'open("simulation/truth/truth.json")',
        'TRUTH_FILE = "x"',
    ],
)
def test_the_check_sees_each_way_to_name_them(line):
    assert FORBIDDEN.search(line)


def simulator_imports(source):
    """The imports of a Python source that reach the simulator, or the helpers of its tests."""
    found = []
    for node in ast.walk(ast.parse(source)):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [f"{node.module or ''}.{alias.name}" for alias in node.names]
        found += [name for name in names if "simulator" in name.split(".")]
    return found


def test_the_loader_tests_do_not_use_the_simulator():
    files = [ROOT / "tests" / "worked_example_files.py", *sorted((ROOT / "tests" / "pipeline").rglob("*.py"))]

    assert {"worked_example_files.py", "conftest.py", "test_file_load.py"} <= {path.name for path in files}
    found = {path.name: simulator_imports(path.read_text(encoding="utf-8")) for path in files}
    assert {name: imports for name, imports in found.items() if imports} == {}


@pytest.mark.parametrize(
    "line",
    [
        "import simulator",
        "import simulator.world as world",
        "from simulator import world",
        "from simulator.erp_files import HEADERS",
        "from tests.simulator.helpers import read_csv",
        "from tests import simulator",
        "def late():\n    import simulator",
    ],
)
def test_the_check_sees_each_way_to_import_it(line):
    assert simulator_imports(line)
