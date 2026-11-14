const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** "3d 4h", "5h 12m" or "8m": how long something has been in its stage. */
export function formatDuration(since: string | Date, now: Date = new Date()): string {
  const elapsed = Math.max(0, now.getTime() - new Date(since).getTime());
  const days = Math.floor(elapsed / DAY);
  const hours = Math.floor((elapsed % DAY) / HOUR);
  const minutes = Math.floor((elapsed % HOUR) / MINUTE);
  if (days > 0) return hours > 0 ? `${days}d ${hours}h` : `${days}d`;
  if (hours > 0) return minutes > 0 ? `${hours}h ${minutes}m` : `${hours}h`;
  return `${minutes}m`;
}

const dateFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC",
});
const dateTimeFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

/** A calendar date ("2026-12-01") shown without shifting it across time zones. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return "-";
  return dateFormat.format(new Date(`${value.slice(0, 10)}T00:00:00Z`));
}

export function formatDateTime(value: string): string {
  return dateTimeFormat.format(new Date(value));
}

const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  return money.format(Number(value));
}

export function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  return new Intl.NumberFormat("en-US").format(Number(value));
}

const LABELS: Record<string, string> = {
  property: "Property",
  general_liability: "General liability",
  frame: "Frame",
  joisted_masonry: "Joisted masonry",
  non_combustible: "Non-combustible",
  masonry_non_combustible: "Masonry non-combustible",
  modified_fire_resistive: "Modified fire resistive",
  fire_resistive: "Fire resistive",
  payroll: "Payroll",
  sales: "Sales",
  area: "Area (sq ft)",
  open: "Open",
  closed: "Closed",
  replacement_cost: "Replacement cost",
  actual_cash_value: "Actual cash value",
};

/** Human label for one of the API's fixed values. */
export function label(value: string | null | undefined): string {
  if (!value) return "-";
  return LABELS[value] ?? value.replaceAll("_", " ");
}
