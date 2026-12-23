/** Layout of a graph of dependencies: who goes in which column, and which arrows are worth drawing. */
export interface Dependent {
  key: string;
  depends_on: string[];
}

export interface Edge {
  from: string;
  to: string;
}

/** Columns from left to right. Everything an item needs is in the columns before it. */
export function columnsOf<T extends Dependent>(items: T[]): T[][] {
  const depth = depths(items);
  const columns: T[][] = [];
  for (const item of items) (columns[depth.get(item.key) ?? 0] ??= []).push(item);
  return columns;
}

/**
 * The dependencies that are not already implied by others. If C needs B and B needs A, an arrow
 * from A to C only makes the drawing harder to read.
 */
export function essentialEdges(items: Dependent[]): Edge[] {
  const needs = new Map(items.map((item) => [item.key, item.depends_on]));
  const reaches = (from: string, target: string): boolean =>
    (needs.get(from) ?? []).some((key) => key === target || reaches(key, target));
  return items.flatMap((item) =>
    item.depends_on
      .filter((key) => needs.has(key))
      .filter((key) => !item.depends_on.some((other) => other !== key && reaches(other, key)))
      .map((key) => ({ from: key, to: item.key })),
  );
}

function depths(items: Dependent[]): Map<string, number> {
  const byKey = new Map(items.map((item) => [item.key, item]));
  const known = new Map<string, number>();
  const depth = (key: string): number => {
    const found = known.get(key);
    if (found !== undefined) return found;
    known.set(key, 0);
    const needs = (byKey.get(key)?.depends_on ?? []).filter((other) => byKey.has(other));
    const value = needs.length ? 1 + Math.max(...needs.map(depth)) : 0;
    known.set(key, value);
    return value;
  };
  for (const item of items) depth(item.key);
  return known;
}
