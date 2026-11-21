/** The buildings under an opened premises: each value, its source and its correction. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Marked, Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Unknown } from "@/components/ui/states";
import { api, type Building, type Fact, type FactList, type PremisesRow } from "@/lib/api";
import { formatMoney, formatNumber, label, plural } from "@/lib/format";

import { type PanelProps } from "../shared";
import { sumText } from "./common";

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
  canCorrect,
  onChanged,
}: {
  premises: PremisesRow;
  submissionId: string;
  canCorrect: boolean;
  onChanged: PanelProps["onChanged"];
}) {
  const facts = useQuery({ queryKey: ["facts", submissionId], queryFn: () => api.facts(submissionId) });
  const factFor = (building: Building, field: string) =>
    facts.data?.facts.find((f) => f.subject_type === "building" && f.subject_id === building.id && f.field === field) ?? null;
  return (
    <Card className="animate-enter">
      <CardHeader className="flex flex-row flex-wrap items-baseline justify-between gap-2">
        <CardTitle>
          Premises {p.number}: {p.address} {p.postal_code}
        </CardTitle>
        <span className="text-xs text-muted-foreground">
          {plural(p.buildings.length, "building")} · insured value {sumText(p.total)}
        </span>
      </CardHeader>
      <CardContent className="space-y-4">
        {facts.isError && <Notice kind="failed">Could not load where the values came from: {facts.error.message}</Notice>}
        {p.buildings.map((b) => (
          <section key={b.id} aria-label={`Building ${b.number}`} className="space-y-2 border-t pt-3 first:border-t-0 first:pt-0">
            <h3 className="flex flex-wrap items-baseline gap-2 text-sm font-semibold text-foreground">
              Building {b.number}
              {b.description && <span className="text-muted-foreground">{b.description}</span>}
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
            <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,200px),1fr))] gap-x-6 gap-y-2">
              {BUILDING_FIELDS.map(({ field, name, kind }) => (
                <BuildingValue
                  key={field}
                  name={name}
                  value={shown(b[field], kind)}
                  fact={factFor(b, field)}
                  canCorrect={canCorrect}
                  submissionId={submissionId}
                  onChanged={onChanged}
                />
              ))}
            </dl>
          </section>
        ))}
        <p className="text-xs text-faint">
          A correction is made through the review of extracted values and keeps the value that was read
          beside it.{" "}
          <Link to={`/submissions/${submissionId}/review`} className="link">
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
      void queryClient.invalidateQueries({ queryKey: ["submission", submissionId] });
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
