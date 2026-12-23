import { useState } from "react";

import { useWidth } from "../../lib/useWidth";

export interface Column {
  key: string;
  /** What the column is, for its tooltip. */
  title: string;
  /** Under the axis. */
  tick: string;
  values: number[];
}

interface Series {
  label: string;
  fill: string;
}

const TOP = 14;
const BOTTOM = 26;
const LEFT = 38;
const GAP = 2;
/** Room for each column. A few of them stay together at the beginning of the axis. */
const WIDEST = 110;

/** Stacked columns over time. Each one can be pointed at, focused and chosen. */
export function Columns({
  label,
  columns,
  series,
  chosen,
  onChoose,
  height = 190,
}: {
  label: string;
  columns: Column[];
  series: Series[];
  chosen?: string;
  onChoose?: (key: string) => void;
  height?: number;
}) {
  const [box, width] = useWidth(720);
  const [pointed, setPointed] = useState<number>();
  const most = Math.max(...columns.map((column) => sum(column.values)), 1);
  const top = niceTop(most);
  const plot = height - TOP - BOTTOM;
  const slot = Math.min(WIDEST, (width - LEFT) / Math.max(columns.length, 1));
  const thick = Math.min(24, slot * 0.62);
  const center = (index: number) => LEFT + slot * (index + 0.5);
  const every = Math.ceil(columns.length / Math.max(1, Math.floor((width - LEFT) / 64)));
  const active = pointed === undefined ? undefined : columns[pointed];

  return (
    <figure aria-label={label}>
      <ul className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
        {series.map((item) => (
          <li key={item.label} className="flex items-center gap-2">
            <span
              aria-hidden
              className="size-2.5 rounded-[3px]"
              style={{ background: item.fill }}
            />
            {item.label}
          </li>
        ))}
      </ul>
      <div ref={box} className="relative">
        <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`}>
          {[0, 0.5, 1].map((part) => (
            <g key={part}>
              <line
                x1={LEFT}
                x2={width}
                y1={TOP + plot * (1 - part)}
                y2={TOP + plot * (1 - part)}
                stroke="rgb(190 225 235 / 0.12)"
              />
              <text
                x={LEFT - 8}
                y={TOP + plot * (1 - part) + 4}
                textAnchor="end"
                className="tabular fill-faint text-[11.5px]"
              >
                {top * part}
              </text>
            </g>
          ))}
          {columns.map((column, index) => (
            <g
              key={column.key}
              role={onChoose ? "button" : "img"}
              tabIndex={0}
              aria-pressed={onChoose ? column.key === chosen : undefined}
              aria-label={`${column.title}: ${series.map((item, i) => `${column.values[i] ?? 0} ${item.label.toLowerCase()}`).join(", ")}`}
              className={onChoose ? "cursor-pointer" : ""}
              opacity={
                (pointed ?? index) === index &&
                (!chosen || pointed === index || column.key === chosen)
                  ? 1
                  : 0.55
              }
              onMouseEnter={() => setPointed(index)}
              onMouseLeave={() => setPointed(undefined)}
              onFocus={() => setPointed(index)}
              onBlur={() => setPointed(undefined)}
              onClick={() => onChoose?.(column.key)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onChoose?.(column.key);
                }
              }}
            >
              <rect
                x={center(index) - slot / 2}
                y={0}
                width={slot}
                height={height}
                fill="transparent"
              />
              {stack(column.values, plot / top).map((part, i) => (
                <path
                  key={i}
                  d={block(
                    center(index) - thick / 2,
                    TOP + plot - part.from,
                    thick,
                    part.size,
                    part.last,
                  )}
                  fill={series[i]?.fill}
                />
              ))}
              {index % every === 0 && (
                <text
                  x={center(index)}
                  y={height - 6}
                  textAnchor="middle"
                  className="fill-faint text-[11.5px]"
                >
                  {column.tick}
                </text>
              )}
            </g>
          ))}
        </svg>
        {active && pointed !== undefined && (
          <div
            role="presentation"
            className="pointer-events-none absolute top-0 z-10 w-max max-w-64 rounded-lg border border-edge-strong bg-raised px-3 py-2 text-sm shadow-xl"
            style={
              center(pointed) > width / 2
                ? { right: width - center(pointed) + thick }
                : { left: center(pointed) + thick }
            }
          >
            <p className="font-[540]">{active.title}</p>
            {series.map((item, i) => (
              <p key={item.label} className="flex items-center gap-2 text-muted">
                <span
                  aria-hidden
                  className="size-2 rounded-[2px]"
                  style={{ background: item.fill }}
                />
                {active.values[i] ?? 0} {item.label.toLowerCase()}
              </p>
            ))}
          </div>
        )}
      </div>
    </figure>
  );
}

function sum(values: number[]): number {
  return values.reduce((total, value) => total + value, 0);
}

/** A round number for the top of the axis that can be halved. */
function niceTop(value: number): number {
  const unit = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 4, 6, 8, 10].find((candidate) => candidate * unit >= value) ?? 10;
  return Math.max(2, step * unit);
}

function stack(values: number[], scale: number) {
  let from = 0;
  const last = values.findLastIndex((value) => value > 0);
  return values.map((value, index) => {
    const size = value > 0 ? Math.max(2, value * scale - (index < last ? GAP : 0)) : 0;
    const part = { from, size, last: index === last };
    from += value > 0 ? size + GAP : 0;
    return part;
  });
}

/** A rectangle that grows upwards. Only the end of the data is rounded. */
function block(x: number, bottom: number, width: number, height: number, rounded: boolean): string {
  if (height <= 0) return "";
  const r = rounded ? Math.min(4, height, width / 2) : 0;
  return `M${x} ${bottom}V${bottom - height + r}q0 ${-r} ${r} ${-r}h${width - 2 * r}q${r} 0 ${r} ${r}V${bottom}Z`;
}
