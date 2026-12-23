import { ago, between, bytes, count, duration, plural, roughly, sentence } from "./format";

test.each([
  [0, "0 s"],
  [0.42, "420 ms"],
  [3.44, "3.4 s"],
  [48.2, "48 s"],
  [120, "2 min"],
  [200, "3 min 20 s"],
  [3600, "1 h"],
  [4320, "1 h 12 min"],
])("%d seconds are written as %s", (seconds, text) => {
  expect(duration(seconds)).toBe(text);
});

test("a figure that changes every second has no decimals", () => {
  expect([roughly(0.4), roughly(3.6)]).toEqual(["<1 s", "4 s"]);
});

test("counts are exact until they are too long to read", () => {
  expect([count(1284), count(12_945), plural(1, "test"), plural(2, "test")]).toEqual([
    "1,284",
    "12.9K",
    "1 test",
    "2 tests",
  ]);
});

test("sizes choose their unit", () => {
  expect([bytes(900), bytes(1536), bytes(6.6 * 1024 ** 3)]).toEqual(["900 B", "1.5 KB", "6.6 GB"]);
});

test("the recent past is relative and the rest is a date", () => {
  const now = Date.parse("2026-01-15T10:00:00Z");
  expect(ago("2026-01-15T09:59:30Z", now)).toBe("just now");
  expect(ago("2026-01-15T09:57:00Z", now)).toBe("3 minutes ago");
  expect(ago("2025-12-01T12:00:00Z", now)).toBe("Dec 1, 2025");
});

test("a stretch that has not finished lasts until now", () => {
  const now = Date.parse("2026-01-15T10:00:30Z");
  expect(between("2026-01-15T10:00:00Z", null, now)).toBe(30);
});

test("names of the API are written for people", () => {
  expect(sentence("backend_static")).toBe("Backend static");
});
