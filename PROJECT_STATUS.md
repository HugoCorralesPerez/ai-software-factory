# Project status

Updated on 2026-12-23. Version 0.1.0, **not tagged yet**: the acceptance criteria are not all verified.

## By phase

| Phase | State | What supports it |
|---|---|---|
| 0. Research | Done | [Decisions](docs/architecture/README.md) |
| 1. Foundation | Done | API, database, migrations, command line |
| 2. Orchestration | Done | State machine, queue, recovery, limits. A real run survived several restarts of the platform |
| 3. Agents | Done | Ten roles with permissions. Used with a real local model |
| 4. Code generation | Done | Contract first: template, derived code, and files written by agents |
| 5. Sandbox | Done | Tests that try to escape from it |
| 6. QA engine | Done | Eight suites, correction loop, audit |
| 7. Interface | Done | The eight sections, with the live state of the runs |
| 8. End-to-end demonstration | **In progress** | See below |
| 9. GitHub preparation | **In progress** | Documents written. Missing: screenshots, changelog, results of the demonstration |
| 10. Final audit | Pending | |

## What is verified

- Unit tests of the backend, style and types pass (last commit).
- Component tests and build of the interface passed. It has not changed since.
- Whole runs with a scripted model, up to the package, passed before the last changes of the planner
  and of the checks of the code. **They have to run again.**
- The finance application was built once, file by file, with the local model `ornith-1.5:9b`, and
  passed the eight suites. That was a test bench, not a run of the platform.

## The demonstration

The first real run of the platform analysed the text, designed the application and wrote most of the
backend by itself. It cannot finish without being resumed: the report `balance` used up its attempts.
Every weakness that it showed has been corrected in the platform, so **the run that will be published
has to be a new one**, from the beginning.

## Next steps, in order

1. Show the text of each line in the problems that are sent back to a developer. The model cannot
   count lines, so "Line 112" alone makes it correct the wrong place.
2. Let the first run end, resume it, and look at how the correction loop behaves with a real model.
3. Correct the minimum version of Node. React Router and jsdom need `^22.22.2 || ^24.15.0 || >=26`,
   and these places still say 22.12: both `package.json`, the `Makefile` of the template,
   `sandbox/toolchain.py` and `documents/manual.py`. The template changes, so `ai-factory setup` is
   needed again. Not during a run.
4. Run the integration tests.
5. New run of the demonstration, from the beginning. Unpack its package outside the factory and start
   it following its own README.
6. Take the screenshots with `scripts/take-screenshots.py` (never executed yet), and write the results
   in `README.md` and `docs/DEMO.md`.
7. `CHANGELOG.md` and release notes.
8. Check the 18 acceptance criteria one by one. Only then, the local tag `v0.1.0`.

## Not verified

- The workflow of GitHub Actions has never run on GitHub. Its syntax was checked.
- OpenAI-compatible servers and Claude were only tested against a simulated server.
- `scripts/*.sh` have not been executed from a clean copy.
- There is no Docker backend for the sandbox.
