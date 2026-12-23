# 3. Contract first: derive what follows, generate what needs judgement

## What it had to solve

A complete application is about a hundred files that must agree on hundreds of names. Asking a
9-billion-parameter model for all of them gives files that look right one by one and do not fit
together: a route that calls a service with another name, a page that reads a field that the API
never sends. Bigger models make fewer of these mistakes, not none.

## Decision

The Software Architect does not write code or free prose. It fills in a **blueprint**: entities with
their fields, reports with their results, and pages with what they show. The platform checks it
(references, reserved words, filters, reachable pages) before anybody depends on it, and returns the
exact problems to the model when something is wrong.

Everything that follows mechanically from the blueprint is written by code:

| Derived by the platform | Written by an agent |
|---|---|
| Project structure, configuration, base UI kit | Database models |
| HTTP routes and error handling | Validation schemas |
| Typed API client and data hooks | Business logic and report calculations |
| Navigation and routing | Forms |
| Contract tests of the API and of every page | Pages |
| Browser journeys | Acceptance scenarios |
| Technical documentation | User guide |

The unit of work of a developer agent is one file with one purpose. Its order contains the contract
of that file, what it can import, the rules that come from the requirements and one example of the
same kind taken from a reference application that is part of the tests of the platform.

In the recorded demonstration this meant 20 files of code written by the model, each one compiled and
compared with its contract before it is accepted.

## What it costs

- The platform builds one family of applications very deliberately: records that people create,
  filter, edit and summarise. A game, a chat or a scheduler does not fit in the blueprint, and the
  Product Analyst writes down what is left out.
- The conventions (a dialog per form, a row of actions per record) are shared by every generated
  application. They look like members of a family.
- Changing a convention touches the generator, the briefs and the derived tests together. Tests of
  the platform compare them, so that they cannot drift apart unnoticed.
