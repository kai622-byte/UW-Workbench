/**
 * Property's calls (`m2i-property`, `m5i-property`): insured values and their parts, how
 * the buildings spread, the premises schedule, the hazard and crime grades with the
 * insured value at each grade. Premises and buildings are added, removed and restored
 * through the shared rows (`./rows.ts`, depth contract DP12); the forms' shapes are here. Shapes only these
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
  /** Removed by a person and left out of every figure; a removed premises' buildings count here. */
  removed_premises: number;
  removed_buildings: number;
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

export type RoofBandKey = "under_5" | "5_to_9" | "10_to_14" | "15_to_19" | "20_or_more" | "unknown";

/** Buildings whose roof is of an age band at the effective date. */
export interface RoofBand {
  key: RoofBandKey;
  count: number;
  value: ValueSum;
  /** Fractions, as decimal strings; the share of value is null when a value is unknown. */
  share_of_buildings: string | null;
  share_of_value: string | null;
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
  roof_year: Range;
  /** In whole years at the effective date, worked out and never stored. */
  roof_age: Range;
  roof_bands: RoofBand[];
  effective_date: string | null;
  removed_buildings: number;
}

/** A removal mark (DP12) with who made it. */
export interface Removal {
  removed_at: string;
  removed_by: string | null;
  reason: string | null;
}

/** A building under a premises, with its roof's age and its removal mark. */
export interface PremisesBuilding extends Building {
  roof_age: number | null;
  removal: Removal | null;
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
  /** Removed ones included, marked. */
  buildings: PremisesBuilding[];
  latitude: number | null;
  longitude: number | null;
  /** Set when a person removed the premises: its figures are its own and count in no total. */
  removal: Removal | null;
}

export interface PremisesList {
  /** Those that count first, in the order asked; then the removed ones, by number. */
  rows: PremisesRow[];
  /** Premises that count (not removed), before the filters. */
  total: number;
  /** Premises removed, before the filters. */
  removed: number;
  /** Premises the filters let through, removed ones included, before paging. */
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

/** The premises at one grade of one subject, and their insured value; null: not graded. */
export interface GradeValue {
  grade: GradeLevel | null;
  premises: number;
  buildings: number;
  value: ValueSum;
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
  /** The insured value at each grade, highest first, then the premises not graded. */
  by_grade: GradeValue[];
  /** Public sources: the premises whose very low is the Index saying the hazard does not occur there. */
  does_not_apply_premises: number[];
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
  /** Public sources only: the address the geocoder matched, and the census tract graded. */
  matched_address: string | null;
  tract: string | null;
  /** On a census tract boundary: every tract at the point; each hazard's higher rating is read. */
  tracts_here: string[];
  /** Public sources only: each hazard the Index gave no grade for, with its words. */
  unknown: Record<string, string>;
  /** Public sources only: the hazards the Index says do not occur there (very low). */
  does_not_apply: string[];
  /** Public sources only: flood zone, elevation and seismic design values, worded by code. */
  findings: HazardFinding[];
  /** Public sources only: the findings services that did not answer. */
  findings_failed: string[];
}

/** A flood zone, elevation or seismic finding of a premises (depth contract 16, H10). */
export interface HazardFinding {
  id: string;
  kind: "flood_zone" | "elevation" | "seismic_design";
  summary: string;
  source: string | null;
  hidden: boolean;
  /** Hidden by a person, with their reason. */
  hidden_reason: string | null;
  hidden_by: string | null;
}

/** The last try at the public sources, when it failed after the answer shown. */
export interface FailedTry {
  at: string;
  services: string[];
  premises: number[];
}

/** A premises a rule on a grade fired on, or could not read; null: not graded. */
export interface GradedPremises {
  location_id: string;
  number: number;
  address: string;
  grades: Record<string, GradeLevel | null>;
}

/** A rule that tests a premises' grade, and what it said on the current run. */
export interface GradeRule {
  rule_id: string;
  rule_set: string;
  /** The version the result was evaluated under. */
  version_number: number | null;
  name: string;
  /** The rule in plain words, worked out by code from the rule. */
  words: string;
  result: "fired" | "did_not_fire" | "could_not_evaluate" | "not_applicable";
  subjects: string[];
  /** Fired: where it fired. Could not be evaluated: the premises with no grade it needed. */
  premises: GradedPremises[];
}

export interface Grades {
  has_property: boolean;
  /** Property or general liability: a rule on a premises may be about either. */
  gradable: boolean;
  source_name: string;
  synthetic: boolean;
  premises: number;
  fetched_at: string | null;
  status: "returned" | "no_match" | "failed" | null;
  requested_by: string | null;
  fetches: number;
  /** From the public sources (FEMA and the USGS), not the stand-in. */
  public: boolean;
  /** Why the stand-in answered with the public sources on: no address was found. */
  note: string | null;
  /** A request to the public sources is being answered. */
  working: boolean;
  /** The last try failed; the grades shown are the answer before it. */
  last_failed: FailedTry | null;
  cards: GradeCard[];
  high_perils: HighPeril[];
  by_premises: PremisesGrades[];
  rules: GradeRule[];
}

/** A new premises' address: every part needed. */
export interface PremisesIn {
  street: string;
  city: string;
  state: string;
  postal_code: string;
}

/** A new building's values; one left out is unknown, never zero. */
export interface BuildingIn {
  occupancy?: string;
  construction_type?: string;
  year_built?: number;
  stories?: number;
  square_feet?: number;
  protection_class?: number;
  sprinklered?: boolean;
  building_value?: string;
  contents_value?: string;
  business_income_value?: string;
  roof_year?: number;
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
