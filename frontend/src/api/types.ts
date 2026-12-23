// Generated from the schemas of the API by scripts/generate_api_types.py. Do not edit.

export interface AcceptanceCriterion {
  id: string;
  requirement_id: string;
  given: string;
  when: string;
  then: string;
}

export interface AgentDetail {
  role: AgentRole;
  name: string;
  kind: AgentKind;
  mission: string;
  inputs: string[];
  outputs: string[];
  tools: string[];
  success_criteria: string[];
  write_scopes: string[];
  state: "idle" | "working";
  current: AgentTask | null;
  progress: ProgressOut | null;
  stats: AgentStats;
  instructions: string;
  history: AgentTask[];
  calls: ModelCallOut[];
}

export type AgentKind = "model" | "hybrid" | "deterministic";

export interface AgentOut {
  role: AgentRole;
  name: string;
  kind: AgentKind;
  mission: string;
  inputs: string[];
  outputs: string[];
  tools: string[];
  success_criteria: string[];
  write_scopes: string[];
  state: "idle" | "working";
  current: AgentTask | null;
  progress: ProgressOut | null;
  stats: AgentStats;
}

export type AgentRole = "product_analyst" | "architect" | "planner" | "backend_developer" | "frontend_developer" | "qa_engineer" | "code_reviewer" | "security_auditor" | "documentation_engineer" | "release_manager";

export interface AgentStats {
  tasks_completed: number;
  tasks_failed: number;
  documents: number;
  model_calls: number;
  rejected_answers: number;
  tokens: number;
  model_seconds: number;
}

/** A task, with enough context to find it. */
export interface AgentTask {
  run_id: string;
  project_name: string;
  key: string;
  title: string;
  status: TaskStatus;
  summary: string | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface Ambiguity {
  question: string;
  assumption: string;
  impact: "low" | "medium" | "high";
}

export interface ApplicationOut {
  id: string;
  run_id: string;
  project_id: string;
  name: string;
  slug: string;
  version: string;
  summary: string;
  status: "verified" | "partial";
  technologies: string[];
  gates: GateOut[];
  sha256: string;
  size_bytes: number;
  created_at: string;
  preview_url: string | null;
  documents: string[];
}

export interface ArtifactInfo {
  kind: string;
  version: number;
  title: string;
  agent: string;
  created_at: string;
}

export interface ArtifactOut {
  kind: string;
  version: number;
  title: string;
  agent: string;
  created_at: string;
  data: Record<string, unknown>;
  markdown: string;
  versions: number[];
}

/** Everything the generators and the developer agents need to know. */
export interface Blueprint {
  app_name: string;
  slug: string;
  summary: string;
  overview: string;
  currency: string | null;
  entities: Entity[];
  reports: Report[];
  pages: Page[];
  decisions: Decision[];
  risks: string[];
}

/** Something the platform needs. `detail` says what it is or how to get it. */
export interface ComponentStatus {
  key: string;
  name: string;
  ready: boolean;
  detail: string;
}

export interface CriterionResult {
  criterion: string;
  requirement: string;
  sentence: string;
  verdict: Verdict;
  tests: string[];
  reason: string;
}

export interface DashboardOut {
  totals: Totals;
  active: RunSummary[];
  recent: RunSummary[];
  events: EventOut[];
  working_agents: AgentRole[];
}

export interface Decision {
  title: string;
  decision: string;
  rationale: string;
}

export interface DecisionIn {
  approved: boolean;
  comment?: string;
}

/** The specification of the main demonstration, exactly as it was written. */
export interface DemoOut {
  name: string;
  specification: string;
  technologies: string[];
}

export interface EdgeCase {
  situation: string;
  expected_behavior: string;
}

export interface Entity {
  name: string;
  description: string;
  fields: EntityField[];
  unique_together: string[];
  operations: Operation[];
  filters: Filter[];
  /** Name of the collection. It is stored too, for who reads the design without this code. */
  resource: string;
}

export interface EntityField {
  name: string;
  type: FieldType;
  required: boolean;
  unique: boolean;
  description: string;
  enum_values: string[];
  references: string | null;
  minimum: number | null;
  maximum: number | null;
  max_length: number | null;
}

export interface EnvironmentVariable {
  name: string;
  description: string;
  value: string | null;
  secret: boolean;
  is_set: boolean;
}

export interface EventOut {
  seq: number;
  run_id: string;
  task_id: string | null;
  at: string;
  kind: string;
  level: "info" | "success" | "warning" | "error";
  agent: string | null;
  message: string;
  data: Record<string, unknown>;
}

export interface ExecutionDetail {
  id: string;
  task_id: string | null;
  purpose: string;
  command: string;
  backend: string;
  outcome: string;
  exit_code: number | null;
  duration_ms: number;
  peak_memory_mb: number;
  created_at: string;
  stdout: string;
  stderr: string;
}

export interface ExecutionOut {
  id: string;
  task_id: string | null;
  purpose: string;
  command: string;
  backend: string;
  outcome: string;
  exit_code: number | null;
  duration_ms: number;
  peak_memory_mb: number;
  created_at: string;
}

export type FieldType = "string" | "text" | "integer" | "decimal" | "boolean" | "date" | "datetime" | "month" | "enum" | "reference";

export interface FileChangeDetail {
  id: string;
  task_id: string | null;
  path: string;
  action: string;
  origin: string;
  agent: string;
  reason: string;
  lines_added: number;
  lines_removed: number;
  created_at: string;
  diff: string;
}

export interface FileChangeOut {
  id: string;
  task_id: string | null;
  path: string;
  action: string;
  origin: string;
  agent: string;
  reason: string;
  lines_added: number;
  lines_removed: number;
  created_at: string;
}

export interface FileContent {
  path: string;
  content: string;
  truncated: boolean;
}

export interface FileEntry {
  path: string;
  size: number;
  origin: string;
  protected: boolean;
}

export interface Filter {
  field: string;
  match: Match;
}

export interface FindingOut {
  id: string;
  agent: string;
  source: string;
  category: string;
  severity: "critical" | "high" | "medium" | "low" | "info";
  title: string;
  description: string;
  path: string;
  line: number | null;
  evidence: string;
  recommendation: string;
  status: string;
  created_at: string;
}

export interface FixAttemptOut {
  id: string;
  task_id: string | null;
  iteration: number;
  agent: string;
  path: string;
  failure: string;
  diagnosis: string;
  outcome: string;
  result: string;
  created_at: string;
}

export interface FunctionalRequirement {
  id: string;
  title: string;
  description: string;
  priority: Priority;
}

export interface GateOut {
  key: string;
  title: string;
  passed: boolean;
  detail: string;
}

export interface Health {
  status: "ok";
  version: string;
}

/** What the sandbox enforces and, just as important, what it does not. */
export interface IsolationOut {
  backend: string;
  filesystem: string;
  network: string;
  resources: string;
  limitations: string[];
}

/** Budgets of a run. Whatever happens, a run ends. */
export interface Limits {
  run_minutes: number;
  model_calls: number;
  tokens: number;
  attempts_per_answer: number;
  attempts_per_task: number;
  fix_iterations: number;
  attempts_per_failure: number;
  parallel_tasks: number;
  sandbox_seconds: number;
  sandbox_memory_mb: number;
}

export type Match = "equals" | "from" | "to" | "contains";

export interface ModelCallDetail {
  id: string;
  task_id: string | null;
  agent: string;
  purpose: string;
  provider: string;
  model: string;
  attempt: number;
  status: string;
  issues: string[];
  prompt_tokens: number;
  completion_tokens: number;
  duration_ms: number;
  created_at: string;
  system: string;
  messages: Record<string, string>[];
  response: string;
}

export interface ModelCallOut {
  id: string;
  task_id: string | null;
  agent: string;
  purpose: string;
  provider: string;
  model: string;
  attempt: number;
  status: string;
  issues: string[];
  prompt_tokens: number;
  completion_tokens: number;
  duration_ms: number;
  created_at: string;
}

export interface ModelOut {
  name: string;
  size_bytes: number | null;
  detail: string;
}

export interface ModelPreferences {
  provider: "ollama" | "openai" | "anthropic";
  model: string;
  temperature: number;
  context_window: number;
  reasoning: boolean;
}

export interface NonFunctionalRequirement {
  id: string;
  category: "performance" | "security" | "usability" | "reliability" | "accessibility" | "maintainability";
  description: string;
}

export type Operation = "create" | "update" | "delete";

export interface Page {
  name: string;
  route: string;
  title: string;
  purpose: string;
  widgets: Widget[];
}

export interface Permissions {
  external_providers: boolean;
  resume_on_start: boolean;
}

/** One passage of the run through a phase. Testing and fixing usually have several. */
export interface PhaseOut {
  state: RunState;
  started_at: string;
  finished_at: string | null;
  worked_from: number;
  worked_to: number | null;
}

export interface Plan {
  tasks: PlannedTask[];
}

export interface PlannedTask {
  key: string;
  title: string;
  description: string;
  agent: string;
  phase: RunState;
  kind: TaskKind;
  subject: string;
  priority: Priority;
  notes: string;
  files: string[];
  criteria: string[];
  depends_on: string[];
}

export interface Preferences {
  model: ModelPreferences;
  limits: Limits;
  permissions: Permissions;
}

export interface PreviewOut {
  url: string;
}

export type Priority = "must" | "should" | "could";

/** Every error of the API has this shape. */
export interface Problem {
  detail: string;
  errors: string[];
}

/** What a model is writing right now. */
export interface ProgressOut {
  agent: string;
  purpose: string;
  chunks: number;
  seconds: number;
}

export interface ProjectIn {
  name: string;
  specification: string;
  technologies?: string[];
  constraints?: string;
  acceptance_criteria?: string;
  is_demo?: boolean;
}

export interface ProjectOut {
  id: string;
  name: string;
  specification: string;
  technologies: string[];
  constraints: string;
  acceptance_criteria: string;
  is_demo: boolean;
  created_at: string;
  runs: RunSummary[];
}

export interface ProviderOut {
  name: "ollama" | "openai" | "anthropic";
  title: string;
  external: boolean;
  available: boolean;
  detail: string;
  models: ModelOut[];
}

export interface Report {
  name: string;
  description: string;
  params: ReportParam[];
  fields: ReportField[];
}

export interface ReportField {
  name: string;
  type: "string" | "integer" | "decimal" | "boolean" | "date" | "month" | "list";
  description: string;
  item_fields: ReportItemField[];
}

export interface ReportItemField {
  name: string;
  type: "string" | "integer" | "decimal" | "boolean" | "date" | "month";
  description: string;
}

export interface ReportParam {
  name: string;
  type: "string" | "integer" | "date" | "month";
  required: boolean;
  description: string;
}

/** Canonical requirements document of a run. */
export interface RequirementsSpec {
  product_name: string;
  summary: string;
  problem: string;
  target_users: string[];
  functional: FunctionalRequirement[];
  non_functional: NonFunctionalRequirement[];
  acceptance_criteria: AcceptanceCriterion[];
  ambiguities: Ambiguity[];
  edge_cases: EdgeCase[];
  out_of_scope: string[];
}

/** Whether anybody is working on the run right now. `state` says *where* in the process a run is; `activity` says *whether it is moving*. Keeping them apart is what lets a restart leave a run as "developing, interrupted" instead of inventing extra phases. */
export type RunActivity = "idle" | "queued" | "running" | "waiting_approval" | "interrupted" | "finished";

export interface RunCounts {
  tasks: Partial<Record<TaskStatus, number>>;
  tests_passed: number | null;
  tests_failed: number | null;
  open_findings: number;
  files: number;
}

export interface RunDetail {
  id: string;
  project_id: string;
  project_name: string;
  number: number;
  state: RunState;
  activity: RunActivity;
  resume_state: RunState | null;
  provider: string;
  model: string;
  iteration: number;
  active_seconds: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  application_id: string | null;
  counts: RunCounts;
  specification: string;
  technologies: string[];
  constraints: string;
  acceptance_criteria: string;
  options: RunOptions;
  grants: number;
  usage: Usage;
  phases: PhaseOut[];
  pending_approval: string | null;
  progress: ProgressOut | null;
}

export interface RunIn {
  model?: string | null;
  review_requirements?: boolean;
  review_architecture?: boolean;
}

/** The part of a run that changes all the time. It is also sent through the event stream. */
export interface RunLive {
  id: string;
  state: RunState;
  activity: RunActivity;
  iteration: number;
  active_seconds: number;
  progress: ProgressOut | null;
}

/** Snapshot taken when a run is created, so that later changes do not rewrite its rules. */
export interface RunOptions {
  limits: Limits;
  temperature: number;
  context_window: number;
  reasoning: boolean;
  review_requirements: boolean;
  review_architecture: boolean;
}

/** Phase of the engineering process a run is in. */
export type RunState = "created" | "analyzing" | "requirements_ready" | "designing" | "architecture_ready" | "planning" | "developing" | "testing" | "fixing" | "auditing" | "documenting" | "releasing" | "completed" | "failed" | "cancelled";

export interface RunSummary {
  id: string;
  project_id: string;
  project_name: string;
  number: number;
  state: RunState;
  activity: RunActivity;
  resume_state: RunState | null;
  provider: string;
  model: string;
  iteration: number;
  active_seconds: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  application_id: string | null;
  counts: RunCounts;
}

export interface SettingsOut {
  preferences: Preferences;
  environment: EnvironmentVariable[];
}

export interface SuiteOut {
  name: string;
  title: string;
  status: "passed" | "failed" | "error" | "not_run";
  reason: string;
  passed: number;
  failed: number;
  skipped: number;
  coverage: number | null;
  duration_ms: number;
}

export interface SuiteTotals {
  name: string;
  title: string;
  passed: number;
  failed: number;
  skipped: number;
}

export interface SystemOut {
  version: string;
  machine: string;
  operating_system: string;
  processors: number;
  memory_gb: number;
  free_disk_gb: number;
  home: string;
  used_mb: number;
  components: ComponentStatus[];
  isolation: IsolationOut | null;
}

export type TaskKind = "foundation" | "models" | "resource" | "report" | "page" | "scenarios" | "tests" | "review" | "security" | "documentation" | "release";

export interface TaskOut {
  id: string;
  key: string;
  position: number;
  title: string;
  description: string;
  agent: string;
  phase: RunState;
  kind: string;
  subject: string;
  priority: string;
  status: TaskStatus;
  files: string[];
  criteria: string[];
  attempts: number;
  summary: string | null;
  error: string | null;
  started_at: string | null;
  finished_at: string | null;
  depends_on: string[];
}

/** Status of a unit of work. `UNVERIFIED` is deliberate: an agent finished producing the work, but nothing independent has confirmed it yet. Only a real check moves a task from there to `COMPLETED`. */
export type TaskStatus = "pending" | "running" | "unverified" | "completed" | "failed" | "blocked" | "cancelled";

export interface TestCaseOut {
  id: string;
  suite: string;
  name: string;
  file: string;
  status: "passed" | "failed" | "skipped";
  duration_ms: number;
  message: string;
  details: string;
  criteria: string[];
}

export interface TestRunContext {
  id: string;
  run_id: string;
  iteration: number;
  trigger: string;
  passed: number;
  failed: number;
  skipped: number;
  backend_coverage: number | null;
  frontend_coverage: number | null;
  suites: SuiteOut[];
  created_at: string;
  project_name: string;
  run_number: number;
}

export interface TestRunDetail {
  id: string;
  run_id: string;
  iteration: number;
  trigger: string;
  passed: number;
  failed: number;
  skipped: number;
  backend_coverage: number | null;
  frontend_coverage: number | null;
  suites: SuiteOut[];
  created_at: string;
  cases: TestCaseOut[];
}

export interface TestRunOut {
  id: string;
  run_id: string;
  iteration: number;
  trigger: string;
  passed: number;
  failed: number;
  skipped: number;
  backend_coverage: number | null;
  frontend_coverage: number | null;
  suites: SuiteOut[];
  created_at: string;
}

export interface TestingOut {
  executed: number;
  passed: number;
  failed: number;
  skipped: number;
  suites: SuiteTotals[];
  test_runs: TestRunContext[];
}

export interface Totals {
  projects: number;
  runs: number;
  active_runs: number;
  completed_runs: number;
  failed_runs: number;
  verified_applications: number;
  partial_applications: number;
  tests_executed: number;
  tests_failed: number;
  corrections: number;
  corrections_fixed: number;
  model_calls: number;
  tokens: number;
  active_seconds: number;
}

export interface Usage {
  model_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  model_seconds: number;
  sandbox_executions: number;
  sandbox_seconds: number;
}

export type Verdict = "verified" | "failed" | "unverified";

export interface Widget {
  kind: WidgetKind;
  title: string;
  source: string;
  description: string;
}

export type WidgetKind = "stat" | "bar_chart" | "line_chart" | "donut_chart" | "progress" | "table" | "form" | "filters";
