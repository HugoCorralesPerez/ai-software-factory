import { keepPreviousData, queryOptions } from "@tanstack/react-query";

import { get } from "./client";
import type {
  AgentDetail,
  AgentOut,
  ApplicationOut,
  ArtifactInfo,
  ArtifactOut,
  DashboardOut,
  DemoOut,
  EventOut,
  ExecutionDetail,
  ExecutionOut,
  FileChangeDetail,
  FileChangeOut,
  FileContent,
  FileEntry,
  FindingOut,
  FixAttemptOut,
  ModelCallDetail,
  ModelCallOut,
  ProjectOut,
  ProviderOut,
  RunDetail,
  RunSummary,
  SettingsOut,
  SystemOut,
  TaskOut,
  TestingOut,
  TestRunDetail,
  TestRunOut,
} from "./types";

/** One place for the address and the cache key of everything the interface reads. */
function query<T>(path: string, ...key: string[]) {
  return queryOptions({
    queryKey: key.length ? key : [path.split("/")[1] ?? path],
    queryFn: ({ signal }) => get<T>(path, signal),
  });
}

function ofRun<T>(runId: string, part: string) {
  return query<T>(`/runs/${runId}/${part}`, "run", runId, part);
}

export const dashboard = () => query<DashboardOut>("/dashboard");
export const projects = () => query<ProjectOut[]>("/projects");
export const project = (id: string) => query<ProjectOut>(`/projects/${id}`, "projects", id);
export const runs = () => query<RunSummary[]>("/runs");
export const demo = () => query<DemoOut>("/demo");
export const testing = () => query<TestingOut>("/testing");
export const agents = () => query<AgentOut[]>("/agents");
export const agent = (role: string) => query<AgentDetail>(`/agents/${role}`, "agents", role);
export const applications = () => query<ApplicationOut[]>("/applications");
export const application = (id: string) =>
  query<ApplicationOut>(`/applications/${id}`, "applications", id);
export const system = () => query<SystemOut>("/system");
export const providers = () => query<ProviderOut[]>("/providers");
export const settings = () => query<SettingsOut>("/settings");

export const run = (id: string) => query<RunDetail>(`/runs/${id}`, "run", id, "detail");
export const tasks = (id: string) => ofRun<TaskOut[]>(id, "tasks");
export const events = (id: string) =>
  query<EventOut[]>(`/runs/${id}/events?limit=2000`, "run", id, "events");
export const artifacts = (id: string) => ofRun<ArtifactInfo[]>(id, "artifacts");
export const files = (id: string) => ofRun<FileEntry[]>(id, "files");
export const changes = (id: string) => ofRun<FileChangeOut[]>(id, "changes");
export const testRuns = (id: string) => ofRun<TestRunOut[]>(id, "tests");
export const fixes = (id: string) => ofRun<FixAttemptOut[]>(id, "fixes");
export const findings = (id: string) => ofRun<FindingOut[]>(id, "findings");
export const modelCalls = (id: string) => ofRun<ModelCallOut[]>(id, "model-calls");
export const executions = (id: string) => ofRun<ExecutionOut[]>(id, "executions");

export const artifact = (id: string, kind: string, version?: number) =>
  query<ArtifactOut>(
    `/runs/${id}/artifacts/${kind}${version === undefined ? "" : `?version=${version}`}`,
    "run",
    id,
    "artifacts",
    kind,
    String(version ?? "latest"),
  );

export const fileContent = (id: string, path: string) => ({
  ...query<FileContent>(
    `/runs/${id}/files/content?path=${encodeURIComponent(path)}`,
    "run",
    id,
    "files",
    path,
  ),
  placeholderData: keepPreviousData,
});

// These never change once written.
const forever = { staleTime: Infinity };
export const change = (id: string) => ({
  ...query<FileChangeDetail>(`/changes/${id}`, "change", id),
  ...forever,
});
export const modelCall = (id: string) => ({
  ...query<ModelCallDetail>(`/model-calls/${id}`, "model-call", id),
  ...forever,
});
export const execution = (id: string) => ({
  ...query<ExecutionDetail>(`/executions/${id}`, "execution", id),
  ...forever,
});
export const testRun = (id: string) => ({
  ...query<TestRunDetail>(`/tests/${id}`, "test-run", id),
  ...forever,
});
