/** The Findings topic (what the rules found, notes, what is missing, documents not received) and waiting on the broker, with its overview card. */

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked, NoticeList, rowTint, RuleMark, ruleMarkKind } from "@/components/ui/marks";
import { Failed, Loading } from "@/components/ui/states";
import { type FiredRule } from "@/lib/api";
import { cn } from "@/lib/utils";

import { WebFindingsCard } from "../agent";
import type { PanelProps } from "../shared";
import { loadFindings } from "./pieces";
import { WaitingControl } from "./waiting";

// -- findings --------------------------------------------------------------------------------

function RuleItem({ rule }: { rule: FiredRule }) {
  return (
    <li className={cn("space-y-0.5 border-t border-subtle px-3 py-2 first:border-t-0", rowTint(ruleMarkKind(rule)))}>
      <p className="flex flex-wrap items-baseline gap-x-2">
        <RuleMark rule={rule} />
        <span>{rule.name}</span>
        {rule.lines.length > 0 && <span className="text-xs text-faint">{rule.lines.join(", ")}</span>}
      </p>
      {rule.message && rule.message !== rule.word && <p className="text-muted-foreground">{rule.message}</p>}
      {(rule.wording || rule.passage) && (
        <details className="type-meta">
          <summary className="link w-fit cursor-pointer">Rule and source</summary>
          {rule.wording && <p>{rule.wording}</p>}
          {rule.passage && <p>{rule.passage.locator && rule.passage.locator !== rule.passage.text
            ? `${rule.passage.locator} · “${rule.passage.text}”`
            : rule.passage.locator ?? rule.passage.text}</p>}
        </details>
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
            <p className="text-muted-foreground">No triage result recorded.</p>
          ) : f.rules.length === 0 ? (
            <p className="text-muted-foreground">No appetite rule matched.</p>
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
              <p className="text-xs text-faint">Needs review · Notes from the appetite guide</p>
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
              The guide has the information it needs. No gaps in loss history.
            </Marked>
          ) : (
            <NoticeList items={f.missing.map((m) => ({ kind: "waiting" as const, text: m.label }))} />
          )}
          {f.proposed_total > 0 && (
            <p className="text-xs text-muted-foreground">
              {f.proposed_total} unconfirmed value{f.proposed_total === 1 ? "" : "s"} ·{" "}
              <Link to={`/submissions/${s.id}/review`} className="link">
                View values and sources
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
              All expected documents received.
            </Marked>
          ) : (
            <NoticeList items={f.documents.map((d) => ({ kind: "waiting" as const, text: d.label }))} />
          )}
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
