/**
 * The card of Insured values read from the exposure answer, which Casualty exposures reads
 * too: the largest premises, the value a square foot and the earlier years of insured value.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { SectionCard } from "@/components/ui/card";
import { Failed, Loading } from "@/components/ui/states";
import { plural } from "@/lib/format";

import { AddButton, AddRowForm, exposureQuery, FigureValue, useRowsChanged, YearsTable } from "../risk/rows";
import type { PanelProps } from "../shared";

export function LargestPremisesCard({ submission: s, can, onChanged }: PanelProps) {
  const query = useQuery(exposureQuery(s.id));
  const changed = useRowsChanged(s.id, () => onChanged());
  const [adding, setAdding] = useState(false);
  if (query.isPending) return <Loading what="the largest premises" />;
  if (query.isError) return <Failed what="the largest premises" error={query.error} />;
  const view = query.data;
  const p = view.property;
  if (!p) return null;
  return (
    <SectionCard
      title="Largest premises and earlier years"
      meta={`${plural(p.premises, "premises", "premises")} · all premises together`}
    >
      <p className="flex flex-wrap gap-x-6 gap-y-1">
        {p.largest_premises && (
          <span className="inline-flex items-baseline gap-1.5">
            <span className="type-label">{p.largest_premises.label}</span>
            <span className="type-value">
              <FigureValue figure={p.largest_premises} />
            </span>
          </span>
        )}
        <span className="inline-flex items-baseline gap-1.5">
          <span className="type-label">{p.value_per_square_foot.label}</span>
          <span className="type-value">
            <FigureValue figure={p.value_per_square_foot} />
          </span>
        </span>
      </p>
      <YearsTable years={view.property_years} submissionId={s.id} can={can} changed={changed} />
      {view.property_years.length === 0 && <p className="text-xs text-faint">No earlier year of insured value is held.</p>}
      {can("add_row") && !adding && <AddButton onClick={() => setAdding(true)}>Add an earlier year</AddButton>}
      {adding && (
        <AddRowForm
          submissionId={s.id}
          kind="exposure_periods"
          title="Add an earlier year of insured value"
          note="An earlier year is held only with its figure."
          fixed={{ line: "property", measure: "insured_value" }}
          fields={[
            { name: "period_start", label: "From", type: "date", required: true },
            { name: "period_end", label: "To", type: "date", required: true },
            { name: "amount", label: "Insured value", type: "money", required: true },
            { name: "kind", label: "Estimated or audited", type: "choice",
              choices: [{ value: "estimated", label: "Estimated" }, { value: "audited", label: "Audited" }] }, // prettier-ignore
          ]}
          onDone={() => {
            setAdding(false);
            changed();
          }}
          onCancel={() => setAdding(false)}
        />
      )}
      <p className="text-xs text-faint">Premises and buildings are added, corrected and removed under Premises.</p>
    </SectionCard>
  );
}
LargestPremisesCard.queries = (id: string) => [exposureQuery(id)];
