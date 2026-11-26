/** The Findings topic (what the rules found, notes, what is missing, documents not received) and waiting on the broker, with its overview card. */

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, NoticeList, rowTint, TierMark, type FilledTier } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { type FiredRule } from "@/lib/api";
import { TIER_MARK } from "@/lib/status";
import { cn } from "@/lib/utils";

import { WebFindingsCard } from "../agent";
import type { PanelProps } from "../shared";
import { loadFindings } from "./pieces";
import { WaitingControl } from "./waiting";

// -- findings --------------------------------------------------------------------------------

const FILLED: string[] = ["preferred", "considered", "undesirable", "na"];

function RuleItem({ rule }: { rule: FiredRule }) {
  const declineSuggested = rule.word === "Decline suggested";
  // The appetite guide's tiers are drawn in their own colours, not as signals; a decline
  // suggested for the whole submission, and a kept score's Adverse or Caution, are the
  // exception, so their row is tinted.
  const kind = declineSuggested ? "held" : (TIER_MARK[rule.tier] ?? null);
  return (
    <li className={cn("space-y-0.5 border-t border-subtle px-3 py-2 first:border-t-0", rowTint(kind))}>
      <p className="flex flex-wrap items-baseline gap-x-2">
        {!declineSuggested && FILLED.includes(rule.tier) ? (
          <TierMark tier={rule.tier as FilledTier} />
        ) : (
          <Marked kind={kind}>{rule.word}</Marked>
        )}
        <span>{rule.name}</span>
        {rule.lines.length > 0 && <span className="text-xs text-faint">{rule.lines.join(", ")}</span>}
      </p>
      {rule.message && <p className="text-muted-foreground">{rule.message}</p>}
      {rule.wording && <p className="text-xs text-faint">{rule.wording}</p>}
      {rule.passage && (
        <p className="text-xs text-faint">
          {/* A rules file names a cell and has no text of its own: the text is the cell's
              name, so it is said once. */}
          {rule.passage.locator && rule.passage.locator !== rule.passage.text
            ? `${rule.passage.locator}: “${rule.passage.text}”`
            : `Passage ${rule.passage.locator ?? `“${rule.passage.text}”`}`}
        </p>
      )}
    </li>
  );
}

export function FindingsPanel(props: PanelProps) {
  const s = props.submission;
  const findings = useQuery({ queryKey: ["findings", s.id], queryFn: () => loadFindings(s.id) });
  if (findings.isError) {
    return <Failed what="the findings" error={findings.error} />;
  }
  if (!findings.data) {
    return <Loading what="the findings" />;
  }
  const f = findings.data;
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Waiting on</CardTitle>
        </CardHeader>
        <CardContent>
          <WaitingControl {...props} />
        </CardContent>
      </Card>
      {/* The other cards packed into balanced columns: no holes under a short one. */}
      <div className="columns-[420px_3] gap-4 [&>*]:mb-4 [&>*]:break-inside-avoid">
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
          <CardTitle>What the appetite rules found</CardTitle>
          {f.appetite_version !== null && (
            <span className="text-xs text-faint">Appetite guide version {f.appetite_version}</span>
          )}
        </CardHeader>
        <CardContent>
          {!f.triaged ? (
            <p className="text-muted-foreground">Not triaged yet: no rule has been run.</p>
          ) : f.rules.length === 0 ? (
            <p className="text-muted-foreground">No appetite rule fired.</p>
          ) : (
            <ul>
              {f.rules.map((rule) => (
                <RuleItem key={rule.rule_id} rule={rule} />
              ))}
            </ul>
          )}
          {f.unevaluated.length > 0 && (
            <div className="mt-3 space-y-1">
              <p className="text-xs text-faint">Could not be evaluated</p>
              <NoticeList
                items={f.unevaluated.map((u) => ({
                  kind: "waiting" as const,
                  text: (
                    <>
                      {u.name} <span className="text-muted-foreground">({u.word})</span>: missing{" "}
                      {u.missing_labels.join(", ").toLowerCase()}
                    </>
                  ),
                }))}
              />
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Notes and class commentary</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {f.notes.length === 0 && f.comments.length === 0 && (
            <p className="text-muted-foreground">No notes or class commentary for this submission.</p>
          )}
          {f.notes.length > 0 && (
            <div className="space-y-1">
              <p className="text-xs text-faint">The appetite guide's notes: these need a person</p>
              <NoticeList
                items={f.notes.map((n) => ({
                  kind: "waiting" as const,
                  text: (
                    <>
                      {n.text}
                      {n.passage?.locator && <span className="text-xs text-faint"> · {n.passage.locator}</span>}
                    </>
                  ),
                }))}
              />
            </div>
          )}
          {f.comments.length > 0 && (
            <div>
              <p className="text-xs text-faint">Class commentary and notes on lines, for reading</p>
              <ul>
                {f.comments.map((rule) => (
                  <RuleItem key={rule.rule_id} rule={rule} />
                ))}
              </ul>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>What is missing</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {f.missing.length === 0 ? (
            <Marked kind="done" className="text-muted-foreground">
              Nothing the rules or the loss history need is missing.
            </Marked>
          ) : (
            <NoticeList items={f.missing.map((m) => ({ kind: "waiting" as const, text: m.label }))} />
          )}
          {f.proposed_total > 0 && (
            <p className="text-xs text-muted-foreground">
              {f.proposed_total} value{f.proposed_total === 1 ? " is" : "s are"} proposed and not yet
              confirmed.{" "}
              <Link to={`/submissions/${s.id}/review`} className="link">
                Review them
              </Link>
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Documents not received</CardTitle>
        </CardHeader>
        <CardContent>
          {f.documents.length === 0 ? (
            <Marked kind="done" className="text-muted-foreground">
              Every document a submission normally carries for its lines has arrived.
            </Marked>
          ) : (
            <NoticeList items={f.documents.map((d) => ({ kind: "waiting" as const, text: d.label }))} />
          )}
          <p className="mt-2 text-xs text-faint">
            Expected: an application, loss runs for each line, and for property a statement of
            values.
          </p>
        </CardContent>
      </Card>
      <WebFindingsCard {...props} />
      </div>
    </div>
  );
}
FindingsPanel.queries = (id: string) => [
  { queryKey: ["findings", id], queryFn: () => loadFindings(id) },
];

// -- the overview card while waiting ---------------------------------------------------------

export function WaitingCard(props: PanelProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Waiting on</CardTitle>
      </CardHeader>
      <CardContent>
        <WaitingControl {...props} />
      </CardContent>
    </Card>
  );
}
