"""What the API accepts and answers. The TypeScript types of the interface are derived from here."""

import datetime as dt
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ai_factory.agents.profiles import AgentKind, AgentRole
from ai_factory.domain.states import RunActivity, RunState, TaskStatus
from ai_factory.preferences import Preferences, ProviderName, RunOptions

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
Specification = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=20, max_length=20_000)
]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4_000)]
Technology = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# Requests -----------------------------------------------------------------------------------------


class ProjectIn(BaseModel):
    name: Name
    specification: Specification
    technologies: Annotated[list[Technology], Field(max_length=12)] = []
    constraints: Notes = ""
    acceptance_criteria: Notes = ""
    is_demo: bool = False


class RunIn(BaseModel):
    model: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    """Another model of the current provider, only for this run."""
    review_requirements: bool = False
    review_architecture: bool = False


class DecisionIn(BaseModel):
    approved: bool
    comment: Notes = ""


# Runs ---------------------------------------------------------------------------------------------


class ProgressOut(Record):
    """What a model is writing right now."""

    agent: str
    purpose: str
    chunks: int
    seconds: float


class RunCounts(BaseModel):
    tasks: dict[TaskStatus, int] = {}
    tests_passed: int | None = None
    tests_failed: int | None = None
    """``None`` until something is tested: no result is not the same as no failures."""
    open_findings: int = 0
    files: int = 0


class RunSummary(Record):
    id: str
    project_id: str
    project_name: str = ""
    number: int
    state: RunState
    activity: RunActivity
    resume_state: RunState | None
    provider: str
    model: str
    iteration: int
    active_seconds: float
    error: str | None
    created_at: dt.datetime
    started_at: dt.datetime | None
    finished_at: dt.datetime | None
    application_id: str | None = None
    counts: RunCounts = RunCounts()


class Usage(BaseModel):
    model_calls: int
    prompt_tokens: int
    completion_tokens: int
    model_seconds: float
    sandbox_executions: int
    sandbox_seconds: float


class PhaseOut(BaseModel):
    """One passage of the run through a phase. Testing and fixing usually have several."""

    state: RunState
    started_at: dt.datetime
    finished_at: dt.datetime | None
    worked_from: float
    """Seconds the run had worked when it arrived. The waits between two of them do not count."""
    worked_to: float | None


class RunDetail(RunSummary):
    specification: str
    technologies: list[str]
    constraints: str
    acceptance_criteria: str
    options: RunOptions
    grants: int
    usage: Usage
    phases: list[PhaseOut]
    pending_approval: str | None
    progress: ProgressOut | None


class RunLive(BaseModel):
    """The part of a run that changes all the time. It is also sent through the event stream."""

    id: str
    state: RunState
    activity: RunActivity
    iteration: int
    active_seconds: float
    progress: ProgressOut | None


class TaskOut(Record):
    id: str
    key: str
    position: int
    title: str
    description: str
    agent: str
    phase: RunState
    kind: str
    subject: str
    priority: str
    status: TaskStatus
    files: list[str]
    criteria: list[str]
    attempts: int
    summary: str | None
    error: str | None
    started_at: dt.datetime | None
    finished_at: dt.datetime | None
    depends_on: list[str] = []


class EventOut(Record):
    seq: int
    run_id: str
    task_id: str | None
    at: dt.datetime
    kind: str
    level: Literal["info", "success", "warning", "error"]
    agent: str | None
    message: str
    data: dict[str, Any]


class ProjectOut(Record):
    id: str
    name: str
    specification: str
    technologies: list[str]
    constraints: str
    acceptance_criteria: str
    is_demo: bool
    created_at: dt.datetime
    runs: list[RunSummary] = []


# Evidence -----------------------------------------------------------------------------------------


class ArtifactInfo(Record):
    kind: str
    version: int
    title: str
    agent: str
    created_at: dt.datetime


class ArtifactOut(ArtifactInfo):
    data: dict[str, Any]
    markdown: str
    versions: list[int] = []


class FileEntry(BaseModel):
    path: str
    size: int
    origin: str
    """``template``, ``derived`` or ``agent``: who is responsible for its content."""
    protected: bool


class FileContent(BaseModel):
    path: str
    content: str
    truncated: bool


class FileChangeOut(Record):
    id: str
    task_id: str | None
    path: str
    action: str
    origin: str
    agent: str
    reason: str
    lines_added: int
    lines_removed: int
    created_at: dt.datetime


class FileChangeDetail(FileChangeOut):
    diff: str


class SuiteOut(BaseModel):
    name: str
    title: str
    status: Literal["passed", "failed", "error", "not_run"]
    reason: str
    passed: int
    failed: int
    skipped: int
    coverage: float | None
    duration_ms: int


class TestRunOut(Record):
    __test__ = False

    id: str
    run_id: str
    iteration: int
    trigger: str
    passed: int
    failed: int
    skipped: int
    backend_coverage: float | None
    frontend_coverage: float | None
    suites: list[SuiteOut]
    created_at: dt.datetime


class TestCaseOut(Record):
    __test__ = False

    id: str
    suite: str
    name: str
    file: str
    status: Literal["passed", "failed", "skipped"]
    duration_ms: int
    message: str
    details: str
    criteria: list[str]


class TestRunDetail(TestRunOut):
    cases: list[TestCaseOut] = []


class FixAttemptOut(Record):
    id: str
    task_id: str | None
    iteration: int
    agent: str
    path: str
    failure: str
    diagnosis: str
    outcome: str
    result: str
    created_at: dt.datetime


class FindingOut(Record):
    id: str
    agent: str
    source: str
    category: str
    severity: Literal["critical", "high", "medium", "low", "info"]
    title: str
    description: str
    path: str
    line: int | None
    evidence: str
    recommendation: str
    status: str
    created_at: dt.datetime


class ModelCallOut(Record):
    id: str
    task_id: str | None
    agent: str
    purpose: str
    provider: str
    model: str
    attempt: int
    status: str
    issues: list[str]
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int
    created_at: dt.datetime


class ModelCallDetail(ModelCallOut):
    system: str
    messages: list[dict[str, str]]
    response: str


class ExecutionOut(Record):
    id: str
    task_id: str | None
    purpose: str
    command: str
    backend: str
    outcome: str
    exit_code: int | None
    duration_ms: int
    peak_memory_mb: int
    created_at: dt.datetime


class ExecutionDetail(ExecutionOut):
    stdout: str
    stderr: str


# Applications -------------------------------------------------------------------------------------


class GateOut(BaseModel):
    key: str
    title: str
    passed: bool
    detail: str


class ApplicationOut(Record):
    id: str
    run_id: str
    project_id: str
    name: str
    slug: str
    version: str
    summary: str
    status: Literal["verified", "partial"]
    technologies: list[str]
    gates: list[GateOut]
    sha256: str
    size_bytes: int
    created_at: dt.datetime
    preview_url: str | None = None
    documents: list[str] = []


class PreviewOut(BaseModel):
    url: str


# Agents -------------------------------------------------------------------------------------------


class AgentStats(BaseModel):
    tasks_completed: int = 0
    tasks_failed: int = 0
    documents: int = 0
    """Requirements, designs, plans and reports. Each version counts."""
    model_calls: int = 0
    rejected_answers: int = 0
    """Answers that a check sent back. They are normal: this is how a small model gets it right."""
    tokens: int = 0
    model_seconds: float = 0


class AgentTask(BaseModel):
    """A task, with enough context to find it."""

    run_id: str
    project_name: str
    key: str
    title: str
    status: TaskStatus
    summary: str | None
    error: str | None
    started_at: dt.datetime | None
    finished_at: dt.datetime | None


class AgentOut(BaseModel):
    role: AgentRole
    name: str
    kind: AgentKind
    mission: str
    inputs: list[str]
    outputs: list[str]
    tools: list[str]
    success_criteria: list[str]
    write_scopes: list[str]
    state: Literal["idle", "working"]
    current: AgentTask | None
    progress: ProgressOut | None
    stats: AgentStats


class AgentDetail(AgentOut):
    instructions: str
    history: list[AgentTask]
    calls: list[ModelCallOut]


# Overviews ----------------------------------------------------------------------------------------


class Totals(BaseModel):
    projects: int
    runs: int
    active_runs: int
    completed_runs: int
    failed_runs: int
    verified_applications: int
    partial_applications: int
    tests_executed: int
    tests_failed: int
    corrections: int
    corrections_fixed: int
    model_calls: int
    tokens: int
    active_seconds: float


class DashboardOut(BaseModel):
    totals: Totals
    active: list[RunSummary]
    recent: list[RunSummary]
    events: list[EventOut]
    working_agents: list[AgentRole]


class TestRunContext(TestRunOut):
    project_name: str
    run_number: int


class SuiteTotals(BaseModel):
    name: str
    title: str
    passed: int
    failed: int
    skipped: int


class TestingOut(BaseModel):
    executed: int
    passed: int
    failed: int
    skipped: int
    suites: list[SuiteTotals]
    test_runs: list[TestRunContext]


# System -------------------------------------------------------------------------------------------


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    version: str


class ComponentStatus(BaseModel):
    """Something the platform needs. ``detail`` says what it is or how to get it."""

    key: str
    name: str
    ready: bool
    detail: str


class IsolationOut(Record):
    """What the sandbox enforces and, just as important, what it does not."""

    backend: str
    filesystem: str
    network: str
    resources: str
    limitations: list[str]


class SystemOut(BaseModel):
    version: str
    machine: str
    operating_system: str
    processors: int
    memory_gb: float
    free_disk_gb: float
    home: str
    used_mb: float
    components: list[ComponentStatus]
    isolation: IsolationOut | None


class ModelOut(Record):
    name: str
    size_bytes: int | None
    detail: str


class ProviderOut(BaseModel):
    name: ProviderName
    title: str
    external: bool
    available: bool
    detail: str
    models: list[ModelOut]


class EnvironmentVariable(BaseModel):
    name: str
    description: str
    value: str | None
    """Never the value of a secret: only whether it is set."""
    secret: bool
    is_set: bool


class SettingsOut(BaseModel):
    preferences: Preferences
    environment: list[EnvironmentVariable]


class DemoOut(BaseModel):
    """The specification of the main demonstration, exactly as it was written."""

    name: str
    specification: str
    technologies: list[str]


class Problem(BaseModel):
    """Every error of the API has this shape."""

    detail: str
    errors: list[str] = []
