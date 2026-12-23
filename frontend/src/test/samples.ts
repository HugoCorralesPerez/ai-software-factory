import type {
  ApplicationOut,
  DashboardOut,
  DemoOut,
  EventOut,
  Preferences,
  ProjectOut,
  ProviderOut,
  RunDetail,
  RunSummary,
  SettingsOut,
  SuiteOut,
  SystemOut,
  TaskOut,
  TestCaseOut,
  TestRunDetail,
} from "../api/types";

const MOMENT = "2026-01-15T10:00:00Z";

export function run(changes: Partial<RunSummary> = {}): RunSummary {
  return {
    id: "run_1",
    project_id: "prj_1",
    project_name: "Corner Library",
    number: 1,
    state: "developing",
    activity: "running",
    resume_state: null,
    provider: "ollama",
    model: "a-model",
    iteration: 0,
    active_seconds: 90,
    error: null,
    created_at: MOMENT,
    started_at: MOMENT,
    finished_at: null,
    application_id: null,
    counts: {
      tasks: {},
      tests_passed: null,
      tests_failed: null,
      open_findings: 0,
      files: 0,
    },
    ...changes,
  };
}

export function runDetail(changes: Partial<RunDetail> = {}): RunDetail {
  return {
    ...run(),
    specification: "Build a web application for a small library.",
    technologies: ["React", "TypeScript", "FastAPI", "SQLite"],
    constraints: "",
    acceptance_criteria: "",
    options: {
      limits: preferences().limits,
      temperature: 0.2,
      context_window: 16_384,
      reasoning: false,
      review_requirements: false,
      review_architecture: false,
    },
    grants: 1,
    usage: {
      model_calls: 3,
      prompt_tokens: 900,
      completion_tokens: 300,
      model_seconds: 30,
      sandbox_executions: 2,
      sandbox_seconds: 4,
    },
    phases: [],
    pending_approval: null,
    progress: null,
    ...changes,
  };
}

export function project(changes: Partial<ProjectOut> = {}): ProjectOut {
  return {
    id: "prj_1",
    name: "Corner Library",
    specification: "Build a web application for a small library.",
    technologies: ["React", "TypeScript", "FastAPI", "SQLite"],
    constraints: "",
    acceptance_criteria: "",
    is_demo: false,
    created_at: MOMENT,
    runs: [run()],
    ...changes,
  };
}

export function task(changes: Partial<TaskOut> & Pick<TaskOut, "key">): TaskOut {
  return {
    id: `tsk_${changes.key}`,
    position: 0,
    title: `Task ${changes.key}`,
    description: "Something to do",
    agent: "backend_developer",
    phase: "developing",
    kind: "resource",
    subject: "books",
    priority: "high",
    status: "pending",
    files: [],
    criteria: [],
    attempts: 0,
    summary: null,
    error: null,
    started_at: null,
    finished_at: null,
    depends_on: [],
    ...changes,
  };
}

export function event(seq: number, message: string, changes: Partial<EventOut> = {}): EventOut {
  return {
    seq,
    run_id: "run_1",
    task_id: null,
    at: MOMENT,
    kind: "task",
    level: "info",
    agent: null,
    message,
    data: {},
    ...changes,
  };
}

export function application(changes: Partial<ApplicationOut> = {}): ApplicationOut {
  return {
    id: "app_1",
    run_id: "run_1",
    project_id: "prj_1",
    name: "Library Desk",
    slug: "library-desk",
    version: "0.1.0",
    summary: "Keeps track of the books of a small library.",
    status: "verified",
    technologies: ["React", "TypeScript", "FastAPI", "SQLite"],
    gates: [{ key: "tests", title: "Every test suite ran and passed", passed: true, detail: "" }],
    sha256: "0".repeat(64),
    size_bytes: 300_000,
    created_at: MOMENT,
    preview_url: null,
    documents: ["README.md"],
    ...changes,
  };
}

export function suite(changes: Partial<SuiteOut> = {}): SuiteOut {
  return {
    name: "backend",
    title: "Backend: unit and API tests",
    status: "passed",
    reason: "",
    passed: 40,
    failed: 0,
    skipped: 0,
    coverage: 95,
    duration_ms: 300,
    ...changes,
  };
}

export function testRun(suites: SuiteOut[], cases: TestCaseOut[] = []): TestRunDetail {
  const total = (key: "passed" | "failed" | "skipped") =>
    suites.reduce((sum, item) => sum + item[key], 0);
  return {
    id: "tst_1",
    run_id: "run_1",
    iteration: 0,
    trigger: "first",
    passed: total("passed"),
    failed: total("failed"),
    skipped: total("skipped"),
    backend_coverage: 95,
    frontend_coverage: null,
    suites,
    created_at: MOMENT,
    cases,
  };
}

export function dashboard(changes: Partial<DashboardOut> = {}): DashboardOut {
  return {
    totals: {
      projects: 0,
      runs: (changes.active?.length ?? 0) + (changes.recent?.length ?? 0),
      active_runs: 0,
      completed_runs: 0,
      failed_runs: 0,
      verified_applications: 0,
      partial_applications: 0,
      tests_executed: 0,
      tests_failed: 0,
      corrections: 0,
      corrections_fixed: 0,
      model_calls: 0,
      tokens: 0,
      active_seconds: 0,
    },
    active: [],
    recent: [],
    events: [],
    working_agents: [],
    ...changes,
  };
}

export function preferences(changes: Partial<Preferences["model"]> = {}): Preferences {
  return {
    model: {
      provider: "ollama",
      model: "a-model",
      temperature: 0.2,
      context_window: 16_384,
      reasoning: false,
      ...changes,
    },
    limits: {
      run_minutes: 240,
      model_calls: 300,
      tokens: 2_000_000,
      attempts_per_answer: 4,
      attempts_per_task: 2,
      fix_iterations: 3,
      attempts_per_failure: 3,
      parallel_tasks: 1,
      sandbox_seconds: 300,
      sandbox_memory_mb: 4096,
    },
    permissions: { external_providers: false, resume_on_start: true },
  };
}

export function settings(saved: Preferences): SettingsOut {
  return {
    preferences: saved,
    environment: [
      {
        name: "ANTHROPIC_API_KEY",
        description: "Key of the Anthropic API",
        value: null,
        secret: true,
        is_set: true,
      },
    ],
  };
}

export function providers(): ProviderOut[] {
  return [
    {
      name: "ollama",
      title: "Ollama",
      external: false,
      available: true,
      detail: "2 models",
      models: [
        { name: "a-model", size_bytes: 5_000_000_000, detail: "9B" },
        { name: "another-model", size_bytes: null, detail: "" },
      ],
    },
    {
      name: "anthropic",
      title: "Anthropic",
      external: true,
      available: false,
      detail: "No key",
      models: [],
    },
  ];
}

export function demo(): DemoOut {
  return {
    name: "Personal Finance",
    specification: "Build a personal finance management web application.",
    technologies: ["React", "TypeScript", "FastAPI", "SQLite"],
  };
}

export function system(): SystemOut {
  return {
    version: "0.1.0",
    machine: "arm64",
    operating_system: "macOS 26",
    processors: 10,
    memory_gb: 16,
    free_disk_gb: 200,
    home: "/home/somebody/.ai-software-factory",
    used_mb: 1,
    components: [{ key: "sandbox", name: "Sandbox", ready: true, detail: "Seatbelt" }],
    isolation: null,
  };
}
