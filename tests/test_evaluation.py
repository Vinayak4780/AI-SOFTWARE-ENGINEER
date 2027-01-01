from __future__ import annotations

import pytest

from aiswe.evaluation.evaluator import _task_passed
from aiswe.evaluation.tasks import TASKS
from aiswe.providers import PROVIDERS
from aiswe.sandbox.docker import Sandbox, SandboxError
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


def test_evaluation_suite_has_at_least_fifty_unique_tasks():
    assert len(TASKS) >= 50
    assert len({task.id for task in TASKS}) == len(TASKS)
    assert all(task.acceptance_tests for task in TASKS)


def test_model_git_mount_is_read_only(tmp_path):
    (tmp_path / ".git").mkdir()

    assert Sandbox(tmp_path)._model_git_mounts() == [
        "-v", f"{(tmp_path / '.git').resolve()}:/workspace/.git:ro"
    ]


def test_linked_worktrees_are_rejected_by_the_secure_sandbox(tmp_path):
    common = tmp_path / "common.git"
    worktree = tmp_path / "worktree"
    common.mkdir()
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {common}\n")

    with pytest.raises(SandboxError, match="Linked worktrees"):
        Sandbox(worktree)._model_git_mounts()


def test_git_metadata_symlinks_are_rejected(tmp_path):
    repo = tmp_path / "repo"
    external_git = tmp_path / "external.git"
    repo.mkdir()
    external_git.mkdir()
    try:
        (repo / ".git").symlink_to(external_git, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlink creation unavailable: {exc}")

    with pytest.raises(SandboxError, match="symlinks or junctions"):
        Sandbox(repo)._model_git_mounts()
