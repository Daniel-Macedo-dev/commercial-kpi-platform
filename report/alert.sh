#!/usr/bin/env bash
# Keeps at most one open GitHub Issue about the weekly run.
#
# Environment: RUN_RESULT ("success"; anything else is a failure), PUBLISH_RESULT ("failure" or "cancelled" is a
# failure too), AS_OF, FAILURE_TEXT, RUN_URL, and GH_TOKEN and GH_REPO, which gh reads by itself.
# Values reach gh as quoted text or on standard input, so they are never run as commands.
set -euo pipefail

label="weekly-run"
title="Weekly run failed"
as_of="${AS_OF:-}"
failure="${FAILURE_TEXT:-}"
# An unset variable must not end the script before the Issue is written.
result="${RUN_RESULT:-}"
run_url="${RUN_URL:-}"
not_published=""
# A publication that ran out of time is "cancelled". "skipped" means the site is not meant to go online.
if [[ "${PUBLISH_RESULT:-}" == "failure" || "${PUBLISH_RESULT:-}" == "cancelled" ]]; then
    not_published="The site was not updated: putting it online failed or ran out of time."
fi
run_line=""
if [[ -n "$run_url" ]]; then
    run_line=$'\n\n'"Run: $run_url"
fi

# No filter flag: --search and --label are both answered by the search index, which is late, and a late answer
# would open a second Issue. So list the open Issues and pick the label here.
number="$(gh issue list --state open --limit 1000 --json number,labels \
    --jq "map(select(any(.labels[]; .name == \"$label\"))) | .[0].number // empty")"

if [[ "$result" == "success" && -z "$not_published" ]]; then
    if [[ -n "$number" ]]; then
        body="The weekly run succeeded."
        if [[ -n "$as_of" ]]; then
            body+=$'\n\n'"as_of: $as_of"
        fi
        body+="$run_line"
        gh issue comment "$number" --body-file - <<<"$body"
        gh issue close "$number"
    fi
    exit 0
fi

body="The weekly run failed."
if [[ "$result" != "success" && ( -z "$as_of" || -z "$failure" ) ]]; then
    body+=$'\n\n'"The run ended before it could say why."
fi
if [[ -n "$not_published" ]]; then
    body+=$'\n\n'"$not_published"
fi
if [[ -n "$as_of" ]]; then
    body+=$'\n\n'"as_of: $as_of"
fi
if [[ -n "$failure" ]]; then
    body+=$'\n\n'"$failure"
fi
body+="$run_line"

if [[ -n "$number" ]]; then
    gh issue comment "$number" --body-file - <<<"$body"
else
    # --force makes this succeed whether or not the label exists.
    gh label create "$label" --color B60205 --description "The weekly run" --force
    gh issue create --title "$title" --label "$label" --body-file - <<<"$body"
fi
