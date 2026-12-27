"""Every check of the Power BI project, without Power BI Desktop. See docs/power-bi.md.

    python powerbi/check.py [--root <folder with a powerbi/ folder>]

Needs Windows, Node.js (npx) and, the first time, access to GitHub and npm.
"""

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
TOOLS = REPOSITORY / "build" / "tools"
RULES = REPOSITORY / "powerbi" / "model_rules.json"
REFERENCES = REPOSITORY / "powerbi" / "check_references.py"

REPORT_PACKAGE = "@microsoft/powerbi-report-authoring-cli@0.5.0"
# Desktop writes report schema 3.5.0, and the address of that schema answers 404.
ACCEPTED_WARNING = re.compile(r"^WARNING \[PBIR_SCHEMA_UNREACHABLE\] ×1\s*\n[^\n]*report/3\.5\.0/schema\.json", re.M)
SUMMARY = re.compile(r"^(\d+) error\(s\), (\d+) warning\(s\)", re.M)

EDITOR_VERSION = "2.29.0"
EDITOR_URL = (
    f"https://github.com/TabularEditor/TabularEditor/releases/download/{EDITOR_VERSION}/TabularEditor.Portable.zip"
)
EDITOR_SHA256 = "c0d3a7abda4572baaf3aeedf9cb342ce7ad4d9840e6438d6b13df02267d308a4"


def run(command):
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    output = done.stdout + done.stderr
    print(output.strip(), flush=True)
    return done.returncode, output


def check_report(root):
    npx = shutil.which("npx")
    if npx is None:
        print("npx was not found: install Node.js")
        return False
    project = root / "powerbi" / "commercial-kpi.pbip"
    code, output = run([npx, "-y", REPORT_PACKAGE, "validate", "--format", "text", str(project)])
    return code == 0 and report_is_clean(output)


def report_is_clean(output):
    """True only for a summary that was read: no error, and no warning but the accepted one."""
    summary = SUMMARY.search(output)
    if not summary:
        print("the summary of the report validator could not be read")
        return False
    errors, warnings = map(int, summary.groups())
    return errors == 0 and (warnings == 0 or (warnings == 1 and bool(ACCEPTED_WARNING.search(output))))


def tabular_editor(tools=TOOLS):
    """The path of Tabular Editor, unpacked from a zip whose SHA-256 was verified in this call."""
    folder = tools / f"tabular-editor-{EDITOR_VERSION}"
    archive = folder / "TabularEditor.Portable.zip"
    if not archive.exists():
        folder.mkdir(parents=True, exist_ok=True)
        partial = archive.with_suffix(".part")
        urllib.request.urlretrieve(EDITOR_URL, partial)
        partial.replace(archive)
    found = hashlib.sha256(archive.read_bytes()).hexdigest()
    if found != EDITOR_SHA256:
        raise RuntimeError(f"wrong SHA-256 of {archive}: {found}, expected {EDITOR_SHA256}. Delete the file.")
    with zipfile.ZipFile(archive) as contents:
        contents.extractall(folder / "program")
    return folder / "program" / "TabularEditor.exe"


def check_model(root):
    try:
        editor = tabular_editor()
    except (OSError, RuntimeError, zipfile.BadZipFile) as error:
        print(error)
        return False
    model = root / "powerbi" / "commercial-kpi.SemanticModel" / "definition"
    code, output = run([str(editor), str(model), "-A", str(RULES), "-V"])
    return code == 0 and model_was_analyzed(output)


def model_was_analyzed(output):
    """Tabular Editor must say that it got as far as the rules, so a model it could not open never passes."""
    opened = "Loading model..." in output and "Running Best Practice Analyzer..." in output
    if not opened or "Error loading" in output:
        print("Tabular Editor did not analyse the model")
        return False
    return True


def check_references(root):
    code, _ = run([sys.executable, str(REFERENCES), "--root", str(root)])
    return code == 0


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=REPOSITORY, help="folder that holds the powerbi/ folder")
    root = parser.parse_args(arguments).root.resolve()
    sys.stdout.reconfigure(errors="replace")  # a Windows pipe cannot hold every character the tools print
    results = {}
    for name, check in (("report", check_report), ("model", check_model), ("references", check_references)):
        print(f"--- {name}", flush=True)
        results[name] = check(root)
    for name, passed in results.items():
        print(f"{name}: {'passed' if passed else 'FAILED'}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
