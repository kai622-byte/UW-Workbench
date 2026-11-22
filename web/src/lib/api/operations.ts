/**
 * The Operations page (`m5g-portfolio`; depth contract section 5): the time from received
 * to each milestone, waiting on the broker apart, and the quote and bind ratios beside,
 * for the portfolio's filters. Every figure opens the submissions behind it.
 */

import { queryString, request } from "./client";
import type { Indications, PortfolioCount, PortfolioQuery, Ratio } from "./portfolio";

export type OperationsBy = "line" | "industry_type" | "tier" | "broker" | "office" | "underwriter" | "month";

/** Days from one milestone to another: the median and the middle half, on `known`. */
export interface Spread {
  known: PortfolioCount;
  unknown: PortfolioCount;
  median: string | null;
  low: string | null;
  high: string | null;
}

export interface OperationsRow {
  key: string;
  label: string;
  submissions: PortfolioCount;
  times: Record<string, Spread>;
  waiting: { waited: PortfolioCount; median: string | null };
  quoted: PortfolioCount;
  bound: PortfolioCount;
  quote_rate: Ratio;
  bind_rate: Ratio;
  indications: Indications;
}

export interface Operations {
  by: OperationsBy;
  milestones: string[];
  labels: Record<string, string>;
  whole: OperationsRow;
  rows: OperationsRow[];
  steps: { start: string; end: string; spread: Spread }[];
  synthetic: number;
}

export const operationsApi = {
  operations: (f: PortfolioQuery, by: OperationsBy) =>
    request<Operations>(`/operations${queryString({ ...f, by })}`),
};
