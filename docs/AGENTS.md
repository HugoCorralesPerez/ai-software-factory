# Agents

Ten roles, each with a narrow job, the tools for it and a way to know whether it was done. They all
work with a single model: what changes is their instructions, their context and what they may touch.

An agent is not a conversation. It receives an order, answers it, and the platform checks the answer
before anybody else sees it.

## The team

| Agent | What produces the result | Delivers | May write |
|---|---|---|---|
| Product Analyst | Model | Requirements, acceptance criteria, doubts and assumptions | Nothing |
| Software Architect | Model | Blueprint, architecture document | Nothing |
| Project Planner | Rules, and a model for the notes | Task graph, traceability, notes for the developers | Nothing |
| Backend Developer | Model | Database models, schemas, business logic | `backend/app/{models,schemas,services}/*.py` |
| Frontend Developer | Model | Forms and pages | `frontend/src/components/*/*Form.tsx`, `frontend/src/pages/*Page.tsx` |
| QA Engineer | Tools, and a model for the scenarios | Acceptance tests, results, diagnoses | `backend/tests/acceptance/*.py` |
| Code Reviewer | Tools, and a model that reads | Findings that quote the code | Nothing |
| Security Auditor | Tools, and a model that reads | Findings, audit report | Nothing |
| Documentation Engineer | Data, and a model for the guide | README, user guide, technical documentation | `README.md`, `docs/*.md`, `docs/pictures/*.png` |
| Release Manager | Rules only | Gates, package, delivery report | Nothing |

The Release Manager uses no model on purpose. Whether something can be released has one right answer.
The same reason explains why the task graph is calculated: a task that a model forgets or invents
would cost a whole run.

Everything else, such as the template, routes, API client, navigation and contract tests, is signed
by **Platform**, which is not an agent.

## What defines an agent

Each profile is in [`agents/profiles.py`](../backend/src/ai_factory/agents/profiles.py): mission,
inputs, outputs, tools, success criteria and write permissions. Its standing instructions are a
Markdown file in [`agents/instructions`](../backend/src/ai_factory/agents/instructions). You can read
both in **Agents**, together with what each one has done and what it is doing now.

The permissions are not a request to the model. They are checked by the only module that can write
in a project ([`workspace/files.py`](../backend/src/ai_factory/workspace/files.py)): the path must
stay inside, the author must be allowed to write it, and the file must not be locked.

## How they share results

Through the database and the project, never by talking to each other:

```mermaid
flowchart LR
  spec["Specification"] --> analyst["Product Analyst"]
  analyst --> req["Requirements"]
  req --> architect["Software Architect"]
  architect --> bp["Blueprint"]
  bp --> planner["Project Planner"]
  req --> planner
  planner --> plan["Task graph"]
  plan --> dev["Backend and Frontend<br/>Developers"]
  bp --> dev
  dev --> code["Code"]
  req --> qa["QA Engineer"]
  bp --> qa
  code --> qa
  qa -- "failures and diagnosis" --> dev
  qa --> results["Test results"]
  code --> reviewer["Code Reviewer<br/>Security Auditor"]
  reviewer --> findings["Findings"]
  results --> docs["Documentation Engineer"]
  bp --> docs
  docs --> release["Release Manager"]
  findings --> release
  results --> release
  release --> package["Package"]
```

## What each one is asked

**Product Analyst.** Two questions: the product with its functional requirements, and then
qualities, doubts, edge cases and what is out of scope. Rejected if something listed in the
specification is not covered, or if an assumption contradicts the architecture: data kept in the
browser, or records that nobody has typed. Requirements that are written twice, that are checked like
another one, or that are really about the code, are left out without asking again.

**Software Architect.** Three questions: data, reports, pages. Rejected if a reference leads
nowhere, a name is reserved, a table would store something that the application calculates (a
summary, a chart, a month), a report hides a list in single figures or asks people to type the
number of a record, an entity has no page, or a report is never shown. Identical copies, and pages
that show the same as another one, are left out without asking again.

**Project Planner.** The tasks, their order, their importance and the criteria that each one serves are
calculated. The model writes what is easy to get wrong in each task, for whoever develops it.
Rejected if a task has no notes.

**Developers.** One file per question. The order contains its contract, the code it can use, the
rules of the requirements that concern it, and an example of the same kind. Rejected with the exact
messages of the compiler, the linter and the contract probe.

**QA Engineer.** For each requirement, scenarios written as data: which calls are made to the API and
what each must answer. They are rehearsed against the contract first, so that a wrong scenario does
not send a developer to break something that works. Criteria that only make sense on the screen are
matched with one of the tests of the interface. A criterion about a figure, a rejection or a change
in the data is not: those tests use prepared data and would prove nothing. Criteria without a proof
are declared as such.
When a test fails and several files could be guilty, it reads them and decides.

**Code Reviewer and Security Auditor.** They read files written by agents and report findings. A
finding that does not quote text that exists in the file is discarded, and the audit says how many
were.

**Documentation Engineer.** Writes the user guide. An explanation that mentions a page, button or
field that does not exist is left out. If a page is left without any, the guide is rejected, and if
there is no valid one, the platform writes a plain guide from the blueprint and says so.

## Limits

- An agent has no tools of its own: it cannot run commands, browse, install or publish anything. The
  platform runs the tools and shows it the result.
- Two readings of the same code by a small model may find different things. That is why opinions
  never block a release.
- The quality of the interface depends on the model more than anything else in the project.
