# Demonstration

The factory builds a personal finance manager from the text below. It is the same path as any other
project: same form, same agents, same tools, same gates. The only thing that is special about it is
that its text is already written, so that anybody can repeat it.

```text
Build a personal finance management web application.

The application must allow users to:

* Create income and expense transactions.
* Categorize transactions.
* View monthly financial summaries.
* Filter transactions by date and category.
* Set monthly budgets.
* Visualize spending using charts.
* View their current balance.
* Edit and delete transactions.

Use React, TypeScript, FastAPI and SQLite.

Include validation, error handling, responsive design and automated tests.
```

## Repeat it

After the [installation](../README.md#installation), with Ollama running and `make start`:

1. Open <http://127.0.0.1:8400>, go to **New project** and press **Use the demonstration**.
2. Press **Build it**. The run opens by itself.

Or, without the interface:

```bash
make demo
```

Keep the computer plugged in. The platform can be closed and opened again: the run continues where
it was.

## What to look at

| Step | Who | Where | What to check |
|---|---|---|---|
| 1. Specification | You | Overview | The original text is stored and never changes |
| 2. Requirements | Product Analyst | Requirements | Requirements, criteria with example values, special cases, and the assumptions made about what the text does not say |
| 3. Architecture | Software Architect | Architecture | Components, data model, endpoints, pages, decisions and risks |
| 4. Plan | Project Planner | Tasks | The graph of dependencies, and the criteria that each task serves |
| 5. Development | Backend and Frontend Developers | Files, Logs | Which files come from the template, which are derived from the contract and which were written by a model. Answers that were rejected, and why |
| 6. Tests | QA Engineer | Tests, Testing center | The eight suites with the result of each test |
| 7. Correction | QA Engineer and developers | Results, Files | Each attempt: diagnosis, change, and whether it was kept or undone |
| 8. Audit | Code Reviewer, Security Auditor | Results | What was checked, what was found, and who says it: a tool or a model |
| 9. Documentation | Documentation Engineer | Files, folder `docs` | README, user guide with pictures of the application, technical guide |
| 10. Delivery | Release Manager | Results, Applications | The seven gates, and the package |

## What comes out

```text
personal-finance-manager/
├── backend/        FastAPI, SQLAlchemy, and its tests
├── frontend/       React and TypeScript, its tests, and the compiled interface in dist/
├── docs/           User guide, technical guide, requirements and architecture
│   ├── pictures/   Taken from the running application
│   └── reports/    Tests, audit, delivery, and the log of the run
├── Makefile        install, build, start, test, lint
└── README.md
```

It does not need the factory, nor anything from it. In any computer with Python 3.12 and Node:

```bash
make install && make build && make start
```

## A recorded run

Run 4 of the project, `run_01maj61pjhpk34zsje`, on 2026-12-23. MacBook Air M5, 16 GB, `ornith-1.5:9b` in Ollama.
The figures come from the database of the platform.

| Phase | Work |
|---|---|
| Analysis | 4 min 57 s |
| Design | 4 min 57 s |
| Plan | 1 min 31 s |
| Development | 20 min 44 s |
| Tests, almost all of it writing the acceptance scenarios | 37 min 22 s |
| Corrections | 10 min 38 s |
| Audit | 8 min 22 s |
| Documentation | 2 min 10 s |
| Release | 1 s |
| **Total** | **90 min 42 s** |

From the first minute to the last there were two hours and three minutes, because the platform was
closed several times in between.

### Tests

| Round | Passed | Failed | What happened |
|---|---|---|---|
| First | 190 | 2 | Variables that were never used, in tests that the platform itself had written. The platform was corrected |
| Second | 191 | 0 | |
| Third | 186 | 7 | The same code with two checks more: charts that were not in the design, and "Invalid Date" on the screen |
| Fourth | 187 | 5 | After the first corrections. The charts are gone, the date is still wrong |
| Fifth | 192 | 0 | After the last correction |

### Corrections

| File | Attempt | Result |
|---|---|---|
| `BudgetsPage.tsx` | 1 | Fixed |
| `TransactionsPage.tsx` | 1 | Better, and kept: the charts disappeared, but the model used the function for months in a column of days |
| `TransactionsPage.tsx` | 2 | The model returned the same file |
| `TransactionsPage.tsx` | 3 | Fixed, when it was also told which line broke a rule |

### What was not proved

Four of the 42 criteria: the list when a category has no transactions, the filter by dates and category
at once, and what two pages show when they open. The README of the application lists them. The two
filters were tried by hand afterwards, on the delivered package, and they work.

### How much help it had

This run was also the test of the platform. It was corrected and restarted 14 times while the run was
going on, most of them because the QA Engineer accepted weak proofs, and the run continued after each
one. The generated code was never edited by hand. A whole run with the final version, from beginning
to end and without touching anything, has not been made yet.

The three runs before it did not finish. The first was cancelled on purpose during its corrections, the
second failed because the analysis repeated a requirement four times, and the third was cancelled
because its design asked people to type the number of a category. Each one left a rule behind.

### Outside the factory

The package was unpacked in another folder and used as its README says. `make install`, `make build`,
`make start`, `make lint` and `make test` worked, with 102 tests of the backend and 46 of the
interface. Then it was used by hand: totals at the limits of a month, deleting a category in use,
wrong types, wrong months.

That showed one defect that no test had noticed: in the report of spending, a category without expenses
says that it has one, although its total is right. No page shows that number.

## What can change

A language model does not answer twice the same. Another run will have other sentences, another
design, other mistakes and perhaps another ending. These things do not change:

- A run that ends as *completed* passed the seven gates.
- A run that ends as *failed* says which ones it did not pass, and its package is marked as
  *partial*.
- Everything that happened can be read afterwards.

A failed run can be resumed: it gets another round of attempts and starts from what it had.

## Script for a video

Three minutes. The run lasts much longer, so it is recorded in pieces. When the picture is sped up,
**say it on the screen** ("20 × speed"), and show the clock of the run, which is always visible in
the monitor.

Before recording: a clean terminal, the platform open at 1440 × 900 with the dark theme, and
notifications off. Record the whole run and cut afterwards; nothing has to be acted.

| Time | On the screen | Voice |
|---|---|---|
| 0:00 – 0:12 | The finished application: a transaction is added and the balance changes | "Nobody wrote this application. I described it in a few sentences, and a team of AI agents built it on this laptop, without the cloud." |
| 0:12 – 0:28 | **New project**, *Use the demonstration*. Scroll through the text. Press **Build it** | "This is all I gave it: eight things that a person has to be able to do, and the technologies." |
| 0:28 – 0:48 | **Requirements**: a criterion with its example values, then the assumptions | "First, an analyst turns it into requirements that can be tested. What I did not say, it writes down as an assumption, so I can disagree." |
| 0:48 – 1:05 | **Architecture**: the data model and the endpoints. Then **Tasks**: the graph | "The architect designs the data, the API and the pages. That design is a contract, and the plan comes out of it." |
| 1:05 – 1:30 | **Execution monitor**, sped up. Stop on a rejected answer in **Logs** | "The developers write one file at a time. Here a file was rejected before it reached the tests, and this is the reason that the model received." |
| 1:30 – 1:55 | **Tests**: the suites pass one by one. Then the browser tests | "Agents do not decide when they are finished. The tests do, and they are written by somebody else, from the contract. The last ones use a real browser." |
| 1:55 – 2:20 | **Results**: a correction. Show the diagnosis and the difference between versions | "When something fails, the factory looks for the cause and asks for a correction. If it does not improve the result, it is undone." |
| 2:20 – 2:38 | **Results**: gates and audit. Show what was left unverified | "Before delivering, it audits the code and checks seven conditions. What could not be proved is said here, with that word." |
| 2:38 – 2:55 | Terminal: unzip the package in an empty folder, `make install`, `make start`, open it | "And this is the delivery: source code, tests and documentation. It runs without the factory." |
| 2:55 – 3:00 | The repository | "It is open source. The link is below." |

If the recorded run had no corrections, or ended as failed, tell that instead. The interesting part
of this project is that it knows the difference.
