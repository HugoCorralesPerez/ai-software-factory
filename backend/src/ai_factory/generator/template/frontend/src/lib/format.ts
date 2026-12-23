import { CURRENCY } from "./config";

const LOCALE = "en-US";

const decimal = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const integer = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const money = CURRENCY
  ? new Intl.NumberFormat(LOCALE, { style: "currency", currency: CURRENCY })
  : decimal;

export const formatDecimal = (value: number): string => decimal.format(value);
export const formatInteger = (value: number): string => integer.format(value);

/** Amount of money in the application's currency. */
export const formatMoney = (value: number): string => money.format(value);

/** `2026-03-09` -> `Mar 9, 2026` */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  return date.toLocaleDateString(LOCALE, { year: "numeric", month: "short", day: "numeric" });
}

/** `2026-03` -> `March 2026` */
export function formatMonth(value: string): string {
  const date = new Date(`${value}-01T00:00:00`);
  return date.toLocaleDateString(LOCALE, { year: "numeric", month: "long" });
}

/** `not_started` -> `Not started` */
export function humanize(value: string): string {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Today in local time, as `YYYY-MM-DD`. */
export function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${String(now.getDate()).padStart(2, "0")}`;
}

/** Current month in local time, as `YYYY-MM`. */
export const currentMonth = (): string => today().slice(0, 7);
