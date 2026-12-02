/**
 * An opened premises: its address and buildings, each value with its source and its
 * correction, the roof's age at the effective date, and buildings added, removed (with a
 * reason) and restored by a person (depth contract DP12). A removed building stays,
 * struck through, and counts in no figure.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Marked, Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Unknown } from "@/components/ui/states";
import { api, type Building, type Fact, type FactList, type PremisesBuilding, type PremisesRow } from "@/lib/api";
import { formatMoney, formatNumber, label, plural } from "@/lib/format";
import { cn } from "@/lib/utils";

import { type PanelProps } from "../shared";
import { followRegrade, sumText } from "./common";
import { AddBuilding, RemoveRow, RestoreButton, removalText } from "./rows";

/** The building fields shown under a premises, in order, with the API's field names. */
const BUILDING_FIELDS: { field: keyof Building & string; name: string; kind: "money" | "number" | "year" | "text" | "choice" | "boolean" }[] = [
  { field: "building_value", name: "Building value", kind: "money" },
  { field: "contents_value", name: "Contents value", kind: "money" },
  { field: "business_income_value", name: "Business income value", kind: "money" },
  { field: "occupancy", name: "Occupancy", kind: "text" },
  { field: "construction_type", name: "Construction", kind: "choice" },
  { field: "year_built", name: "Year built", kind: "year" },
  { field: "stories", name: "Stories", kind: "number" },
  { field: "square_feet", name: "Area (sq ft)", kind: "number" },
  { field: "protection_class", name: "Protection class", kind: "number" },
  { field: "sprinklered", name: "Sprinklered", kind: "boolean" },
  { field: "roof_year", name: "Roof year", kind: "year" },
];

/** The address fields of a premises, corrected through the review of values. */
const ADDRESS_FIELDS: { field: "street" | "city" | "state" | "postal_code"; name: string }[] = [
  { field: "street", name: "Street" },
  { field: "city", name: "City" },
  { field: "state", name: "State" },
  { field: "postal_code", name: "ZIP code" },
];

function shown(value: Building[keyof Building], kind: string): ReactNode {
  if (value === null || value === undefined || value === "") return <Unknown />;
  if (kind === "money") return <span className="tabular-nums">{formatMoney(value as string)}</span>;
  if (kind === "boolean") return value ? "Yes" : "No";
  if (kind === "choice") return label(String(value));
  if (kind === "number") return <span className="tabular-nums">{formatNumber(value as number)}</span>;
  if (kind === "year") return <span className="tabular-nums">{String(value)}</span>;
  return String(value);
}

const STATUS_WORD: Record<Fact["status"], string> = {
  proposed: "proposed",
  confirmed: "confirmed",
  overridden: "corrected",
};

export function PremisesBuildings({
  premises: p,
  submissionId,
  can,
  onChanged,
}: {
  premises: PremisesRow;
  submissionId: string;
  can: PanelProps["can"];
  onChanged: PanelProps["onChanged"];
}) {
  const canCorrect = can("review_facts") && !p.removal;
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<PremisesBuilding | null>(null);
  const [removingPremises, setRemovingPremises] = useState(false);
  const facts = useQuery({ queryKey: ["facts", submissionId], queryFn: () => api.facts(submissionId) });
  const factOf = (subjectType: string, id: string, field: string) =>
    facts.data?.facts.find((f) => f.subject_type === subjectType && f.subject_id === id && f.field === field) ?? null;
  const factFor = (building: Building, field: string) => factOf("building", building.id, field);
  const counting = p.buildings.filter((b) => !b.removal);
  return (
    <Card className="animate-enter">
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <CardTitle className={cn(p.removal && "line-through")}>
          Premises {p.number}: {p.address} {p.postal_code}
        </CardTitle>
        <span className="text-xs text-muted-foreground">
          {plural(counting.length, "building")}
          {counting.length < p.buildings.length ? ` (${p.buildings.length - counting.length} removed)` : ""} · insured value{" "}
          {sumText(p.total)}
        </span>
      </CardHeader>
      <CardContent className="space-y-4">
        {facts.isError && <Notice kind="failed">Could not load where the values came from: {facts.error.message}</Notice>}
        {p.removal && (
          <p className="flex flex-wrap items-baseline gap-2 text-muted-foreground">
            {removalText(p.removal)}. It counts in no total, chart, count or rule.
            {can("restore_row") && (
              <RestoreButton submissionId={submissionId} what={`premises ${p.number}`} restore={() => api.restoreRow(submissionId, "locations", p.location_id)} onChanged={onChanged} />
            )}
          </p>
        )}
        {!p.removal && can("remove_row") && !removingPremises && (
          <Button variant="link" size="sm" className="h-auto px-0 text-xs" onClick={() => setRemovingPremises(true)}>
            Remove this premises…
          </Button>
        )}
        {removingPremises && (
          <RemoveRow
            submissionId={submissionId}
            what={`premises ${p.number} (${p.address})`}
            consequence={`It stays on the file, struck through, and leaves every total, chart, count and rule${
              counting.length > 0 ? `, with its ${plural(counting.length, "building")}` : ""
            }.`}
            remove={(reason) => api.removeRow(submissionId, "locations", p.location_id, reason)}
            onChanged={onChanged}
            onClose={() => setRemovingPremises(false)}
          />
        )}
        <section aria-label="Address" className="space-y-2">
          <h3 className="type-subheading">Address</h3>
          <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-6 gap-y-2">
            {ADDRESS_FIELDS.map(({ field, name }) => (
              <BuildingValue
                key={field}
                name={name}
                value={shown(p[field], "text")}
                fact={factOf("location", p.location_id, field)}
                canCorrect={canCorrect}
                submissionId={submissionId}
                onChanged={onChanged}
              />
            ))}
          </dl>
        </section>
        {p.buildings.map((b) => (
          <section
            key={b.id}
            aria-label={`Building ${b.number}`}
            className={cn("space-y-2 border-t pt-3", b.removal && "text-muted-foreground")}
          >
            <h3 className="flex flex-wrap items-baseline gap-2 type-subheading">
              <span className={cn(b.removal && "line-through")}>Building {b.number}</span>
              {b.description && <span className="text-muted-foreground">{b.description}</span>}
              {!p.removal && !b.removal && can("remove_row") && (
                <Button variant="link" size="sm" className="h-auto px-0 text-xs" aria-label={`Remove building ${b.number}`} onClick={() => setRemoving(b)}>
                  Remove…
                </Button>
              )}
              <span className="ml-auto text-muted-foreground">
                Total{" "}
                {b.total_insured_value !== null ? (
                  <span className="tabular-nums text-foreground">{formatMoney(b.total_insured_value)}</span>
                ) : (
                  <Marked kind="waiting">
                    unknown
                    {[b.building_value, b.contents_value, b.business_income_value].some((v) => v !== null)
                      ? `, at least ${formatMoney(b.known_insured_value)}`
                      : ""}
                  </Marked>
                )}
              </span>
            </h3>
            {b.removal && (
              <p className="flex flex-wrap items-baseline gap-2 text-xs">
                {removalText(b.removal)}. It counts in no figure.
                {!p.removal && can("restore_row") && (
                  <RestoreButton submissionId={submissionId} what={`building ${b.number}`} restore={() => api.restoreRow(submissionId, "buildings", b.id)} onChanged={onChanged} />
                )}
              </p>
            )}
            {removing?.id === b.id && (
              <RemoveRow
                submissionId={submissionId}
                what={`building ${b.number} of premises ${p.number}`}
                consequence="It stays under the premises, struck through, and leaves every total, chart, count and rule."
                remove={(reason) => api.removeRow(submissionId, "buildings", b.id, reason)}
                onChanged={onChanged}
                onClose={() => setRemoving(null)}
              />
            )}
            <dl className={cn("grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-6 gap-y-2", b.removal && "line-through")}>
              {BUILDING_FIELDS.map(({ field, name, kind }) => (
                <BuildingValue
                  key={field}
                  name={name}
                  value={
                    field === "roof_year" ? (
                      <>
                        {shown(b.roof_year, "year")}
                        <span className="text-xs text-muted-foreground">
                          {b.roof_age !== null ? `${plural(b.roof_age, "year")} old at the effective date` : "age unknown"}
                        </span>
                      </>
                    ) : (
                      shown(b[field], kind)
                    )
                  }
                  fact={factFor(b, field)}
                  canCorrect={canCorrect && !b.removal}
                  submissionId={submissionId}
                  onChanged={onChanged}
                />
              ))}
            </dl>
          </section>
        ))}
        {p.buildings.length === 0 && <p className="text-muted-foreground">No buildings on this premises.</p>}
        {!p.removal && can("add_row") && !adding && (
          <Button variant="outline" size="sm" onClick={() => setAdding(true)}>
            Add a building
          </Button>
        )}
        {adding && (
          <AddBuilding submissionId={submissionId} number={p.number} onChanged={onChanged} onClose={() => setAdding(false)} />
        )}
        <p className="text-xs text-faint">
          A correction is made through the review of extracted values and keeps the value that was read
          beside it.{" "}
          {/* The review screen opens at this premises' values and marks them. */}
          <Link
            to={`/submissions/${submissionId}/review?subjects=${[p.location_id, ...p.buildings.map((b) => b.id)].join(",")}`}
            className="link"
          >
            Open the review screen
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}

function BuildingValue({
  name,
  value,
  fact,
  canCorrect,
  submissionId,
  onChanged,
}: {
  name: string;
  value: ReactNode;
  fact: Fact | null;
  canCorrect: boolean;
  submissionId: string;
  onChanged: PanelProps["onChanged"];
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [next, setNext] = useState("");
  const [reason, setReason] = useState("");
  const correct = useMutation({
    mutationFn: () => api.overrideFact(fact!.id, next.trim(), reason.trim()),
    onSuccess: (updated: FactList) => {
      queryClient.setQueryData(["facts", submissionId], updated);
      void queryClient.invalidateQueries({ queryKey: ["property", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["exposure", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["submission", submissionId] });
      // A corrected address is graded again in the background: follow it.
      if (fact?.subject_type === "location") void followRegrade(queryClient, submissionId);
      setEditing(false);
      onChanged();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (next.trim() && reason.trim()) correct.mutate();
  }
  return (
    <div>
      <dt className="text-xs text-faint">
        {name}
        {fact && <span> · {STATUS_WORD[fact.status]}</span>}
      </dt>
      <dd className="mt-0.5 flex flex-wrap items-baseline gap-2">
        {value}
        {fact && canCorrect && !editing && (
          <Button
            variant="link"
            size="sm"
            className="h-auto px-0 text-xs"
            onClick={() => {
              setNext(fact.value === null ? "" : String(fact.value));
              setReason("");
              correct.reset();
              setEditing(true);
            }}
          >
            Correct
          </Button>
        )}
      </dd>
      {editing && fact && (
        <form onSubmit={submit} className="mt-1 space-y-1.5">
          {fact.value_type === "choice" || fact.value_type === "boolean" ? (
            <NativeSelect aria-label={`New ${name.toLowerCase()}`} value={next} onChange={(event) => setNext(event.target.value)}>
              <option value="">Choose</option>
              {(fact.value_type === "boolean" ? ["true", "false"] : fact.choices).map((c) => (
                <option key={c} value={c}>
                  {fact.value_type === "boolean" ? (c === "true" ? "Yes" : "No") : label(c)}
                </option>
              ))}
            </NativeSelect>
          ) : (
            <Input aria-label={`New ${name.toLowerCase()}`} className="h-8" value={next} onChange={(event) => setNext(event.target.value)} autoFocus />
          )}
          <Input aria-label="Reason for the correction" placeholder="Reason" className="h-8" value={reason} onChange={(event) => setReason(event.target.value)} />
          <span className="flex gap-2">
            <Button type="submit" variant="outline" size="sm" disabled={!next.trim() || !reason.trim() || correct.isPending}>
              Save correction
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </span>
          {correct.error && (
            <Notice kind="failed" role="alert">
              {correct.error.message}
            </Notice>
          )}
        </form>
      )}
    </div>
  );
}
