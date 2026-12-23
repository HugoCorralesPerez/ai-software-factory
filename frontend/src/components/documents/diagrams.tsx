import type { Blueprint, Entity } from "../../api/types";
import { sentence } from "../../lib/format";
import { columnsOf } from "../../lib/graph";
import { useWidth } from "../../lib/useWidth";
import { curve, Flow } from "../graph/Flow";

/** Which page uses which part of the API, and what is stored. */
export function ComponentDiagram({ blueprint }: { blueprint: Blueprint }) {
  const { pages, entities, reports } = blueprint;
  const parts = [
    ...entities.map((entity) => ({
      id: entity.resource,
      title: sentence(entity.resource),
      note: `/api/${address(entity.resource)}`,
    })),
    ...reports.map((report) => ({
      id: report.name,
      title: sentence(report.name),
      note: `/api/reports/${address(report.name)}`,
    })),
  ];
  return (
    <Flow
      label="Components of the application"
      headings={["Browser, React", "Server, FastAPI", "Database"]}
      leastColumn={210}
      columns={[
        pages.map((page) => ({ id: `page:${page.name}`, title: page.title, note: page.route })),
        parts,
        [{ id: "database", title: "SQLite", note: "One file" }],
      ]}
      edges={[
        ...pages.flatMap((page) =>
          [...new Set(page.widgets.map((widget) => widget.source))]
            .filter((source) => parts.some((part) => part.id === source))
            .map((source) => ({ from: `page:${page.name}`, to: source })),
        ),
        ...parts.map((part) => ({ from: part.id, to: "database" })),
      ]}
    />
  );
}

function address(name: string): string {
  return name.replaceAll("_", "-");
}

const HEADER = 40;
const LINE = 26;
const CARD = 250;
const STACK = 26;

/** The tables, with a line from each reference to the table it points to. */
export function DataModelDiagram({ blueprint }: { blueprint: Blueprint }) {
  const [box, available] = useWidth(960);
  const columns = columnsOf(
    blueprint.entities.map((entity) => ({
      key: entity.name,
      entity,
      depends_on: entity.fields.flatMap((field) =>
        field.references && field.references !== entity.name ? [field.references] : [],
      ),
    })),
  );
  const heights = columns.map(
    (column) => column.reduce((sum, { entity }) => sum + cardHeight(entity) + STACK, 0) - STACK,
  );
  const height = Math.max(...heights, HEADER) + 4;
  const gap = Math.min(130, Math.max(60, (available - columns.length * CARD) / columns.length));
  const places = new Map<string, { x: number; y: number }>();
  columns.forEach((column, x) => {
    let y = (height - (heights[x] ?? 0)) / 2;
    for (const { entity } of column) {
      places.set(entity.name, { x: x * (CARD + gap), y });
      y += cardHeight(entity) + STACK;
    }
  });
  const width = columns.length * (CARD + gap) - gap + 2;

  return (
    <figure ref={box} aria-label="Data model" className="sideways pb-2">
      <div className="relative" style={{ width, height }}>
        <svg width={width} height={height} className="absolute inset-0" fill="none" aria-hidden>
          {blueprint.entities.flatMap((entity) =>
            entity.fields.map((field, row) => {
              const from = places.get(entity.name);
              const to = places.get(field.references ?? "");
              if (!from || !to || from === to) return null;
              const y = from.y + HEADER + LINE * (row + 0.5);
              return (
                <g key={`${entity.name}.${field.name}`} stroke="var(--color-ok-mark)">
                  <path d={curve(to.x + CARD, to.y + HEADER / 2, from.x, y)} strokeWidth={1.5} />
                  <circle cx={from.x} cy={y} r={3.5} fill="var(--color-ok-mark)" stroke="none" />
                </g>
              );
            }),
          )}
        </svg>
        {blueprint.entities.map((entity) => (
          <section
            key={entity.name}
            aria-label={entity.name}
            className="absolute overflow-hidden rounded-xl border border-edge-strong bg-raised"
            style={{
              left: places.get(entity.name)?.x,
              top: places.get(entity.name)?.y,
              width: CARD,
            }}
          >
            <h4
              className="!m-0 flex items-center border-b border-edge px-3.5 !text-sm"
              style={{ height: HEADER }}
            >
              {entity.name}
            </h4>
            <dl>
              {entity.fields.map((field) => (
                <div
                  key={field.name}
                  className="flex items-center justify-between gap-3 px-3.5 text-[0.8125rem]"
                  style={{ height: LINE }}
                  title={field.description}
                >
                  <dt className="truncate font-mono text-xs">
                    {field.name}
                    {!field.required && <span className="text-faint">, optional</span>}
                  </dt>
                  <dd className="flex-none text-xs text-faint">
                    {field.references ?? field.type}
                    {field.unique && ", unique"}
                  </dd>
                </div>
              ))}
            </dl>
          </section>
        ))}
      </div>
    </figure>
  );
}

function cardHeight(entity: Entity): number {
  return HEADER + entity.fields.length * LINE + 2;
}
