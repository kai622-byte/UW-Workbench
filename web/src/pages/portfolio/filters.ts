/**
 * The portfolio's filter bar in the address, and the link from a count to the work queue
 * with the same filters. The bar's keys are the queue's keys, so the queue reads them
 * as they are; the API says which extra filters open what a count counted.
 */

import { useQuery } from "@tanstack/react-query";
import { useLocation } from "react-router";

import { api, type PortfolioQuery, type QueueParams } from "@/lib/api";
import type { UrlState } from "@/lib/url-state";

/** The address keys the filter bar owns ("period" with "from" and "to" for the dates). */
export const BAR_KEYS = [
  "period", "from", "to", "underwriter", "broker", "office", "producer", "line",
  "industry_type", "segment", "state", "tier", "stage",
] as const; // prettier-ignore

export type Period = "" | "last_month" | "last_quarter" | "this_year" | "last_year" | "all" | "custom";
export const PERIODS: { value: Period; label: string }[] = [
  { value: "", label: "Effective in the last 365 days, and later" },
  { value: "last_month", label: "Effective last month" },
  { value: "last_quarter", label: "Effective last quarter" },
  { value: "this_year", label: "Effective this year" },
  { value: "last_year", label: "Effective last year" },
  { value: "all", label: "Any effective date" },
  { value: "custom", label: "Effective between…" },
];

function iso(day: Date): string {
  return day.toISOString().slice(0, 10);
}

/** From the first day of `month` (0-based; may run past the year either way) for `months` months. */
function monthRange(year: number, month: number, months: number): { effective_from: string; effective_to: string } {
  const first = new Date(Date.UTC(year, month, 1));
  const last = new Date(Date.UTC(year, month + months, 0));
  return { effective_from: iso(first), effective_to: iso(last) };
}

/**
 * The effective-date range a period means, as of `today`: the organisation's today from
 * the API (`app.clock`; a review link may move it), the browser's only until it arrives.
 */
export function periodRange(
  period: string,
  from: string,
  to: string,
  today: Date = new Date(),
): { effective_from?: string; effective_to?: string } {
  const year = today.getUTCFullYear();
  const month = today.getUTCMonth();
  switch (period) {
    case "all":
      return {};
    case "last_month":
      // The whole calendar month before this one (December, from a January).
      return monthRange(year, month - 1, 1);
    case "last_quarter": {
      // The whole calendar quarter before this one (October to December, from a January).
      const quarterStart = month - (month % 3);
      return monthRange(year, quarterStart - 3, 3);
    }
    case "this_year":
      return { effective_from: `${year}-01-01`, effective_to: `${year}-12-31` };
    case "last_year":
      return { effective_from: `${year - 1}-01-01`, effective_to: `${year - 1}-12-31` };
    case "custom":
      return { effective_from: from || undefined, effective_to: to || undefined };
    default: {
      // The opening view: effective dates from 365 days ago on, so the open book (whose
      // cover starts in the coming weeks) is in it too.
      const start = new Date(today.getTime() - 365 * 24 * 60 * 60 * 1000);
      return { effective_from: iso(start) };
    }
  }
}

/** The filter bar as the API reads it. */
export function barQuery(url: UrlState, today?: Date): PortfolioQuery {
  const get = url.get;
  const underwriter = get("underwriter");
  const tier = get("tier");
  const stage = get("stage");
  return {
    ...periodRange(get("period"), get("from"), get("to"), today),
    underwriter_id: underwriter && underwriter !== "unassigned" ? underwriter : undefined,
    unassigned: underwriter === "unassigned" || undefined,
    broker_id: get("broker") || undefined,
    office_id: get("office") || undefined,
    producer_id: get("producer") || undefined,
    line: get("line") || undefined,
    industry_type: get("industry_type") || undefined,
    segment: get("segment") || undefined,
    state: get("state") || undefined,
    tier: tier && tier !== "not_triaged" ? tier : undefined,
    triaged: tier === "not_triaged" ? "false" : undefined,
    stage: stage && stage !== "open" ? stage : undefined,
    open: stage === "open" || undefined,
  };
}

/** The filter bar as the API reads it, its periods counted from the organisation's
 * today (`app.clock`), which the filter options carry. */
export function useBar(url: UrlState): { bar: PortfolioQuery; ready: boolean } {
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const today = options.data ? new Date(`${options.data.today}T12:00:00Z`) : undefined;
  return { bar: barQuery(url, today), ready: !options.isPending };
}

/** The API's names for the queue's filters, as the queue's address names them. */
const QUEUE_KEY: Record<string, string> = {
  broker_id: "broker",
  office_id: "office",
  producer_id: "producer",
  underwriter_id: "underwriter",
};

/** The work queue's address for what `bar` and `extra` select, on the queue's "All" tab. */
export function queueLink(bar: PortfolioQuery, extra: QueueParams = {}, returnTo?: string): string {
  const params = new URLSearchParams({ tab: "all" });
  const merged: Record<string, unknown> = { ...bar, ...extra };
  // A count's own underwriter replaces the bar's, and the other way round.
  if ("underwriter_id" in extra) delete merged.unassigned;
  if ("unassigned" in extra) delete merged.underwriter_id;
  // A recorded-tier count can be limited to a particular tier. Likewise, the open
  // count can be limited to one open stage. Preserve the narrower filters.
  if ("tier" in extra) delete merged.triaged;
  if (extra.triaged === "false") delete merged.tier;
  if ("stage" in extra) delete merged.open;
  for (const [key, value] of Object.entries(merged)) {
    if (value === undefined || value === "" || value === false) continue;
    if (key === "unassigned") params.set("underwriter", "unassigned");
    else params.set(QUEUE_KEY[key] ?? key, String(value));
  }
  // A count opens on what it counted: everyone's work unless it names whose. (An
  // underwriter's queue otherwise opens on their own.)
  if (!params.has("underwriter")) params.set("underwriter", "anyone");
  if (returnTo) params.set("returnTo", returnTo);
  return `/queue?${params.toString()}`;
}

/** Include the view and its controls even for links inside a cached table cell. */
export function useQueueLink(bar: PortfolioQuery) {
  const { pathname, search } = useLocation();
  return (extra: QueueParams) => queueLink(bar, extra, pathname + search);
}

export function percent(value: string | null | undefined): string {
  if (value === null || value === undefined) return "";
  return `${Math.round(Number(value) * 100)}%`;
}

/**
 * Under a map or a table: how many of a cut's `rows` name no state of their own and were placed by
 * the insured's address. Nothing when none were.
 */
export function placedByInsuredWords(placed: number, rows: number): string | undefined {
  if (placed <= 0) return undefined;
  const one = placed === 1;
  const all = `${rows.toLocaleString("en-US")} ${rows === 1 ? "row" : "rows"}`;
  return `${placed.toLocaleString("en-US")} of ${all} ${one ? "names" : "name"} no state of ${one ? "its" : "their"} own and ${
    one ? "is" : "are"
  } placed by the insured's address.`;
}
