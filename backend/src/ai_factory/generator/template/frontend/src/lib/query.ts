import { useMutation, useQueryClient } from "@tanstack/react-query";

/** Mutation that refreshes everything on screen, because any change can alter lists and reports. */
export function useWrite<Input, Output>(write: (input: Input) => Promise<Output>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: write, onSuccess: () => client.invalidateQueries() });
}
