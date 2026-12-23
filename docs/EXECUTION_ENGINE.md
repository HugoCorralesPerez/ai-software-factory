# Execution engine

How a run advances, survives interruptions and always ends. The code is in
[`orchestrator`](../backend/src/ai_factory/orchestrator).

## One phase at a time

The engine looks at the phase of the run in the database, calls the function of that phase and
stores where it leads. It keeps nothing in memory that matters:

- A phase starts by reading what the previous ones stored.
- If the documents or files of a phase already exist, they are not made again.
- A task that was half done when the process died goes back to *pending*. Files that had already been
  accepted are recognised by their digest and kept.
- When development continues after a pause, accepted files are checked again. If the platform was
  updated and one of them would not pass today, its task is opened again, because the files that use
  it would fail and their authors would get the blame.

A run is worked on by one thread. By default the platform works on one run at a time and the others
wait in a queue, because a local model and a browser already use most of a laptop. Both numbers can
be changed: `FACTORY_CONCURRENT_RUNS`, and "Tasks at the same time" in Settings.

## Interruptions

| What happens | What the run does |
|---|---|
| You close the platform | The current step stops, the run is marked as interrupted |
| The process is killed or the computer restarts | The next start finds the run still marked as running, and treats it as interrupted |
| The platform starts again | Interrupted runs continue by themselves, unless Settings says otherwise |
| You press **Cancel** | The model stops writing and the processes in the sandbox are killed. It takes effect in less than a second in most cases |
| You press **Resume** on a failed or cancelled run | It returns to the phase where it stopped, with a new budget |

## Budgets

Every run has limits, stored when it is created, so changing the settings does not change the rules
of a run in progress. When one is reached, the run stops and says which.

| Limit | Default | Counts |
|---|---|---|
| Time of work | 240 minutes | Waiting for your approval does not count |
| Answers from the model | 300 | |
| Tokens | 2,000,000 | Read and written |
| Attempts per answer | 4 | How many times an answer can be sent back with its problems |
| Attempts per task | 2 | Starting the task again from the beginning |
| Correction rounds | 5 | |
| Attempts per failure | 3 | Corrections of the same problem |
| Time and memory of an execution | 180 seconds, 2 GB | Each program run in the sandbox |

Resuming a run that had finished grants the budget once more. Continuing after a restart grants
nothing.

## Tasks

The plan is a graph calculated from the blueprint. A task starts when everything it needs is ready.
If something it needs fails, the task is *blocked* and says by what.

```mermaid
stateDiagram-v2
  direction LR
  [*] --> pending
  pending --> running
  running --> unverified: files accepted
  unverified --> completed: its tests pass
  unverified --> failed: one of its tests fails
  failed --> completed: a correction works
  running --> failed: no acceptable answer
  pending --> blocked: it needs a failed task
  running --> pending: interrupted
```

*Unverified* is the honest name for "the agent says it is done". Only a test that covers the task
changes it.

## How an answer is accepted

The same loop is used for documents and for code:

1. Ask, with an answer constrained to a schema when it is data.
2. Check. For data: the schema and the rules of that document. For code, in this order:
   - forbidden constructs, notes such as `TODO` or `placeholder`, format, linter and compiler;
   - a probe that imports the module, compares it with the contract and uses it: it calls each function
     with an empty database and with stored records, and it creates, changes and deletes a record,
     checking what is stored after each step. A query that joins tables without a condition is an
     error here, not a wrong total later;
   - in a page or a form, every title and label of the design has to be in the code.
3. Correct what has one right answer without asking. In code: imports that are missing or left over,
   unused names, a parenthesis closed with a brace. In documents: a requirement that is written
   twice, a report that only repeats the list of records.
4. If problems remain, show them to the model together with its last answer, and repeat. Each problem
   carries the code of its line, because a model cannot count lines, and the way to solve it when it
   is one of the mistakes that small models repeat.

The temperature rises slightly in each attempt, so that the model does not insist on the same idea.
An answer that never ends is cut at a length that fits each kind of file, and it is not shown to the
model again: it would go on with it.

## The correction loop

```mermaid
flowchart TB
  suites["Run the eight suites"] --> ok{"Everything passes?"}
  ok -- yes --> audit["Audit"]
  ok -- no --> doubt{"Is the expected figure<br/>of a report in doubt?"}
  doubt -- yes --> second["Second, blind calculation"]
  second -- "it agrees with the application" --> correct["Correct the test<br/>and record it"]
  second -- "it does not" --> who
  doubt -- no --> who["Find the files behind the failure"]
  correct --> suites
  who --> several{"More than one suspect?"}
  several -- yes --> qa["The QA Engineer chooses<br/>and explains the cause"]
  several -- no --> dev
  qa --> dev["Its author corrects the file"]
  dev --> affected["Run the affected suites"]
  affected --> better{"Fewer failures and<br/>nothing new broken?"}
  better -- yes --> keep["Keep the change"]
  better -- no --> undo["Undo it, remember why"]
  keep --> suites
  undo --> left{"Attempts left?"}
  left -- yes --> who
  left -- no --> audit
```

- **Who is behind a failure** is worked out without a model. An error raised inside a file accuses that
  file and no other. If there is none, the suspects are the file a checker complains about, or the
  pages and services that the contract connects with the test. The QA Engineer only chooses when
  several files remain.
- **The failures are read again after each correction**, because one defect often looks like several.
- **The author receives** its file, the failure, the code of the test, the diagnosis and what was
  already tried without success.
- **A change stays only if it is an improvement**: fewer failures, and no test that passed before
  fails now. Otherwise the file goes back to what it was.
- **After each round every suite runs again**, not only the affected ones.
- **When there is nothing left to try**, the run does not stop halfway. It is audited, documented and
  packaged as *partial*, and its final state is *failed*, with the reasons.

Serious findings of the audit enter the same loop, with one difference: a correction is accepted if
the tests are not worse, and the next audit says whether the finding is gone.

## The release gates

A run is *completed* only if all seven pass:

| Gate | It passes when |
|---|---|
| All the planned work is verified | Every development task was confirmed by tests |
| Every test suite ran and passed | The eight suites finished without failures |
| The acceptance criteria are met | None fails, and each essential requirement has at least one proof |
| The checks of the audit found nothing serious | Every check ran, and no tool found anything high or critical |
| The documentation is complete | The documents exist and their links lead somewhere |
| Tests and contract are the original ones | The digest of each protected file is the recorded one |
| The package works on its own | Unpacked in an empty folder, it starts, serves its interface and stores data |

## Following a run

Each thing that happens is an event with a number. The interface reads them from the database through
server-sent events: what is shown live is exactly what is stored, and a reconnection continues from
the last event seen. What a model is writing at this moment travels separately, because it changes
too often to be worth storing.
