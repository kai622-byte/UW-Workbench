/**
 * The portfolio (`m2g-portfolio`): five views behind one filter bar, and the CUO's
 * targets. Every count comes with `queue`, the work-queue filters beyond the bar's that
 * open exactly the submissions it counted.
 */

import { queryString, request } from "./client";
import type { Funnel, HitRatio, IndustryType, MixRow, PortfolioTarget } from "./contract";
import type { UserSummary } from "./account";
import type { Line, Stage } from "./submission";

/** The filter bar, as the API reads it. Each is also a work-queue filter. */
export interface PortfolioQuery {
  effective_from?: string;
  effective_to?: string;
  underwriter_id?: string;
  unassigned?: boolean;
  broker_id?: string;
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
  value: string;
  lacking: number;
  queue: QueueParams;
  lacking_queue: QueueParams;
}

export interface PortfolioExposures {
  measure: ExposureMeasure;
  label: string;
  money: boolean;
  submissions: number;
  value: string;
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
}

export interface PortfolioMix {
  year: number;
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
  id: string;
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
  underwriters: UserSummary[];
  brokers: PortfolioBroker[];
  producers: { id: string; name: string; broker_id: string }[];
  lines: Line[];
  industry_types: IndustryType[];
  segments: string[];
  states: string[];
  stages: Stage[];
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
