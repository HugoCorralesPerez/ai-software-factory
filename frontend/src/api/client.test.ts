import { vi } from "vitest";

import { ApiError, get, post, remove } from "./client";

const answer = (response: Response | Error) =>
  vi.stubGlobal("fetch", async () => {
    if (response instanceof Error) throw response;
    return response;
  });

test("a refusal keeps the reason and each invalid field", async () => {
  const body = { detail: "The request is not valid", errors: ["name: too short"] };
  answer(Response.json(body, { status: 422 }));
  await expect(post("/projects", {})).rejects.toMatchObject({
    status: 422,
    message: "The request is not valid",
    errors: ["name: too short"],
  });
});

test.each([
  ["nothing answers", new TypeError("Failed to fetch")],
  ["something else answers", new Response("<html>Bad gateway</html>", { status: 502 })],
])("when %s, it says that the platform does not answer", async (_, response) => {
  answer(response);
  const error = await get("/dashboard").catch((reason: unknown) => reason);
  expect(error).toBeInstanceOf(ApiError);
  expect((error as ApiError).message).toMatch(/The platform does not answer/);
});

test("an answer without content is not read as JSON", async () => {
  answer(new Response(null, { status: 204 }));
  await expect(remove("/projects/prj_1")).resolves.toBeUndefined();
});
