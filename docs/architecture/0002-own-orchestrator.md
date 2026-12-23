# 2. Own orchestrator instead of an agent framework

## What it had to solve

A run has fixed phases, a graph of tasks that is different every time, budgets, human approvals and
a correction loop with precise rules about what may be kept. It takes long enough that being
interrupted is normal: the laptop sleeps, the user closes the terminal, the process dies.

## Considered

**LangGraph** models an application as a graph of nodes with a checkpointed state. It would give
persistence and human-in-the-loop for free. But the interesting parts would still have to be
written: the rules that decide whether a correction stays, the budgets, the sandbox, the evidence.
The state of a run would live in the serialised checkpoints of a library instead of in tables that
the interface can query, and the platform needs those tables anyway, to answer questions such as
"which tests failed in the second round". Two sources of truth would have to agree.

**Agents that talk to each other** until they consider the work done. With a small local model this
is the least reliable option: nothing guarantees that the conversation ends, or that it ends with
something that works.

## Decision

The orchestrator is ordinary code, in [`backend/src/ai_factory/orchestrator`](../../backend/src/ai_factory/orchestrator):

- An explicit state machine. An illegal change of phase is an exception, not a row in the database.
- One function per phase. It reads what the previous phases stored, does its part, stores the result
  and says what comes next. Repeating it after an interruption is safe.
- Agents do not call each other. The orchestrator gives each one an order with the exact context it
  needs, checks the answer and stores it. The next agent reads the result, not the conversation.
- Every request to a model, execution, file change and decision is a row, written in its own short
  transaction by a single module.

## What it costs

- Around 2,500 lines that a framework would have shortened.
- The phases are fixed. Adding a new kind of process means writing code, not drawing a graph.
