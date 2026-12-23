# 5. Isolation: the macOS sandbox, or nothing

## What it had to solve

Every application is tested by running code that nobody has read. It must not see personal files,
credentials or the network, and it must not be able to exhaust the machine.

## Considered

**Docker.** The strongest option on Linux. On a Mac it needs a virtual machine with its own memory,
on a laptop whose memory is already shared with a language model. It was not installed on the
development machine either, and an untested backend is not a backend.

**Python's own restrictions, or a virtual environment.** They are not a security boundary.

**Running without isolation, with a warning.** Rejected. A warning does not protect anything.

## Decision

Seatbelt, the kernel sandbox that macOS applies to App Store applications, driven by `sandbox-exec`.
It starts instantly and it is enforced by the kernel for the whole process tree. The profile denies
everything and then allows the minimum: reading the project and the pinned toolchain, writing only
in the folders a tool needs, no network, and one assigned port on localhost when the application has
to be served. A supervisor adds limits of time, processor, memory, processes, file size and output.

The rest of the platform depends on a small protocol
([`sandbox/base.py`](../../backend/src/ai_factory/sandbox/base.py)), not on Seatbelt, so another
backend can be added without touching the agents or the tests.

**Where no backend exists, the platform refuses to run generated code.** There is no switch to
disable this.

## What it costs

- Runs only work on macOS today.
- Apple marks `sandbox-exec` as deprecated and does not document the profile language. Every rule the
  platform relies on is checked by tests that try to break it
  ([`tests/integration/test_sandbox.py`](../../backend/tests/integration/test_sandbox.py)).
- It shares the kernel with the host. Against an exploit of the kernel, a virtual machine is stronger.
- macOS does not enforce memory limits per process tree; a watchdog measures it ten times per second.
