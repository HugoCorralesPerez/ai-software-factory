import { type ReactNode, useEffect, useState } from "react";

import type { Edge } from "../../lib/graph";
import { useWidth } from "../../lib/useWidth";

export interface FlowNode {
  id: string;
  title: string;
  note?: string;
  /** A sign before the title. */
  mark?: ReactNode;
  warm?: boolean;
}

interface FlowProps {
  label: string;
  columns: FlowNode[][];
  edges: Edge[];
  headings?: string[];
  selected?: string;
  onSelect?: (id: string) => void;
  /** Colour of the arrows that leave a node. */
  strokeOf?: (edge: Edge) => string;
  leastColumn?: number;
  /** Two lines for each title instead of one. */
  tall?: boolean;
  /** Keep this node in sight when the drawing is wider than its place. */
  follow?: string;
}

const SPACE = 12;
const GAP = 34;
const FAINT = "rgb(190 225 235 / 0.2)";

/** Boxes in columns joined by curves. Pointing at one brings out what it is connected to. */
export function Flow({
  label,
  columns,
  edges,
  headings,
  selected,
  onSelect,
  strokeOf = () => FAINT,
  leastColumn = 148,
  tall = false,
  follow,
}: FlowProps) {
  const [box, available] = useWidth(960);
  const [pointed, setPointed] = useState<string>();
  const top = headings ? 30 : 4;
  const node = tall ? 60 : 44;
  const row = node + SPACE;
  const rows = Math.max(1, ...columns.map((column) => column.length));
  const height = top + rows * row;
  const width = Math.max(available, columns.length * (leastColumn + GAP) - GAP);
  const step = (width + GAP) / Math.max(1, columns.length);
  const boxWidth = step - GAP;

  const places = new Map(
    columns.flatMap((column, x) =>
      column.map(({ id }, y) => [
        id,
        { x: x * step, y: top + (y + (rows - column.length) / 2) * row + SPACE / 2 },
      ]),
    ),
  );
  const focus = pointed ?? selected;
  const near = new Set(
    edges.flatMap((edge) => (edge.from === focus || edge.to === focus ? [edge.from, edge.to] : [])),
  );

  const target = follow === undefined ? undefined : places.get(follow)?.x;
  useEffect(() => {
    if (target === undefined || !box.current) return;
    const left = target + boxWidth / 2 - box.current.clientWidth / 2;
    box.current.scrollTo?.({ left, behavior: "smooth" });
  }, [box, target, boxWidth]);

  return (
    <figure ref={box} aria-label={label} className="sideways pb-2">
      <div className="relative" style={{ width, height }}>
        {headings?.map((heading, x) => (
          <p
            key={heading}
            className="absolute top-0 truncate text-sm text-faint"
            style={{ left: x * step, width: boxWidth }}
          >
            {heading}
          </p>
        ))}
        <svg width={width} height={height} className="absolute inset-0" fill="none" aria-hidden>
          {edges.map((edge) => {
            const from = places.get(edge.from);
            const to = places.get(edge.to);
            if (!from || !to) return null;
            const lit = edge.from === focus || edge.to === focus;
            return (
              <path
                key={`${edge.from}-${edge.to}`}
                d={curve(from.x + boxWidth, from.y + node / 2, to.x, to.y + node / 2)}
                stroke={lit ? "var(--color-text)" : strokeOf(edge)}
                strokeWidth={lit ? 1.75 : 1.5}
                className="transition-[stroke] duration-200"
              />
            );
          })}
        </svg>
        {columns.flat().map(({ id, title, note, mark, warm }) => {
          const place = places.get(id);
          const dimmed = focus !== undefined && id !== focus && !near.has(id);
          const className = `absolute flex items-center gap-2.5 rounded-xl border px-3 text-left transition-[opacity,border-color,box-shadow] duration-200 ${
            warm
              ? "border-hot/60 bg-hot/10 shadow-[0_0_24px_-8px_rgb(255_140_50/0.8)]"
              : "border-edge-strong bg-raised"
          } ${id === selected ? "!border-text" : ""} ${dimmed ? "opacity-45" : ""}`;
          const style = { left: place?.x, top: place?.y, width: boxWidth, height: node };
          const content = (
            <>
              {mark}
              <span className="min-w-0 leading-tight">
                <span
                  className={`text-[0.8125rem] font-[540] ${tall ? "line-clamp-2" : "block truncate"}`}
                >
                  {title}
                </span>
                {note && <span className="block truncate text-xs text-faint">{note}</span>}
              </span>
            </>
          );
          const events = {
            onMouseEnter: () => setPointed(id),
            onMouseLeave: () => setPointed(undefined),
          };
          return onSelect ? (
            <button
              key={id}
              type="button"
              title={title}
              aria-pressed={id === selected}
              className={`${className} cursor-pointer hover:border-muted`}
              style={style}
              onClick={() => onSelect(id)}
              {...events}
            >
              {content}
            </button>
          ) : (
            <div key={id} title={title} className={className} style={style} {...events}>
              {content}
            </div>
          );
        })}
      </div>
    </figure>
  );
}

export function curve(x1: number, y1: number, x2: number, y2: number): string {
  const middle = (x1 + x2) / 2;
  return `M${x1} ${y1}C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}`;
}
