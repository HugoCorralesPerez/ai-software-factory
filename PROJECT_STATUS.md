# Project status

Updated on 2026-12-23. Version 0.1.0.

## By phase

| Phase | State | What supports it |
|---|---|---|
| 0. Research | Done | [Decisions](docs/architecture/README.md) |
| 1. Foundation | Done | API, database, migrations, command line |
| 2. Orchestration | Done | State machine, queue, recovery, limits. A real run survived 14 restarts of the platform |
| 3. Agents | Done | Ten roles with permissions. Used with a real local model |
| 4. Code generation | Done | Contract first: template, derived code, and files written by agents |
| 5. Sandbox | Done | Tests that try to escape from it |
| 6. QA engine | Done | Eight suites, correction loop, audit |
| 7. Interface | Done | The eight sections, with the live state of the runs |
| 8. End-to-end demonstration | Done | [A recorded run](docs/DEMO.md#a-recorded-run), completed and used outside the factory |
| 9. GitHub preparation | Done | Documents, workflow and real pictures. Published on 2026-12-23 |
| 10. Final audit | Done | The table below |

## Acceptance criteria

| # | Criterion | State | How it was verified |
|---|---|---|---|
| 1 | The platform starts locally | Verified | `scripts/setup.sh` and `scripts/start.sh` in a clean copy of the repository |
| 2 | A specification can be entered | Verified | Four real runs. The form of the interface has its own tests |
| 3 | It generates requirements | Verified | 14 requirements and 42 criteria in the recorded run |
| 4 | It proposes an architecture | Verified | Data model, API, reports, pages, decisions and risks |
| 5 | It plans tasks | Verified | 19 tasks with dependencies |
| 6 | It coordinates real agents | Verified | 116 answers of a local model, stored with their questions |
| 7 | It generates a functional application | Verified | It was used by hand, outside the factory |
| 8 | It runs it in a controlled environment | Verified | 538 executions in the sandbox, and the tests that try to escape from it |
| 9 | It runs real tests | Verified | 192 in the last round, up to a real browser |
| 10 | It records the results | Verified | The five rounds are stored, with the failures of each one |
| 11 | It corrects errors when possible | Verified | Two pages corrected by the agent that wrote them, one in three attempts |
| 12 | It generates documentation | Verified | README, user guide, technical guide, requirements, architecture and reports |
| 13 | It delivers the source code | Verified | A package of 125 files |
| 14 | The application works on its own | Verified | `make install`, `build`, `start`, `lint` and `test` in another folder |
| 15 | The demonstration works from end to end | Verified, with help | The run was completed, but the platform was corrected and restarted while it went on. See below |
| 16 | The documentation is professional | Written | Whoever reads it has the last word |
| 17 | GitHub Actions runs the checks | **Partly verified** | Three of its four jobs pass on GitHub: backend, interface, and dependencies with the search for secrets. The fourth, on a Mac, ran once and failed 84 of 146 tests: the sandbox did not let the Python of that machine start. The cause is corrected and the 146 tests pass on the computer of development with a Python of the same kind; the job has not run again since |
| 18 | The limitations are documented | Verified | [README](README.md#current-limitations), and the list below |

## Not verified

- **A whole run without touching anything, with the final version.** The recorded one was also the test
  of the platform. Its phases have all worked with a real model, but not in one go.
- The job of GitHub Actions that needs a Mac, after the correction of the sandbox.
- OpenAI-compatible servers and Claude: only tested against a simulated server.
- The stops to approve the requirements and the architecture: tested with a scripted model, never used
  in a real run.
- Other specifications. The four real runs used the text of the demonstration.

## Known defects

- The generated finance application says that a category without expenses has one, in the report of
  spending. Its total is right. No suite of the factory notices it.
- There is no Docker backend for the sandbox, so generated code only runs on macOS.

## Next steps

1. Repeat the demonstration with the final version, without touching anything, and publish its result
   whatever it is.
2. Try specifications that are different from the finance manager.
3. Check the numbers of each report against records that leave some group empty.

## Data for GitHub

The name, the description and the topics of the repository:

- **Name:** `ai-software-factory`
- **Description:** An autonomous AI-powered software engineering platform that transforms natural
  language specifications into tested, documented and executable applications.
- **Topics:** `artificial-intelligence`, `multi-agent-systems`, `autonomous-agents`,
  `software-engineering`, `python`, `fastapi`, `react`, `typescript`, `code-generation`,
  `developer-tools`, `automation`, `software-testing`
