/**
 * The portfolio targets panel of the CUO view (`m2g-portfolio`): a count of submissions or
 * of bound policies per line, industry type or governing state, for a year. A change is
 * logged and needs no approval (contract P16). In counts, never premium.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";

import { columnHelper, DataTable, useDataTable } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type PortfolioTarget } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatNumber, label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

type Dimension = PortfolioTarget["dimension"];
type Measure = PortfolioTarget["measure"];
const DIMENSIONS: { value: Dimension; label: string }[] = [
  { value: "line", label: "Line" },
  { value: "industry_type", label: "Industry type" },
  { value: "state", label: "Governing state" },
];
const MEASURES: { value: Measure; label: string }[] = [
  { value: "submissions", label: "Submissions" },
  { value: "bound", label: "Bound policies" },
];

type Row = PortfolioTarget & { what: string };
const NO_ROWS: Row[] = [];

export function TargetsPanel() {
  const { user } = useAuth();
  const url = useUrlState();
  const queryClient = useQueryClient();
  const thisYear = new Date().getUTCFullYear();
  const year = Number(url.get("year")) || thisYear;
  const canEdit = user?.permissions.includes("config:edit") ?? false;
  const targets = useQuery({
    queryKey: ["portfolio", "targets", year],
    queryFn: () => api.portfolioTargets(year),
  });
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const industries = Object.fromEntries((options.data?.industry_types ?? []).map((i) => [i.key, i.name]));
  const describe = (t: PortfolioTarget) =>
    t.dimension === "line" ? label(t.key) : t.dimension === "industry_type" ? (industries[t.key] ?? t.key) : t.key;
  const rows: Row[] = (targets.data ?? NO_ROWS).map((t) => ({ ...t, what: describe(t) }));
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["portfolio"] });
  const remove = useMutation({ mutationFn: api.removePortfolioTarget, onSuccess: () => void refresh() });

  const helper = columnHelper<Row>();
  const columns = helper.columns([
    helper.accessor("dimension", {
      header: "By",
      enableSorting: false,
      cell: ({ getValue }) => DIMENSIONS.find((d) => d.value === getValue())?.label,
    }),
    helper.accessor("what", { header: "For", enableSorting: false }),
    helper.accessor("measure", {
      header: "Counting",
      enableSorting: false,
      cell: ({ getValue }) => MEASURES.find((m) => m.value === getValue())?.label,
    }),
    helper.accessor("target", {
      header: "Target",
      enableSorting: false,
      cell: ({ getValue }) => <span className="tabular-nums">{formatNumber(getValue())}</span>,
    }),
    ...(canEdit
      ? [
          helper.display({
            id: "remove",
            header: () => <span className="sr-only">Remove</span>,
            cell: ({ row }) => (
              <Button
                variant="ghost"
                size="sm"
                disabled={remove.isPending}
                onClick={() => remove.mutate(row.original.id)}
                aria-label={`Remove the target for ${row.original.what}, ${row.original.measure}`}
              >
                <X aria-hidden />
                Remove
              </Button>
            ),
          }),
        ]
      : []),
  ]);
  const table = useDataTable({ columns, data: rows, url, defaultSort: "dimension" });

  return (
    <div className="space-y-4">
      <div>
        <h2 className="type-section-header">Portfolio targets</h2>
        <p className="text-muted-foreground">
          How many submissions, and how many bound policies, to aim for in a year by line, industry type or
          governing state. The portfolio&apos;s{" "}
          <Link to={`/portfolio/targets?year=${year}`} className="link">
            Targets view
          </Link>{" "}
          shows the mix against them. Changes are logged; they need no approval and do not change any score.
        </p>
      </div>
      <label className="flex items-center gap-2">
        <span className="text-muted-foreground">Year</span>
        <NativeSelect aria-label="Year" value={String(year)} onChange={(event) => url.update({ year: event.target.value })}>
          {[thisYear + 1, thisYear, thisYear - 1].map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </NativeSelect>
      </label>
      {canEdit && (
        <TargetForm year={year} industries={options.data?.industry_types ?? []} lines={options.data?.lines ?? []} onSaved={refresh} />
      )}
      {remove.error && (
        <Notice kind="failed" role="alert">
          The target was not removed: {remove.error.message}
        </Notice>
      )}
      <DataTable
        table={table}
        label={`Portfolio targets for ${year}`}
        error={targets.isError ? `Could not load the targets: ${targets.error.message}` : null}
        empty={targets.isLoading ? "Loading…" : `No targets for ${year} yet.`}
      />
    </div>
  );
}

function TargetForm({
  year,
  industries,
  lines,
  onSaved,
}: {
  year: number;
  industries: { key: string; name: string }[];
  lines: string[];
  onSaved: () => void;
}) {
  const [dimension, setDimension] = useState<Dimension>("line");
  const [key, setKey] = useState("");
  const [measure, setMeasure] = useState<Measure>("submissions");
  const [count, setCount] = useState("");
  const save = useMutation({
    mutationFn: () => api.setPortfolioTarget({ year, dimension, key: key.trim(), measure, target: Number(count) }),
    onSuccess: () => {
      setCount("");
      onSaved();
    },
  });
  const valid = key.trim() !== "" && count !== "" && Number.isInteger(Number(count)) && Number(count) >= 0;
  function submit(event: FormEvent) {
    event.preventDefault();
    if (valid) save.mutate();
  }
  return (
    <form onSubmit={submit} className="space-y-2 rounded-lg border p-3" aria-label="Set a target">
      <div className="flex flex-wrap items-end gap-2">
        <label className="space-y-1">
          <span className="block text-xs text-faint">By</span>
          <NativeSelect
            aria-label="By"
            value={dimension}
            onChange={(event) => {
              setDimension(event.target.value as Dimension);
              setKey("");
            }}
          >
            {DIMENSIONS.map((d) => (
              <option key={d.value} value={d.value}>
                {d.label}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-faint">For</span>
          {dimension === "state" ? (
            <Input
              aria-label="For"
              placeholder="TX"
              maxLength={2}
              className="h-8 w-20 uppercase"
              value={key}
              onChange={(event) => setKey(event.target.value.toUpperCase())}
            />
          ) : (
            <NativeSelect aria-label="For" value={key} onChange={(event) => setKey(event.target.value)}>
              <option value="">Choose…</option>
              {dimension === "line"
                ? lines.map((line) => (
                    <option key={line} value={line}>
                      {label(line)}
                    </option>
                  ))
                : industries.map((i) => (
                    <option key={i.key} value={i.key}>
                      {i.name}
                    </option>
                  ))}
            </NativeSelect>
          )}
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-faint">Counting</span>
          <NativeSelect aria-label="Counting" value={measure} onChange={(event) => setMeasure(event.target.value as Measure)}>
            {MEASURES.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-faint">Target for {year}</span>
          <Input
            aria-label={`Target for ${year}`}
            type="number"
            min={0}
            step={1}
            className="h-8 w-28"
            value={count}
            onChange={(event) => setCount(event.target.value)}
          />
        </label>
        <Button type="submit" size="sm" disabled={!valid || save.isPending}>
          Set the target
        </Button>
        {save.isSuccess && !save.isPending && <Marked kind="done">Saved and logged</Marked>}
      </div>
      <p className="text-xs text-faint">Setting a target that already exists changes it.</p>
      {save.error && (
        <Notice kind="failed" role="alert">
          The target was not saved: {save.error.message}
        </Notice>
      )}
    </form>
  );
}
