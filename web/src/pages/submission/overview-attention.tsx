import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Marked } from "@/components/ui/marks";
import { Failed } from "@/components/ui/states";
import type { Findings } from "@/lib/api";
import { plural } from "@/lib/format";
import { isValue } from "@/lib/next-step";
import { useTopicLink } from "@/lib/url-state";

import { loadFindings } from "./risk/pieces";
import type { PanelProps } from "./shared";

function Items({ items }: { items: string[] }) {
  return (
    <>
      <p className="text-body">{items[0]}</p>
      {items.length > 1 && (
        <details>
          <summary className="link w-fit cursor-pointer">Show {items.length - 1} more</summary>
          <ul className="list-disc space-y-1 pl-5 text-body">
            {items.slice(1).map((text, i) => <li key={i}>{text}</li>)}
          </ul>
        </details>
      )}
    </>
  );
}

export function reviewItems(f: Findings, omit?: Findings["missing"][number] | null) {
  const checks = [
    ...f.missing.filter((m) => m !== omit && isValue(m)).map((m) => m.label),
    ...f.unevaluated.map((r) => `${r.name} needs ${r.missing_labels.join(", ")}`),
    ...f.notes.map((n) => n.text),
  ];
  const missing = [...f.missing.filter((m) => !isValue(m)), ...f.documents];
  return { checks, missing };
}

/** Findings count checks as well as gaps. The separate broker draft tracks requests,
 * including ones already made, and can also ask for a breakdown by line. */
export function OverviewAttention({ submission: s, can }: PanelProps) {
  const drafts = useTopicLink("drafts");
  const findings = useQuery({ queryKey: ["findings", s.id], queryFn: () => loadFindings(s.id) });
  if (!["cleared", "triaged"].includes(s.stage)) return null;
  if (findings.isError) return <Failed what="findings" error={findings.error} retry={findings.refetch} />;
  const f = findings.data;
  if (!f?.needs_attention) return null;
  const { checks, missing } = reviewItems(f);
  return (
    <Card aria-label="Review items">
      <CardHeader>
        <CardTitle>
          <Marked kind="waiting">{plural(f.needs_attention, "item")} to review</Marked>
        </CardTitle>
      </CardHeader>
      <CardContent className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,320px),1fr))] gap-4">
        {checks.length > 0 && (
          <div className="space-y-1">
            <h3 className="type-subheading">Check in the file ({checks.length})</h3>
            <Items items={checks} />
          </div>
        )}
        {missing.length > 0 && (
          <div className="space-y-1">
            <h3 className="type-subheading">Missing information ({missing.length})</h3>
            <Items items={missing.map((m) => m.label)} />
            {can("copy_draft") && (
              <Link className="link" {...drafts()}>Review broker requests</Link>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
