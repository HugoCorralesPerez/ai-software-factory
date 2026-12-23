"""macOS backend: the kernel sandbox behind App Store applications, driven by ``sandbox-exec``.

It starts instantly and needs no virtual machine, which matters on a laptop that is also running a
language model. Apple marks the command as deprecated and does not document its profile language, so
every rule relied upon here is checked by the adversarial tests in ``tests/integration``.
"""

import platform
import secrets
from pathlib import Path

from ai_factory.domain.errors import SandboxUnavailableError
from ai_factory.sandbox.base import (
    Execution,
    SandboxCapabilities,
    SandboxSpec,
    StopCheck,
    never_stop,
)
from ai_factory.sandbox.supervisor import SupervisedProcess

SANDBOX_EXEC = Path("/usr/bin/sandbox-exec")

_BASE_PROFILE = """\
(version 1)
(deny default)
(import "system.sb")
(allow process-fork)
(allow signal (target same-sandbox))
(allow process-info* (target same-sandbox))
(allow sysctl-read)
"""

_MAX_LINKS = 64  # a cycle of links cannot loop forever

CAPABILITIES = SandboxCapabilities(
    backend="seatbelt",
    filesystem="only the project and the pinned toolchain are readable, writes only where allowed",
    network="blocked, DNS included, except one assigned port on localhost for a server",
    resources="time, CPU, memory, processes, file size and output are limited",
    limitations=(
        "Shares the kernel with the host: weaker than a virtual machine against kernel exploits",
        "Memory is enforced by a watchdog that samples ten times per second, not by the kernel",
        "sandbox-exec is deprecated by Apple, although still part of macOS",
    ),
)


class SeatbeltSandbox:
    capabilities = CAPABILITIES

    def __init__(self) -> None:
        if platform.system() != "Darwin" or not SANDBOX_EXEC.exists():
            raise SandboxUnavailableError("Seatbelt is only available on macOS")

    def run(self, spec: SandboxSpec, *, check_stop: StopCheck = never_stop) -> Execution:
        return self._launch(spec).wait(check_stop)

    def start(self, spec: SandboxSpec) -> SupervisedProcess:
        return self._launch(spec)

    def _launch(self, spec: SandboxSpec) -> SupervisedProcess:
        marker = secrets.token_hex(8)
        scratch = _scratch_directory(spec)
        return SupervisedProcess(
            [str(SANDBOX_EXEC), "-p", build_profile(spec, scratch), *spec.argv],
            shown_argv=spec.argv,
            cwd=spec.cwd,
            env={
                # Nothing is inherited: the environment of the platform may contain credentials.
                "PATH": "/usr/bin:/bin",
                "LANG": "en_US.UTF-8",
                "HOME": str(scratch),
                "TMPDIR": str(scratch),
                **spec.env,
            },
            limits=spec.limits,
            marker=marker,
        )


def _scratch_directory(spec: SandboxSpec) -> Path:
    """Private home and temporary directory, inside the workspace so that it goes away with it."""
    scratch = spec.workspace.resolve() / ".sandbox"
    scratch.mkdir(parents=True, exist_ok=True)
    return scratch


def build_profile(spec: SandboxSpec, scratch: Path) -> str:
    workspace = spec.workspace.resolve()
    readable = [workspace, *(p.resolve() for p in spec.readable)]
    writable = [scratch, *(p.resolve() for p in spec.writable)]
    executable = [p.resolve() for p in spec.executable]
    links = _links_on_the_way([*spec.readable, *spec.executable, Path(spec.argv[0])])
    for path in writable:
        if not path.is_relative_to(workspace):
            msg = f"{path} is outside the workspace and cannot be writable"
            raise ValueError(msg)

    rules = [
        _BASE_PROFILE,
        _allow("process-exec", executable),
        _allow("file-read*", [*readable, *executable]),
        _allow("file-write*", writable),
        # Programs resolve their own path one directory at a time. This reveals that the parent
        # directories exist, never what they contain.
        "(allow file-read-metadata\n"
        + "\n".join(f"  (path-ancestors {_quote(p)})" for p in [*readable, *executable, *links])
        + "\n".join(f"\n  (literal {_quote(p)})" for p in links)
        + ")",
    ]
    if spec.port is not None:
        address = f'"localhost:{spec.port}"'
        rules.append(
            f"(allow network-bind (local ip {address}))\n"
            f"(allow network-inbound (local ip {address}))\n"
            f"(allow network-outbound (remote ip {address}))"
        )
    return "\n".join(rules) + "\n"


def _links_on_the_way(paths: list[Path]) -> list[Path]:
    """Every symbolic link followed while resolving ``paths``.

    The kernel checks each hop, and rules written for the final destination do not cover them. A
    virtual environment, for example, reaches its interpreter through two links.
    """
    links: dict[Path, None] = {}
    for path in paths:
        pending = list(path.absolute().parts[1:])
        current = Path("/")
        while pending:
            candidate = current / pending.pop(0)
            if candidate.is_symlink() and len(links) < _MAX_LINKS:
                links[candidate] = None
                target = candidate.readlink()
                pending = [*target.parts, *pending]
                current = Path("/") if target.is_absolute() else current
                pending = pending[1:] if target.is_absolute() else pending
            elif candidate.name == "..":
                current = current.parent
            else:
                current = candidate
    return list(links)


def _allow(operation: str, paths: list[Path]) -> str:
    if not paths:
        return ""
    filters = "\n".join(
        f"  ({'literal' if path.is_file() else 'subpath'} {_quote(path)})" for path in paths
    )
    return f"(allow {operation}\n{filters})"


def _quote(path: Path) -> str:
    text = str(path)
    if any(ord(character) < 32 for character in text):
        msg = "Paths with control characters are not supported"
        raise ValueError(msg)
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
