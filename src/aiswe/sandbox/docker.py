"""Docker-based sandbox runtime.

Each task gets one ephemeral, hardened container: no capabilities, no new
privileges, a process-count limit, a memory/CPU cap, and no network access
unless explicitly requested. The container mounts a single host repo at
/workspace and is destroyed when the task ends.

The container runtime defaults to the standard "runc". Once gVisor is
installed (see PLAN.md, Phase 0/2), pass runtime="runsc" for hardened
syscall-level isolation with no code changes needed elsewhere.
"""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

IMAGE_NAME = "aiswe-sandbox:latest"
DOCKER_DIR = Path(__file__).resolve().parent / "image"
HELPER_PATH_IN_CONTAINER = "/usr/local/bin/aiswe_helper.py"
DEFAULT_RUNTIME = os.environ.get("AISWE_DOCKER_RUNTIME", "runc")
SANDBOX_USER = "sandboxuser"  # uid 1000, created in image/Dockerfile


class SandboxError(RuntimeError):
    """Raised when the Docker sandbox can't be built, started, or reached."""


def build_image() -> None:
    """Build (or rebuild) the sandbox image. Cheap when layers are cached."""
    result = subprocess.run(
        ["docker", "build", "-t", IMAGE_NAME, str(DOCKER_DIR)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise SandboxError(f"failed to build sandbox image:\n{result.stderr}")


@dataclass
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str


class Sandbox:
    """One ephemeral, hardened Docker container mounted on a single repo."""

    def __init__(
        self,
        repo_path: str | Path,
        *,
        network: bool = False,
        memory: str = "1g",
        cpus: str = "2",
        runtime: str = DEFAULT_RUNTIME,
    ) -> None:
        self.repo_path = str(Path(repo_path).resolve())
        self.network = network
        self.memory = memory
        self.cpus = cpus
        self.runtime = runtime
        self.container_name = f"aiswe-task-{uuid.uuid4().hex[:12]}"
        self._started = False
        self._git_name: str | None = None
        self._git_email: str | None = None

    def start(self) -> None:
        git_mounts = self._model_git_mounts()
        cmd = [
            "docker", "run", "-d", "--rm",
            "--name", self.container_name,
            "--runtime", self.runtime,
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", "256",
            "--memory", self.memory,
            "--cpus", self.cpus,
            "--network", "bridge" if self.network else "none",
            # Read-only image filesystem; only /tmp and the home dir are writable
            # (both wiped with the container) -- plus the repo itself.
            "--read-only",
            "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=512m",
            "--tmpfs", f"/home/{SANDBOX_USER}:rw,exec,nosuid,nodev,size=512m,uid=1000,gid=1000,mode=700",
            "-v", f"{self.repo_path}:/workspace",
            *git_mounts,
            "-w", "/workspace",
        ]
        # No host environment is forwarded into the container -- in particular
        # not GH_TOKEN/GITHUB_TOKEN: those are passed only to the specific gh/git
        # commands that need them (run_shell(..., env=...), see tools/github.py),
        # so arbitrary model-run commands can't read them.
        cmd += [IMAGE_NAME, "sleep", "infinity"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise SandboxError(f"failed to start sandbox container:\n{result.stderr}")
        self._started = True
        # ~/.gitconfig lives on the fresh tmpfs home, so git's ownership check
        # for the bind-mounted repo is relaxed here rather than in the image.
        trust = self.run_shell("git config --global --add safe.directory /workspace", timeout=30)
        if trust.exit_code != 0:
            raise SandboxError(f"failed to configure git in sandbox:\n{trust.stderr}")

    def _standard_git_dir(self) -> Path:
        git_dir = Path(self.repo_path) / ".git"
        if git_dir.is_file():
            raise SandboxError("Linked worktrees are not supported by the secure sandbox.")
        if not git_dir.is_dir():
            raise SandboxError("A host-initialized Git repository is required for the secure sandbox.")
        if os.path.normcase(str(git_dir.resolve())) != os.path.normcase(str(git_dir.absolute())):
            raise SandboxError("Git metadata directories must not be symlinks or junctions.")
        return git_dir

    def _model_git_mounts(self) -> list[str]:
        """.git is read-only in the model container; only trusted commit helpers can write it."""
        git_dir = self._standard_git_dir()
        return ["-v", f"{git_dir}:/workspace/.git:ro"]

    def _protected_git_mounts(self) -> list[str]:
        """Protect Git configuration and hooks in the isolated trusted commit container."""
        git_dir = self._standard_git_dir()
        (git_dir / "hooks").mkdir(exist_ok=True)
        mounts = []
        for name in ("config", "hooks"):
            source = git_dir / name
            if source.exists():
                mounts += ["-v", f"{source}:/workspace/.git/{name}:ro"]
        return mounts

    def prepare_git(self, name: str, email: str) -> None:
        """Give the container a git identity in its ephemeral ~/.gitconfig."""
        setup = (
            f"git config --global user.name {shlex.quote(name)} && "
            f"git config --global user.email {shlex.quote(email)}"
        )
        self._git_name = name
        self._git_email = email
        result = self.run_shell(setup, timeout=30)
        if result.exit_code != 0:
            raise SandboxError(f"failed to set up git in sandbox:\n{result.stderr}")

    def restart(self) -> None:
        """Kill prior shell processes before scanning a stable staged snapshot."""
        if self._git_name is None or self._git_email is None:
            raise SandboxError("Git identity has not been configured")
        self.stop()
        self.start()
        self.prepare_git(self._git_name, self._git_email)

    def stop(self) -> None:
        if not self._started:
            return
        result = subprocess.run(
            ["docker", "stop", "-t", "5", self.container_name],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise SandboxError(f"failed to stop sandbox before trusted Git operation:\n{result.stderr}")
        self._started = False

    def __enter__(self) -> "Sandbox":
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def run_shell(self, command: str, timeout: int = 120, env: tuple[str, ...] = ()) -> ExecResult:
        """`env`: names of host environment variables to pass to this one
        command only (`docker exec -e NAME` reads the value from our own
        environment, so it never appears on a command line)."""
        env_args = [arg for name in env if os.environ.get(name) for arg in ("-e", name)]
        try:
            result = subprocess.run(
                ["docker", "exec", *env_args, self.container_name, "sh", "-c", command],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as e:
            stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            stderr = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
            return ExecResult(124, stdout, stderr + "\n[command timed out]")
        return ExecResult(result.returncode, result.stdout, result.stderr)

    def call_helper(self, action: str, timeout: int = 30, **kwargs: Any) -> dict[str, Any]:
        payload = json.dumps({"action": action, **kwargs})
        try:
            result = subprocess.run(
                ["docker", "exec", "-i", self.container_name, "python3", HELPER_PATH_IN_CONTAINER],
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "helper call timed out"}
        if not result.stdout.strip():
            return {"ok": False, "error": result.stderr.strip() or "helper produced no output"}
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {"ok": False, "error": f"bad helper output: {result.stdout!r} {result.stderr!r}"}

    def _run_trusted_git_helper(self, action: str, timeout: int = 60, **kwargs: Any) -> dict[str, Any]:
        if self._git_name is None or self._git_email is None:
            return {"ok": False, "error": "Git identity has not been configured"}
        cmd = [
            "docker", "run", "--rm",
            "--runtime", self.runtime,
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", "64",
            "--memory", self.memory,
            "--cpus", self.cpus,
            "--network", "none",
            "--read-only",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=128m",
            "--tmpfs", f"/home/{SANDBOX_USER}:rw,nosuid,nodev,size=128m,uid=1000,gid=1000,mode=700",
            "-e", "GIT_CONFIG_NOSYSTEM=1",
            "-v", f"{self.repo_path}:/workspace",
            *self._protected_git_mounts(),
            "-w", "/workspace",
            IMAGE_NAME,
            "python3", HELPER_PATH_IN_CONTAINER,
        ]
        payload = json.dumps({
            "action": action,
            "git_name": self._git_name,
            "git_email": self._git_email,
            **kwargs,
        })
        try:
            result = subprocess.run(
                cmd,
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return {"ok": False, "error": f"trusted Git operation timed out\n{stdout}{stderr}"}
        if not result.stdout.strip():
            return {"ok": False, "error": result.stderr.strip() or "trusted Git helper produced no output"}
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {"ok": False, "error": f"bad trusted Git helper output: {result.stdout!r} {result.stderr!r}"}

    def stage_changes(self) -> dict[str, Any]:
        """Stage a stable workspace snapshot in a one-shot container unavailable to the model."""
        return self._run_trusted_git_helper("git_stage")

    def commit_staged(self, message: str, expected_diff: str) -> dict[str, Any]:
        """Commit only the staged diff that passed the security and review gates."""
        expected_hash = hashlib.sha256(expected_diff.encode("utf-8")).hexdigest()
        return self._run_trusted_git_helper(
            "git_commit",
            message=message,
            expected_diff_hash=expected_hash,
        )
