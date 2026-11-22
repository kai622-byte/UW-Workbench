/** The Hazard and crime grades topic. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MeterBar } from "@/components/ui/chart";
import { Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { api, type GradeCard, type GradeRule, type Grades } from "@/lib/api";
import { formatDateTime, label, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import { numeric, type PanelProps } from "../shared";
import { GRADE_LEVELS, GRADE_WORD, SUBJECT_WORD, gradesQuery, shortSum, sumText } from "./common";

// -- hazard and crime grades -------------------------------------------------------------------

function GradeCardView({ card, grades }: { card: GradeCard; grades: Grades }) {
  const where = grades.by_premises.filter((p) => card.at_highest_premises.includes(p.number));
  const valueAt = (grade: GradeCard["highest"]) => card.by_grade.find((v) => v.grade === grade) ?? null;
  const highest = card.highest ? valueAt(card.highest) : null;
  return (
    <Card>
      <CardHeader className="flex flex-row items-baseline justify-between gap-2">
        <CardTitle>{SUBJECT_WORD[card.subject] ?? label(card.subject)}</CardTitle>
        <span className="type-metric">{card.highest ? GRADE_WORD[card.highest] : <Unknown>not graded</Unknown>}</span>
      </CardHeader>
      <CardContent className="space-y-2">
        <ul className="space-y-1" aria-label={`${SUBJECT_WORD[card.subject]}: premises by grade`}>
          {GRADE_LEVELS.map((g) => (
            <li key={g} className="grid grid-cols-[5.5rem_1fr_1.5rem_4.5rem] items-center gap-2 text-xs">
              <span className={card.spread[g] ? "text-muted-foreground" : "text-faint"}>{GRADE_WORD[g]}</span>
              <MeterBar value={card.spread[g]} max={grades.premises} />
              <span className={cn(numeric, card.spread[g] ? "text-foreground" : "text-faint")}>{card.spread[g]}</span>
              <span className={cn(numeric, "text-muted-foreground")}>{valueAt(g) ? shortSum(valueAt(g)!.value) : ""}</span>
            </li>
          ))}
          {card.not_graded > 0 && (
            <li className="grid grid-cols-[5.5rem_1fr_1.5rem_4.5rem] items-center gap-2 text-xs">
              <span className="text-faint">Not graded</span>
              <MeterBar value={card.not_graded} max={grades.premises} slot={null} />
              <span className={cn(numeric, "text-faint")}>{card.not_graded}</span>
              <span className={cn(numeric, "text-faint")}>{valueAt(null) ? shortSum(valueAt(null)!.value) : ""}</span>
            </li>
          )}
        </ul>
        {card.highest && highest && (
          <p className="text-xs text-muted-foreground">
            {GRADE_WORD[card.highest]} at {plural(highest.premises, "premises", "premises")}, insured value {sumText(highest.value)}
            {grades.premises > 1 ? `: ${where.map((p) => `${p.number}. ${p.address}`).join("; ")}` : ""}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

const RESULT_WORD: Record<GradeRule["result"], string> = {
  fired: "Fired",
  did_not_fire: "Did not fire",
  could_not_evaluate: "Could not be evaluated",
  not_applicable: "Not applicable",
};

/** The rules that test a premises' grade: what each said, on which premises, at which grade. */
function GradeRules({ rules: every }: { rules: GradeRule[] }) {
  // What a person acts on: the rules that fired, and those that could not read a grade.
  const rules = every.filter((r) => r.result === "fired" || r.result === "could_not_evaluate");
  const quiet = every.length - rules.length;
  const grade = (g: string | null) => (g ? GRADE_WORD[g as keyof typeof GRADE_WORD].toLowerCase() : "not graded");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Rules on these grades</CardTitle>
      </CardHeader>
      <CardContent>
        {rules.length === 0 && <p className="text-muted-foreground">No rule on a grade fired here.</p>}
        <ul className="space-y-3" aria-label="Rules on these grades">
          {rules.map((r) => (
            <li key={r.rule_id} className="space-y-0.5">
              <p className="flex flex-wrap items-baseline gap-2">
                <span className="type-subheading">{r.name}</span>
                <span className="text-xs text-muted-foreground">
                  {r.rule_set}
                  {r.version_number !== null ? ` v${r.version_number}` : ""}
                </span>
                {r.result === "could_not_evaluate" ? (
                  <Marked kind="waiting">{RESULT_WORD[r.result]}</Marked>
                ) : (
                  <span className={r.result === "fired" ? "text-foreground" : "text-muted-foreground"}>{RESULT_WORD[r.result]}</span>
                )}
              </p>
              <p className="text-xs text-muted-foreground">{r.words}</p>
              {r.premises.length > 0 && (
                <p className="text-xs">
                  {r.result === "fired" ? "On " : "No grade for "}
                  {r.premises
                    .map(
                      (p) =>
                        `premises ${p.number} (${p.address})${r.result === "fired" ? `: ${r.subjects.map((sub) => `${(SUBJECT_WORD[sub] ?? label(sub)).toLowerCase()} ${grade(p.grades[sub] ?? null)}`).join(", ")}` : ""}`,
                    )
                    .join("; ")}
                </p>
              )}
            </li>
          ))}
        </ul>
        {quiet > 0 && (
          <p className="mt-2 text-xs text-faint">
            {plural(quiet, "other rule")} on a grade did not fire or did not apply to this submission.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

export function GradesPanel({ submission: s, can }: PanelProps) {
  const queryClient = useQueryClient();
  const found = useQuery(gradesQuery(s.id));
  const fetch = useMutation({
    mutationFn: () => api.requestGrades(s.id),
    onSuccess: (next) => {
      queryClient.setQueryData(["property", s.id, "grades"], next);
      void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
      // Fetching runs the rules again: the score, the reasons and the summary may move.
      void queryClient.invalidateQueries({ queryKey: ["triage", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["summary", s.id] });
    },
  });
  if (found.isError) return <Failed what="the hazard and crime grades" error={found.error} />;
  if (!found.data) return <Loading what="the hazard and crime grades" />;
  const g = found.data;
  const hazards = g.cards.filter((c) => c.kind === "hazard");
  const crimes = g.cards.filter((c) => c.kind === "crime");
  const moved = g.by_premises.filter((p) => p.address_changed);
  const ungraded = g.by_premises.filter((p) => Object.keys(p.grades).length === 0 && !p.address_changed);
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
          <div className="space-y-1">
            <CardTitle>Hazard and crime grades</CardTitle>
            <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              {g.synthetic && <Tag>Synthetic</Tag>}
              {g.fetched_at ? (
                <span>
                  Fetched {formatDateTime(g.fetched_at)}
                  {g.requested_by ? ` by ${g.requested_by}` : ""} from {g.source_name}
                  {g.fetches > 1 ? ` · fetched ${g.fetches} times` : ""}
                </span>
              ) : (
                <span>Not fetched yet</span>
              )}
            </p>
          </div>
          {can("request_location_grades") && (
            <span className="inline-flex items-center gap-2">
              {fetch.isPending && <Working>Fetching</Working>}
              <Button variant="outline" size="sm" onClick={() => fetch.mutate()} disabled={fetch.isPending}>
                {g.fetched_at ? "Refresh" : "Fetch grades"}
              </Button>
            </span>
          )}
        </CardHeader>
        <CardContent className="space-y-2">
          {fetch.error && (
            <Notice kind="failed" role="alert">
              {fetch.error.message}
            </Notice>
          )}
          {g.synthetic && (
            <p className="text-xs text-faint">
              Synthetic: a stand-in for an outside source, grading each premises from its place in the
              invented world. A rule can test a premises' grade; with no grade fetched, the rule could not be
              evaluated. Fetching the grades again runs the rules again.
            </p>
          )}
          {!g.fetched_at ? (
            <p className="text-muted-foreground">
              No grades have been fetched for these premises.
              {!can("request_location_grades") && " They can be fetched while the submission is in review."}
            </p>
          ) : (
            <p className="text-muted-foreground">
              Each card gives the highest grade and how the {plural(g.premises, "premises", "premises")} spread
              across the grades, with the insured value at each (≥: at least, a value was not given).
            </p>
          )}
          {g.fetched_at && ungraded.length > 0 && (
            <ul className="space-y-1">
              {ungraded.map((p) => (
                <li key={p.location_id}>
                  <Marked kind="waiting" className="text-muted-foreground">
                    Premises {p.number} ({p.address}) has no grade
                    {p.not_graded_reason
                      ? `: ${p.not_graded_reason}. Correct the address on the review screen, then refresh`
                      : ": it was added after the grades were fetched. Refresh to grade it"}
                  </Marked>
                </li>
              ))}
            </ul>
          )}
          {moved.length > 0 && (
            <Marked kind="waiting" className="text-muted-foreground">
              {moved.map((p) => `Premises ${p.number}`).join(", ")}: the address changed after the grades were
              fetched. Refresh to grade it again.
            </Marked>
          )}
        </CardContent>
      </Card>
      {g.rules.length > 0 && <GradeRules rules={g.rules} />}
      {g.fetched_at && (
        <>
          <section aria-label="Hazards" className="space-y-2">
            <h3 className="type-subheading">Hazards</h3>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] items-start gap-4">
              {hazards.map((c) => (
                <GradeCardView key={c.subject} card={c} grades={g} />
              ))}
            </div>
          </section>
          <section aria-label="Crime" className="space-y-2">
            <h3 className="type-subheading">Crime</h3>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] items-start gap-4">
              {crimes.map((c) => (
                <GradeCardView key={c.subject} card={c} grades={g} />
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
GradesPanel.queries = (id: string) => [gradesQuery(id)];
