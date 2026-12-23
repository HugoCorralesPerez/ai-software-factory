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
| 9. GitHub preparation | **In progress** | Documents written. Missing: screenshots and the results of the demonstration |
| 10. Final audit | Pending | |

## What is verified

- Unit tests of the backend, style and types pass (last commit).
- `scripts/setup.sh` and `scripts/start.sh` work from a clean copy of the repository.
- Component tests and build of the interface passed. It has not changed since.
- The 128 integration tests pass on this computer: the sandbox, the suites, the correction loop, and
  whole runs up to the package with a scripted model (2026-12-23).
- The finance application was built once, file by file, with the local model `ornith-1.5:9b`, and
  passed the eight suites. That was a test bench, not a run of the platform.

## The demonstration

The first real run was a trial. The model analysed the text, designed the application and wrote it, the
suites found 32 failures, and the correction loop solved the first ones. It was cancelled on purpose:
every weakness that it showed (seven of the platform, one of the design) is corrected in the code.

The second run failed in the analysis: the model wrote one requirement twice in its four attempts, and
the platform sent the whole document back each time. Now it leaves the repetition out by itself.

The run that will be published is the fourth one, from the beginning, started on 2026-12-23 at 20:29:
`run_01maj61pjhpk34zsje`. Its results will be written in the README, whatever they are.

While it was testing, the platform was corrected and restarted several times, because the QA Engineer
was accepting tests of the interface as proof of what the API does. The run goes on by itself after
each restart, and the proofs that would not be accepted now are written again.

The three before it were useful to correct the platform, and they are still in the history of the
project. The first was cancelled during the corrections, the second failed because one requirement
was repeated, and the third was cancelled while it was developing: its design asked people to type
the number of a category, and no rule noticed. Now there is one.

## Next steps, in order

1. Let the fourth run end. If it fails, correct the platform and resume it.
2. Unpack its package outside the factory and start it following its own README.
3. Take the screenshots with `scripts/take-screenshots.py` (never executed yet), and write the results
   in `README.md` and `docs/DEMO.md`.
4. Give the changelog its version and date, and write the release notes.
5. Check the 18 acceptance criteria one by one. Only then, the local tag `v0.1.0`.

## Not verified

- The workflow of GitHub Actions has never run on GitHub. Its syntax was checked.
- OpenAI-compatible servers and Claude were only tested against a simulated server.
- There is no Docker backend for the sandbox.
