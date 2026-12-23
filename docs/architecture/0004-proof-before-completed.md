# 4. Proof before "completed"

## What it had to solve

Models are convinced that their work is finished. A platform that repeats that conviction in a green
badge is worse than no platform.

## Decision

- A development task goes from *running* to **unverified** when its files compile and respect their
  contract. Only the tests that cover it can move it to *completed*. If one of them fails, it goes
  to *failed*.
- The tests are not written by whoever writes the code. Contract tests and browser journeys are
  derived from the blueprint before the code exists. Acceptance scenarios are written by the QA
  Engineer as data, rehearsed against the contract, and turned into tests by the platform.
- Tests are locked files. The developers have no permission to write them, their digest is recorded,
  and a release gate compares it at the end.
- A correction stays only if fewer tests fail and no test that passed before fails now. Otherwise it
  is undone. The same problem is attempted a limited number of times.
- A suite that does not produce a complete report counts as an error. Silence is never a pass.
- An application is *verified* when seven gates pass: verified tasks, tests, acceptance criteria,
  audit, documents, untouched tests, and a package that starts from an empty folder. If any of them
  fails the run ends as *failed*, and the package is still delivered, marked as *partial*.
- What a model thinks about the code is reported as an opinion and never blocks a release. What a
  tool measures does.

### The one exception

The only value in a test that nobody else can check is the expected result of a report ("the balance
is 1,150.50"), because the QA Engineer calculates it. If the application disagrees, the platform asks
for a second calculation that sees neither the first one nor the answer of the application. The test
is corrected only when that second calculation and the application agree. Every correction is
recorded and listed in the test report.

## What it costs

- Runs take longer. A large part of the time is spent proving, not writing.
- Criteria about things that cannot be tested automatically ("the interface is pleasant") are
  delivered as *unverified*, with that word.
- A test and the code could still be wrong in the same way if the blueprint itself misunderstood the
  specification. That is what the optional review of requirements and architecture is for.
