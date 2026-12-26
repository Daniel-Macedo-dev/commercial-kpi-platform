"""`python -m simulator`: write the landing files and the truth file."""

import argparse
import shutil
import sys
from datetime import date
from pathlib import Path

from simulator.build import build_world, parse_faults
from simulator.erp_files import plan_erp_files, write_erp_files
from simulator.targets_file import plan_target_files, write_target_files
from simulator.truth import build_truth, write_truth


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _may_write(out: Path) -> bool:
    """A missing folder, an empty one or a previous output of this command."""
    if not out.exists():
        return True
    if not out.is_dir():
        return False
    if not any(out.iterdir()):
        return True
    # A link to the truth file of another folder says nothing about what this folder holds.
    truth = out / "truth" / "truth.json"
    return truth.is_file() and not _is_link(truth.parent) and not _is_link(truth)


def _clear(folder: Path) -> None:
    # The truth folder goes last: if a deletion fails, this is still known as a previous output.
    for child in sorted(folder.iterdir(), key=lambda path: (path.name == "truth", path.name)):
        # A link is removed itself; what it points to is not ours to delete.
        if child.is_junction():
            child.rmdir()
        elif child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m simulator", description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("simulation"), help="output folder (default: %(default)s)")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 21), help="default: %(default)s")
    parser.add_argument("--seed", type=int, default=42, help="default: %(default)s")
    parser.add_argument("--faults", default="", help="`F2,F6`, or `all` for every fault except F4 (default: none)")
    arguments = parser.parse_args(argv)
    out: Path = arguments.out

    try:
        faults = parse_faults(arguments.faults)
    except ValueError as error:
        print(f"{error}. Nothing was changed.", file=sys.stderr)
        return 1

    try:
        # Resolved once: `missing/..` must be checked and written as the same folder on every system.
        out = out.resolve()
        if not _may_write(out):
            print(f"{out} is not an empty folder or a previous output. Nothing was changed.", file=sys.stderr)
            return 1
        world = build_world(arguments.seed, arguments.as_of, faults)
        out.mkdir(parents=True, exist_ok=True)
        _clear(out)
        # The truth file comes first, so an interrupted run can be run again.
        write_truth(build_truth(world, faults), out)
        landing = out / "landing"
        landing.mkdir()
        write_erp_files(plan_erp_files(world), landing)
        write_target_files(plan_target_files(world), landing)
    except OSError as error:
        print(f"Could not write to {out}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
