import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";

import { API } from "../api/client";
import { App } from "../App";
import { dashboard, demo, preferences, providers, runDetail, settings, system } from "./samples";

type Answer = unknown | ((body: unknown) => unknown);

/** An answer of the platform that is not a success. */
export class Refusal {
  constructor(
    readonly status: number,
    readonly detail: string,
    readonly errors: string[] = [],
  ) {}
}

export interface Request {
  method: string;
  path: string;
  body: unknown;
}

const USUAL: Record<string, Answer> = {
  "GET /dashboard": dashboard(),
  "GET /system": system(),
  "GET /settings": settings(preferences()),
  "GET /providers": providers(),
  "GET /demo": demo(),
  "GET /projects": [],
  "GET /runs": [],
  "GET /runs/run_1": runDetail(),
  "GET /runs/run_1/tasks": [],
  "GET /runs/run_1/events": [],
  "GET /runs/run_1/artifacts": [],
  "GET /runs/run_1/files": [],
  "GET /runs/run_1/changes": [],
  "GET /runs/run_1/tests": [],
  "GET /runs/run_1/fixes": [],
  "GET /runs/run_1/findings": [],
  "GET /runs/run_1/model-calls": [],
  "GET /runs/run_1/executions": [],
};

/**
 * Answer instead of the platform. Returns what was asked, in order. Something that no test
 * expected gets a 404 that names it, so it can be seen in the page.
 */
export function serve(answers: Record<string, Answer> = {}): Request[] {
  const known = { ...USUAL, ...answers };
  const asked: Request[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    const path = url.slice(API.length);
    const body = typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    asked.push({ method, path, body });
    const key = `${method} ${path.split("?")[0]}`;
    const answer = key in known ? known[key] : new Refusal(404, `Nobody expected ${key}`);
    const value = typeof answer === "function" ? answer(body) : answer;
    if (value instanceof Refusal)
      return Response.json({ detail: value.detail, errors: value.errors }, value);
    return value === undefined ? new Response(null, { status: 202 }) : Response.json(value);
  });
  return asked;
}

/** The whole interface, opened at an address. */
export function open(path: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: 15_000 } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}
