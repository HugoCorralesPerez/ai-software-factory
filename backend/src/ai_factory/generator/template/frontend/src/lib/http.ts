/** Error answered by the API, ready to be shown to a person. */
export class ApiError extends Error {
  readonly status: number;
  /** Validation messages by field name. */
  readonly fieldErrors: Record<string, string>;

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
}

interface RequestOptions {
  query?: object;
  body?: unknown;
}

/** Call the API. Empty query values are left out of the URL. */
export async function http<T>(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  { query, body }: RequestOptions = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path + toQueryString(query), {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "The server cannot be reached. Check that it is running.");
  }
  if (!response.ok) throw await toApiError(response);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

function toQueryString(query: object | undefined): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(name, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

async function toApiError(response: Response): Promise<ApiError> {
  const payload: unknown = await response.json().catch(() => null);
  const detail =
    typeof payload === "object" && payload !== null && "detail" in payload ? payload.detail : null;
  if (typeof detail === "string") return new ApiError(response.status, detail);
  if (Array.isArray(detail)) {
    const issues = detail as ValidationIssue[];
    const fields = Object.fromEntries(issues.map((issue) => [String(issue.loc.at(-1)), issue.msg]));
    return new ApiError(response.status, "Please review the highlighted fields.", fields);
  }
  return new ApiError(response.status, `The server answered with an error (${response.status}).`);
}
