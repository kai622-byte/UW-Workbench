/**
 * The Named insureds topic (docs/screens.md section 12): the first named insured, which is
 * the insured; every other organisation the submission asks to cover, under it, each with
 * how it is related, its operations and where that was read; and the insured's other
 * submissions. With no list supplied it says "not supplied", and the missing-document check
 * asks for it. A person adds or removes an organisation here; a correction is the value
 * review.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { SectionCard } from "@/components/ui/card";
import { AiMark, Notice } from "@/components/ui/marks";
import { Failed, Loading, Unknown } from "@/components/ui/states";
import { api, type NamedInsuredNode } from "@/lib/api";
import { plural } from "@/lib/format";

import { clearanceQuery, EarlierCard } from "./clearance";
import { FirstNamedInsuredCard } from "./file";
import { AddButton, AddRowForm, RowsTable, useRowsChanged } from "./risk/rows";
import { Field, type PanelProps, type Topic } from "./shared";

const namedInsuredsQuery = (id: string) => ({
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

function OtherNamedInsuredsCard({ submission: s, can, onChanged }: PanelProps) {
  const query = useQuery(namedInsuredsQuery(s.id));
  const changed = useRowsChanged(s.id, () => onChanged());
  const [adding, setAdding] = useState(false);
  if (query.isPending) return <Loading what="the named insureds" />;
  if (query.isError) return <Failed what="the named insureds" error={query.error} />;
  const view = query.data;
  // The first named insured has its own card: those under it start at the left.
  const rows = view.nodes.filter((n) => n.id !== view.first_named_id);
  const others = rows.filter((n) => !n.removed_at).length;
  const step = view.first_named_id ? 1 : 0;
  return (
    <SectionCard
      title="Other named insureds"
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
      {rows.length > 0 ? (
        <RowsTable
          label="Other named insureds"
          kind="named_insureds"
          submissionId={s.id}
          rows={rows}
          canRemove={can("remove_row")}
          canRestore={can("restore_row")}
          onChanged={changed}
          // The API removes no row marked first named, and restores one only while no
          // first named insured is held.
          pickable={(n) => n.relation !== "first_named" || (!!n.removed_at && !view.first_named_id)}
          columns={[
            { header: "Organisation",
              cell: (n) => {
                const depth = Math.max(0, n.depth - step);
                return (
                  <span className="inline-flex items-baseline gap-1" style={{ paddingLeft: `${depth * 1.25}rem` }}>
                    {depth > 0 && <span aria-hidden className="text-faint">└</span>}
                    <span className="text-foreground">{n.name}</span>
                    {n.proposed.length > 0 && !n.removed_at && <AiMark />}
                  </span>
                );
              } },
            { header: "Relation",
              cell: (n) => (
                <>
                  {n.relation_words}
                  {n.relation_note ? <span className="block text-xs text-faint">{n.relation_note}</span> : null}
                </>
              ) },
            { header: "Operations", cell: (n) => n.operations ?? <Unknown /> },
            { header: "State", cell: (n) => n.state ?? <Unknown /> },
          ]} // prettier-ignore
        />
      ) : (
        <p className="text-muted-foreground">No other named insured is held.</p>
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

/** How the list of named insureds names the first named insured, beside the insured's own fields. */
function NamedOnTheList({ node }: { node: NamedInsuredNode }) {
  const meta = [node.source.label, node.operations, node.state].filter(Boolean).join(" · ");
  return (
    <Field name="Named on the list as">
      <span className="inline-flex items-baseline gap-1">
        {node.name}
        {node.proposed.length > 0 && !node.removed_at && <AiMark />}
      </span>
      <span className="block type-meta">{meta}</span>
    </Field>
  );
}

function NamedInsuredsTopic(props: PanelProps) {
  const clearance = useQuery(clearanceQuery(props.submission.id));
  const named = useQuery(namedInsuredsQuery(props.submission.id));
  const first = named.data?.nodes.find((n) => n.id === named.data?.first_named_id);
  return (
    <div className="space-y-4">
      <FirstNamedInsuredCard {...props}>{first && <NamedOnTheList node={first} />}</FirstNamedInsuredCard>
      <OtherNamedInsuredsCard {...props} />
      {clearance.data && <EarlierCard earlier={clearance.data.earlier.map((e) => e.earlier)} />}
    </div>
  );
}
NamedInsuredsTopic.queries = (id: string) => [namedInsuredsQuery(id), clearanceQuery(id)];

/** Always there: a submission always has its insured. `insured` was the first named insured's own topic. */
export const NAMED_INSUREDS_TOPIC: Topic = {
  key: "named_insureds",
  label: "Named insureds",
  content: NamedInsuredsTopic,
  aliases: ["insured"],
};
