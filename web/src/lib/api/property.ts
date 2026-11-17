/**
 * Property's calls (`m2i-property`): insured values and their parts, how the buildings
 * spread, the premises schedule, and the hazard and crime grades. Shapes only these
 * routes return live here; the shared ones (`Building`, `LocationGrade`) are in
 * `./submission.ts` and `./contract.ts`.
 */

import { post, queryString, request } from "./client";
import type { LocationGrade } from "./contract";
import type { Building } from "./submission";

export type Measure = "total" | "building" | "contents" | "business_income";
export type Sprinklered = "yes" | "no" | "partly" | "unknown";
export type GradeLevel = LocationGrade["grade"];

/**
 * A sum over buildings. `value` is known only when every building's value is known;
 * otherwise it is null, `at_least` is what was given and `unknown` counts the rest.
 */
export interface ValueSum {
  value: string | null;
  at_least: string;
  unknown: number;
  /** Buildings that gave anything towards it: "at least $0" when some gave zero. */
  given: number;
}

export interface PremisesValue {
  location_id: string;
  number: number;
  address: string;
  buildings: number;
  value: ValueSum;
}

export interface MeasureValues {
  sum: ValueSum;
  /** Over the buildings whose value is known; `left_out` says how many were not. */
  average: string | null;
  averaged: number;
  left_out: number;
  by_premises: PremisesValue[];
}

export interface UnknownValue {
  location_id: string;
  location_number: number;
  building_number: number;
  address: string;
  missing: ("building" | "contents" | "business_income")[];
}

export interface InsuredValues {
  has_property: boolean;
  premises: number;
  buildings: number;
  measures: Record<Measure, MeasureValues>;
  unknown: UnknownValue[];
}

export interface Bucket {
  /** "unknown" for buildings where the value was not given. */
  key: string;
  count: number;
  value: ValueSum;
}

export interface Range {
  low: number | null;
  high: number | null;
  unknown: number;
}

export interface Construction {
  has_property: boolean;
  buildings: number;
  construction: Bucket[];
  decade_built: Bucket[];
  occupancy: Bucket[];
  protection_class: Bucket[];
  sprinklered: Bucket[];
  year_built: Range;
  protection: Range;
  average_area: string | null;
  area_averaged: number;
  area_left_out: number;
}

export interface PremisesRow {
  location_id: string;
  number: number;
  street: string;
  city: string;
  state: string;
  postal_code: string;
  address: string;
  total: ValueSum;
  building_value: ValueSum;
  contents_value: ValueSum;
  business_income_value: ValueSum;
  square_feet: ValueSum;
  year_built: Range;
  /** Low to high (the tallest is `high`), with how many are unknown. */
  stories: Range;
  construction: string[];
  sprinklered: Sprinklered;
  buildings: Building[];
}

export interface PremisesList {
  rows: PremisesRow[];
  total: number;
  matched: number;
  /** Left out by the value range because their total is unknown. */
  unknown_value_left_out: number;
  states: string[];
  cities: string[];
}

export type PremisesSort =
  | "number" | "address" | "city" | "state" | "total" | "building_value" | "contents_value"
  | "business_income_value" | "square_feet" | "year_built" | "stories"; // prettier-ignore

export interface PremisesQuery {
  state?: string;
  city?: string;
  sprinklered?: Sprinklered | "";
  value_min?: string;
  value_max?: string;
  sort?: PremisesSort;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface GradeCard {
  kind: LocationGrade["kind"];
  subject: string;
  highest: GradeLevel | null;
  at_highest: number;
  spread: Record<GradeLevel, number>;
  not_graded: number;
  /** The premises at the highest grade, by number. */
  at_highest_premises: number[];
}

/** A peril graded high or very high somewhere, as the API works it out. */
export interface HighPeril {
  subject: string;
  highest: GradeLevel;
  premises: number;
}

export interface PremisesGrades {
  location_id: string;
  number: number;
  address: string;
  grades: Record<string, GradeLevel>;
  /** The address changed after the grades were fetched. */
  address_changed: boolean;
  /** Why the source gave no grade for it ("address incomplete"), if it said. */
  not_graded_reason: string | null;
}

export interface Grades {
  has_property: boolean;
  source_name: string;
  synthetic: boolean;
  premises: number;
  fetched_at: string | null;
  status: "returned" | "no_match" | "failed" | null;
  requested_by: string | null;
  fetches: number;
  cards: GradeCard[];
  high_perils: HighPeril[];
  by_premises: PremisesGrades[];
}

const base = (id: string) => `/submissions/${id}/property`;

export const propertyApi = {
  insuredValues: (id: string) => request<InsuredValues>(`${base(id)}/values`),
  construction: (id: string) => request<Construction>(`${base(id)}/construction`),
  premises: (id: string, query: PremisesQuery = {}) =>
    request<PremisesList>(`${base(id)}/premises${queryString(query)}`),
  grades: (id: string) => request<Grades>(`${base(id)}/grades`),
  requestGrades: (id: string) => post<Grades>(`${base(id)}/grades`),
};
