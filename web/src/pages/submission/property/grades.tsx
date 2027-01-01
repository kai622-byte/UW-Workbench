/** Hazard and crime grades, a part of Property exposures. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MeterBar } from "@/components/ui/chart";
import { Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import {
  api,
  type GradeCard,
  type GradeRule,
  type Grades,
  type HazardFinding,
  type PremisesGrades,
} from "@/lib/api";
import { formatDateTime, label, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ReasonForm } from "../risk/pieces";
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
        <span className="type-metric">
          {card.highest ? GRADE_WORD[card.highest] : <Unknown>{grades.public ? "unknown" : "not graded"}</Unknown>}
        </span>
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
              <span className="text-faint">{grades.public ? "Unknown" : "Not graded"}</span>
              <MeterBar value={card.not_graded} max={grades.premises} slot={null} />
              <span className={cn(numeric, "text-faint")}>{card.not_graded}</span>
              <span className={cn(numeric, "text-faint")}>{valueAt(null) ? shortSum(valueAt(null)!.value) : ""}</span>
            </li>
          )}
        </ul>
        {card.does_not_apply_premises.length > 0 && (
          <p className="text-xs text-muted-foreground">
            Very low: does not apply here, at{" "}
            {card.does_not_apply_premises.length === grades.premises
              ? "every premises"
              : `premises ${card.does_not_apply_premises.join(", ")}`}{" "}
            (the Index says the hazard does not occur there)
          </p>
        )}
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

const SOURCES = "Public sources: FEMA National Risk Index, by census tract";

/** Each premises as the public sources found it: the matched address, the hazards the
 * Index gave no grade, and the flood zone, elevation and seismic values beside them. */
function PublicPremises({ grades, submissionId, canHide }: { grades: Grades; submissionId: string; canHide: boolean }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Premises as the public sources found them</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-3" aria-label="Premises as the public sources found them">
          {grades.by_premises.map((p) => (
            <PublicPremisesRow key={p.location_id} premises={p} submissionId={submissionId} canHide={canHide} />
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

function PublicPremisesRow({
  premises: p,
  submissionId,
  canHide,
}: {
  premises: PremisesGrades;
  submissionId: string;
  canHide: boolean;
}) {
  const unknown = Object.entries(p.unknown);
  return (
    <li className="space-y-1">
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className="type-subheading">Premises {p.number}</span>
        {p.matched_address ? (
          <span className="text-muted-foreground">matched to {p.matched_address}</span>
        ) : (
          <span className="text-muted-foreground">
            not graded: {p.not_graded_reason ?? "not asked about (added after the grades were fetched)"}
          </span>
        )}
      </p>
      <p className="text-xs text-faint">As entered: {p.address}</p>
      {p.tracts_here.length > 1 && (
        <p className="text-xs text-muted-foreground">
          On a census tract boundary (tracts {p.tracts_here.join(" and ")}): each hazard's higher rating is read
        </p>
      )}
      {p.matched_address && p.not_graded_reason && (
        <p className="text-xs text-muted-foreground">Not graded: {p.not_graded_reason}</p>
      )}
      {p.matched_address && unknown.length > 0 && (
        <p className="text-xs text-muted-foreground">
          {unknown.map(([subject, words]) => `${SUBJECT_WORD[subject] ?? label(subject)} unknown (${words})`).join(" · ")}
        </p>
      )}
      {p.findings.length > 0 && (
        <ul className="space-y-1 text-xs" aria-label={`Premises ${p.number}: findings`}>
          {p.findings.map((f) => (
            <HazardFindingRow key={f.id} finding={f} submissionId={submissionId} canHide={canHide} />
          ))}
        </ul>
      )}
      {p.findings_failed.length > 0 && (
        <Notice kind="failed">
          No answer from {p.findings_failed.join(" or ")}:{" "}
          {p.findings_failed.length === 1 ? "that finding is" : "those findings are"} left out.
        </Notice>
      )}
    </li>
  );
}

/** One flood zone, elevation or seismic finding. A person may hide it, with a reason, so the
 * playbook reading leaves it out; it stays stored and can be shown again. */
function HazardFindingRow({
  finding: f,
  submissionId,
  canHide,
}: {
  finding: HazardFinding;
  submissionId: string;
  canHide: boolean;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const hide = useMutation({
    mutationFn: (reason: string) => api.hideFinding(submissionId, f.id, !f.hidden, reason),
    onSuccess: () => {
      setOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["property", submissionId, "grades"] });
      void queryClient.invalidateQueries({ queryKey: ["submission", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["activity", submissionId] });
    },
  });
  return (
    <li className={cn("space-y-1", f.hidden && "text-muted-foreground")}>
      <div className="flex flex-wrap items-baseline gap-x-2">
        {f.hidden && <Tag>Hidden</Tag>}
        <span>{f.summary}</span>
        {f.source && <span className="text-faint">· {f.source}</span>}
        {canHide && !open && (
          <Button variant="ghost" size="sm" className="h-auto px-1 text-xs" onClick={() => setOpen(true)}>
            {f.hidden ? "Show again" : "Hide"}
          </Button>
        )}
      </div>
      {f.hidden && (
        <p>
          Hidden{f.hidden_by ? ` by ${f.hidden_by}` : ""}: {f.hidden_reason}
        </p>
      )}
      {hide.error && <Notice kind="failed" role="alert">{hide.error.message}</Notice>}
      {open && (
        <ReasonForm
          label={f.hidden ? "Why show it again" : "Why hide this finding"}
          confirm={f.hidden ? "Show" : "Hide"}
          pending={hide.isPending}
          onSubmit={(reason) => hide.mutate(reason)}
          onCancel={() => setOpen(false)}
        />
      )}
    </li>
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
  // While the public sources are being asked, look again every two seconds.
  const found = useQuery({ ...gradesQuery(s.id), refetchInterval: (q) => (q.state.data?.working ? 2000 : false) });
  // When an answer lands, the rules ran again: the score, the reasons and the summary may move.
  const wasWorking = useRef(false);
  const working = found.data?.working ?? false;
  useEffect(() => {
    if (wasWorking.current && !working) {
      // The answer moved the file's version and may have moved its actions.
      void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["property", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["activity", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["triage", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["summary", s.id] });
      void queryClient.invalidateQueries({ queryKey: ["submissions"] });
    }
    wasWorking.current = working;
  }, [working, queryClient, s.id]);
  const fetch = useMutation({
    mutationFn: () => api.requestGrades(s.id),
    onSuccess: (next) => {
      queryClient.setQueryData(["property", s.id, "grades"], next);
      // A fetch, or a request logged for the public sources, moves the file's version.
      void queryClient.invalidateQueries({ queryKey: ["submission", s.id] });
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
                  {g.public ? `${SOURCES} · fetched` : "Fetched"} {formatDateTime(g.fetched_at)}
                  {g.requested_by ? ` by ${g.requested_by}` : ""}
                  {g.public ? "" : ` from ${g.source_name}`}
                  {g.fetches > 1 ? ` · fetched ${g.fetches} times` : ""}
                </span>
              ) : (
                <span>Not fetched yet</span>
              )}
            </p>
          </div>
          {can("request_location_grades") && (
            <span className="inline-flex items-center gap-2">
              {(fetch.isPending || g.working) && (
                <Working>{g.working ? "Asking the public sources" : "Fetching"}</Working>
              )}
              <Button variant="outline" size="sm" onClick={() => fetch.mutate()} disabled={fetch.isPending || g.working}>
                {g.fetched_at ? "Refresh" : "Fetch grades"}
              </Button>
            </span>
          )}
          {!can("request_location_grades") && g.working && <Working>Asking the public sources</Working>}
        </CardHeader>
        <CardContent className="space-y-2">
          {fetch.error && (
            <Notice kind="failed" role="alert">
              {fetch.error.message}
            </Notice>
          )}
          {g.last_failed && (
            <Notice kind="failed" role="alert">
              The last try at the public sources, {formatDateTime(g.last_failed.at)}, failed: no answer from{" "}
              {g.last_failed.services.join(" or ")}
              {g.last_failed.premises.length > 0 ? ` for premises ${g.last_failed.premises.join(", ")}` : ""}.{" "}
              {g.fetched_at ? "The grades below are the last answer that returned." : "No grade has been fetched."}
            </Notice>
          )}
          {g.note && <p className="text-xs text-muted-foreground">{g.note}.</p>}
          {g.public && (
            <p className="measure text-xs text-faint">
              A grade from FEMA's National Risk Index describes the census tract a premises lies in, not the
              building: the Index's expected annual loss rating for the hazard. A hazard the Index gives no rating
              for is unknown, and a rule that needs it could not be evaluated. The flood zone, elevation and seismic
              values come from FEMA's flood maps and the US Geological Survey; no rule reads them.
            </p>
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
          {g.fetched_at && !g.public && ungraded.length > 0 && (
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
            {g.public ? (
              <p>
                {crimes
                  .map((c, i) => {
                    const word = SUBJECT_WORD[c.subject] ?? label(c.subject);
                    return i === 0 ? word : word.toLowerCase();
                  })
                  .join(", ")}
                :{" "}
                <Unknown className="text-muted-foreground">unknown (no public source)</Unknown>
                <span className="text-xs text-muted-foreground">
                  {" "}
                  · {plural(g.premises, "premises", "premises")}, each counted unknown
                </span>
              </p>
            ) : (
              <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] items-start gap-4">
                {crimes.map((c) => (
                  <GradeCardView key={c.subject} card={c} grades={g} />
                ))}
              </div>
            )}
          </section>
        </>
      )}
      {g.public && <PublicPremises grades={g} submissionId={s.id} canHide={can("hide_finding")} />}
    </div>
  );
}
GradesPanel.queries = (id: string) => [gradesQuery(id)];
