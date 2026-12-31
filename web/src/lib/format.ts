import type { CustomField, ExtractionRun, VersionStatus } from "@/lib/api";

export const VERSION_STATUS_WORDS: Record<VersionStatus, string> = {
  draft: "Draft",
  submitted: "Waiting for approval",
  approved: "Current",
  superseded: "Superseded",
  discarded: "Discarded",
};

export const CUSTOM_FIELD_STATUS_WORDS: Record<CustomField["status"], string> = {
  proposed: "Proposed",
  active: "Active",
  retired: "Retired",
};

export function readingIssueWords(run: Pick<ExtractionRun, "status" | "provider" | "error">): string {
  const status = run.status === "unavailable" ? "Reader unavailable" : "Reading failed";
  const summary = `${status} (${run.provider})`;
  return run.error ? `${summary}: ${run.error}` : summary;
}

/** "1 building", "3 buildings", "2 premises": a count with its noun. */
export function plural(n: number, word: string, many = `${word}s`): string {
  return `${n} ${n === 1 ? word : many}`;
}

export const together = (items: string[]) => items.length > 1 ? items.slice(0, -1).join(", ") + " and " + items.at(-1) : items.join("");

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

/** "just now", "5 minutes ago", "3 hours ago", "yesterday", then "Dec 26". */
export function ago(at: string, now: number): string {
  const minutes = Math.floor((now - Date.parse(at)) / MINUTE), hours = Math.floor(minutes / 60);
  if (minutes < 1) return "just now";
  if (hours < 1) return `${plural(minutes, "minute")} ago`;
  if (hours < 24) return `${plural(hours, "hour")} ago`;
  const day = new Date(at), yesterday = new Date(now);
  yesterday.setDate(yesterday.getDate() - 1);
  if (day.toDateString() === yesterday.toDateString()) return "yesterday";
  return day.toLocaleDateString("en-US", { month: "short", day: "numeric" });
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

/** A role's own title as it reads inside a sentence: "an underwriting manager", "a CUO". */
export function aRole(title: string): string {
  const acronym = /^[A-Z]{2}/.test(title);
  const words = acronym ? title : title.charAt(0).toLowerCase() + title.slice(1);
  // An acronym is said letter by letter; "unit" and "user" begin with a "you".
  const vowel = acronym ? /^[AEFHILMNORSX]/.test(words) : /^(?!uni|use|usu|eu)[aeiou]/i.test(words);
  return `${vowel ? "an" : "a"} ${words}`;
}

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

const scaled = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 0,
  maximumFractionDigits: 3,
});

/**
 * Money as a person reads it: a million or more in millions, not with all the zeros
 * ("$5M", "$1.25M", "$14.375M", "$2.5B"), to three places of
 * millions; less in whole dollars ("$950,000"). The API words money the same way
 * (`app/money_words.py`). A value a person checks against its document is shown in full
 * (`formatValue`), and a premium as reported never goes through here (`formatAsReported`).
 */
export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  const n = Number(value);
  if (Math.abs(n) < 1_000_000) return money.format(n);
  // Billions once three places of millions round to a thousand: "$1B", not "$1,000M".
  if (Math.abs(Math.round(n / 1_000)) >= 1_000_000) return `${scaled.format(n / 1_000_000_000)}B`;
  return `${scaled.format(n / 1_000_000)}M`;
}

/** A premium as reported: the digits as entered, grouped in thousands, never rounded. */
export function formatAsReported(amount: string): string {
  const [whole = "", cents] = amount.split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `$${grouped}${cents !== undefined ? `.${cents}` : ""}`;
}

export function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "-";
  return new Intl.NumberFormat("en-US").format(Number(value));
}

const LABELS: Record<string, string> = {
  property: "Property",
  general_liability: "General liability",
  commercial_auto: "Commercial auto",
  workers_compensation: "Workers compensation",
  excess: "Excess",
  trucks_tractors_trailers: "Trucks, tractors and trailers",
  private_passenger: "Private passenger",
  public: "Public autos",
  special: "Special types",
  dealers_garages: "Auto dealers and garages",
  light: "Light",
  medium: "Medium",
  heavy: "Heavy",
  extra_heavy: "Extra heavy",
  local: "Local",
  intermediate: "Intermediate",
  long_distance: "Long distance",
  preferred: "Preferred",
  considered: "Considered",
  undesirable: "Undesirable",
  na: "N/A",
  attractive: "Attractive",
  caution: "Caution",
  adverse: "Adverse",
  needs_information: "Needs information",
  decline_suggested: "Decline suggested",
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
  reopened: "Reopened",
  application: "Application",
  statement_of_values: "Statement of values",
  loss_run: "Loss run",
  named_insured_schedule: "Schedule of named insureds",
  vehicle_schedule: "Schedule of vehicles",
  broker_of_record_letter: "Broker of record letter",
  other: "Other",
  unknown: "Not classified",
  new_submission: "New submission",
  follow_up: "Follow-up",
  unrelated: "Unrelated",
  needs_review: "Review needed",
  received: "Working",
  processed: "Processed",
  failed: "Failed",
  submission_documents: "Submission documents",
  loss_runs: "Loss runs",
  replacement_cost: "Replacement cost",
  actual_cash_value: "Actual cash value",
};

/** Human label for one of the API's fixed values. */
export function label(value: string | null | undefined): string {
  if (!value) return "-";
  return LABELS[value] ?? value.replaceAll("_", " ");
}

const LINE_CODES: Record<string, string> = {
  general_liability: "GL",
  commercial_auto: "CA",
  excess: "XS",
  property: "Prop",
  workers_compensation: "WC",
};

/** A line of business as its short code ("GL"), for tight columns; the full label otherwise. */
export function lineCode(line: string): string {
  return LINE_CODES[line] ?? label(line);
}

/** A fact's value for display, by the type the API says it has. */
export function formatValue(
  value: string | number | boolean | string[] | null,
  type: string,
): string {
  if (value === null || value === undefined || value === "") return "-";
  if (Array.isArray(value)) return value.map((item) => label(item)).join(", ");
  if (typeof value === "boolean") return value ? "Yes" : "No";
  // In full: the person compares it with the document it was read from.
  if (type === "money") return money.format(Number(value));
  if (type === "date") return formatDate(String(value));
  if (type === "choice") return label(String(value));
  return String(value);
}

export function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export const firstLower = (text: string) =>
  /^[A-Z]{2}/.test(text) ? text : text.charAt(0).toLowerCase() + text.slice(1);

export function formatDay(date: string) {
  return new Date(date).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
}
