/**
 * The class tables panel of the CUO view (`m5d-risk`; exposure research 6.2): each load of
 * a class table for a line and its states, the current ones first, with its classes, and a
 * form to load one from a CSV file. A load replaces the current table for its line and
 * states and is logged; it needs no approval, and moves no score. Our own tables at home.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { SectionCard, CardBleed } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Notice, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Failed, Loading } from "@/components/ui/states";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type ClassTableInfo } from "@/lib/api";
import { formatDateTime, label } from "@/lib/format";
import { cn } from "@/lib/utils";

import { measureWords } from "../submission/risk/rows";

const LINES = ["general_liability", "workers_compensation", "commercial_auto", "excess", "property"];

function LoadForm({ onDone }: { onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [line, setLine] = useState("general_liability");
  const [name, setName] = useState("");
  const [states, setStates] = useState("");
  const [source, setSource] = useState<"own" | "licensed">("own");
  const load = useMutation({
    mutationFn: () => api.loadClassTable(file!, line, name, states, source),
    onSuccess: () => {
      setFile(null);
      setName("");
      setStates("");
      onDone();
    },
  });
  return (
    <form
      aria-label="Load a class table"
      className="space-y-3 rounded-lg border bg-card p-3"
      onSubmit={(event) => {
        event.preventDefault();
        if (file && name.trim()) load.mutate();
      }}
    >
      <p className="type-subheading">Load a class table</p>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,180px),1fr))] gap-3">
        <label className="block text-xs">
          <span className="mb-1 block text-faint">Line</span>
          <NativeSelect value={line} onChange={(event) => setLine(event.target.value)}>
            {LINES.map((l) => (
              <option key={l} value={l}>
                {label(l)}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="block text-xs">
          <span className="mb-1 block text-faint">Name (required)</span>
          <Input value={name} onChange={(event) => setName(event.target.value)} maxLength={200} />
        </label>
        <label className="block text-xs">
          <span className="mb-1 block text-faint">States (empty: every state with no table of its own)</span>
          <Input value={states} onChange={(event) => setStates(event.target.value)} placeholder="GA, SC" />
        </label>
        <label className="block text-xs">
          <span className="mb-1 block text-faint">Whose</span>
          <NativeSelect value={source} onChange={(event) => setSource(event.target.value as "own" | "licensed")}>
            <option value="own">Our own</option>
            <option value="licensed">Licensed, from the loaded file only</option>
          </NativeSelect>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          aria-label="Class table file"
          className="sr-only"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <Button type="button" variant="outline" size="sm" onClick={() => input.current?.click()}>
          <Upload aria-hidden />
          {file ? file.name : "Choose a CSV file"}
        </Button>
        <Button type="submit" variant="outline" size="sm" disabled={!file || !name.trim() || load.isPending}>
          Load
        </Button>
        {load.isPending && <Working>Loading</Working>}
      </div>
      <p className="text-xs text-faint">
        Columns: code, description, measure, unit_label, group, hazard_group. Every bad row is named, and then
        nothing is loaded. Logged; no approval: a class table moves no score.
      </p>
      {load.error && (
        <Notice kind="failed" role="alert" className="whitespace-pre-line">
          {load.error.message}
        </Notice>
      )}
    </form>
  );
}

function TableRows({ table }: { table: ClassTableInfo }) {
  const detail = useQuery({ queryKey: ["class-table", table.id], queryFn: () => api.classTable(table.id) });
  if (detail.isPending) return <Loading what="the classes" />;
  if (detail.isError) return <Failed what="the classes" error={detail.error} />;
  return (
    <CardBleed>
      <Table aria-label={`Classes of ${table.name}`}>
        <TableHeader>
          <TableRow className="hover:bg-transparent">
            <TableHead>Code</TableHead>
            <TableHead>Description</TableHead>
            <TableHead>Measured by</TableHead>
            <TableHead>Group</TableHead>
            <TableHead>Hazard group</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {detail.data.rows.map((r) => (
            <TableRow key={r.code}>
              <TableCell className="tabular-nums">{r.code}</TableCell>
              <TableCell>{r.description}</TableCell>
              <TableCell>{r.measure ? measureWords(r.measure, r.unit_label) : <span className="text-faint">not given</span>}</TableCell>
              <TableCell>{r.group ?? <span className="text-faint">not given</span>}</TableCell>
              <TableCell>{r.hazard_group ?? <span className="text-faint">not given</span>}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </CardBleed>
  );
}

export function ClassTablesPanel() {
  const queryClient = useQueryClient();
  const tables = useQuery({ queryKey: ["class-tables"], queryFn: api.classTables });
  const [open, setOpen] = useState<string | null>(null);
  if (tables.isPending) return <Loading what="the class tables" />;
  if (tables.isError) return <Failed what="the class tables" error={tables.error} />;
  return (
    <div className="space-y-4">
      <SectionCard title="Class tables" meta="what a class code means and what it is measured by">
        <ul className="space-y-1">
          {tables.data.tables.map((t) => (
            <li key={t.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-b border-subtle py-2 last:border-b-0">
              <button
                type="button"
                className={cn("link text-left", open === t.id && "font-semibold")}
                aria-expanded={open === t.id}
                onClick={() => setOpen(open === t.id ? null : t.id)}
              >
                {t.name}
              </button>
              <span className="text-body">{label(t.line)}</span>
              <span className="text-body">{t.states.length ? t.states.join(", ") : "every state"}</span>
              <span className="type-meta">{t.row_count} classes</span>
              {t.is_current ? <Tag>Current</Tag> : <span className="type-meta">replaced</span>}
              {t.source === "licensed" && <Tag>Licensed</Tag>}
              <span className="type-meta">
                {t.loaded_by ? `loaded by ${t.loaded_by}` : "loaded with the synthetic seed"}, {formatDateTime(t.loaded_at)}
              </span>
              {open === t.id && (
                <div className="w-full pt-2">
                  <TableRows table={t} />
                </div>
              )}
            </li>
          ))}
        </ul>
      </SectionCard>
      {tables.data.can_load && (
        <LoadForm onDone={() => void queryClient.invalidateQueries({ queryKey: ["class-tables"] })} />
      )}
    </div>
  );
}
