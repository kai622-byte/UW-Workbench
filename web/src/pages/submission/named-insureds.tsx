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
import { AiMark, Notice } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { api, type SubmissionDetail } from "@/lib/api";
import { plural } from "@/lib/format";

import { AddButton, AddRowForm, RowsTable, useRowsChanged } from "./risk/rows";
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
        <RowsTable
          label="Named insureds"
          kind="named_insureds"
          submissionId={s.id}
          // The first named insured is the insured: it is never removed, so it takes no box.
          rows={view.nodes}
          canRemove={can("remove_row")}
          canRestore={can("restore_row")}
          onChanged={changed}
          pickable={(n) => n.relation !== "first_named"}
          columns={[
            { header: "Organisation",
              cell: (n) => (
                <span className="inline-flex items-baseline gap-1" style={{ paddingLeft: `${n.depth * 1.25}rem` }}>
                  {n.depth > 0 && <span aria-hidden className="text-faint">└</span>}
                  <span className={n.relation === "first_named" ? "type-subheading" : "text-foreground"}>{n.name}</span>
                  {n.proposed.length > 0 && !n.removed_at && <AiMark />}
                </span>
              ) },
            { header: "Relation",
              cell: (n) => (
                <>
                  {n.relation_words}
                  {n.relation_note ? <span className="block text-xs text-faint">{n.relation_note}</span> : null}
                </>
              ) },
            { header: "Operations", cell: (n) => n.operations ?? (n.relation === "first_named" ? "-" : <Unknown />) },
            { header: "State", cell: (n) => n.state ?? <Unknown /> },
          ]} // prettier-ignore
        />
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
