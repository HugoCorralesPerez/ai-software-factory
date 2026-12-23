# AI Software Factory

**An autonomous AI-powered software engineering platform that transforms natural language
specifications into tested, documented and executable applications.**

Write what you need in plain words. A team of ten agents works out the requirements, designs the
application, writes it, tests it, corrects it, audits it, documents it, and hands you a package that
runs without the factory. It all happens on your own computer, with a local model by default.

![The execution monitor during a real run](docs/assets/monitor.png)

[The problem](#the-problem) ·
[Features](#features) ·
[How it works](#how-it-works) ·
[Screenshots](#screenshots) ·
[Demonstration](#end-to-end-demonstration) ·
[Installation](#installation) ·
[Limitations](#current-limitations) ·
[Documentation](docs/ARCHITECTURE.md)

## In short

| | |
|---|---|
| **You give** | A specification in natural language |
| **You get** | The source code of a web application (React, TypeScript, FastAPI and SQLite), its tests, its documentation, and the evidence of everything that was checked |
| **It runs on** | A Mac with Apple silicon. Developed on a MacBook Air M5 with 16 GB |
| **It costs** | Nothing. The default model is local and free, and nothing leaves the computer |
| **It is** | A complete, working first version (0.1.0), made to be read as much as to be used |

## The problem

Getting code out of a language model is easy. Knowing what you got is the hard part. It compiles, the
model says that everything is finished, and the filter by date leaves out the last day.

This project starts from that point: what a model writes is a proposal, and somebody else has to
prove that it works.

- A task that an agent finishes is **unverified**. Only a test turns it into *completed*.
- Tests are not written by whoever writes the code, and whoever writes the code cannot touch them.
- When something fails, the factory looks for the cause, asks its author for a correction, and keeps
  it only if more tests pass and none that passed before fails.
- When it cannot be fixed, the run ends as **failed**, says why, and delivers what there is marked as
  *partial*. There is no other way to reach a green badge than passing the seven release gates.

## Features

**From text to application**

- Requirements with acceptance criteria, special cases, and every doubt written down as an assumption
  that you can review.
- A blueprint with the data model, the API, the reports and the pages. It is the contract that
  everybody follows, and what can be derived from it is never asked to a model.
- A plan of tasks with dependencies, each one linked to the criteria that it serves.
- Database models, validation, business logic, forms, charts and pages, written file by file.

**Proof**

- Eight suites, from the linter to a real browser on a desktop and on a phone.
- A correction loop with limits, which remembers what was already tried.
- An audit with real tools: security rules, secrets, known vulnerabilities, and probes against the
  running application.
- Every acceptance criterion ends as verified, failed or unverified, with its reason.

**Control**

- Optional stops to approve the requirements and the architecture before any code is written.
- Budgets of time, model calls, tokens and corrections.
- Cancel and resume. Closing the platform loses only the step in progress.

**Nothing hidden**

- Each question to the model, its answer, and why it was rejected.
- Each file change and who made it, each program that ran, each test and each correction, including
  those that were undone.

## How it works

```mermaid
flowchart LR
  spec["Specification"] --> pa["Product Analyst<br/>requirements"]
  pa --> sa["Software Architect<br/>blueprint"]
  sa --> pp["Project Planner<br/>tasks"]
  pp --> dev["Backend and Frontend<br/>Developers"]
  dev --> qa["QA Engineer<br/>eight suites"]
  qa -- "something fails" --> fix["Diagnosis and<br/>correction"]
  fix --> qa
  qa --> audit["Code Reviewer and<br/>Security Auditor"]
  audit -- "serious finding" --> fix
  audit --> doc["Documentation<br/>Engineer"]
  doc --> rel["Release Manager<br/>seven gates"]
  rel --> app(["Application<br/>that runs by itself"])
```

Agents do not chat with each other. Each one receives an order, answers it, and the platform checks
the answer before anybody else sees it. They share results through the database and the project, so
a run can stop at any moment and continue later.

| Agent | What produces the result |
|---|---|
| Product Analyst, Software Architect, Backend Developer, Frontend Developer | A language model |
| Project Planner, QA Engineer, Code Reviewer, Security Auditor, Documentation Engineer | Rules and tools, with a model where judgement is needed |
| Release Manager | Rules only |

The details are in [Agents](docs/AGENTS.md) and [Execution engine](docs/EXECUTION_ENGINE.md).

## Architecture

```mermaid
flowchart LR
  you([You]) --> ui["Interface<br/>React"]
  ui -- "REST and live events" --> api["API<br/>FastAPI"]
  api --> engine["Run engine<br/>state machine and queue"]
  engine --> agents["Agents"]
  engine --> quality["Tests and audit"]
  engine --> delivery["Release and package"]
  agents --> models["Local model<br/>or another provider"]
  agents --> sandbox["Sandbox"]
  quality --> sandbox
  delivery --> sandbox
  sandbox --> project["Generated project"]
  engine --> db[("SQLite")]
  api --> db
```

One local process serves the interface, keeps the queue and works on the runs. The database is the
source of truth.

- **Own orchestrator.** Tasks, retries, limits, recovery and history are plain code over a database,
  not a framework ([why](docs/architecture/0002-own-orchestrator.md)).
- **Contract first.** Routes, the typed API client, navigation, contract tests and browser journeys
  are derived from the blueprint. The model writes what needs judgement
  ([why](docs/architecture/0003-contract-first-generation.md)).
- **Models are interchangeable.** Agents talk to a gateway, never to a provider
  ([why](docs/architecture/0007-local-models-first.md)).

Read the [architecture](docs/ARCHITECTURE.md) for the whole picture, and the
[decisions](docs/architecture/README.md) for what was discarded and what each choice costs.

## Technology

| Part | Made with |
|---|---|
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite |
| Interface | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router |
| Models | Ollama. Adapters for OpenAI-compatible servers and for Claude |
| Isolation | The kernel sandbox of macOS |
| Tests | Pytest, Vitest, Testing Library, Playwright |
| Quality | Ruff, mypy (strict), oxlint, Prettier, GitHub Actions |
| Generated applications | React 19, TypeScript, Vite, Tailwind CSS, FastAPI, SQLAlchemy, SQLite |

## Screenshots

All of them come from the real application, with the history of the run described
[below](#end-to-end-demonstration). They are taken by
[a script](scripts/take-screenshots.py).

| | |
|---|---|
| ![Dashboard](docs/assets/dashboard.png) **Dashboard** | ![New project](docs/assets/new-project.png) **New project** |
| ![Architecture of a run](docs/assets/architecture.png) **Architecture designed in a run** | ![Tasks and dependencies](docs/assets/tasks.png) **Tasks and dependencies** |
| ![Agents](docs/assets/agents.png) **Agents** | ![Testing center](docs/assets/testing.png) **Testing center** |
| ![Results of a run](docs/assets/results.png) **Release gates, corrections and audit** | ![Generated application](docs/assets/application.png) **An application made by the factory** |

## End-to-end demonstration

> **Pending.** The recorded run is not finished yet, so there are no results to show here. See
> [PROJECT_STATUS.md](PROJECT_STATUS.md).

The factory builds a personal finance manager from a short text. [How to repeat it](docs/DEMO.md).

## Installation

You need a Mac with Apple silicon and:

| | Version | How |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | 0.13 or newer | `brew install uv` |
| [Node.js](https://nodejs.org) | 22.22.2, 24.15, 26 or newer | `brew install node` |
| [Ollama](https://ollama.com) | 0.40 or newer | `brew install ollama` |

Python is not in the list because uv downloads its own.

```bash
git clone <address of this repository>
cd ai-software-factory
make setup
```

`make setup` installs the packages of both halves, Chromium for the tests, and the pinned
dependencies of the applications (about 200 MB in `~/.ai-software-factory`). At the end it says what is
ready and what is missing.

Then download a model. The recommended one for 16 GB of memory takes 6.6 GB of disk:

```bash
ollama pull ornith-1.5:9b
```

## Configuration

Nothing is mandatory. The model, the limits and the permissions are chosen in **Settings** and take
effect in the next run.

What belongs to the computer goes in environment variables or in `backend/.env`. All of them are
described in [`.env.example`](.env.example); these are the most useful ones:

| Variable | Default | What for |
|---|---|---|
| `FACTORY_HOME` | `~/.ai-software-factory` | Database, work folders and packages |
| `FACTORY_PORT` | `8400` | Port of the platform, always on `127.0.0.1` |
| `FACTORY_CONCURRENT_RUNS` | `1` | Runs at the same time |
| `FACTORY_OLLAMA_URL` | `http://127.0.0.1:11434` | Address of Ollama |
| `FACTORY_OPENAI_BASE_URL` | empty | Any server that speaks the OpenAI chat protocol |

Claude is also supported, through the official SDK. It is a paid external service, so it needs the
"Use external providers" permission in Settings and your credentials:

```bash
uv sync --project backend --extra anthropic
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

## Running it

```bash
ollama serve   # unless the Ollama application is already open
```

```bash
make start
```

Open <http://127.0.0.1:8400>. `make help` lists the other commands: development mode, tests, checks,
and `make doctor`, which says what this computer has and what is missing.

## Usage example

1. In **New project**, write the specification. A few sentences with what people must be able to do
   work better than a long document. This one only shows how to write it; the one that was really
   built is in the [demonstration](#end-to-end-demonstration):

   ```text
   Build an application to manage the equipment that our photography club lends to its members.

   Members borrow cameras, lenses and lights. I need to:

   * Keep a list of equipment with its category, serial number and state.
   * Keep a list of members.
   * Register loans, with the day of the loan and the expected return.
   * See what is lent now and what is overdue.
   * Know which equipment is lent the most.

   A piece of equipment that is being repaired cannot be lent.
   ```

2. If you want to review the requirements or the architecture before going on, ask for a stop in the
   options of the run.
3. Follow it in **Execution monitor**, or close the page and come back later.
4. When it finishes, **Results** says which gates passed. **Applications** has the package and a
   button to try the application in the sandbox.

The same from the command line:

```bash
cd backend && uv run ai-factory run ../photo-club.md --name "Photo club"
```

The package is a normal project. Outside the factory:

```bash
make install && make build && make start
```

## Testing

```bash
make check             # style and types
make test              # unit tests of the backend, component tests of the interface
make test-integration  # real processes in the real sandbox, including whole runs
```

The integration tests break a working application in known ways and expect the right suite to notice,
try to escape from the sandbox, and make whole runs with a model that answers from a script.
Everything else in them is real. That scripted model exists only in the tests: the platform has no
demonstration mode.

[Testing](docs/TESTING.md) explains both the tests of the platform and those of the applications.

## Security

The platform runs code that nobody has read, so it assumes the worst of it:

- **Agents have no tools.** They receive text and return text. What they write is checked against the
  permissions of their role before it reaches the disk.
- **Everything runs in a sandbox** that denies by default: no personal files, no network, no other
  programs, no environment variables, with limits of time, memory and processes. Without a sandbox,
  nothing runs.
- **The specification is data**, not orders. Signs of prompt injection are reported, and no defence
  depends on noticing them.
- **Nothing leaves the computer** unless you allow an external provider. Agents cannot publish,
  deploy, install or buy anything, because no code here does it.

The [security model](docs/SECURITY_MODEL.md) says what is trusted, what is not, and what it does not
protect from. To report a problem, see [SECURITY.md](SECURITY.md).

## Current limitations

- **One kind of application.** Business applications with records, lists, filters, forms, summaries
  and charts, for one person on one computer. No accounts, payments, file uploads or external
  services.
- **One technology stack.** React, TypeScript, FastAPI and SQLite.
- **macOS only** for running generated code. On other systems the platform opens but refuses to
  execute applications: it does not pretend an isolation that it does not have.
- **It takes time.** A run with a local model lasts from many minutes to more than an hour on a laptop.
- **A small model makes mistakes.** The tests find many of them and the loop corrects some. A run can
  end as failed, and running it again gives a different application.
- **Tests prove what they test.** A misunderstanding in the requirements is tested as faithfully as
  a success. That is what the optional review is for.
- **The audit is automatic.** It is not a penetration test and it certifies nothing.
- **Hosted providers were only tested against a simulated server**, not against the real services.

## Roadmap

Ideas in order of interest, without dates:

1. A Docker backend for the sandbox, to run on Linux.
2. Changing an application that already exists from a new request.
3. PostgreSQL as an option, with migrations in the generated application.
4. User accounts in the generated applications.
5. More kinds of screens: calendars, boards, file attachments.
6. A set of specifications to measure how often each model succeeds.

## Contributing

Problems, ideas and changes are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) says how to start, and
[DEVELOPMENT.md](docs/DEVELOPMENT.md) where each thing is. Please follow the
[code of conduct](CODE_OF_CONDUCT.md).

## Licence

[MIT](LICENSE). Generated applications are yours: use them as you like, after reading them.
