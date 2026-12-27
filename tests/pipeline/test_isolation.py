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


# The CRM loader is tested against the real app of the API; that needs these two modules and nothing else.
ALLOWED_IMPORTS = {"tests/pipeline/test_crm_load.py": ("simulator.crm_api", "simulator.build")}


def forbidden_imports(path, source):
    """The simulator imports of a file, named from the root of the repository, that it may not have."""
    allowed = ALLOWED_IMPORTS.get(path, ())
    return [
        name
        for name in simulator_imports(source)
        if not any(name == module or name.startswith(f"{module}.") for module in allowed)
    ]


def test_the_loader_tests_do_not_use_the_simulator():
    files = [ROOT / "tests" / "worked_example_files.py", *sorted((ROOT / "tests" / "pipeline").rglob("*.py"))]

    assert {"worked_example_files.py", "conftest.py", "test_file_load.py"} <= {path.name for path in files}
    names = {path: path.relative_to(ROOT).as_posix() for path in files}
    found = {name: forbidden_imports(name, path.read_text(encoding="utf-8")) for path, name in names.items()}
    assert {name: imports for name, imports in found.items() if imports} == {}


def test_only_the_crm_load_test_may_import_the_api_and_its_world():
    crm_load = "tests/pipeline/test_crm_load.py"
    needed = "from simulator.build import build_world\nfrom simulator.crm_api import create_app"

    assert forbidden_imports(crm_load, needed) == []
    for other in ("tests/pipeline/test_file_load.py", "tests/pipeline/more/test_crm_load.py",
                  "tests/worked_example_files.py", "pipeline/crm.py"):  # fmt: skip
        assert len(forbidden_imports(other, needed)) == 2
    for line in (
        "import simulator",
        "from simulator import world",
        "from simulator import *",
        "from simulator.truth import build_truth",
        "from simulator.build_more import x",
        "from tests.simulator.helpers import read_csv",
        "from tests.simulator import crm_api",
    ):
        assert forbidden_imports(crm_load, line), line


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
