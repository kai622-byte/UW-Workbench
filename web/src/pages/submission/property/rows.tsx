/**
 * Premises and buildings a person adds, removes with a reason, or restores (depth
 * contract DP12), through the shared rows (`api.addRow`, `api.removeRow`, `api.restoreRow`). A removal is a mark, not a deletion: the row stays, struck through,
 * and leaves every total, chart and rule; the API does the counting. Each form is shown
 * only when the API allows its action (`add_row`, `remove_row`, `restore_row`).
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type BuildingIn, type PremisesIn, type Removal } from "@/lib/api";
import { formatDate, label } from "@/lib/format";

import { type PanelProps } from "../shared";
import { followRegrade } from "./common";

/** After a change: every property figure and the file itself are fetched again. */
function useRowChange<T>(submissionId: string, onChanged: PanelProps["onChanged"], run: () => Promise<T>, done?: () => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["property", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["exposure", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["facts", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["activity", submissionId] });
      // The rules ran again: the score, the reasons and the summary's stale mark may move.
      void queryClient.invalidateQueries({ queryKey: ["triage", submissionId] });
      void queryClient.invalidateQueries({ queryKey: ["summary", submissionId] });
      done?.();
      onChanged();
    },
  });
}

function Labelled({ name, children }: { name: string; children: ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="type-label">{name}</span>
      {children}
    </label>
  );
}

const ADDRESS: { key: keyof PremisesIn; name: string; width: string }[] = [
  { key: "street", name: "Street", width: "min-w-56 flex-[2]" },
  { key: "city", name: "City", width: "min-w-36 flex-1" },
  { key: "state", name: "State", width: "w-20" },
  { key: "postal_code", name: "ZIP code", width: "w-28" },
];

export function AddPremises({ submissionId, onChanged, onClose }: { submissionId: string; onChanged: PanelProps["onChanged"]; onClose: () => void }) {
  const [address, setAddress] = useState<PremisesIn>({ street: "", city: "", state: "", postal_code: "" });
  const queryClient = useQueryClient();
  // A new address is graded in the background when grades were fetched before: follow it.
  const add = useRowChange(submissionId, onChanged, () => api.addRow(submissionId, "locations", { ...address }), () => {
    onClose();
    void followRegrade(queryClient, submissionId);
  });
  const complete = ADDRESS.every((a) => address[a.key].trim() !== "");
  function submit(event: FormEvent) {
    event.preventDefault();
    if (complete) add.mutate();
  }
  return (
    <Card className="animate-enter">
      <CardHeader>
        <CardTitle>Add a premises</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} aria-label="Add a premises" className="space-y-3">
          <div className="flex flex-wrap gap-3">
            {ADDRESS.map((a) => (
              <span key={a.key} className={a.width}>
                <Labelled name={a.name}>
                  <Input
                    className="h-8"
                    value={address[a.key]}
                    onChange={(event) => setAddress({ ...address, [a.key]: event.target.value })}
                    autoFocus={a.key === "street"}
                    maxLength={a.key === "state" ? 2 : a.key === "postal_code" ? 10 : a.key === "city" ? 100 : 200}
                  />
                </Labelled>
              </span>
            ))}
          </div>
          <p className="text-xs text-faint">
            The address is kept with your name as its source. Add its buildings once it is listed. In review, when
            the hazard and crime grades have been fetched, they are fetched again for it.
          </p>
          <span className="flex gap-2">
            <Button type="submit" variant="outline" size="sm" disabled={!complete || add.isPending}>
              Add premises
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={onClose}>
              Cancel
            </Button>
          </span>
          {add.error && (
            <Notice kind="failed" role="alert">
              {add.error.message}
            </Notice>
          )}
        </form>
      </CardContent>
    </Card>
  );
}

const CONSTRUCTION = ["frame", "joisted_masonry", "non_combustible", "masonry_non_combustible", "modified_fire_resistive", "fire_resistive"];

type BuildingDraft = Record<keyof BuildingIn, string>;
const EMPTY_BUILDING: BuildingDraft = {
  building_value: "", contents_value: "", business_income_value: "", occupancy: "", construction_type: "",
  year_built: "", stories: "", square_feet: "", protection_class: "", sprinklered: "", roof_year: "",
}; // prettier-ignore
const MONEY: (keyof BuildingIn)[] = ["building_value", "contents_value", "business_income_value"];
const WHOLE: (keyof BuildingIn)[] = ["year_built", "stories", "square_feet", "protection_class", "roof_year"];
const BUILDING_NAMES: Record<keyof BuildingIn, string> = {
  building_value: "Building value", contents_value: "Contents value", business_income_value: "Business income value",
  occupancy: "Occupancy", construction_type: "Construction", year_built: "Year built", stories: "Stories",
  square_feet: "Area (sq ft)", protection_class: "Protection class", sprinklered: "Sprinklered", roof_year: "Roof year",
}; // prettier-ignore

/** The values typed, as the API takes them: a box left empty is not sent (unknown, not zero). */
function buildingBody(draft: BuildingDraft): BuildingIn {
  const body: BuildingIn = {};
  for (const key of Object.keys(draft) as (keyof BuildingIn)[]) {
    const raw = draft[key].trim();
    if (raw === "") continue;
    if (WHOLE.includes(key)) (body as Record<string, unknown>)[key] = Number(raw);
    else if (key === "sprinklered") body.sprinklered = raw === "yes";
    else (body as Record<string, unknown>)[key] = raw;
  }
  return body;
}

export function AddBuilding({
  submissionId,
  number,
  onChanged,
  onClose,
}: {
  submissionId: string;
  /** The premises' number: a building is added to its premises by number. */
  number: number;
  onChanged: PanelProps["onChanged"];
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<BuildingDraft>(EMPTY_BUILDING);
  const add = useRowChange(submissionId, onChanged, () => api.addRow(submissionId, "buildings", { location_number: number, ...buildingBody(draft) }), onClose);
  const set = (key: keyof BuildingIn, value: string) => setDraft({ ...draft, [key]: value });
  function submit(event: FormEvent) {
    event.preventDefault();
    add.mutate();
  }
  return (
    <form onSubmit={submit} aria-label={`Add a building to premises ${number}`} className="space-y-3 border-t pt-3 animate-enter">
      <h3 className="type-subheading">Add a building</h3>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,160px),1fr))] gap-3">
        {(Object.keys(EMPTY_BUILDING) as (keyof BuildingIn)[]).map((key) => (
          <Labelled key={key} name={BUILDING_NAMES[key]}>
            {key === "construction_type" ? (
              <NativeSelect className="h-8 w-full" value={draft[key]} onChange={(event) => set(key, event.target.value)}>
                <option value="">Unknown</option>
                {CONSTRUCTION.map((c) => (
                  <option key={c} value={c}>
                    {label(c)}
                  </option>
                ))}
              </NativeSelect>
            ) : key === "sprinklered" ? (
              <NativeSelect className="h-8 w-full" value={draft[key]} onChange={(event) => set(key, event.target.value)}>
                <option value="">Unknown</option>
                <option value="yes">Yes</option>
                <option value="no">No</option>
              </NativeSelect>
            ) : (
              <Input
                className="h-8"
                inputMode={MONEY.includes(key) || WHOLE.includes(key) ? "numeric" : undefined}
                value={draft[key]}
                onChange={(event) =>
                  set(key, MONEY.includes(key) ? event.target.value.replace(/[^0-9.]/g, "") : WHOLE.includes(key) ? event.target.value.replace(/[^0-9]/g, "") : event.target.value)
                }
              />
            )}
          </Labelled>
        ))}
      </div>
      <p className="text-xs text-faint">A box left empty is unknown, never zero. Each value is kept with your name as its source.</p>
      <span className="flex gap-2">
        <Button type="submit" variant="outline" size="sm" disabled={add.isPending}>
          Add building
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={onClose}>
          Cancel
        </Button>
      </span>
      {add.error && (
        <Notice kind="failed" role="alert">
          {add.error.message}
        </Notice>
      )}
    </form>
  );
}

/** Asks why, then removes a premises or a building. `what` names it: "premises 2 (40 Ridge Rd, Denver CO)". */
export function RemoveRow({
  submissionId,
  what,
  consequence,
  remove,
  onChanged,
  onClose,
}: {
  submissionId: string;
  what: string;
  consequence: string;
  remove: (reason: string) => Promise<unknown>;
  onChanged: PanelProps["onChanged"];
  onClose: () => void;
}) {
  const [reason, setReason] = useState("");
  const change = useRowChange(submissionId, onChanged, () => remove(reason.trim()), onClose);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (reason.trim()) change.mutate();
  }
  return (
    <form onSubmit={submit} aria-label={`Remove ${what}`} className="space-y-2 rounded-lg border bg-card p-3 animate-enter">
      <p>
        Remove {what}? {consequence}
      </p>
      <Input aria-label="Reason for the removal" placeholder="Why it is removed" className="h-8 max-w-xl" value={reason} onChange={(event) => setReason(event.target.value)} autoFocus />
      <span className="flex gap-2">
        <Button type="submit" variant="outline" size="sm" disabled={!reason.trim() || change.isPending}>
          Remove
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={onClose}>
          Cancel
        </Button>
      </span>
      {change.error && (
        <Notice kind="failed" role="alert">
          {change.error.message}
        </Notice>
      )}
    </form>
  );
}

export function RestoreButton({
  submissionId,
  what,
  restore,
  onChanged,
}: {
  submissionId: string;
  what: string;
  restore: () => Promise<unknown>;
  onChanged: PanelProps["onChanged"];
}) {
  const change = useRowChange(submissionId, onChanged, restore);
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <Button variant="link" size="sm" className="h-auto px-0 text-xs" aria-label={`Restore ${what}`} disabled={change.isPending} onClick={() => change.mutate()}>
        Restore
      </Button>
      {change.error && (
        <Notice kind="failed" role="alert">
          {change.error.message}
        </Notice>
      )}
    </span>
  );
}

/** "Removed by Priya Raman on 21 Nov 2026: sold in May." */
export function removalText(removal: Removal): string {
  return `Removed${removal.removed_by ? ` by ${removal.removed_by}` : ""} on ${formatDate(removal.removed_at)}${removal.reason ? `: ${removal.reason}` : ""}`;
}
