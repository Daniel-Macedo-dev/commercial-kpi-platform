"""Runs the real report/alert.sh against a fake `gh` that keeps the Issue and the label in a file."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ALERT = Path(__file__).resolve().parents[2] / "report" / "alert.sh"
RUN_URL = "https://example.invalid/actions/runs/1"
FAILURE_TEXT = "The pipeline failed at step 'checks'.\nFailed blocking checks:\n- ROW_BALANCE: 1 subject: a|1"

FAKE_GH = r'''
import json
import os
import sys
from pathlib import Path

state_file = Path(os.environ["FAKE_GH_STATE"])
state = json.loads(state_file.read_text(encoding="utf-8"))
arguments = sys.argv[1:]
command = " ".join(arguments[:2])
rest = arguments[2:]
body = sys.stdin.buffer.read().decode("utf-8") if "--body-file" in rest else None
state["calls"].append(command)


def save():
    state_file.write_text(json.dumps(state), encoding="utf-8")


def fail(message):
    save()
    print(message, file=sys.stderr)
    sys.exit(1)


def option(name):
    return rest[rest.index(name) + 1]


if command == os.environ.get("FAKE_GH_FAIL"):
    fail("HTTP 502")
if command == "issue list":
    # --label and --search are both answered by the search index, which is late.
    wanted = 'map(select(any(.labels[]; .name == "weekly-run"))) | .[0].number // empty'
    if "--label" in rest or "--search" in rest or option("--json") != "number,labels" or option("--jq") != wanted:
        fail("unexpected arguments of issue list")
    listed = [issue for issue in state["issues"] if issue["state"] == option("--state")][: int(option("--limit"))]
    labelled = [issue for issue in listed if "weekly-run" in issue["labels"]]
    if labelled:
        sys.stdout.buffer.write(f"{labelled[0]['number']}\n".encode())
elif command == "label create":
    if rest[0] in state["labels"] and "--force" not in rest:
        fail("label already exists")
    if rest[0] not in state["labels"]:
        state["labels"].append(rest[0])
elif command == "issue create":
    if option("--label") not in state["labels"]:
        fail("could not add label: not found")
    issue = {"number": len(state["issues"]) + 7, "title": option("--title"), "labels": [option("--label")]}
    state["issues"].append(issue | {"state": "open", "body": body, "comments": []})
elif command in ("issue comment", "issue close"):
    issue = next(issue for issue in state["issues"] if str(issue["number"]) == rest[0])
    if command == "issue close":
        issue["state"] = "closed"
    else:
        issue["comments"].append(body)
else:
    fail("unexpected command")
save()
'''


def find_bash() -> str:
    """Git's bash on Windows (the `bash` on PATH there can be another system's), the system one elsewhere."""
    if os.name != "nt":
        bash = shutil.which("bash")
    else:
        git = shutil.which("git")
        folders = Path(git).resolve().parents[:3] if git else []
        candidates = [folder / "bin" / "bash.exe" for folder in folders]
        bash = next((str(candidate) for candidate in candidates if candidate.is_file()), None)
    assert bash, "these tests need bash"
    return bash


class Repository:
    """A repository as `gh` sees it, held by the fake."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.bin = folder / "bin"
        self.bin.mkdir()
        (folder / "gh-config").mkdir()
        wrapper = self.bin / "gh"
        wrapper.write_text(
            '#!/usr/bin/env bash\nexec "$FAKE_GH_PYTHON" "$FAKE_GH_SCRIPT" "$@"\n', encoding="utf-8", newline="\n"
        )
        wrapper.chmod(0o755)
        (folder / "fake_gh.py").write_text(FAKE_GH, encoding="utf-8")
        self.state_file = folder / "state.json"
        self.write({"calls": [], "labels": [], "issues": []})

    def write(self, state):
        self.state_file.write_text(json.dumps(state), encoding="utf-8")

    @property
    def state(self):
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def run(
        self, result, *, publish="skipped", as_of="2026-04-27", failure_text="", fail="", unset=(), run_url=RUN_URL
    ):
        env = {
            name: value
            for name, value in os.environ.items()
            if not name.upper().startswith(("GH_", "GITHUB_", "BASH_FUNC_")) and name.upper() != "BASH_ENV"
        }
        env |= {
            "RUN_RESULT": result,
            "PUBLISH_RESULT": publish,
            "AS_OF": as_of,
            "FAILURE_TEXT": failure_text,
            "RUN_URL": run_url,
            "GH_TOKEN": "bogus",
            "GH_REPO": "example/repository",
            "GH_CONFIG_DIR": str(self.folder / "gh-config"),
            "HOME": str(self.folder),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "MSYS_NO_PATHCONV": "1",
            "MSYS2_ARG_CONV_EXCL": "*",
            "FAKE_GH_PYTHON": Path(sys.executable).as_posix(),
            "FAKE_GH_SCRIPT": (self.folder / "fake_gh.py").as_posix(),
            "FAKE_GH_STATE": str(self.state_file),
            "FAKE_GH_FAIL": fail,
        }
        for name in unset:
            del env[name]
        # PATH is set inside bash because Git's launcher puts its own folders first. Exit 97: `gh` is not the fake.
        start = (
            'fake="$(cd "$1" && pwd)"; export PATH="$fake:$PATH"; '
            '[ "$(command -v gh)" = "$fake/gh" ] || exit 97; exec "$BASH" "$2"'
        )
        done = subprocess.run(
            [find_bash(), "--noprofile", "--norc", "-c", start, "_", self.bin.as_posix(), ALERT.as_posix()],
            cwd=self.folder,
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert done.returncode != 97, "the fake gh is not the one bash resolves"
        return done


@pytest.fixture
def repository(tmp_path):
    return Repository(tmp_path)


def succeed(repository, result, **values):
    done = repository.run(result, **values)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return repository.state


def test_a_first_failure_opens_one_issue_with_its_label(repository):
    state = succeed(repository, "failure", failure_text=FAILURE_TEXT)

    assert state["labels"] == ["weekly-run"]
    [issue] = state["issues"]
    assert (issue["title"], issue["labels"], issue["state"]) == ("Weekly run failed", ["weekly-run"], "open")
    assert "2026-04-27" in issue["body"]
    assert FAILURE_TEXT in issue["body"]
    assert RUN_URL in issue["body"]
    assert "before it could say why" not in issue["body"]


def test_two_failures_and_a_good_run_use_one_issue(repository):
    succeed(repository, "failure", failure_text=FAILURE_TEXT)
    state = succeed(repository, "cancelled", as_of="2026-05-04", failure_text="The second failure.")

    [issue] = state["issues"]
    assert issue["state"] == "open"
    [comment] = issue["comments"]
    assert "2026-05-04" in comment and "The second failure." in comment and RUN_URL in comment

    state = succeed(repository, "success", as_of="2026-05-11")

    [issue] = state["issues"]
    assert issue["state"] == "closed"
    assert "2026-05-11" in issue["comments"][-1] and RUN_URL in issue["comments"][-1]
    assert state["calls"].count("issue create") == 1
    assert state["calls"][-2:] == ["issue comment", "issue close"]


def test_a_good_run_with_an_issue_open_closes_it(repository):
    repository.write(
        {
            "calls": [],
            "labels": ["weekly-run"],
            "issues": [{"number": 3, "labels": ["weekly-run"], "state": "open", "comments": []}],
        }
    )

    state = succeed(repository, "success")

    assert state["issues"][0]["state"] == "closed"
    assert len(state["issues"][0]["comments"]) == 1


def test_a_good_run_without_an_issue_does_nothing(repository):
    state = succeed(repository, "success")

    assert state == {"calls": ["issue list"], "labels": [], "issues": []}


def test_an_open_issue_without_the_label_is_left_alone(repository):
    other = {"number": 3, "labels": ["bug"], "state": "open", "comments": []}
    repository.write({"calls": [], "labels": ["bug"], "issues": [other]})

    state = succeed(repository, "success")

    assert state["calls"] == ["issue list"]
    assert state["issues"] == [other]

    state = succeed(repository, "failure", failure_text=FAILURE_TEXT)

    untouched, weekly = state["issues"]
    assert untouched == other
    assert (weekly["title"], weekly["labels"], weekly["state"]) == ("Weekly run failed", ["weekly-run"], "open")

    state = succeed(repository, "success")

    untouched, weekly = state["issues"]
    assert untouched == other
    assert weekly["state"] == "closed"


def test_a_label_that_exists_is_no_obstacle(repository):
    repository.write({"calls": [], "labels": ["weekly-run"], "issues": []})

    state = succeed(repository, "failure", failure_text=FAILURE_TEXT)

    assert state["labels"] == ["weekly-run"]
    assert len(state["issues"]) == 1


@pytest.mark.parametrize(
    ("as_of", "failure_text"), [("", ""), ("2026-04-27", ""), ("", "Known failure.")], ids=["both", "text", "as_of"]
)
def test_a_run_that_ended_early_says_so_and_gives_what_is_known(repository, as_of, failure_text):
    state = succeed(repository, "failure", as_of=as_of, failure_text=failure_text)

    body = state["issues"][0]["body"]
    assert "The run ended before it could say why." in body
    assert RUN_URL in body
    assert as_of in body
    assert failure_text in body


@pytest.mark.parametrize("publish", ["failure", "cancelled"])
def test_a_site_that_did_not_go_online_is_a_failure_of_a_good_run(repository, publish):
    state = succeed(repository, "success", publish=publish)

    [issue] = state["issues"]
    assert issue["state"] == "open"
    assert issue["body"].startswith("The weekly run failed.")
    assert "The site was not updated" in issue["body"]
    assert "2026-04-27" in issue["body"] and RUN_URL in issue["body"]
    assert "before it could say why" not in issue["body"]

    state = succeed(repository, "success", publish=publish)

    [issue] = state["issues"]
    assert issue["state"] == "open"
    assert "The site was not updated" in issue["comments"][-1]


@pytest.mark.parametrize("publish", ["skipped", "success"])
def test_a_good_run_that_did_not_fail_to_publish_closes_the_issue(repository, publish):
    succeed(repository, "failure", failure_text=FAILURE_TEXT)

    state = succeed(repository, "success", publish=publish)

    [issue] = state["issues"]
    assert issue["state"] == "closed"
    assert issue["comments"][-1].startswith("The weekly run succeeded.")


def test_a_failed_run_with_publish_skipped_says_nothing_about_the_site(repository):
    state = succeed(repository, "failure", failure_text=FAILURE_TEXT)

    assert "site" not in state["issues"][0]["body"]


VARIABLES = ("RUN_RESULT", "PUBLISH_RESULT", "AS_OF", "FAILURE_TEXT", "RUN_URL")


@pytest.mark.parametrize("unset", [*[(name,) for name in VARIABLES], VARIABLES], ids=[*VARIABLES, "all"])
def test_an_unset_variable_does_not_stop_the_issue(repository, unset):
    state = succeed(repository, "failure", failure_text=FAILURE_TEXT, unset=unset)

    [issue] = state["issues"]
    assert issue["state"] == "open"


def test_an_unset_result_counts_as_a_failure(repository):
    succeed(repository, "failure", failure_text=FAILURE_TEXT)

    state = succeed(repository, "success", unset=("RUN_RESULT",))

    [issue] = state["issues"]
    assert issue["state"] == "open"
    assert issue["comments"][-1].startswith("The weekly run failed.")


def test_a_good_run_without_its_link_still_closes_the_issue(repository):
    succeed(repository, "failure", failure_text=FAILURE_TEXT)

    state = succeed(repository, "success", unset=("RUN_URL",))

    assert state["issues"][0]["state"] == "closed"


def test_an_empty_link_leaves_the_run_line_out(repository):
    succeed(repository, "failure", failure_text=FAILURE_TEXT, run_url="")
    succeed(repository, "failure", failure_text=FAILURE_TEXT, run_url="")

    [issue] = succeed(repository, "success", run_url="")["issues"]

    for text in (issue["body"], *issue["comments"]):
        assert "Run:" not in text


def test_a_value_never_becomes_part_of_a_command(repository):
    hostile = 'a "quote" and \'another\' $(touch ran1) `touch ran2` ${HOME} \\n; touch ran3\n* --title x\nSão Paulo'

    succeed(repository, "failure", as_of="$(touch ran4)", failure_text=hostile)
    state = succeed(repository, "failure", failure_text=hostile)

    [issue] = state["issues"]
    for text in (issue["body"], issue["comments"][0]):
        assert hostile in text
    assert "$(touch ran4)" in issue["body"]
    assert not list(repository.folder.glob("ran*"))


@pytest.mark.parametrize(
    ("result", "issue_open", "failing"),
    [
        ("failure", False, "issue list"),
        ("failure", False, "label create"),
        ("failure", False, "issue create"),
        ("failure", True, "issue comment"),
        ("success", False, "issue list"),
        ("success", True, "issue comment"),
        ("success", True, "issue close"),
    ],
)
def test_a_failing_gh_call_ends_the_script(repository, result, issue_open, failing):
    if issue_open:
        succeed(repository, "failure", failure_text=FAILURE_TEXT)
        repository.write(repository.state | {"calls": []})

    done = repository.run(result, failure_text=FAILURE_TEXT, fail=failing)

    assert done.returncode != 0
    assert repository.state["calls"][-1] == failing


def test_the_script_has_lf_line_ends():
    assert b"\r" not in ALERT.read_bytes()
    assert "*.sh text eol=lf" in (ALERT.parents[1] / ".gitattributes").read_text(encoding="utf-8").splitlines()
