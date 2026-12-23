import type { Problem } from "./types";

export const API = "/api/v1";

/** An answer that says no. `errors` has one line for each invalid field. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly errors: string[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  return send<T>(path, { signal });
}

export async function post<T = void>(path: string, body?: unknown): Promise<T> {
  return send<T>(path, { method: "POST", ...asJson(body) });
}

export async function put<T>(path: string, body: unknown): Promise<T> {
  return send<T>(path, { method: "PUT", ...asJson(body) });
}

export async function remove(path: string): Promise<void> {
  return send(path, { method: "DELETE" });
}

function asJson(body: unknown): RequestInit {
  if (body === undefined) return {};
  return { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } };
}

async function send<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API}${path}`, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError(0, "The platform does not answer. Is it still running?");
  }
  if (!response.ok) throw await explain(response);
  if (!response.headers.get("content-type")?.includes("json")) return undefined as T;
  return (await response.json()) as T;
}

async function explain(response: Response): Promise<ApiError> {
  try {
    const problem = (await response.json()) as Problem;
    return new ApiError(response.status, problem.detail, problem.errors ?? []);
  } catch {
    // Something between the browser and the API answered, such as the development proxy.
    return new ApiError(response.status, "The platform does not answer. Is it still running?");
  }
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong";
}
