import { vi } from "vitest";

import { replies } from "./samples";

export interface ApiCall {
  method: string;
  path: string;
  query: Record<string, string>;
  body: unknown;
}

export interface Failure {
  status: number;
  detail: unknown;
}

/**
 * Replace the network with sample answers and record every request.
 *
 * `failures` maps a request such as `GET /api/items` to the error it must answer.
 */
export function fakeApi(failures: Record<string, Failure> = {}) {
  const calls: ApiCall[] = [];

  async function answer(input: string | URL | Request, init?: RequestInit): Promise<Response> {
    const url = new URL(String(input), "http://localhost");
    const method = init?.method ?? "GET";
    const body: unknown = typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
    calls.push({ method, path: url.pathname, query: Object.fromEntries(url.searchParams), body });

    const key = `${method} ${url.pathname}`;
    const failure = failures[key];
    if (failure) return Response.json({ detail: failure.detail }, { status: failure.status });
    if (!(key in replies)) {
      return Response.json({ detail: `The contract has no ${key}` }, { status: 404 });
    }
    if (method === "DELETE") return new Response(null, { status: 204 });
    return Response.json(replies[key], { status: method === "POST" ? 201 : 200 });
  }

  vi.stubGlobal("fetch", vi.fn(answer));
  return {
    calls,
    /** Requests of one kind, for example `sent("POST", "/api/items")`. */
    sent: (method: string, path: string) =>
      calls.filter((call) => call.method === method && call.path === path),
  };
}
