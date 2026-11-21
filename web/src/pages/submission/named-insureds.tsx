/**
 * The Named insureds topic (`m5d-risk`; docs/screens.md section 12): every organisation the
 * submission asks to cover, under the first named insured, each with how it is related,
 * its operations and where that was read. With no list supplied it says "not supplied",
 * and the missing-document check asks for it. A person adds or removes one here; a
 * correction is the value review.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { SectionCard } from "@/components/ui/card";
import { Notice } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { api, type NamedInsuredNode, type SubmissionDetail } from "@/lib/api";
import { plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AddButton, AddRowForm, RemovedNote, RowActions, struck, useRowsChanged } from "./risk/rows";
import { offered, type PanelProps, type Topic } from "./shared";

export const namedInsuredsQuery = (id: string) => ({
  queryKey: ["named-insureds", id],
  queryFn: () => api.namedInsureds(id),
});

const RELATIONS = [
  ["subsidiary", "Subsidiary"],
  ["affiliate", "Affiliate"],
  ["parent", "Parent"],
  ["joint_venture", "Joint venture"],
  ["trading_name", "Trading name"],
  ["other", "Other"],
].map(([value, label]) => ({ value: value!, label: label! }));

function Node({ node, s, can, changed }: {
  node: NamedInsuredNode;
  s: SubmissionDetail;
  can: (action: string) => boolean;
  changed: () => void;
}) {
  const first = node.relation === "first_named";
  return (
    <li
      className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-b border-subtle py-2 last:border-b-0"
      style={{ paddingLeft: `${node.depth * 1.5}rem` }}
    >
      <span className={cn("min-w-56 flex-1", struck(node))}>
        {node.depth > 0 && <span aria-hidden className="mr-1 text-faint">└</span>}
        <span className={first ? "type-subheading" : "text-foreground"}>{node.name}</span>
        <RemovedNote row={node} />
      </span>
      <span className={cn("w-40 text-body", struck(node))}>
        {node.relation_words}
        {node.relation_note ? <span className="block text-xs text-faint">{node.relation_note}</span> : null}
      </span>
      <span className={cn("min-w-48 flex-1 text-body", struck(node))}>
        {node.operations ?? (first ? null : <Unknown>operations unknown</Unknown>)}
        {node.state ? `${node.operations ? ", " : ""}${node.state}` : ""}
      </span>
      <span className="min-w-40 text-xs text-muted-foreground">
        {node.source.label}
        {node.proposed.length > 0 && !node.removed_at && (
          <span className="block text-faint">{node.proposed.length} unconfirmed</span>
        )}
      </span>
      {!first && (
        <RowActions
          submissionId={s.id}
          kind="named_insureds"
          row={node}
          what={node.name}
          canRemove={can("remove_row")}
          canRestore={can("restore_row")}
          onChanged={changed}
        />
      )}
    </li>
  );
}

export function NamedInsuredsTopic({ submission: s, can, onChanged }: PanelProps) {
  const query = useQuery(namedInsuredsQuery(s.id));
  const changed = useRowsChanged(s.id, () => onChanged());
  const [adding, setAdding] = useState(false);
  if (query.isPending) return <Loading what="the named insureds" />;
  if (query.isError) return <Failed what="the named insureds" error={query.error} />;
  const view = query.data;
  const others = view.count - (view.first_named ? 1 : 0);
  return (
    <SectionCard
      title="Named insureds"
      meta={
        view.supplied
          ? `${plural(others, "organisation")} under ${view.first_named ?? "the first named insured"}`
          : "not supplied"
      }
    >
      {!view.supplied && (
        <Notice kind="waiting">
          No list of named insureds was supplied: only the insured itself is held. The list is asked for with the
          missing documents.
        </Notice>
      )}
      {view.nodes.length > 0 ? (
        <ul aria-label="Named insureds">
          {view.nodes.map((node) => (
            <Node key={node.id} node={node} s={s} can={can} changed={changed} />
          ))}
        </ul>
      ) : (
        <p className="text-muted-foreground">No named insured is held.</p>
      )}
      {can("add_row") && !adding && <AddButton onClick={() => setAdding(true)}>Add an organisation</AddButton>}
      {adding && (
        <AddRowForm
          submissionId={s.id}
          kind="named_insureds"
          title="Add an organisation to cover"
          note="Its relation to the insured is never guessed: say how it is related."
          fields={[
            { name: "name", label: "Name", required: true },
            { name: "relation", label: "Relation", type: "choice", choices: RELATIONS, required: true },
            { name: "operations", label: "Operations" },
            { name: "state", label: "State", hint: "two letters" },
            { name: "tax_id", label: "Federal tax ID" },
          ]}
          onDone={() => {
            setAdding(false);
            changed();
          }}
          onCancel={() => setAdding(false)}
        />
      )}
    </SectionCard>
  );
}
NamedInsuredsTopic.queries = (id: string) => [namedInsuredsQuery(id)];

export function hasNamedInsureds(s: SubmissionDetail): boolean {
  return s.named_insureds.length > 0 || offered(s, "add_row");
}


export const NAMED_INSUREDS_TOPIC: Topic = {
  key: "named_insureds",
  label: "Named insureds",
  content: NamedInsuredsTopic,
  hasData: hasNamedInsureds,
};
