# Development

## What you need

| | Version | For |
|---|---|---|
| macOS | 26 is the one it is developed on | Running generated code. Other systems can work on the platform, but not run applications |
| [uv](https://docs.astral.sh/uv/) | 0.13 or newer | Python and its packages. It downloads Python 3.13 by itself |
| [Node.js](https://nodejs.org) | 22.22.2, 24.15, 26 or newer | The interface, and the applications |
| [Ollama](https://ollama.com) | 0.40 or newer | A local model. Only needed to make real runs |

```bash
make setup
```

It installs the packages of both halves, Chromium for the tests, and the pinned dependencies of
generated applications (about 200 MB in `~/.ai-software-factory`). It can be run again.

## Everyday commands

`make help` shows them all.

```bash
make dev
```

The interface reloads itself on <http://localhost:5180>. The backend, on port 8400, is started again by
hand after a change, so that an edit does not interrupt a run.

| Command | What it does |
|---|---|
| `make check` | Format, lint and types |
| `make test` | Fast tests of both halves |
| `make test-integration` | Slow tests, with the real sandbox |
| `make format` | Applies the format |
| `make types` | Writes `frontend/src/api/types.ts` again after a change in the API |
| `make audit` | Known vulnerabilities |

To try something without touching your data, use another folder and another port:

```bash
FACTORY_HOME=/tmp/factory FACTORY_PORT=8500 uv run --project backend ai-factory serve
```

The pinned dependencies are installed per folder. To avoid downloading them again, link the ones you
have: `ln -s ~/.ai-software-factory/toolchains /tmp/factory/toolchains`.

## Where things are

```text
backend/
  src/ai_factory/          see docs/ARCHITECTURE.md for each package
    generator/template/    what every generated application starts from
    generator/reference/   the parts of a finished application that agents see as examples
  tests/unit, tests/integration, tests/support
frontend/
  src/api                  types, queries and live stream
  src/lib                  pure functions, with their tests
  src/components           by subject: run, tests, documents, charts, line...
  src/pages                one file per section, and one per tab of a run
docs/                      documentation. docs/architecture has the decisions
scripts/                   setup, start, development, types and screenshots
```

## How to change…

**The API.** Change `api/schemas.py`, `api/queries.py` or a route, run `make types`, and use the new
type in the interface. A test fails if you forget the second step.

**The database.** Change `persistence/models.py` and write a migration:

```bash
cd backend && uv run python ../scripts/new-migration.py "what changes"
```

A test compares the models with the result of the migrations. Migrations run by themselves when the
platform starts.

**What an agent does.** Its standing instructions are in `agents/instructions`, its orders in the
module of the agent, and the orders of the developers in `agents/briefs.py`. Prefer a check in code to
another sentence in a prompt: a check always works.

**The template of generated applications.** Edit `generator/template`. Its conventions are described to
the developers in `generator/conventions.py`, and a test compares both. If you change a version:

```bash
cd backend/src/ai_factory/generator/template/frontend && npm install --package-lock-only
```

```bash
cd backend/src/ai_factory/generator/template/backend && for part in requirements requirements-dev; do uv pip compile --no-header --universal --generate-hashes --python-version 3.12 $part.in -o $part.txt; done
```

Then run `ai-factory setup` and `make test-integration`: the reference application is built and tested
with the new versions.

**A model provider.** Implement the protocol of `llm/base.py` in a new module, name it in
`llm/registry.py`, and test it against a simulated server like the others.

**An isolation backend.** Implement `Sandbox` from `sandbox/base.py` and choose it in
`sandbox/selection.py`. It must pass `tests/integration/test_sandbox.py` without changing the tests.

## Conventions

- Python: `ruff` and `mypy --strict`. TypeScript: `oxlint` and `prettier`, strict types.
- A comment explains a reason that the code cannot show. Names and types explain the rest.
- Errors that a person can solve are a `FactoryError` with a sentence that says how.
- What a run does is recorded through the `RunJournal`. Nothing else writes in its history.
- Nothing is shown as true if it was not measured. "Unverified", "not run" and "not measured" are
  valid results; a zero or a green tick in their place is a bug.
- Texts of the interface: standard words, sentence case, no filler. Every status has a word and an
  icon, never only a colour.

## Looking at a run from outside

Everything is in the database:

```bash
sqlite3 -box ~/.ai-software-factory/factory.db "select agent, purpose, status, duration_ms/1000 as s from model_calls order by id desc limit 10"
```

The project that is being built is in `~/.ai-software-factory/workspaces/<run>/project`.
