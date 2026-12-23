# 1. Stack of the platform

## What it had to solve

A long-running, single-user tool that lives on a laptop: it coordinates processes and model calls
for the better part of an hour, must survive being closed at any moment, and has to show live what
is happening. The laptop also runs the language model, so the platform itself has to be light.

## Decision

| Part | Chosen | Also considered |
|---|---|---|
| API | FastAPI and Pydantic 2 | Django (brings an ORM, an admin and accounts that are not needed) |
| Storage | SQLite in WAL mode, SQLAlchemy 2, Alembic | PostgreSQL (a server to install and keep running for one user) |
| Work | Threads of the same process | Celery or RQ with Redis (two more services for one queue of one user) |
| Live updates | Server-sent events read from the database | WebSockets (nothing travels from the browser that needs them) |
| Interface | React 19, TypeScript 7, Vite 8 | Next.js (server rendering brings nothing to a local tool that is behind no search engine) |
| Styles | Tailwind CSS 4 and own components | A component library (faster to start, but every product made with it looks the same) |
| Charts | Hand-written SVG | A chart library (four small charts do not justify its weight) |
| Lint | Ruff and mypy; oxlint and Prettier | typescript-eslint, which did not support TypeScript 7 when this was decided |
| Agents | Own orchestrator | LangGraph: see [decision 2](0002-own-orchestrator.md) |
| Isolation | macOS sandbox | Docker: see [decision 5](0005-sandbox.md) |

## What it costs

- One process does everything. That is right for one person and wrong for a team: there are no
  accounts, and a second machine cannot help.
- SQLAlchemy keeps the door to PostgreSQL open, but nothing has been tested on it. It would need its
  own migrations check and a different way to follow events.
- The types of the interface are generated from the API by a script of this repository, and a test
  fails when they are out of step. It replaces an OpenAPI generator, and it only knows what this API
  uses.
