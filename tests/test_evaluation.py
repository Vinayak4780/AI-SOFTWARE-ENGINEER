from __future__ import annotations

import pytest

from aiswe.evaluation.evaluator import _task_passed
from aiswe.providers import PROVIDERS
from aiswe.sandbox.docker import Sandbox
from aiswe.tools import TOOL_SCHEMAS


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


def test_public_feature_counts_match_implementation():
    assert len(PROVIDERS) == 15
    assert len(TOOL_SCHEMAS) == 15
    assert len({schema["function"]["name"] for schema in TOOL_SCHEMAS}) == 15


def test_linked_worktree_gitdir_mount_is_read_only(tmp_path):
    common = tmp_path / "common.git"
    worktree = tmp_path / "worktree"
    hooks = common / "hooks"
    hooks.mkdir(parents=True)
    (common / "config").write_text("[core]\n\trepositoryformatversion = 0\n")
    (common / "config.lock").write_text("")
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {common}\n")

    mounts = Sandbox(worktree)._protected_git_mounts()
    assert f"{common / 'config'}:/workspace/.git/config:ro" in mounts
    assert f"{hooks}:/workspace/.git/hooks:ro" in mounts
