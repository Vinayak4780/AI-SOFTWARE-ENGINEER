"""Evaluation harness: runs the fixed task set (tasks.py) against fresh
scratch repos through the real `aiswe run` CLI path (not an in-process
shortcut -- this tests what a user actually runs), then scores each task only
when the agent succeeds, commits, and passes acceptance tests stored outside
the agent-editable repository. See PLAN.md Roadmap v2.

Usage:
    .venv\\Scripts\\python.exe -m aiswe.evaluation.evaluator
    .venv\\Scripts\\python.exe -m aiswe.evaluation.evaluator --model groq/llama-3.1-8b-instant

Nothing before this file measured whether a prompt/model/routing change made
the agent better or worse -- run this before and after such a change to get
an actual number instead of a guess.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .tasks import TASKS, EvalTask

PROJECT_ROOT = Path(__file__).resolve().parents[3]
_VENV_PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
PYTHON = str(_VENV_PYTHON) if _VENV_PYTHON.exists() else sys.executable


@dataclass
class EvalResult:
    task_id: str
    passed: bool
    duration_s: float
    agent_exit_code: int | None = None
    acceptance_exit_code: int | None = None
    commit_created: bool = False
    detail: str = ""


def _git_head(repo_dir: Path) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo_dir, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def _task_passed(agent_exit_code: int, acceptance_exit_code: int, commit_created: bool) -> bool:
    return agent_exit_code == 0 and acceptance_exit_code == 0 and commit_created


def _init_repo(task: EvalTask, repo_dir: Path) -> None:
    for relpath, content in task.files.items():
        p = repo_dir / relpath
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    for cmd in (
        ["git", "init", "-q"],
        ["git", "config", "user.email", "eval@aiswe.local"],
        ["git", "config", "user.name", "aiswe-eval"],
        ["git", "add", "-A"],
        ["git", "commit", "-q", "-m", "init"],
    ):
        subprocess.run(cmd, cwd=repo_dir, check=True, capture_output=True, text=True)


def run_one(task: EvalTask, *, model: str | None = None) -> EvalResult:
    temp_dir = Path(tempfile.mkdtemp(prefix=f"aiswe-eval-{task.id}-"))
    repo_dir = temp_dir / "repo"
    acceptance_dir = temp_dir / "acceptance"
    start = time.time()
    try:
        repo_dir.mkdir()
        acceptance_dir.mkdir()
        _init_repo(task, repo_dir)
        base_commit = _git_head(repo_dir)

        cmd = [PYTHON, "-m", "aiswe.cli", "run", "--repo", str(repo_dir), "--task", task.task, "--yes"]
        if model:
            cmd += ["--model", model]
        run_result = subprocess.run(
            cmd, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=task.timeout_s
        )

        for relpath, content in task.acceptance_tests.items():
            p = acceptance_dir / relpath
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        test_result = subprocess.run(
            [PYTHON, "-m", "pytest", "-q", "--rootdir", str(repo_dir), str(acceptance_dir)],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=60,
        )
        commit_created = _git_head(repo_dir) != base_commit
        passed = _task_passed(run_result.returncode, test_result.returncode, commit_created)
        detail = ""
        if run_result.returncode:
            detail = (run_result.stdout + run_result.stderr)[-1500:] or "agent command failed"
        elif test_result.returncode:
            detail = (test_result.stdout + test_result.stderr)[-1500:] or "acceptance tests failed"
        elif not commit_created:
            detail = "agent did not create a commit"
        return EvalResult(
            task_id=task.id,
            passed=passed,
            duration_s=time.time() - start,
            agent_exit_code=run_result.returncode,
            acceptance_exit_code=test_result.returncode,
            commit_created=commit_created,
            detail=detail,
        )
    except subprocess.TimeoutExpired:
        return EvalResult(task.id, False, time.time() - start, detail="timed out")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run aiswe's fixed evaluation task set")
    parser.add_argument("--model", default=None, help="force a specific litellm model id for every task")
    parser.add_argument("--output", type=Path, help="write the per-task results as JSON")
    args = parser.parse_args()

    results = [run_one(t, model=args.model) for t in TASKS]

    passed = sum(r.passed for r in results)
    print(f"\n=== aiswe evaluation: {passed}/{len(results)} passed ({passed / len(results):.1%}) ===")
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        print(f"[{status}] {r.task_id} ({r.duration_s:.1f}s)")
        if not r.passed and r.detail:
            print(f"       {r.detail[:300]}")
    if args.output:
        args.output.write_text(
            json.dumps(
                {
                    "task_count": len(results),
                    "passed": passed,
                    "pass_rate": passed / len(results),
                    "results": [asdict(r) for r in results],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
