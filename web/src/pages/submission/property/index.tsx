/**
 * Property exposures in the submission file: one topic whose parts are Premises, Insured
 * values, Construction and protection, and Hazard and crime grades, chosen by tabs; and the
 * overview's Insured values card. Every figure comes from the API; a value not given is
 * "unknown" and counted, never shown as zero.
 */

import { topicOfParts, type OverviewCard, type PanelProps, type Topic } from "../shared";
import { ConstructionPanel } from "./construction";
import { GradesPanel } from "./grades";
import { PremisesPanel } from "./premises";
import { InsuredValuesCard, InsuredValuesPanel } from "./values";

// -- registration ----------------------------------------------------------------------------

const hasProperty = (s: PanelProps["submission"]) => s.lines.includes("property");
// A rule on a premises may be about property or general liability (depth contract 4.4).
const gradable = (s: PanelProps["submission"]) => hasProperty(s) || s.lines.includes("general_liability");

/** Property exposures, added in `index.tsx` with one line. Each part keeps the key it had as a topic. */
export const PROPERTY_EXPOSURES_TOPIC: Topic = topicOfParts("property_exposures", "Property exposures", [
  {
    key: "premises",
    label: "Premises",
    content: PremisesPanel,
    // With property or general liability requested, a person can add the first premises here.
    hasData: (s) => s.locations.length > 0 || gradable(s),
  },
  { key: "insured_values", label: "Insured values", content: InsuredValuesPanel, hasData: hasProperty },
  { key: "construction", label: "Construction and protection", content: ConstructionPanel, hasData: hasProperty },
  {
    key: "grades",
    label: "Hazard and crime grades",
    content: GradesPanel,
    hasData: (s) => gradable(s) && s.locations.length > 0,
  },
]);

/** The overview's Insured values card. */
export const PROPERTY_CARD: OverviewCard = {
  key: "insured_values",
  card: InsuredValuesCard,
  shows: hasProperty,
};
