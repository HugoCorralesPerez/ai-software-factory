# Architecture

One local process does everything: it serves the interface, keeps the queue of runs and works on
them. The database is the source of truth, so closing that process at any moment loses nothing but
the step in progress.

The reasons behind the main choices are in [architecture/](architecture/README.md).

## The parts

```mermaid
flowchart LR
  person([You]) --> ui["Interface<br/>React"]
  ui -- "REST and live events" --> api["API<br/>FastAPI"]
  cli["Command line"] --> service
  api --> service["Run service<br/>queue and threads"]
  service --> engine["Run engine<br/>state machine"]
  engine --> agents["Agents"]
  engine --> quality["Quality<br/>suites, journeys, audit"]
  engine --> delivery["Delivery<br/>gates and package"]
  agents --> gateway["Model gateway<br/>budget and record"]
  gateway --> models["Ollama<br/>or another provider"]
  agents --> workspace["Project files<br/>write permissions"]
  quality --> tools["Project tools"]
  agents --> tools
  delivery --> tools
  tools --> sandbox["Sandbox"]
  sandbox --> app["Generated application"]
  engine --> journal["Journal"]
  gateway --> journal
  tools --> journal
  journal --> db[("SQLite")]
  api --> db
```

| Package of `backend/src/ai_factory` | Responsibility | Knows about |
|---|---|---|
| `domain` | Requirements, blueprint, plan, states. Pure logic: no input or output | nothing else |
| `llm` | One adapter per provider, behind one interface | the network |
| `agents` | Profiles, permissions, prompts, and how each answer is checked | `domain`, the gateway |
| `generator` | Template, and the code that follows from a blueprint | `domain` |
| `sandbox` | Runs a program with limits and without access to anything else | the operating system |
| `workspace` | The files of a project and the tools that act on them | `sandbox` |
| `quality` | Suites, acceptance scenarios, browser journeys, diagnosis of failures | `workspace`, `domain` |
| `security` | Audit checks, advisories, signs of prompt injection | `workspace` |
| `documents` | Every document, written from data | `domain` |
| `delivery` | Release gates, package, preview | `workspace`, `quality` |
| `orchestrator` | Phases, queue, recovery, correction loop, history | all of the above |
| `persistence` | Tables, sessions, migrations | SQLAlchemy |
| `api` | HTTP, live events, the compiled interface | `orchestrator`, `persistence` |

The interface lives in `frontend/src`: `api` (types generated from the backend, queries, live
stream), `lib` (pure functions), `components` and `pages`.

## Life of a run

```mermaid
stateDiagram-v2
  direction LR
  [*] --> created
  created --> analyzing
  analyzing --> requirements_ready
  requirements_ready --> designing
  requirements_ready --> analyzing: sent back
  designing --> architecture_ready
  architecture_ready --> planning
  architecture_ready --> designing: sent back
  planning --> developing
  developing --> testing
  testing --> fixing: something fails
  fixing --> testing
  testing --> auditing
  auditing --> fixing: serious finding
  auditing --> documenting
  documenting --> fixing: after a pause, a test fails
  documenting --> releasing
  releasing --> completed
  completed --> [*]
```

From any of these phases a run can also become *failed* or *cancelled*. Both remember the phase they
came from, so they can be resumed.

The phase says **where** a run is. A second field, the activity, says **whether it is moving**:
queued, running, waiting for approval, interrupted or finished. Keeping them apart is what lets a
restart leave a run as "developing, interrupted" without inventing phases.

The rules of the engine are in [EXECUTION_ENGINE.md](EXECUTION_ENGINE.md).

## From a sentence to a file

1. The **Product Analyst** turns the specification into requirements with acceptance criteria.
2. The **Software Architect** fills in the blueprint, in three questions: data, reports, pages. The
   platform checks each one and returns the exact problems.
3. The **Project Planner** gets a task graph calculated from the blueprint and the requirements, and
   adds what whoever develops each task has to watch out for.
4. The platform writes the template and everything that follows from the blueprint, and locks it.
5. The **developers** receive one order per file. An answer is stored, formatted, compiled and
   compared with its contract. If something is wrong, it goes back with the exact problem.
6. The **QA Engineer** writes acceptance scenarios as data. The platform rehearses each one against
   the contract, turns it into a test and runs the eight suites.
7. Failures become [corrections](EXECUTION_ENGINE.md#the-correction-loop).
8. The **Code Reviewer** and the **Security Auditor** run their tools and read the code.
9. The **Documentation Engineer** writes the user guide. The other documents come from the data.
10. The **Release Manager** checks seven gates and packages the result.

## The blueprint

The contract that everybody shares
([`domain/blueprint.py`](../backend/src/ai_factory/domain/blueprint.py)):

- **Entities**: fields with a type, limits, options, references to other entities, uniqueness and
  which of them can be filtered.
- **Reports**: parameters and results, including lists such as "spending by category".
- **Pages**: route, title and widgets: figures, bar, line and donut charts, progress bars, tables,
  forms and filters. Each one takes its data from an entity or from a report.

Paths, names of classes, labels of forms and locations of files are not in it. They are derived in
one place, so an endpoint is called the same in the router, the client, the tests and the documents.

## What is stored

Everything a person may want to know about a run is a row. Nothing has to be read from log files.

| Table | Content |
|---|---|
| `projects`, `runs` | Original specification, state, model, options, time used |
| `events` | The timeline, in order. The live stream is this table |
| `artifacts` | Requirements, architecture, plan, test report, audit, delivery. Every version |
| `tasks`, `task_dependencies` | The plan and how each task ended |
| `model_calls` | Each question to a model, its answer, tokens and time |
| `sandbox_executions` | Each program run in the sandbox: command, limits, output, result |
| `file_changes` | Each change of a file: author, reason, difference |
| `test_runs`, `test_cases` | Each execution of the suites, test by test |
| `fix_attempts` | Each correction: what failed, the diagnosis, whether it stayed |
| `findings` | Results of the audit |
| `approvals` | Decisions of a person |
| `applications` | What was delivered, its gates and its fingerprint |
| `preferences` | What is changed in Settings |

Files live outside the repository, in `~/.ai-software-factory` (or `FACTORY_HOME`):

```text
factory.db       the database
toolchains/      pinned dependencies of generated applications, one folder per set of versions
workspaces/      one folder per run, with the project being built
deliveries/      packages
previews/        unpacked applications started with "Try it"
```

## The API

Everything is under `/api/v1`. While the platform runs, its description is served at
`/api/v1/openapi.json`. The groups are:

| Group | What for |
|---|---|
| `/projects`, `/runs` | Create, follow, cancel, resume, approve |
| `/runs/{id}/…` | Evidence: tasks, events, documents, files, changes, tests, corrections, findings, questions, executions |
| `/agents`, `/testing`, `/applications` | The same evidence, across runs |
| `/runs/{id}/stream`, `/stream` | Server-sent events, resumable from the last one seen |
| `/settings`, `/providers`, `/system`, `/demo` | Configuration and state of the platform |
