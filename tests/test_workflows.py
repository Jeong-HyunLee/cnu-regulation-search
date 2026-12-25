"""Catch workflow files that GitHub refuses to start.

GitHub allows the `secrets` context in `env:` and `with:` but not in `if:`. A
workflow that breaks this rule fails with no job and no log, which is how the
collection workflow failed from its first push.
"""
from pathlib import Path

import pytest
import yaml

WORKFLOWS = sorted((Path(__file__).parents[1] / ".github" / "workflows").glob("*.yml"))


def conditions(workflow):
    for name, job in workflow["jobs"].items():
        yield name, job.get("if")
        for step in job.get("steps", []):
            yield f"{name}: {step.get('name') or step.get('uses') or step.get('run')}", step.get("if")


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_can_start(path):
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert workflow["jobs"]
    assert [where for where, condition in conditions(workflow) if "secrets." in str(condition)] == []


def test_workflows_were_found():
    assert len(WORKFLOWS) >= 2
