# 6. One stack for generated applications, installed once and used offline

## What it had to solve

Letting an agent choose and install packages has three problems: a wrong name can install a hostile
package, versions change from one run to the next, and installing needs network at the very moment
when the code should have none.

## Decision

Generated applications use React, TypeScript, FastAPI and SQLite, with the exact versions of a
template that belongs to the platform. `ai-factory setup` installs those packages once, with their
hashes checked and without running their install scripts, and looks up their known vulnerabilities in
the public OSV database. Runs mount the result read-only and work completely offline.

A delivered application contains its own lock files. It installs from the public registries, without
the platform.

## What it costs

- A specification that asks for another stack gets this one, and the requirements say so.
- PostgreSQL is not offered for generated applications, although the specification of the platform
  allowed it: it would be an option nobody has tested.
- Advisories are as recent as the last `setup`. Every audit report carries that date.
