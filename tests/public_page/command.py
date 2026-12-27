"""Small truth files, and ``python -m public_page`` run on them."""

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The date of the build of the worked example.
AS_OF = date(2026, 4, 27)


def command(truth, output, *, options=(), **variables):
    return subprocess.run(
        [sys.executable, "-m", "public_page", "--truth", str(truth), "--output", str(output), *options],
        cwd=ROOT,
        env=os.environ | variables,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def stops(truth, output, words, *, options=(), **variables):
    """The command ends with a message that has ``words``, exit code 1, and writes nothing."""
    result = command(truth, output, options=options, **variables)

    assert result.returncode == 1, result.stdout + result.stderr
    assert words in result.stderr
    assert "Traceback" not in result.stderr
    assert not output.exists()


def report(code, **keys):
    return {"code": code, **keys}


def planted(fault, *reports):
    return {"fault": fault, "keys": {}, "reports": list(reports)}


def total(month, net_sales, units=1):
    empty = {"discounts": "0.00", "taxes": "0.00", "returns": "0.00"}
    return {"month": month, "gross_sales": net_sales, **empty, "net_sales": net_sales, "units": units}


def write_truth(folder, content):
    """``content`` as the truth file of ``folder``; a text is written as it is."""
    path = folder / "truth.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path
