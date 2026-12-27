/**
 * The portfolio: its views behind one filter bar, and
 * the CUO's targets. Every count comes with `queue`, the work-queue filters beyond the bar's that
 * open exactly the submissions it counted.
 */

import { queryString, request } from "./client";
import type { Funnel, HitRatio, IndustryType, MixRow, PortfolioTarget } from "./contract";
import type { UserSummary } from "./account";
import type { AmountSum, MeasureKind } from "./risk";
import type { Line, Stage } from "./submission";

/** The filter bar, as the API reads it. Each is also a work-queue filter. */
export interface PortfolioQuery {
  effective_from?: string;
  effective_to?: string;
  underwriter_id?: string;
  unassigned?: boolean;
  broker_id?: string;
  office_id?: string;
  producer_id?: string;
  line?: string;
  industry_type?: string;
  segment?: string;
  state?: string;
  tier?: string;
  triaged?: string;
  score_state?: string;
  stage?: string;
  open?: boolean;
}

export type QueueParams = Record<string, string>;

/** `part` of `whole` (null with nothing to divide by), with both counts. */
export interface Ratio {
  value: string | null;
  part: number;
  whole: number;
}

/** Indications counted on their own: never a quote. */
export interface Indications {
  indicated: PortfolioCount;
  indicated_quoted: PortfolioCount;
  indicated_bound: PortfolioCount;
  quoted: PortfolioCount;
  to_quoted: Ratio;
  to_bound: Ratio;
  quoted_per_indication: Ratio;
}
export interface PortfolioBroker {
  id: string;
  name: string;
}

export interface PortfolioCount {
  key: string;
  label: string;
  count: number;
  queue: QueueParams;
}

export interface FlowStep extends PortfolioCount {
  /** The share of the step before that reached this one; null for the first. */
  carried: string | null;
}

export interface PremiumReported {
  submission_id: string;
  reference: string;
  kind: "quoted" | "bound" | "lost" | "withdrawn";
  premium: string;
  occurred_on: string;
  source: "person" | "import" | "synthetic_history" | "system_of_record";
  recorded_by: string | null;
}

export interface PortfolioOverview {
  total: number;
  synthetic: number;
  without_effective_date: number;
  funnel: Funnel;
  flow: FlowStep[];
  /** Quoted of submissions; bound of quoted. */
  quote_rate: string | null;
  bind_rate: string | null;
  declined: PortfolioCount;
  now: PortfolioCount[];
  by_tier: PortfolioCount[];
  by_score_state: PortfolioCount[];
  premiums: PremiumReported[];
  indications: Indications;
}

export type ExposureMeasure =
  | "submissions" | "bound" | "annual_revenue" | "annual_payroll" | "total_insured_value"
  | "vehicles" | "premises"; // prettier-ignore

export interface ExposureRow {
  key: string;
  label: string;
  /** An industry type's segment; null for a state or "unknown". */
  segment: string | null;
  submissions: number;
  /** Null when the measure applies to some in the row and none of them has an amount. */
  value: string | null;
  lacking: number;
  queue: QueueParams;
  lacking_queue: QueueParams;
}

export interface PortfolioExposures {
  measure: ExposureMeasure;
  label: string;
  money: boolean;
  submissions: number;
  value: string | null;
  lacking: number;
  lacking_queue: QueueParams;
  not_applicable: number;
  applies_to: Line | null;
  synthetic: number;
  by_state: ExposureRow[];
  by_industry_type: ExposureRow[];
  /** Every segment, in a fixed order, so each keeps its colour whatever the filters. */
  segments: string[];
}

export interface PortfolioMixRow extends MixRow {
  segment: string | null;
  submissions_queue: QueueParams;
  bound_queue: QueueParams;
  /** The year's target times the share of the year gone, in counts. */
  expected_submissions: number | null;
  expected_bound: number | null;
}

export interface PortfolioMix {
  year: number;
  as_of: string;
  days_gone: number;
  days_in_year: number;
  year_gone: string;
  synthetic: number;
  rows: PortfolioMixRow[];
  segments: string[];
}

export interface TeamRow {
  underwriter: UserSummary | null;
  submissions: number;
  quoted: number;
  bound: number;
  quote_rate: string | null;
  bind_rate: string | null;
  queue: QueueParams;
  quoted_queue: QueueParams;
  bound_queue: QueueParams;
}

export interface PortfolioTeam {
  rows: TeamRow[];
  average_submissions: string | null;
  average_quote_rate: string | null;
  average_bind_rate: string | null;
  synthetic: number;
}

export interface TeamMonth {
  month: string;
  total: number;
  queue: QueueParams;
  by_tier: PortfolioCount[];
}

export interface ProducerRow {
  /** null: a broker's submissions that name no office (the Offices view). */
  id: string | null;
  name: string;
  broker: PortfolioBroker;
  submissions: number;
  quoted: number;
  bound: number;
  quote_rate: string | null;
  bind_rate: string | null;
  bound_of_submissions: string | null;
  queue: QueueParams;
  quoted_queue: QueueParams;
  bound_queue: QueueParams;
  hit_ratio: HitRatio | null;
  hit_ratio_words: string | null;
  indications: Indications | null;
}

export interface ProducerPage {
  items: ProducerRow[];
  total: number;
  page: number;
  page_size: number;
  synthetic: number;
}

export interface ProducerQuery {
  q?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface PortfolioFilterOptions {
  /** The organisation's today: the periods are counted from it. */
  today: string;
  underwriters: UserSummary[];
  brokers: PortfolioBroker[];
  offices: { id: string; name: string; broker_id: string }[];
  producers: { id: string; name: string; broker_id: string }[];
  lines: Line[];
  industry_types: IndustryType[];
  segments: string[];
  states: string[];
  stages: Stage[];
}

export interface SeriesPoint {
  key: string;
  label: string;
  start: string;
  end: string;
  submissions: PortfolioCount;
  triaged: PortfolioCount;
  preferred: PortfolioCount;
  quoted: PortfolioCount;
  bound: PortfolioCount;
  quote_rate: Ratio;
  bind_rate: Ratio;
  share_preferred: Ratio;
  indications: Indications;
}

export interface PortfolioOverTime {
  by: "month" | "quarter";
  points: SeriesPoint[];
  without_effective_date: number;
  synthetic: number;
}

/** A sum that may be "at least", the Exposure topic's own (`AmountOut`). */
export type Amount = AmountSum;

export interface MeasureOption {
  line: Line;
  measure: string;
  unit: string;
  label: string;
  kind: MeasureKind;
  risks: number;
}

export interface BookPart {
  key: string;
  label: string;
  amount: Amount;
  risks: number;
  share: string | null;
  cut: string;
}

export interface BookChart {
  dim: string;
  title: string;
  parts: BookPart[];
  folded: number;
  /** By county only: every part, none folded, for the map. */
  every_part: BookPart[] | null;
  /** Exposure rows naming no state of their own, placed in this cut by the insured's address. */
  placed_by_insured: number;
}

export interface SizeBand {
  key: string;
  low: string | null;
  high: string | null;
  risks: PortfolioCount;
  amount: Amount;
}

export interface SizeBands {
  suggested: boolean;
  cuts: string[];
  bands: SizeBand[];
  unknown: SizeBand;
}

export interface RenewalChange {
  submission_id: string;
  reference: string;
  earlier_reference: string | null;
  now: Amount;
  earlier: Amount;
  change: string | null;
}

export interface MeasureBook {
  line: Line;
  measure: string;
  unit: string;
  label: string;
  kind: MeasureKind;
  total: Amount;
  risks: PortfolioCount;
  charts: BookChart[];
  renewals: RenewalChange[];
  bands: SizeBands | null;
}

export interface PortfolioExposureBook {
  risks: number;
  holding: number;
  synthetic: number;
  options: MeasureOption[];
  lines: { line: Line; requesting: number; nothing_held: PortfolioCount }[];
  measure: MeasureBook | null;
}

export interface ExposureChoice {
  measure_line?: string;
  measure?: string;
  unit?: string;
  bands?: string;
}

export interface PremiumRow {
  key: string;
  label: string;
  lines: PortfolioCount;
  reported: number;
  lacking: PortfolioCount;
  premium: string | null;
  share_of_premium: string | null;
  share_of_exposure: string | null;
}

export interface PortfolioPremium {
  of: "bound" | "quoted";
  by: "line" | "state" | "industry_type";
  line: Line | null;
  measure: string | null;
  outcomes: number;
  reported: number;
  lacking: number;
  premium: string | null;
  rows: PremiumRow[];
  per_unit: {
    line: Line;
    measure: string;
    premium: string | null;
    amount: string | null;
    per_unit: string | null;
    rests_on: PortfolioCount;
    left_out: number;
  } | null;
  synthetic: number;
  /** The exposure rows behind the share of exposure, and those the insured's address placed (by state). */
  exposure_rows: number;
  exposure_placed_by_insured: number;
}

export interface PremiumChoice {
  of?: string;
  by?: string;
  premium_line?: string;
  measure?: string;
  unit?: string;
}

export type PortfolioTargetInput = Omit<PortfolioTarget, "id">;

export const portfolioApi = {
  portfolioFilters: () => request<PortfolioFilterOptions>("/portfolio/filters"),
  portfolioOverview: (f: PortfolioQuery) =>
    request<PortfolioOverview>(`/portfolio/overview${queryString(f)}`),
  portfolioExposures: (f: PortfolioQuery, measure: ExposureMeasure) =>
    request<PortfolioExposures>(`/portfolio/exposures${queryString({ ...f, measure })}`),
  portfolioMix: (f: PortfolioQuery, year: number) =>
    request<PortfolioMix>(`/portfolio/mix${queryString({ ...f, year })}`),
  portfolioTeam: (f: PortfolioQuery) => request<PortfolioTeam>(`/portfolio/team${queryString(f)}`),
  portfolioTeamMonths: (f: PortfolioQuery) =>
    request<TeamMonth[]>(`/portfolio/team/months${queryString(f)}`),
  portfolioBrokers: (f: PortfolioQuery, q: ProducerQuery) =>
    request<ProducerPage>(`/portfolio/brokers${queryString({ ...f, ...q })}`),
  portfolioOffices: (f: PortfolioQuery, q: ProducerQuery) =>
    request<ProducerPage>(`/portfolio/offices${queryString({ ...f, ...q })}`),
  portfolioOverTime: (f: PortfolioQuery, by: "month" | "quarter") =>
    request<PortfolioOverTime>(`/portfolio/over-time${queryString({ ...f, by })}`),
  portfolioExposureBook: (f: PortfolioQuery, choice: ExposureChoice) =>
    request<PortfolioExposureBook>(`/portfolio/exposure${queryString({ ...f, ...choice })}`),
  portfolioPremium: (f: PortfolioQuery, choice: PremiumChoice) =>
    request<PortfolioPremium>(`/portfolio/premium${queryString({ ...f, ...choice })}`),
  portfolioProducers: (f: PortfolioQuery, q: ProducerQuery) =>
    request<ProducerPage>(`/portfolio/producers${queryString({ ...f, ...q })}`),
  portfolioTargets: (year?: number) =>
    request<PortfolioTarget[]>(`/portfolio/targets${queryString({ year })}`),
  setPortfolioTarget: (target: PortfolioTargetInput) =>
    request<PortfolioTarget>("/portfolio/targets", {
      method: "PUT",
      body: JSON.stringify(target),
    }),
  removePortfolioTarget: (id: string) =>
    request<void>(`/portfolio/targets/${id}`, { method: "DELETE" }),
};
