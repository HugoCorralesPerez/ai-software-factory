import { columnsOf, essentialEdges } from "./graph";

const items = [
  { key: "A", depends_on: [] },
  { key: "B", depends_on: ["A"] },
  { key: "C", depends_on: ["A", "B"] },
  { key: "D", depends_on: ["A", "elsewhere"] },
];

test("everything an item needs is in the columns before it", () => {
  expect(columnsOf(items).map((column) => column.map((item) => item.key))).toEqual([
    ["A"],
    ["B", "D"],
    ["C"],
  ]);
});

test("an arrow that others already imply is not drawn", () => {
  expect(essentialEdges(items)).toEqual([
    { from: "A", to: "B" },
    { from: "B", to: "C" },
    { from: "A", to: "D" },
  ]);
});
