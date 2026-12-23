/** Small accessible charts drawn as SVG, without dependencies. */

export interface Datum {
  label: string;
  value: number;
}

interface ChartProps {
  title: string;
  data: Datum[];
  /** How values are written, for example `formatMoney`. */
  format?: (value: number) => string;
}

const SERIES_OPACITY = [1, 0.78, 0.6, 0.45, 0.33, 0.24];

function Figure({
  title,
  empty,
  children,
}: {
  title: string;
  empty: boolean;
  children: React.ReactNode;
}) {
  return (
    <figure className="rounded-xl border border-line bg-surface p-5">
      <figcaption className="mb-4 text-sm font-semibold">{title}</figcaption>
      {empty ? <p className="py-10 text-center text-sm text-muted">No data to show</p> : children}
    </figure>
  );
}

/** Horizontal bars: best for comparing categories with long names. */
export function BarChart({ title, data, format = String }: ChartProps) {
  const max = Math.max(...data.map((item) => Math.abs(item.value)), 0);
  return (
    <Figure title={title} empty={data.length === 0}>
      <ul className="space-y-3">
        {data.map((item) => (
          <li key={item.label}>
            <div className="mb-1 flex justify-between gap-4 text-sm">
              <span className="truncate">{item.label}</span>
              <span className="tabular-nums text-muted">{format(item.value)}</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-sunken" aria-hidden="true">
              <div
                className="h-full rounded-full bg-accent transition-[width] duration-500"
                style={{ width: `${max === 0 ? 0 : (Math.abs(item.value) / max) * 100}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
    </Figure>
  );
}

/** Evolution of one value over time. */
export function LineChart({ title, data, format = String }: ChartProps) {
  const width = 600;
  const height = 200;
  const values = data.map((item) => item.value);
  const max = Math.max(...values, 0);
  const min = Math.min(...values, 0);
  const range = max - min || 1;
  const x = (index: number) => (data.length < 2 ? width / 2 : (index / (data.length - 1)) * width);
  const y = (value: number) => height - ((value - min) / range) * height;
  const points = data.map((item, index) => `${x(index)},${y(item.value)}`).join(" ");
  return (
    <Figure title={title} empty={data.length === 0}>
      <svg
        viewBox={`-8 -12 ${width + 16} ${height + 24}`}
        role="img"
        aria-label={`${title}: ${data.map((item) => `${item.label} ${format(item.value)}`).join(", ")}`}
        className="h-52 w-full"
        preserveAspectRatio="none"
      >
        <line x1="0" x2={width} y1={y(0)} y2={y(0)} className="stroke-line" />
        <polyline
          points={points}
          fill="none"
          strokeWidth="2.5"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
          className="stroke-accent"
        />
        {data.map((item, index) => (
          <circle key={item.label} cx={x(index)} cy={y(item.value)} r="4" className="fill-accent">
            <title>{`${item.label}: ${format(item.value)}`}</title>
          </circle>
        ))}
      </svg>
      <div className="mt-2 flex justify-between text-xs text-muted" aria-hidden="true">
        <span>{data[0]?.label}</span>
        <span>{data.length > 1 ? data.at(-1)?.label : ""}</span>
      </div>
    </Figure>
  );
}

const CIRCUMFERENCE = 2 * Math.PI * 40;

/** Share of each part in a total. Negative values are not drawn. */
export function DonutChart({ title, data, format = String }: ChartProps) {
  const parts = data.filter((item) => item.value > 0);
  const total = parts.reduce((sum, item) => sum + item.value, 0);
  const slices = parts.map((item, index) => {
    const before = parts.slice(0, index).reduce((sum, part) => sum + part.value, 0);
    return {
      ...item,
      start: (before / total) * CIRCUMFERENCE,
      length: (item.value / total) * CIRCUMFERENCE,
      opacity: SERIES_OPACITY[index % SERIES_OPACITY.length],
    };
  });
  return (
    <Figure title={title} empty={slices.length === 0}>
      <div className="flex flex-wrap items-center gap-6">
        <svg viewBox="0 0 100 100" className="size-40 -rotate-90" aria-hidden="true">
          {slices.map((slice) => (
            <circle
              key={slice.label}
              cx="50"
              cy="50"
              r="40"
              fill="none"
              strokeWidth="14"
              strokeDasharray={`${Math.max(slice.length - 1, 0.5)} ${CIRCUMFERENCE}`}
              strokeDashoffset={-slice.start}
              strokeOpacity={slice.opacity}
              className="stroke-accent"
            />
          ))}
        </svg>
        <ul className="min-w-40 flex-1 space-y-2 text-sm">
          {slices.map((slice) => (
            <li key={slice.label} className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className="size-2.5 rounded-full bg-accent"
                style={{ opacity: slice.opacity }}
              />
              <span className="flex-1 truncate">{slice.label}</span>
              <span className="tabular-nums text-muted">{format(slice.value)}</span>
            </li>
          ))}
        </ul>
      </div>
    </Figure>
  );
}

interface ProgressBarProps {
  label: string;
  value: number;
  max: number;
  format?: (value: number) => string;
}

/** How much of a limit has been used. Turns red when the limit is exceeded. */
export function ProgressBar({ label, value, max, format = String }: ProgressBarProps) {
  const percentage = max > 0 ? Math.min(Math.max((value / max) * 100, 0), 100) : 0;
  const exceeded = value > max;
  return (
    <div>
      <div className="mb-1 flex justify-between gap-4 text-sm">
        <span className="truncate">{label}</span>
        <span className={`tabular-nums ${exceeded ? "text-negative" : "text-muted"}`}>
          {format(value)} of {format(max)}
        </span>
      </div>
      <progress className="sr-only" aria-label={label} value={percentage} max={100} />
      <div className="h-2 overflow-hidden rounded-full bg-sunken" aria-hidden="true">
        <div
          className={`h-full rounded-full transition-[width] duration-500 ${exceeded ? "bg-negative" : "bg-accent"}`}
          style={{ width: `${percentage}%` }}
        />
      </div>
    </div>
  );
}
