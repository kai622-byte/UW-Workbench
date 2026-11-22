/**
 * The clearance settings panel of the CUO view (m5a-clearance; whole-path 10.3, B5): the
 * numbers of clearance, changed by the configuration owner. A change is logged and needs
 * no approval (A-P7), and clearance reads it from the next time it runs.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { api, type ClearanceSetting } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

export function ClearanceSettingsPanel() {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["clearance", "settings"], queryFn: api.clearanceSettings });
  return (
    <div className="space-y-4">
      <div className="measure">
        <h2 className="type-section-header">Clearance settings</h2>
        <p className="text-muted-foreground">
          The windows clearance works by: when a submission may be cleared, how long a clearance lasts without a reply,
          how far apart two effective dates may be and still clash, and how long the existing broker has to rescind a
          broker of record letter. Changes are logged and need no approval.
        </p>
      </div>
      {settings.isPending ? (
        <Working>Loading…</Working>
      ) : settings.isError ? (
        <Notice kind="failed">Could not load the settings: {settings.error.message}</Notice>
      ) : (
        <SettingsForm
          key={settings.data.changed_at ?? "defaults"}
          rows={settings.data.settings}
          canEdit={settings.data.can_edit}
          changed={
            settings.data.changed_by
              ? `Last changed by ${settings.data.changed_by}${settings.data.changed_at ? `, ${formatDateTime(settings.data.changed_at)}` : ""}`
              : "The defaults: never changed"
          }
          onSaved={() => void queryClient.invalidateQueries({ queryKey: ["clearance"] })}
        />
      )}
    </div>
  );
}

function SettingsForm({
  rows,
  canEdit,
  changed,
  onSaved,
}: {
  rows: ClearanceSetting[];
  canEdit: boolean;
  changed: string;
  onSaved: () => void;
}) {
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(rows.map((r) => [r.key, String(r.value)])),
  );
  const changes = Object.fromEntries(
    rows.filter((r) => values[r.key] !== String(r.value)).map((r) => [r.key, Number(values[r.key])]),
  );
  const valid = rows.every((r) => {
    const n = Number(values[r.key]);
    return values[r.key] !== "" && Number.isInteger(n) && n >= r.minimum && n <= r.maximum;
  });
  const save = useMutation({ mutationFn: () => api.setClearanceSettings(changes), onSuccess: onSaved });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (valid && Object.keys(changes).length) save.mutate();
  }
  return (
    <form onSubmit={submit} aria-label="Clearance settings" className="space-y-3">
      <table className="text-sm">
        <thead>
          <tr>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Setting</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Days</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Default</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-b border-subtle last:border-b-0">
              <td className="px-4 py-2.5">
                <label htmlFor={`setting-${r.key}`}>{r.label}</label>
              </td>
              <td className="px-4 py-2.5 text-right">
                {canEdit ? (
                  <Input
                    id={`setting-${r.key}`}
                    type="number"
                    min={r.minimum}
                    max={r.maximum}
                    className="ml-auto h-8 w-24 text-right tabular-nums"
                    value={values[r.key]}
                    onChange={(event) => setValues({ ...values, [r.key]: event.target.value })}
                  />
                ) : (
                  <span id={`setting-${r.key}`} className="tabular-nums">
                    {r.value}
                  </span>
                )}
              </td>
              <td className="px-4 py-2.5 text-right text-muted-foreground tabular-nums">{r.default}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-xs text-faint">{changed}</p>
      {canEdit && (
        <div className="flex items-center gap-2">
          <Button type="submit" disabled={!valid || Object.keys(changes).length === 0 || save.isPending}>
            Save the settings
          </Button>
          {save.isPending && <Working>Saving</Working>}
        </div>
      )}
      {!valid && <Notice kind="waiting">Each setting is a whole number of days within its bounds.</Notice>}
      {save.isError && <Notice kind="failed">{save.error.message}</Notice>}
    </form>
  );
}
