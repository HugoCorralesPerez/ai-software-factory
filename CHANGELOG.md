# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- The sandbox did not let the Python from python.org or Homebrew start, so no generated application
  could be tested with it. GitHub Actions found it; the Python that uv installs was not affected.
- The search for secrets of the workflow took the made-up password of a test for a real one.

### Changed

- The slow tests of the workflow run on macOS 26, the version used to develop the platform.

## [0.1.0] - 2026-12-23

The first version. [Release notes](docs/releases/v0.1.0.md).

### Added

- Runs that go from a specification to a package: requirements, blueprint, plan, development, tests,
  corrections, audit, documentation and delivery.
- Ten agents with their own instructions, permissions and success criteria. Nine use a model where
  judgement is needed; the Release Manager only follows rules.
- An orchestrator with states, dependencies, budgets, cancellation, resumption, and recovery after a
  restart.
- Code generation from a contract: the template and the derived code come from the platform, and the
  agents write models, validation, business logic, forms and pages.
- Checks of each file before accepting it: format, types, contract, forbidden constructs, a try with
  an empty database and another with records.
- Isolated execution of generated code in the kernel sandbox of macOS, without network and with
  limits.
- Eight test suites, up to a real browser, and a correction loop that keeps only what improves the
  result.
- An audit with security rules, secrets, known vulnerabilities and probes against the running
  application.
- A web interface to create projects, follow runs, and read every question, answer, change, test and
  decision.
- A command line: `serve`, `doctor`, `setup`, `run` and `demo`.
- Local models through Ollama, and adapters for OpenAI-compatible servers and for Claude.
