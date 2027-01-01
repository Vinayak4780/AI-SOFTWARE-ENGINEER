from __future__ import annotations

import pytest

from aiswe.evaluation.evaluator import _task_passed


@pytest.mark.parametrize(
    ("agent_exit", "acceptance_exit", "commit_created", "expected"),
    [
        (0, 0, True, True),
        (0, 0, False, False),
        (0, 1, True, False),
        (1, 0, True, False),
    ],
)
def test_evaluation_requires_agent_success_acceptance_and_commit(
    agent_exit, acceptance_exit, commit_created, expected
):
    assert _task_passed(agent_exit, acceptance_exit, commit_created) is expected
