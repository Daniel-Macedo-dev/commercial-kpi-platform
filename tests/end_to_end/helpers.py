"""Simulated deliveries, the simulated CRM as a process, and ``python -m pipeline`` on both."""

import contextlib
import json
import socket
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import httpx2

from simulator.__main__ import main as simulate

ROOT = Path(__file__).resolve().parents[2]
SEED = 42
# Every fault but F4, which rejects a file.
FAULTS = "all"


def free_port():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


def simulated(folder, as_of, faults=FAULTS):
    """The simulated files below ``folder``: the landing folder and the truth about it."""
    arguments = ["--out", str(folder), "--as-of", as_of.isoformat(), "--seed", str(SEED), "--faults", faults]
    assert simulate(arguments) == 0
    return folder / "landing", json.loads((folder / "truth" / "truth.json").read_text(encoding="utf-8"))


@contextlib.contextmanager
def crm_api(as_of, log, faults=""):
    """The URL of the simulated CRM. Its output goes to a file: a pipe that nobody reads would stop it."""
    port = free_port()
    command = [sys.executable, "-m", "simulator.crm_api", "--port", str(port), "--seed", str(SEED)]
    command += ["--as-of", as_of.isoformat(), "--faults", faults]
    url = f"http://127.0.0.1:{port}"
    with open(log, "w", encoding="utf-8") as output:
        process = subprocess.Popen(command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 60
            while True:
                assert process.poll() is None and time.monotonic() < deadline, log.read_text(encoding="utf-8")
                with contextlib.suppress(httpx2.HTTPError):
                    if httpx2.get(f"{url}/health", timeout=1).status_code == 200:
                        break
                time.sleep(0.2)
            yield url
        finally:
            process.kill()
            process.wait()


def command(landing, url, as_of=None, summary=None):
    arguments = [sys.executable, "-m", "pipeline", "--landing", str(landing), "--crm-url", url]
    if as_of is not None:
        arguments += ["--as-of", as_of.isoformat()]
    if summary is not None:
        arguments += ["--summary-file", str(summary)]
    return arguments


def pipeline(landing, url, as_of=None, summary=None, env=None):
    return subprocess.run(
        command(landing, url, as_of, summary),
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


AS_OF = date(2026, 12, 21)
