# 7. Local models first, other providers behind a permission

## What it had to solve

The platform must be useful without paying for anything and without sending a specification to
anybody. It must also not be tied to one model: they improve every month.

## Decision

Agents never talk to a provider. They go through a gateway that adds the budget of the run, live
progress, immediate cancellation and a complete record of each question and answer. Providers are
adapters behind a small interface:

| Provider | Where it runs | State |
|---|---|---|
| Ollama | This computer | Default. Used for every result published in this repository |
| OpenAI-compatible servers (llama.cpp, LM Studio, vLLM, hosted services) | Depends on the address | Tested against a simulated server only |
| Anthropic, through its official SDK | External, paid | Tested against a simulated server only |

Whether a provider is external is decided by its address, not by its configuration. An external one
is not even contacted until "Use external providers" is allowed in Settings.

### The recommended model

On a MacBook Air M5 with 16 GB, `ornith-1.5:9b` (MIT licence, 6.6 GB) leaves room for the browser and
the test suites. It was chosen among the models that fit in that memory after building the
demonstration with it. Any other model that follows a JSON schema should work; one that is larger
than the machine allows will be slow, not better.

### Designed for small models

- Questions are narrow and answers are constrained to a schema. Identifiers are assigned by the
  platform, so references cannot dangle.
- Files are written one at a time, with little context: only what that file needs.
- When an answer is rejected, the model sees the exact problems and only its last attempt. Small
  models do worse when the conversation fills up with their own mistakes.
- What has one right answer (a missing import, an unused variable) is corrected by code.
- What is valid in an answer is kept. The proofs of the acceptance criteria are asked for again one
  by one, not all together.
- Fields are written in the order in which one decides them. The grammar of Ollama sorts them by
  name, and a model that has to give the expected result before the operation guesses it. The adapter
  adds a letter to each name on the way out and removes it on the way back.

## What it costs

- A run with a local model takes more than an hour on that laptop: the recorded one, an hour and a half.
- The quality of what a model writes, above all in the pages, depends on the model. The platform
  can prove that something works; it cannot make it elegant.
