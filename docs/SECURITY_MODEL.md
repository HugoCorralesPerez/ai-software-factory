# Security model

The platform runs, on your computer, code that nobody has read. This document says what stops that
code, what does not, and what you should know before using it.

To report a vulnerability, see [SECURITY.md](../SECURITY.md).

## What is trusted

| | Trusted? | Why |
|---|---|---|
| You, at this computer | Yes | There are no accounts. The server only listens on `127.0.0.1` |
| The specification | No | It may come from somebody else, and may contain instructions for the agents |
| What a model answers | No | It can be wrong, or repeat instructions hidden in a text |
| Generated code | No | Nobody has reviewed it |
| Pinned dependencies | Partly | Exact versions, hashes checked, known vulnerabilities consulted |
| Other websites open in your browser | No | They could try to give orders to a local server |

## Layers

### 1. Agents can do very little

An agent receives text and returns text. It has no tools: it cannot run a command, open an address
or read a file by itself. The platform decides what to run and shows it the result.

What it writes goes through one module that checks three things, in this order:

1. The path stays inside the project. Links that lead outside are not followed.
2. The author may write that path. A frontend developer cannot touch the backend, nor the tests.
3. The file is not locked. Tests, routes, configuration and dependencies are.

Agents cannot publish, deploy, install packages or spend money. There is no code that does it.

### 2. The specification is data

It is delimited and introduced as "what the customer wrote". Invisible characters are removed.
A detector looks for signs of [prompt injection](../backend/src/ai_factory/security/injection.py),
such as asking to ignore instructions or to skip the tests, and adds a warning to the run.

The detector is a smoke alarm, not a wall: somebody determined will write around it. Nothing depends
on it. If an agent is convinced of something, it still has the permissions of layer 1, and what it
writes still runs in layer 3.

### 3. Generated code runs isolated

Every program that touches a generated project runs in the macOS kernel sandbox, including
formatters and compilers. The profile starts by denying everything.

| | Allowed |
|---|---|
| Reading | The project, the pinned toolchain, the libraries of the system |
| Writing | A private temporary folder, and only the folders that each tool needs |
| Programs | Python, Node and the tools of the toolchain |
| Network | None, DNS included. A server gets one port on localhost |
| Environment | Built from nothing. Variables of the platform, where credentials live, are not inherited |
| Time, processor, memory, processes, file size, output | Limited. The whole process tree is killed when one is exceeded |

Tests try to break each one of these rules:
[`test_sandbox.py`](../backend/tests/integration/test_sandbox.py).

**If the sandbox is not available, nothing runs.** There is no option to continue without it.

### 4. The browser of the tests

The interface is generated code too. The tests open it in Chromium with its own sandbox, an empty
profile, no name resolution, and every request outside the application blocked.

### 5. Dependencies

Runs cannot install anything. `ai-factory setup` installs, once, the exact versions of the lock files
with their hashes, without running their install scripts, and asks [OSV](https://osv.dev) for known
vulnerabilities. That query contains only names and versions of public packages. Each audit says when
it was made.

### 6. The server of the platform

It has no accounts, so its enemy is another page in your browser. It only answers to its own names
(which stops DNS rebinding), rejects orders that come from another origin, allows no framing and
sends a strict content security policy.

### 7. Credentials

They are read from the environment or from `backend/.env`, which git ignores. They are never stored in
the database, returned by the API, written in the log or passed to generated code. Settings only says
whether each one is present.

### 8. External providers

By default nothing leaves your computer. An external provider is not even contacted until you allow
it in Settings, and then the specification and the generated code are sent to it, at your cost.
Whether an address is external is decided by the address.

## What the audit checks

The Security Auditor runs, for every application: the security rules of Ruff, a search for secrets,
unsafe patterns in the interface, known vulnerabilities, and five probes against the running server
(protection headers, errors that reveal internals, files outside the application, hostile text,
access from other websites). A check that could not run is reported as *not run*, and blocks the
release.

This is an automatic review of a small application. It is not a penetration test and certifies
nothing.

## What it does not protect from

- **Exploits of the kernel.** The sandbox shares it with your system. A virtual machine is stronger.
- **The deprecation of `sandbox-exec`.** Apple does not document it and could remove it.
- **A memory spike shorter than a tenth of a second.** That is how often memory is measured.
- **A hostile package among the pinned ones.** Hashes guarantee that it is the one that was locked,
  not that it is good.
- **Applications once delivered.** They have no accounts and are meant for one person on one computer.
  Do not expose them to the internet as they are.
- **Somebody with access to your user account**, who can read `~/.ai-software-factory` like you.
