# Contributing

Thank you for looking under the hood. Bug reports, ideas and pull requests are welcome.

## Reporting a problem

Open an issue with what you did, what you expected and what happened. If it is about a run, these
three things help more than anything else:

- the output of `make doctor`,
- the model you used,
- the page **Logs** of the run: the first event marked as an error, and the question to the model or
  the execution behind it.

Read them before you paste them. They contain your specification and paths of your computer.

A vulnerability is not an issue. See [SECURITY.md](SECURITY.md).

## Changing the code

1. For anything larger than a fix, open an issue first. It is cheaper to disagree there.
2. Prepare your computer with `make setup`. [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) explains where
   things are and how to change each one.
3. Make the change with its tests. A correction starts with a test that fails.
4. Run `make check` and `make test`. If you touched the sandbox, the suites, the template or the
   engine, run `make test-integration` too, on a Mac.
5. Open a pull request that says why, not only what.

## What will be asked of a change

- **Proof.** If it changes what agents write, show a real run before and after, and say with which
  model. One good run is an anecdote; say how many you made.
- **Honesty.** Nothing may be shown as done, tested or measured if it was not.
- **Limits.** Everything that repeats has an end. Everything that runs generated code runs in the
  sandbox. There is no exception for "it is only a formatter".
- **Few dependencies.** A new one needs a reason, a compatible licence and a pinned version.
- **Small commits**, with a message that a person can understand in a year.

## Good places to start

- Another isolation backend. Docker or a Linux sandbox would open the platform to other systems.
- Another chart or widget for generated applications.
- Results with other local models.

By contributing you agree that your work is published under the [MIT licence](LICENSE), and to follow
the [code of conduct](CODE_OF_CONDUCT.md).
