/** Words, sums and query factories shared by property's topics. */

import type { QueryClient } from "@tanstack/react-query";

import { Unknown } from "@/components/ui/states";
import {
  api,
  type GradeLevel,
  type Measure,
  type Sprinklered,
  type ValueSum,
} from "@/lib/api";
import { formatMoney } from "@/lib/format";

// -- small pieces ----------------------------------------------------------------------------

export const MEASURES: { value: Measure; label: string }[] = [
  { value: "total", label: "Total insured value" },
  { value: "building", label: "Building" },
  { value: "contents", label: "Contents" },
  { value: "business_income", label: "Business income" },
];
export const PART_LABEL = { building: "building", contents: "contents", business_income: "business income" };
export const GRADE_LEVELS: GradeLevel[] = ["very_low", "low", "moderate", "high", "very_high"];
export const GRADE_WORD: Record<GradeLevel, string> = {
  very_low: "Very low",
  low: "Low",
  moderate: "Moderate",
  high: "High",
  very_high: "Very high",
};
export const SUBJECT_WORD: Record<string, string> = {
  flood: "Flood",
  hail: "Hail",
  lightning: "Lightning",
  tornado: "Tornado",
  storm_surge: "Storm surge",
  earthquake: "Earthquake",
  wildfire: "Wildfire",
  burglary: "Burglary",
  theft: "Theft",
  vandalism: "Vandalism",
  robbery: "Robbery",
  assault: "Assault",
};
export const SPRINKLERED_WORD: Record<Sprinklered, string> = {
  yes: "Yes",
  no: "No",
  partly: "Partly",
  unknown: "Unknown",
};
/** A sum over buildings: the value, or "unknown" with what was given as "at least". */
export function Sum({ sum, compact = false }: { sum: ValueSum; compact?: boolean }) {
  if (sum.value !== null) return <span className="tabular-nums">{formatMoney(sum.value)}</span>;
  if (sum.given === 0) return <Unknown />;
  return (
    <span className="tabular-nums">
      <Unknown>{compact ? "≥ " : "at least "}</Unknown>
      {formatMoney(sum.at_least)}
    </span>
  );
}

export function sumText(sum: ValueSum): string {
  if (sum.value !== null) return formatMoney(sum.value);
  return sum.given > 0 ? `at least ${formatMoney(sum.at_least)}` : "unknown";
}

const compact = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});

/** A sum in few characters, for the tip of a bar: "$18.3M", "≥ $6.1M", "unknown". */
export function shortSum(sum: ValueSum): string {
  if (sum.value !== null) return compact.format(Number(sum.value));
  return sum.given > 0 ? `≥ ${compact.format(Number(sum.at_least))}` : "value unknown";
}

export const valuesQuery = (id: string) => ({
  queryKey: ["property", id, "values"],
  queryFn: () => api.insuredValues(id),
});
export const constructionQuery = (id: string) => ({
  queryKey: ["property", id, "construction"],
  queryFn: () => api.construction(id),
});
export const gradesQuery = (id: string) => ({
  queryKey: ["property", id, "grades"],
  queryFn: () => api.grades(id),
});

/**
 * After an address is entered or corrected, the API fetches the grades again in the
 * background (when they were fetched before, in review), runs the rules again, and may
 * clear the premises' map position. Look for that fetch for a short while; when it lands,
 * show the new grades, score, reasons, summary and file. If none is seen in that time
 * (the grades were never fetched, or the fetch landed before the first look), the score,
 * summary and file are fetched again once anyway. Nothing is guessed.
 */
export async function followRegrade(queryClient: QueryClient, id: string, tries = 8, pause = 1500): Promise<void> {
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["property", id] });
    void queryClient.invalidateQueries({ queryKey: ["exposure", id] });
    void queryClient.invalidateQueries({ queryKey: ["triage", id] });
    void queryClient.invalidateQueries({ queryKey: ["summary", id] });
    void queryClient.invalidateQueries({ queryKey: ["submission", id] });
    void queryClient.invalidateQueries({ queryKey: ["activity", id] });
  };
  const cached = queryClient.getQueryData<{ fetched_at: string | null }>(["property", id, "grades"]);
  const before = cached ? cached.fetched_at : ((await api.grades(id).catch(() => null))?.fetched_at ?? null);
  if (before === null) {
    // Never fetched: no grade is fetched by itself, but the rules ran again.
    await new Promise((resolve) => setTimeout(resolve, pause));
    refresh();
    return;
  }
  for (let i = 0; i < tries; i++) {
    await new Promise((resolve) => setTimeout(resolve, pause));
    const now = await api.grades(id).catch(() => null);
    if (now && now.fetched_at !== before) {
      queryClient.setQueryData(["property", id, "grades"], now);
      refresh();
      return;
    }
  }
  refresh();
}
