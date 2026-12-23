"""Choose an isolation backend, or refuse to run."""

import platform

from ai_factory.domain.errors import SandboxUnavailableError
from ai_factory.sandbox.base import Sandbox
from ai_factory.sandbox.seatbelt import SeatbeltSandbox


def select_sandbox() -> Sandbox:
    """Return a working sandbox.

    There is deliberately no "run without isolation" fallback: generated code is unreviewed code.
    """
    if platform.system() == "Darwin":
        return SeatbeltSandbox()
    raise SandboxUnavailableError(
        f"No isolation backend is available on {platform.system()}. "
        "Generated code is never executed without one."
    )
