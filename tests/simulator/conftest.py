import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.simulator.helpers import run_command


@dataclass(frozen=True)
class Run:
    out: Path
    seconds: float


@pytest.fixture(scope="session")
def default_run(tmp_path_factory):
    """`python -m simulator` with no arguments: seed 42, as of 2026-12-21, into `simulation/`."""
    folder = tmp_path_factory.mktemp("default")
    started = time.perf_counter()
    run_command(folder)
    return Run(folder / "simulation", time.perf_counter() - started)
