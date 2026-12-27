"""What the GitHub Issue says about a failed weekly run, read from the summary file of the pipeline."""

import argparse
import json
import sys
from pathlib import Path

SUBJECTS_SHOWN = 5


def failure_text(summary_path, workflow_step: str) -> str:
    """The pipeline's step and failed checks; the workflow step when the pipeline is not what failed."""
    failure = _pipeline_failure(summary_path)
    if failure is None:
        return f"The run failed at workflow step '{workflow_step}'."
    step, subjects_by_code = failure
    lines = [f"The pipeline failed at step '{step}'."]
    if not subjects_by_code:
        lines.append("No blocking check is listed as failed.")
        return "\n".join(lines)
    lines.append("Failed blocking checks:")
    for code, subjects in subjects_by_code.items():
        if not code:
            # A dbt test without a code in the list of checks: its subject is the name of the test.
            lines += [f"- test {name} (not in the list of checks)" for name in subjects]
            continue
        count = f"{len(subjects)} subject{'' if len(subjects) == 1 else 's'}"
        if len(subjects) > SUBJECTS_SHOWN:
            count += f", the first {SUBJECTS_SHOWN}"
        lines.append(f"- {code}: {count}: {', '.join(subjects[:SUBJECTS_SHOWN])}")
    return "\n".join(lines)


def _pipeline_failure(summary_path) -> tuple[str, dict[str, list[str]]] | None:
    """The failed step and the subjects of each check code, or None if the file does not report a failure."""
    try:
        summary = json.loads(Path(summary_path).read_text(encoding="utf-8"))
        if summary["status"] != "failed":
            return None
        step, checks = _one_line(summary["step"]), summary["failed_checks"]
        if not step or not isinstance(checks, list):
            return None
        subjects_by_code: dict[str, list[str]] = {}
        for check in checks:
            subjects_by_code.setdefault(_one_line(check["check_code"]), []).append(_one_line(check["subject"]))
        return step, subjects_by_code
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


def _one_line(value) -> str:
    if not isinstance(value, str):
        raise TypeError("expected text")
    return " ".join(value.split())


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Print why a weekly run failed.")
    parser.add_argument("--summary-file", required=True)
    parser.add_argument("--workflow-step", required=True)
    arguments = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    print(failure_text(arguments.summary_file, arguments.workflow_step))


if __name__ == "__main__":
    main()
