/**
 * Clearance in the submission file: the Clearance topic (each flag beside the submission
 * it clashes with, resolved with a reason), the Renewal topic (earlier values beside the
 * new ones), the renewal card on the overview, and the card of the insured's other
 * submissions, which Named insureds shows too.
 * Every decision is the API's: the page shows the choices it offers and nothing more.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { StageBadge } from "@/components/StageBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Marked, Notice, rowTint, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Failed } from "@/components/ui/states";
import {
  api,
  type ClearanceChoice,
  type ClearanceItem,
  type RenewalComparison,
  type SubmissionBrief,
  type SubmissionDetail,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate, formatDateTime, formatNumber, formatValue, label, plural } from "@/lib/format";
import { onHold } from "@/lib/next-step";
import { cn } from "@/lib/utils";

import { ClearanceStatus, Deciding, LettersCard, SanctionsCard } from "./clearance-depth";
import { offered, type OverviewCard, type PanelProps, type Topic } from "./shared";

// -- pieces shared with the clearance queue -------------------------------------------

/** A submission in one line: reference, insured, broker, lines, effective date, stage. */
export function Brief({ submission: b, link = true }: { submission: SubmissionBrief; link?: boolean }) {
  return (
    <div className="min-w-0 space-y-0.5">
      <p>
        {link ? (
          <Link to={`/submissions/${b.id}?topic=clearance`} className="link">
            {b.insured_name}
          </Link>
        ) : (
          b.insured_name
        )}
      </p>
      <p className="text-xs text-muted-foreground">
        {b.reference} · {b.broker_name} · {b.lines.map(label).join(", ")}
      </p>
      <p className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        Effective {b.effective_date ? formatDate(b.effective_date) : "unknown"}
        <StageBadge stage={b.stage} label={b.stage_label} />
      </p>
    </div>
  );
}

/** What a choice does to the two submissions, in words. */
function consequence(choice: ClearanceChoice, item: ClearanceItem): string | null {
  if (choice.ends === "this") return `ends ${item.submission.reference} as blocked`;
  if (choice.ends === "other" && item.other) return `ends ${item.other.reference} as blocked`;
  return null;
}

/**
 * The choices for one open flag, with the reason they all need. Answers with the
 * submission as it now stands.
 */
export function ResolveForm({
  item,
  next,
  onResolved,
}: {
  item: ClearanceItem;
  next?: boolean;
  onResolved: (updated: SubmissionDetail) => void;
}) {
  const [reason, setReason] = useState("");
  const resolve = useMutation({
    mutationFn: (choice: ClearanceChoice) =>
      api.resolveClearance(item.submission.id, item.finding.id, choice.resolution, reason.trim(), item.submission.version),
    onSuccess: onResolved,
  });
  const ready = reason.trim().length > 0;

  return (
    <Deciding what="flag" name={`Resolve: ${item.why}`} next={next} decide={resolve}>
      <label className="block text-xs">
        <span className="mb-1 block text-faint">Reason (required)</span>
        <Input
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Why, for the log"
          maxLength={4000}
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        {item.choices.map((choice) => (
          <Button
            key={choice.resolution}
            type="button"
            variant="outline"
            size="sm"
            disabled={!ready || !choice.allowed || resolve.isPending}
            onClick={() => resolve.mutate(choice)}
            title={choice.waits_for ?? consequence(choice, item) ?? undefined}
          >
            {choice.label}
          </Button>
        ))}
        {resolve.isPending && <Working>Saving</Working>}
      </div>
      {item.choices
        .filter((c) => !c.allowed && c.waits_for)
        .map((c) => (
          <Notice key={c.resolution} kind="waiting" plain className="text-xs">
            {c.label}: {c.waits_for}
          </Notice>
        ))}
      {item.choices.some((c) => c.ends) && (
        <p className="text-xs text-faint">
          {item.choices
            .filter((c) => c.ends)
            .map((c) => `${c.label}: ${consequence(c, item)}`)
            .join(". ")}
          .
        </p>
      )}
      {resolve.isError && <Notice kind="failed" role="alert">{resolve.error.message}</Notice>}
    </Deciding>
  );
}

/** Clear a submission that lacks the minimum, with the reason it needs. */
export function ClearWithoutMinimumForm({
  submissionId,
  version,
  onCleared,
}: {
  submissionId: string;
  version: number;
  onCleared: (updated: SubmissionDetail) => void;
}) {
  const [reason, setReason] = useState("");
  const clear = useMutation({
    mutationFn: () => api.clearWithoutMinimum(submissionId, reason.trim(), version),
    onSuccess: onCleared,
  });
  return (
    <div role="group" aria-label="Clear without the minimum" className="space-y-2">
      <label className="block text-xs">
        <span className="mb-1 block text-faint">Reason (required)</span>
        <Input
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Why clear it without the minimum"
          maxLength={4000}
        />
      </label>
      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!reason.trim() || clear.isPending}
          onClick={() => clear.mutate()}
        >
          Clear without the minimum
        </Button>
        {clear.isPending && <Working>Saving</Working>}
      </div>
      {clear.isError && <Notice kind="failed" role="alert">{clear.error.message}</Notice>}
    </div>
  );
}

/** How a resolved flag was resolved, by whom and why; about a file the reader may not open only when. */
function Resolution({ item }: { item: ClearanceItem }) {
  const f = item.finding;
  return (
    <Marked kind="done" className="text-muted-foreground">
      {item.resolution_label ? `${item.resolution_label} · ${f.resolved_by?.name ?? "the system"}` : "Decided"}
      {f.resolved_at ? `, ${formatDateTime(f.resolved_at)}` : ""}
      {f.reason ? `: ${f.reason}` : ""}
    </Marked>
  );
}

// -- the Clearance topic ---------------------------------------------------------------

export function clearanceQuery(id: string) {
  return { queryKey: ["clearance", id], queryFn: () => api.clearance(id) };
}

/** After a clearance action: the submission, its clearance, renewal and the queues. */
function useRefresh(id: string, onChanged: PanelProps["onChanged"]) {
  const queryClient = useQueryClient();
  return (updated?: SubmissionDetail) => {
    onChanged(updated);
    void queryClient.invalidateQueries({ queryKey: ["clearance"] });
    void queryClient.invalidateQueries({ queryKey: ["renewal", id] });
    void queryClient.invalidateQueries({ queryKey: ["submission"] });
  };
}

const ENDED = new Set(["bound", "blocked", "declined", "lost", "withdrawn"]);

/** Why an open flag cannot be resolved by the person looking, in words. */
export function notResolvableWords({ submission: { stage }, elsewhere }: ClearanceItem): string {
  if (ENDED.has(stage)) return "This submission has ended: the flag can no longer be resolved here.";
  if (stage === "ready_for_rating")
    return "This submission has been handed off: the flag can no longer be resolved here.";
  return elsewhere ?? "Awaiting a clearance decision.";
}

function Flag({ item, canResolve, next, onResolved, clearedAt }: {
  item: ClearanceItem;
  canResolve: boolean;
  next?: boolean;
  onResolved: (updated: SubmissionDetail) => void;
  clearedAt?: string | null;
}) {
  const open = item.finding.status === "open";
  // Found after clearance only when it was raised after the submission was cleared.
  const foundLate =
    open && clearedAt != null && new Date(item.raised_at).getTime() > new Date(clearedAt).getTime();
  return (
    // An open flag is itself the exception: it carries the refer tint.
    <li className={cn("space-y-3 border-t border-subtle pt-3 first:border-t-0 first:pt-0", open && cn(rowTint("waiting"), "rounded-md p-3 first:pt-3"))}>
      {open ? <Marked kind="waiting">{item.why}</Marked> : <p className="text-muted-foreground">{item.why}</p>}
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,280px),1fr))] gap-4">
        <div>
          <p className="mb-1 text-xs text-faint">This submission</p>
          <Brief submission={item.submission} link={false} />
        </div>
        <div>
          <p className="mb-1 text-xs text-faint">Clashes with</p>
          {item.other ? (
            <Brief submission={item.other} />
          ) : item.other_insured ? (
            <p>{item.other_insured.legal_name}</p>
          ) : (
            <p className="text-faint">unknown</p>
          )}
          {item.other_insured && (
            <p className="mt-1 text-xs text-muted-foreground">
              Tax ID {item.other_insured.tax_id ?? "unknown"} · {item.other_insured.address ?? "address unknown"}
            </p>
          )}
        </div>
      </div>
      {foundLate && (
        <p className="text-xs text-muted-foreground">
          Found after the submission was cleared: the clearance decision may no longer hold.
        </p>
      )}
      {open ? (
        item.finding.kind === "too_early" ? (
          <p className="text-xs text-faint">Cleared by the daily run on that day, if nothing else is open.</p>
        ) : canResolve ? (
          <ResolveForm item={item} next={next} onResolved={onResolved} />
        ) : (
          <p className="text-xs text-faint">{notResolvableWords(item)}</p>
        )
      ) : (
        <Resolution item={item} />
      )}
    </li>
  );
}

function ClearanceTopic({ submission: s, can, onChanged }: PanelProps) {
  const { user } = useAuth();
  const clearance = useQuery(clearanceQuery(s.id));
  const refresh = useRefresh(s.id, onChanged);
  if (clearance.isPending) return <Working>Loading clearance…</Working>;
  const failure = clearance.isError && <Failed what="clearance" error={clearance.error} retry={clearance.refetch} />;
  if (!clearance.data) return failure;
  const c = clearance.data;
  const open = c.findings.filter((f) => f.finding.status === "open");
  const resolved = c.findings.filter((f) => f.finding.status !== "open");
  const held = onHold(s, user?.id);
  const next = held && !held.plain && s.hold!.count > 0 ? s.hold!.what : null;
  const first = next === "flag" && open.find((f) => f.can_resolve);
  // What the submission lacks to be cleared, as clearance last found it.
  const notQualifying = s.stage === "extracted" ? s.attention.find((a) => a.code === "not_qualifying") : undefined;
  return (
    <div className="space-y-4">
      {failure}
      <Card>
        <CardHeader>
          <CardTitle>Clearance</CardTitle>
          {c.cleared_at && (
            <span className="text-xs text-muted-foreground">
              Cleared {formatDateTime(c.cleared_at)} by {c.cleared_by}
            </span>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          <ClearanceStatus submission={s} clearance={c} can={can} onDone={refresh} />
          {notQualifying && (
            <div className="space-y-3 border-b pb-4">
              <Notice kind="waiting">{notQualifying.message}. It is cleared once these arrive.</Notice>
              {can("clear_without_minimum") && (
                <ClearWithoutMinimumForm submissionId={s.id} version={s.version} onCleared={refresh} />
              )}
            </div>
          )}
          {s.stage === "received" ? (
            <p className="text-muted-foreground">Clearance runs once the documents have been read.</p>
          ) : c.findings.length === 0 ? (
            <Marked kind="done">Nothing to flag: no other submission or insured matched.</Marked>
          ) : (
            <>
              {open.length > 0 && (
                <ul aria-label="Open flags" className="space-y-4">
                  {open.map((item) => (
                    <Flag
                      key={item.finding.id}
                      item={item}
                      canResolve={item.can_resolve}
                      next={item === first}
                      onResolved={refresh}
                      clearedAt={c.cleared_at}
                    />
                  ))}
                </ul>
              )}
              {resolved.length > 0 && (
                <div className={open.length ? "border-t pt-4" : undefined}>
                  <p className="mb-3 text-xs text-faint">Resolved</p>
                  <ul aria-label="Resolved flags" className="space-y-4">
                    {resolved.map((item) => (
                      <Flag key={item.finding.id} item={item} canResolve={false} onResolved={refresh} />
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>
      <SanctionsCard submission={s} clearance={c} can={can} next={next === "match"} onDone={refresh} />
      <LettersCard submission={s} clearance={c} can={can} onDone={refresh} />
      <EarlierCard earlier={c.earlier.map((e) => e.earlier)} />
    </div>
  );
}
ClearanceTopic.queries = (id: string) => [clearanceQuery(id)];

export function EarlierCard({ earlier }: { earlier: SubmissionBrief[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Other submissions of this insured</CardTitle>
        <span className="text-xs text-muted-foreground">the last three years</span>
      </CardHeader>
      <CardContent>
        {earlier.length === 0 ? (
          <p className="text-muted-foreground">None earlier.</p>
        ) : (
          <ul className="space-y-3">
            {earlier.map((b) => (
              <li key={b.id}>
                <Brief submission={b} />
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}


// -- the Renewal topic -----------------------------------------------------------------

function renewalQuery(id: string) {
  return { queryKey: ["renewal", id], queryFn: () => api.renewal(id) };
}

/** A compared value in words, by its type in the field schema; a missing one is "unknown". */
function shown(value: unknown, type: string | undefined, compact = false): string {
  if (value === null || value === undefined || value === "") return "unknown";
  if (type === "money" && compact) {
    const n = Number(value);
    if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
    if (n >= 1000) return `${Math.round(n / 1000)}k`;
  }
  // Years and small counts read as written; large counts with separators.
  if (type === "integer") return Number(value) >= 10000 ? formatNumber(value as number) : String(value);
  return formatValue(value as string | number | boolean | string[], type ?? "text");
}

function Comparison({ comparison, types }: { comparison: RenewalComparison; types: Record<string, string> }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" aria-label="Earlier values beside the new ones">
        <thead>
          <tr className="text-left">
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Value</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Last term</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">This submission</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label" />
          </tr>
        </thead>
        <tbody>
          {comparison.values.map((v) => (
            <tr key={v.field} className="border-b border-subtle align-top last:border-b-0">
              <td className="px-4 py-2.5 text-muted-foreground">{v.label}</td>
              <td className="px-4 py-2.5">
                <span className={v.earlier === null ? "text-faint" : undefined}>{shown(v.earlier, types[v.field])}</span>
                {v.earlier_source && <span className="block text-xs text-faint">{v.earlier_source}</span>}
              </td>
              <td className="px-4 py-2.5">
                <span className={v.now === null ? "text-faint" : undefined}>{shown(v.now, types[v.field])}</span>
                {v.now_source && <span className="block text-xs text-faint">{v.now_source}</span>}
              </td>
              <td className="px-4 py-2.5 whitespace-nowrap">
                {v.differs && <Marked kind="waiting">Changed</Marked>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RenewalMark({ submission: s, candidates, renewalOf, onDone }: {
  submission: SubmissionDetail;
  candidates: SubmissionBrief[];
  renewalOf: SubmissionBrief | null;
  onDone: (updated: SubmissionDetail) => void;
}) {
  const [earlier, setEarlier] = useState(renewalOf?.id ?? candidates[0]?.id ?? "");
  const [reason, setReason] = useState("");
  const change = useMutation({
    mutationFn: (mark: boolean) =>
      api.setRenewal(s.id, {
        is_renewal: mark,
        renewal_of_submission_id: mark ? earlier || null : null,
        reason: reason.trim() || undefined,
      }),
    onSuccess: (updated) => {
      setReason("");
      onDone(updated);
    },
  });
  return (
    <div className="space-y-2 border-t pt-4">
      <div className="flex flex-wrap items-end gap-2">
        {!s.is_renewal && candidates.length > 0 && (
          <label className="text-xs">
            <span className="mb-1 block text-faint">Renews</span>
            <NativeSelect value={earlier} onChange={(event) => setEarlier(event.target.value)}>
              {candidates.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.reference} · {c.stage_label} · effective {formatDate(c.effective_date)}
                </option>
              ))}
            </NativeSelect>
          </label>
        )}
        <label className="min-w-48 flex-1 text-xs">
          <span className="mb-1 block text-faint">Reason</span>
          <Input value={reason} onChange={(event) => setReason(event.target.value)} maxLength={4000} />
        </label>
        <Button
          variant="outline"
          size="sm"
          disabled={change.isPending}
          onClick={() => change.mutate(!s.is_renewal)}
        >
          {s.is_renewal ? "Not a renewal" : "Mark as a renewal"}
        </Button>
        {change.isPending && <Working>Saving</Working>}
      </div>
      {change.isError && <Notice kind="failed" role="alert">{change.error.message}</Notice>}
    </div>
  );
}

function RenewalTopic({ submission: s, can, onChanged }: PanelProps) {
  const renewal = useQuery(renewalQuery(s.id));
  const refresh = useRefresh(s.id, onChanged);
  if (renewal.isPending) return <Working>Loading the renewal…</Working>;
  if (renewal.isError) return <Notice kind="failed">{renewal.error.message}</Notice>;
  const r = renewal.data;
  const c = r.comparison;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Renewal</CardTitle>
        {r.renewal_of && (
          <span className="text-xs text-muted-foreground">
            renews{" "}
            <Link to={`/submissions/${r.renewal_of.id}`} className="link">
              {r.renewal_of.reference}
            </Link>
            , {r.renewal_of.stage_label.toLowerCase()}, {formatDate(r.renewal_of.effective_date)} to{" "}
            {formatDate(r.renewal_of.expiration_date)}
          </span>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {!r.is_renewal ? (
          <p className="text-muted-foreground">
            Not marked as a renewal.
            {r.candidates.length === 0 && " The workbench knows no earlier submission of this insured."}
          </p>
        ) : !c ? (
          <p className="text-muted-foreground">Marked as a renewal; no earlier submission is named to compare with.</p>
        ) : (
          <>
            <p>
              {plural(c.changed, "change")} since the last term
              <span className="text-faint">
                {" "}
                · {c.values.filter((v) => v.earlier === null || v.now === null).length} values unknown on one side,
                not counted
              </span>
            </p>
            <Comparison comparison={c} types={r.types} />
          </>
        )}
        {can("set_renewal") && (
          <RenewalMark
            submission={s}
            candidates={r.candidates}
            renewalOf={r.renewal_of}
            onDone={refresh}
          />
        )}
      </CardContent>
    </Card>
  );
}
RenewalTopic.queries = (id: string) => [renewalQuery(id)];

function RenewalCard({ submission: s }: PanelProps) {
  const renewal = useQuery(renewalQuery(s.id));
  const c = renewal.data?.comparison;
  const largest = c ? (renewal.data?.largest ?? []).map((f) => c.values.find((v) => v.field === f)!) : [];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Renewal</CardTitle>
        <Link to={`/submissions/${s.id}?topic=renewal`} className="link">
          Compare
        </Link>
      </CardHeader>
      <CardContent className="space-y-1">
        {renewal.isPending ? (
          <Working>Loading…</Working>
        ) : renewal.isError ? (
          <Notice kind="failed">{renewal.error.message}</Notice>
        ) : !c ? (
          <p className="text-muted-foreground">No earlier submission is named to compare with.</p>
        ) : (
          <>
            <p>
              {plural(c.changed, "change")} since the last term
            </p>
            <ul className="text-muted-foreground">
              {largest.map((v) => (
                <li key={v.field}>
                  {v.label} {shown(v.earlier, renewal.data?.types[v.field], true)} →{" "}
                  {shown(v.now, renewal.data?.types[v.field], true)}
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  );
}
RenewalCard.queries = (id: string) => [renewalQuery(id)];

// -- registered in the submission file (index.tsx) -------------------------------------

export const CLEARANCE_TOPICS: Topic[] = [
  {
    key: "clearance",
    label: "Clearance",
    content: ClearanceTopic,
    attention: (s) =>
      offered(s, "resolve_sanctions_match")
        ? "Possible sanctions match"
        : offered(s, "resolve_clearance")
          ? "Flag to resolve"
          : offered(s, "clear_without_minimum")
            ? "Not qualifying"
            : offered(s, "revoke_clearance")
              ? "Clearance escalated"
              : null,
  },
  {
    key: "renewal",
    label: "Renewal",
    content: RenewalTopic,
    hasData: (s) => s.is_renewal || offered(s, "set_renewal"),
  },
];

export const RENEWAL_CARD: OverviewCard = {
  key: "renewal",
  card: RenewalCard,
  shows: (s) => s.is_renewal,
};
