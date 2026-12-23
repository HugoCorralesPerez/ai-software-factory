import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "./client";

/** The event stream says when something changes, so nothing is read again just in case. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        retry: (times, error) => times < 2 && !(error instanceof ApiError && error.status >= 400),
      },
    },
  });
}
