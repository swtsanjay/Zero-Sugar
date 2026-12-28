import json
import os
import selectors
import shlex
import signal
import subprocess
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import UUID, uuid4

from app.tools.run_command import run_command


_pending = {}
_lock = Lock()
_LIMIT = 20_000
_TIMEOUT = 15


def create_proposal(user_id: UUID, conversation_id: UUID, result: dict) -> dict:
    proposal = {
        "proposal_id": str(uuid4()),
        "conversation_id": str(conversation_id),
        "command": result["command"],
        "directory": result["directory"],
    }
    now = monotonic()
    with _lock:
        for key, (_, expires_at, _) in list(_pending.items()):
            if expires_at <= now:
                del _pending[key]
        for existing_owner, _, existing in _pending.values():
            if (
                existing_owner == user_id and existing["conversation_id"] == str(conversation_id)
                and existing["command"] == proposal["command"]
                and existing["directory"] == proposal["directory"]
            ):
                return existing
        if len(_pending) >= 256:
            raise ValueError("Too many pending workspace commands.")
        _pending[proposal["proposal_id"]] = (user_id, now + 300, proposal)
    return proposal


def take_proposal(proposal_id: UUID, user_id: UUID, conversation_id: UUID):
    with _lock:
        entry = _pending.get(str(proposal_id))
        if entry is None:
            return None
        owner, expires_at, proposal = entry
        if owner != user_id or proposal["conversation_id"] != str(conversation_id):
            return None
        del _pending[str(proposal_id)]
        return proposal if expires_at > monotonic() else None


def execute_proposal(proposal: dict, user_id: UUID) -> dict:
    validated = run_command(proposal["command"], proposal["directory"], user_id=user_id)
    root = Path(os.environ["WORKSPACE_ROOT"].strip()).expanduser().resolve(strict=True)
    # Plain directory listings can use a fixed executable and one validated operand.
    argv = shlex.split(validated["command"])
    command = None
    if argv and argv[0] == "ls" and len(argv) <= 2 and not (
        len(argv) == 2 and argv[1].startswith("-")
    ):
        requested = argv[1] if len(argv) == 2 else "."
        directory = run_command("ls", str(Path(validated["directory"]) / Path(requested).expanduser()),
                                user_id=user_id)["directory"]
        command = ["/bin/ls", directory]

    timeout = _TIMEOUT
    helper = None
    if argv and argv[0] == "docker":
        docker = Path("/Applications/Docker.app/Contents/Resources/bin/docker")
        socket = Path.home() / ".docker/run/docker.sock"
        if not docker.is_file() or not socket.is_socket():
            raise ValueError("Start Docker Desktop before running Adminer.")
        command = [str(docker), "--host", f"unix://{socket}", *argv[1:]]
        helper = docker.with_name("docker-credential-desktop")
        timeout = 120

    # Deny network and writes. Allow reads from the workspace and system runtime.
    profile = f"""(version 1)
    (deny default)
    (allow process-fork process-exec)
    (allow sysctl-read)
    (allow file-read* (subpath {json.dumps(str(root))})
        (subpath "/usr") (subpath "/bin") (subpath "/sbin")
        (subpath "/System") (subpath "/Library/Apple")
        (literal "/dev/null") (literal "/private/var/db/dyld"))
    """
    command = command or [
        "/usr/bin/sandbox-exec", "-p", profile, "/bin/sh", "-c", validated["command"],
    ]
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8", "HOME": str(Path.home())}
    result = _run_process(command, validated["directory"], env, timeout)

    if (
        helper is not None and result["exit_code"] == 127 and not result["timed_out"]
        and "docker-credential-desktop" in result["stderr"]
        and "executable file not found" in result["stderr"]
    ):
        if not helper.is_file() or not os.access(helper, os.X_OK):
            result["recovery"] = "Docker Desktop’s credential helper is missing from its installation."
            return result

        retry_env = {**env, "PATH": f"{helper.parent}:{env['PATH']}"}
        result = _run_process(command, validated["directory"], retry_env, timeout)
        result["recovery"] = "Added Docker Desktop’s credential helper to the runner path and retried once."

    return result


def _run_process(command: list[str], directory: str, env: dict[str, str], timeout: int) -> dict:
    deadline = monotonic() + timeout
    output = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = False
    timed_out = False

    with subprocess.Popen(
        command, cwd=directory, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=env,
        start_new_session=True,
    ) as process:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ, "stdout")
                selector.register(process.stderr, selectors.EVENT_READ, "stderr")
                while selector.get_map():
                    remaining_time = deadline - monotonic()
                    if remaining_time <= 0:
                        raise subprocess.TimeoutExpired("workspace command", timeout)
                    for key, _ in selector.select(remaining_time):
                        chunk = os.read(key.fd, 8192)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        buffer = output[key.data]
                        remaining_bytes = _LIMIT - len(buffer)
                        buffer.extend(chunk[:remaining_bytes])
                        truncated |= len(chunk) > remaining_bytes
            process.wait(timeout=max(0, deadline - monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            # Clean up children that are still in the command's process group.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()

    return {
        **{name: value.decode("utf-8", errors="replace") for name, value in output.items()},
        "exit_code": process.returncode,
        "timed_out": timed_out,
        "truncated": truncated,
    }
