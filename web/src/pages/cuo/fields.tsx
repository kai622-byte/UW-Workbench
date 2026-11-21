/**
 * Fields the CUO adds (contract P11; `m2b-rules`): a field rules can test that the
 * catalogue does not hold. One value per submission or per line, given by a person or
 * an outside delivery. Adding, renaming and retiring are logged without approval.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Tag } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type CustomField, type CustomFieldInput, type Line } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

const TYPES: { value: CustomField["type"]; words: string }[] = [
  { value: "number", words: "Number" },
  { value: "money", words: "Money" },
  { value: "text", words: "Text" },
  { value: "choice", words: "Choices" },
  { value: "yes_no", words: "Yes or no" },
  { value: "date", words: "Date" },
];
const LINES: Line[] = [
  "general_liability",
  "commercial_auto",
  "workers_compensation",
  "excess",
  "property",
];
const NO_FIELDS: CustomField[] = [];
const STATUS_WORDS: Record<CustomField["status"], string> = {
  proposed: "Proposed",
  active: "Active",
  retired: "Retired",
};

/** A key from a label: lower case, words joined by underscores. */
function keyFrom(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .replace(/^(\d)/, "f_$1")
    .slice(0, 80);
}

const helper = columnHelper<CustomField>();

function useColumns(canEdit: boolean) {
  const queryClient = useQueryClient();
  const [renaming, setRenaming] = useState<{ id: string; label: string } | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["config"] });
  const rename = useMutation({
    mutationFn: ({ field, text }: { field: CustomField; text: string }) =>
      api.changeField(field.id, { label: text, choices: field.choices }),
    onSuccess: () => {
      setRenaming(null);
      void refresh();
    },
  });
  const retire = useMutation({ mutationFn: api.retireField, onSuccess: refresh });
  const columns = helper.columns([
    helper.accessor("label", {
      header: "Field",
      enableSorting: false,
      enableHiding: false,
      cell: ({ row }) =>
        renaming?.id === row.original.id ? (
          <form
            className="flex gap-1"
            onSubmit={(event) => {
              event.preventDefault();
              rename.mutate({ field: row.original, text: renaming.label });
            }}
          >
            <Input
              aria-label="New label"
              value={renaming.label}
              onChange={(e) => setRenaming({ id: row.original.id, label: e.target.value })}
            />
            <Button type="submit" variant="outline" size="sm" disabled={rename.isPending}>
              Save
            </Button>
          </form>
        ) : (
          <div>
            {row.original.label}
            <div className="text-xs text-faint">custom.{row.original.key}</div>
          </div>
        ),
    }),
    helper.accessor("type", {
      header: "Type",
      enableSorting: false,
      cell: ({ row }) => (
        <div>
          {TYPES.find((t) => t.value === row.original.type)?.words}
          {row.original.choices.length > 0 && (
            <div className="text-xs text-faint">{row.original.choices.join(", ")}</div>
          )}
        </div>
      ),
    }),
    helper.accessor("scope", {
      header: "Held on",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.scope === "submission"
          ? "The submission"
          : row.original.line
            ? label(row.original.line)
            : "Every line",
    }),
    helper.accessor("status", {
      header: "Status",
      enableSorting: false,
      cell: ({ getValue }) => (
        <Tag kind={getValue() === "proposed" ? "waiting" : null}>{STATUS_WORDS[getValue()]}</Tag>
      ),
    }),
    ...(canEdit
      ? [
          helper.display({
            id: "actions",
            header: "",
            cell: ({ row }) =>
              row.original.status === "retired" ? null : (
                <span className="inline-flex gap-1">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setRenaming({ id: row.original.id, label: row.original.label })}
                  >
                    Rename
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={retire.isPending}
                    onClick={() => retire.mutate(row.original.id)}
                  >
                    Retire
                  </Button>
                </span>
              ),
          }),
        ]
      : []),
  ]);
  return { columns, error: rename.error ?? retire.error };
}

export function AddedFieldsPanel() {
  const { user } = useAuth();
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const url = useUrlState();
  const fields = useQuery({ queryKey: ["config", "fields"], queryFn: api.addedFields });
  const { columns, error } = useColumns(canEdit);
  const table = useDataTable({ columns, data: fields.data ?? NO_FIELDS, url, defaultSort: "label" });
  return (
    <div className="space-y-4">
      <div>
        <h2 className="type-section-header">Added fields</h2>
        <p className="text-muted-foreground">
          Fields rules can test that the workbench does not hold. A person or an outside delivery
          gives their values; until a value arrives, a rule on the field cannot be evaluated.
        </p>
      </div>
      {canEdit && <AddFieldForm />}
      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}
      <DataTable
        table={table}
        label="Added fields"
        error={fields.isError ? `Could not load the fields: ${fields.error.message}` : null}
        empty={fields.isLoading ? "Loading…" : "No fields added yet."}
      />
    </div>
  );
}

function AddFieldForm() {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [type, setType] = useState<CustomField["type"]>("number");
  const [choices, setChoices] = useState("");
  const [held, setHeld] = useState<"submission" | Line | "every_line">("submission");
  const add = useMutation({
    mutationFn: () => {
      const body: CustomFieldInput = {
        key: keyFrom(text),
        label: text.trim(),
        type,
        choices:
          type === "choice"
            ? choices
                .split(",")
                .map((c) => c.trim())
                .filter(Boolean)
            : [],
        scope: held === "submission" ? "submission" : "line",
        line: held === "submission" || held === "every_line" ? null : held,
      };
      return api.addField(body);
    },
    onSuccess: () => {
      setText("");
      setChoices("");
      void queryClient.invalidateQueries({ queryKey: ["config"] });
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) add.mutate();
  }
  return (
    <form onSubmit={submit} aria-label="Add a field" className="space-y-2 rounded-lg border p-4">
      <div className="flex flex-wrap items-end gap-2">
        <label className="min-w-64 flex-1">
          <span className="mb-1 block text-xs text-faint">Label</span>
          <Input
            placeholder="For example, share of sales from liquor"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <label>
          <span className="mb-1 block text-xs text-faint">Type</span>
          <NativeSelect value={type} onChange={(e) => setType(e.target.value as CustomField["type"])}>
            {TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.words}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label>
          <span className="mb-1 block text-xs text-faint">Held on</span>
          <NativeSelect value={held} onChange={(e) => setHeld(e.target.value as typeof held)}>
            <option value="submission">The submission</option>
            <option value="every_line">Every line</option>
            {LINES.map((l) => (
              <option key={l} value={l}>
                {label(l)} only
              </option>
            ))}
          </NativeSelect>
        </label>
        {type === "choice" && (
          <label className="min-w-64">
            <span className="mb-1 block text-xs text-faint">Choices</span>
            <Input
              placeholder="Separated by commas"
              value={choices}
              onChange={(e) => setChoices(e.target.value)}
            />
          </label>
        )}
        <Button type="submit" variant="outline" disabled={!text.trim() || add.isPending}>
          Add the field
        </Button>
      </div>
      {text.trim() && (
        <p className="text-xs text-faint">Rules will name it custom.{keyFrom(text)}</p>
      )}
      {add.error && (
        <Notice kind="failed" role="alert">
          {add.error.message}
        </Notice>
      )}
    </form>
  );
}
