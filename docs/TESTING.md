# Testing

Two different things are tested here: the applications that the factory generates, and the factory
itself.

## Tests of a generated application

Eight suites, from the cheapest to the most realistic. Each one runs in the sandbox. When one cannot
run, it says why and counts as not passed.

| Suite | What runs | What it proves |
|---|---|---|
| Backend: lint and format | `ruff check`, `ruff format` | No obvious mistakes, one style |
| Backend: unit and API tests | `pytest` with coverage | The API respects its contract: validation, filters, conflicts, unknown records, reports |
| Acceptance tests | `pytest` | The figures and rules of the requirements, with their example values |
| Frontend: types, lint, format and design | `tsc`, `oxlint`, `prettier`, own checks | The interface compiles, one style; every page has the titles, controls and charts of the design, and no others |
| Frontend: component tests | `vitest` with coverage | Each page against a simulated API: loading, empty, errors, forms, navigation |
| Frontend: production build | `vite build` | It can be compiled for production |
| Running application | The real server with the compiled interface | It starts, serves every address and keeps its data after a restart |
| End-to-end tests in a browser | Chromium, with Playwright | People can do what the requirements say, on a desktop and on a phone |

Nothing is simulated in the last two: they use the real server, a real database file and a real
browser.

### Who writes the tests

| Tests | Written by | When |
|---|---|---|
| Contract tests of the API and of every page | The platform, from the blueprint | Before the code |
| Browser journeys | The platform, from the blueprint | Before the code |
| Acceptance scenarios | The QA Engineer, as data that the platform turns into tests | After the code, without seeing it |

The developers write none of them, and cannot change them.

### A scenario is rehearsed before it judges

A wrong test is worse than no test, because it sends somebody to break something that works. The QA
Engineer writes a scenario as a list of calls and expected answers. Before accepting it, the
platform plays it against the contract: does the operation exist, is the data valid, would that
filter return two records? If it does not make sense it goes back with the reason.

The expected figure of a report is the one thing the contract does not know. If the application
disagrees with it, a [second blind calculation](EXECUTION_ENGINE.md#the-correction-loop) decides who
is right.

### A screen does not prove the data

The component tests answer with prepared data. They prove that a message is shown, not that an amount
of 0 is refused. So when a criterion expects a figure, a rejection or a change in the data, only a
scenario against the real API counts. The rule reads the words of the criterion and errs on the side
of asking for more: "keeps the form open and shows an error" needs a scenario that proves the
rejection, even though the form belongs to the screen.

The figures of the criterion must be among the checks of its scenario: a criterion that ends in "a
balance of 700" is not proved by a coherent scenario about something else. And when the QA Engineer
answers that one of these criteria cannot be proved, it is asked once more before it is believed.

### What a criterion can be

- **Verified**: at least one test that exists to prove it passed, and none failed.
- **Failed**: one of its tests fails.
- **Unverified**: nothing proves it automatically. The report gives the reason.

Coverage is shown when the suite measured it, and "not measured" when it did not.

## Tests of the platform

```bash
make test              # fast: unit tests of the backend and component tests of the interface
make test-integration  # slow: real processes in the real sandbox
make check             # style and types
```

| Where | What it checks |
|---|---|
| `backend/tests/unit` | States, blueprint, plan, answers, scenarios, permissions, history, queue, API |
| `backend/tests/integration/test_sandbox.py` | Tries to escape: personal files, network, other programs, memory, processes, time |
| `backend/tests/integration/test_suites.py` | Breaks a working application in known ways and expects the right suite to notice |
| `backend/tests/integration/test_e2e.py` | The same with the interface, in a real browser |
| `backend/tests/integration/test_audits.py` | Plants secrets and unsafe code, and expects the audit to find them |
| `backend/tests/integration/test_repair.py` | The correction loop: keeps what helps, undoes what does not, stops |
| `backend/tests/integration/test_engine.py` | Whole runs, from the specification to the package |
| `frontend/src/**/*.test.ts(x)` | Pages of the interface through what a person sees, with a simulated API |

### The scripted model

Whole runs are tested with a model that answers from a script. It writes the
[reference application](../backend/src/ai_factory/generator/reference/library), a small library, and it
can be told to write a mistake first and correct it later, or to insist on it. **Everything else is
real**: the engine, the sandbox, the suites, the browser, the gates and the package. That is how the
correction loop can be tested without depending on what a language model feels like answering.

This model only exists in the tests. The platform has no demonstration mode: a run always uses the
provider that you choose.

### Markers

Tests that need something special skip themselves with a reason when it is missing: the sandbox of
macOS, the pinned dependencies (`ai-factory setup`) or Chromium.

## Continuous integration

[`ci.yml`](../.github/workflows/ci.yml) runs on every push and pull request: style, types and unit
tests of both halves, the build of the interface, the integration tests on a macOS machine, known
vulnerabilities of the four sets of dependencies, and a search for secrets in the history. It needs
no secrets and publishes nothing.
