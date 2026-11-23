/**
 * The tick's numbers, a panel of the configuration owner's view (lane m5j-brief; depth
 * contract 4.2 and 15): when a follow-up to a broker's contact is prepared and how often,
 * how many, when a file says nothing has moved or that it is effective soon, when a quote
 * with no outcome is listed, and the brief's hour. A change is logged and needs no
 * approval; the next brief follows it. While file status and follow-ups are switched off
 * (depth contract 18) it says which five have no effect.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { api, type TickSetting } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

export function TickSettingsPanel() {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["tick", "settings"], queryFn: api.tickSettings });
  return (
    <div className="space-y-4">
      <div className="measure">
        <h2 className="type-section-header">The tick's numbers</h2>
        <p className="text-muted-foreground">
          The scheduled work writes each person's brief and prepares follow-ups to brokers by these numbers. Changes
          are logged, need no approval, and the next brief follows them. Nothing is ever sent to a broker.
        </p>
      </div>
      {settings.isPending ? (
        <Working>Loading…</Working>
      ) : settings.isError ? (
        <Notice kind="failed">Could not load the numbers: {settings.error.message}</Notice>
      ) : (
        <NumbersForm
          key={settings.data.changed_at ?? "defaults"}
          rows={settings.data.settings}
          switchedOff={!settings.data.standing_and_follow_ups}
          canEdit={settings.data.can_edit}
          changed={
            settings.data.changed_by
              ? `Last changed by ${settings.data.changed_by}${settings.data.changed_at ? `, ${formatDateTime(settings.data.changed_at)}` : ""}`
              : "The defaults: never changed"
          }
          onSaved={(next) => queryClient.setQueryData(["tick", "settings"], next)}
        />
      )}
    </div>
  );
}

function NumbersForm({
  rows,
  switchedOff,
  canEdit,
  changed,
  onSaved,
}: {
  rows: TickSetting[];
  switchedOff: boolean;
  canEdit: boolean;
  changed: string;
  onSaved: (next: Awaited<ReturnType<typeof api.tickSettings>>) => void;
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
  const save = useMutation({ mutationFn: () => api.setTickSettings(changes), onSuccess: onSaved });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (valid && Object.keys(changes).length) save.mutate();
  }
  return (
    <form onSubmit={submit} aria-label="The tick's numbers" className="space-y-3">
      {switchedOff && (
        <p className="measure text-muted-foreground" data-standing="switched-off">
          File status and follow-ups are switched off: the {rows.filter((r) => r.switched).length} numbers marked
          below have no effect until they are on again. They can still be changed.
        </p>
      )}
      <div className="overflow-x-auto rounded-lg border bg-card">
        <table className="text-sm">
          <thead>
            <tr>
              <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Number</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Value</th>
              <th className="border-b border-border bg-muted px-4 py-2 text-right type-label">Default</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-b border-subtle last:border-b-0 align-top">
                <td className="px-4 py-2.5">
                  <label htmlFor={`tick-${r.key}`} className="type-value">
                    {r.label}
                  </label>
                  <p id={`tick-${r.key}-help`} className="measure text-muted-foreground">
                    {r.help}
                  </p>
                  {switchedOff && r.switched && (
                    <p className="type-meta">No effect while file status and follow-ups are switched off</p>
                  )}
                </td>
                <td className="px-4 py-2.5 text-right whitespace-nowrap">
                  {canEdit ? (
                    <Input
                      id={`tick-${r.key}`}
                      type="number"
                      min={r.minimum}
                      max={r.maximum}
                      aria-describedby={`tick-${r.key}-help`}
                      className="ml-auto h-8 w-24 text-right tabular-nums"
                      value={values[r.key]}
                      onChange={(event) => setValues({ ...values, [r.key]: event.target.value })}
                    />
                  ) : (
                    <span id={`tick-${r.key}`} className="tabular-nums">
                      {r.value}
                    </span>
                  )}
                  <span className="mt-0.5 block text-xs text-faint">{r.unit}</span>
                </td>
                <td className="px-4 py-2.5 text-right text-muted-foreground tabular-nums">{r.default}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-faint">{changed}</p>
      {canEdit && (
        <div className="flex items-center gap-2">
          <Button type="submit" disabled={!valid || Object.keys(changes).length === 0 || save.isPending}>
            Save the numbers
          </Button>
          {save.isPending && <Working>Saving</Working>}
        </div>
      )}
      {!valid && <Notice kind="waiting">Each number is a whole number within its bounds.</Notice>}
      {save.isError && <Notice kind="failed">{save.error.message}</Notice>}
    </form>
  );
}
