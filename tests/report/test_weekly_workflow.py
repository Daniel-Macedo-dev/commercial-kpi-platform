"""Reads .github/workflows/weekly.yml: what GitHub would run, and with which rights."""

from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "weekly.yml"


@pytest.fixture(scope="module")
def workflow():
    loaded = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # YAML 1.1 reads the key `on` as true.
    loaded["on"] = loaded.pop(True)
    return loaded


def steps(workflow):
    return [step for job in workflow["jobs"].values() for step in job["steps"]]


def step_running(workflow, command):
    [step] = [step for step in workflow["jobs"]["run"]["steps"] if command in step.get("run", "")]
    return step


def test_it_starts_on_mondays_and_by_hand(workflow):
    assert workflow["on"]["schedule"] == [{"cron": "0 9 * * 1"}]
    [plant] = workflow["on"]["workflow_dispatch"]["inputs"].values()
    assert (plant["type"], plant["default"]) == ("boolean", False)
    assert "F4" in plant["description"]


def test_only_one_run_works_at_a_time_and_none_is_cancelled(workflow):
    assert workflow["concurrency"] == {"group": "weekly-run", "cancel-in-progress": False}


def test_each_job_has_only_the_rights_it_needs(workflow):
    assert workflow["permissions"] == {}
    assert {name: job["permissions"] for name, job in workflow["jobs"].items()} == {
        "run": {"contents": "read"},
        "publish": {"pages": "write", "id-token": "write"},
        "alert": {"contents": "read", "issues": "write"},
    }


def test_the_site_goes_online_only_after_a_good_run_with_the_switch_on(workflow):
    publish = workflow["jobs"]["publish"]

    assert publish["needs"] == "run"
    assert publish["if"] == "needs.run.result == 'success' && vars.PUBLISH_SITE == 'true'"
    assert publish["environment"] == {"name": "github-pages", "url": "${{ steps.deploy.outputs.page_url }}"}
    assert 0 < publish["timeout-minutes"] <= 30
    assert [step["uses"] for step in publish["steps"]] == ["actions/configure-pages@v6", "actions/deploy-pages@v5"]
    assert publish["steps"][-1]["id"] == "deploy"


def test_the_run_keeps_the_site_and_packs_it_for_pages(workflow):
    used = {step["uses"]: step["with"] for step in workflow["jobs"]["run"]["steps"] if "with" in step}

    assert used["actions/upload-artifact@v7"] == {"name": "weekly-site", "path": "site/", "if-no-files-found": "error"}
    assert used["actions/upload-pages-artifact@v5"] == {"path": "site"}
    site = step_running(workflow, "python -m public_page")["run"]
    assert "--report" in site and "--catalogue" in site
    catalogue = step_running(workflow, "dbt docs generate --static")["run"]
    assert "jq -e" in catalogue and '.metadata.schema == "marts"' in catalogue


def test_every_action_is_one_of_github(workflow):
    used = {step["uses"] for step in steps(workflow) if "uses" in step}

    assert all(action.startswith("actions/") for action in used)
    assert used == {
        "actions/checkout@v7",
        "actions/setup-python@v7",
        "actions/upload-artifact@v7",
        "actions/upload-pages-artifact@v5",
        "actions/configure-pages@v6",
        "actions/deploy-pages@v5",
    }


def test_the_pipeline_has_15_minutes_and_the_job_a_little_more(workflow):
    assert step_running(workflow, "python -m pipeline ")["timeout-minutes"] == 15
    assert 15 < workflow["jobs"]["run"]["timeout-minutes"] <= 30


def test_no_value_is_pasted_into_a_script(workflow):
    scripts = [step["run"] for step in steps(workflow) if "run" in step]

    assert scripts
    assert not [script for script in scripts if "${{" in script]


def test_the_simulator_and_the_crm_get_the_same_date_and_faults(workflow):
    for command in ("python -m simulator ", "python -m simulator.crm_api"):
        script = step_running(workflow, command)["run"]
        assert '--as-of "$AS_OF"' in script and '--faults "$FAULTS"' in script
    faults = workflow["jobs"]["run"]["env"]["FAULTS"]
    # `all` leaves F4 out, so the list with F4 names every fault.
    assert "F1,F2,F3,F4,F5,F6,F7,F9,F10,F11,F12,F13,F14" in faults and "'all'" in faults


def test_the_alert_runs_whatever_became_of_the_run(workflow):
    alert = workflow["jobs"]["alert"]

    assert (alert["needs"], alert["if"]) == (["run", "publish"], "always()")
    [script] = [step for step in alert["steps"] if "run" in step]
    assert script["run"] == "bash report/alert.sh"
    names = {"RUN_RESULT", "PUBLISH_RESULT", "AS_OF", "FAILURE_TEXT", "RUN_URL", "GH_TOKEN", "GH_REPO"}
    assert set(script["env"]) == names
    assert script["env"]["RUN_RESULT"] == "${{ needs.run.result }}"
    assert script["env"]["PUBLISH_RESULT"] == "${{ needs.publish.result }}"


def test_the_run_reports_its_date_and_failure_even_after_a_failed_step(workflow):
    run = workflow["jobs"]["run"]
    last = run["steps"][-1]

    assert last["if"] == "always()"
    assert "python -m report.failure_text" in last["run"]
    assert set(run["outputs"]) == {"as_of", "failure_text"}
    # The step named to the reader is found by id: every step before the last needs one.
    ids = [step["id"] for step in run["steps"][:-1]]
    assert len(ids) == len(set(ids))
