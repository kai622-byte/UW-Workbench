/**
 * The portfolio (docs/screens.md, sections 10 and 12):
 * one filter bar over its views. The bar and each view's own choices live in the address, so a view can be
 * bookmarked or saved by name. Every count opens the work queue with the same filters.
 */

import { useQuery } from "@tanstack/react-query";
import { RotateCcw, SlidersHorizontal, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Navigate, NavLink, useParams } from "react-router";

import { SavedViews, TableToolbar } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type PortfolioQuery } from "@/lib/api";
import { formatDate, label } from "@/lib/format";
import { useUrlState, type UrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { TIER_WORDS } from "../submission/triage";
import { BAR_KEYS, PERIODS, periodRange, useBar } from "./filters";
import { ExposuresView } from "./exposures";
import { OverTimeView } from "./over-time";
import { OverviewView } from "./overview";
import { ProducersView } from "./producers";
import { TargetYear, TargetsView } from "./targets";
import { TeamView } from "./team";

export interface PortfolioView {
  key: string;
  label: string;
  render: (props: { bar: PortfolioQuery; url: UrlState }) => ReactNode;
}

const VIEWS: PortfolioView[] = [
  { key: "overview", label: "Overview", render: (p) => <OverviewView {...p} /> },
  { key: "exposures", label: "Exposures", render: (p) => <ExposuresView {...p} /> },
  { key: "targets", label: "Targets", render: (p) => <TargetsView {...p} /> },
  { key: "team", label: "Team", render: (p) => <TeamView {...p} /> },
  { key: "producers", label: "Producers", render: (p) => <ProducersView {...p} /> },
  { key: "over-time", label: "Over time", render: (p) => <OverTimeView {...p} /> },
];

export function PortfolioPage() {
  const { view } = useParams();
  const url = useUrlState();
  const current = VIEWS.find((v) => v.key === view);
  const { bar, ready } = useBar(url);
  const search = url.params.toString();
  if (!current) return <Navigate to={{ pathname: "/portfolio/overview", search }} replace />;
  return (
    <div className="space-y-4">
      <h1 className="type-page-title">Portfolio</h1>
      <nav aria-label="Portfolio views" className="flex flex-wrap gap-0.5">
        {VIEWS.map((v) => (
          <NavLink
            key={v.key}
            to={{ pathname: `/portfolio/${v.key}`, search }}
            className={({ isActive }) =>
              cn(
                "rounded-md px-3 py-2",
                isActive ? "bg-accent font-semibold text-foreground" : "text-body hover:bg-accent/60 hover:text-foreground",
              )
            }
          >
            {v.label}
          </NavLink>
        ))}
      </nav>
      <FilterBar url={url} targets={current.key === "targets"} />
      <div className="animate-enter" key={current.key}>
        {ready ? current.render({ bar, url }) : <Working>Loading the portfolio</Working>}
      </div>
    </div>
  );
}

/** The portfolio's filter bar; the Operations page shares it (`screen` names whose saved
 * views it offers, none when the screen has none). */
export function FilterBar({
  url,
  screen = "portfolio",
  targets = false,
}: {
  url: UrlState;
  screen?: "portfolio" | null;
  targets?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const { get, update } = url;
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const o = options.data;
  const broker = get("broker");
  const segment = get("segment");
  const start = o && periodRange("", "", "", new Date(`${o.today}T12:00:00Z`)).effective_from;
  const keys = targets ? BAR_KEYS.filter((key) => !["period", "from", "to"].includes(key)) : BAR_KEYS;
  const filtered = keys.some((key) => get(key));
  const set = (changes: Record<string, string>) => update({ ...changes, page: "" });
  const forBroker = (item: { broker_id: string }) => !broker || item.broker_id === broker;
  const filters: {
    key: string;
    title: string;
    all: string;
    options: { id: string; name: string }[] | undefined;
    clear?: Record<string, string>;
  }[] = [
    { key: "broker", title: "Broker", all: "All brokers", options: o?.brokers, clear: { producer: "", office: "" } },
    { key: "office", title: "Office", all: "All offices", options: o?.offices.filter(forBroker) },
    { key: "producer", title: "Producer", all: "All producers", options: o?.producers.filter(forBroker) },
    {
      key: "segment", title: "Segment", all: "All segments",
      options: o?.segments.map((id) => ({ id, name: id })), clear: { industry_type: "" },
    },
    {
      key: "industry_type", title: "Industry type", all: "All industry types",
      options: [
        ...(o?.industry_types.filter((i) => !segment || i.segment === segment).map((i) => ({ id: i.key, name: i.name })) ?? []),
        { id: "unknown", name: "Unknown industry type" },
      ],
    },
    {
      key: "state", title: "Governing state", all: "All states",
      options: [...(o?.states.map((id) => ({ id, name: id })) ?? []), { id: "unknown", name: "Unknown state" }],
    },
    {
      key: "tier", title: "Tier", all: "Any tier",
      options: [
        ...(["preferred", "considered", "na", "undesirable", "none"] as const).map((id) => ({ id, name: TIER_WORDS[id] })),
        { id: "not_triaged", name: "No tier recorded" },
      ],
    },
    {
      key: "stage", title: "Stage", all: "Any stage",
      options: [{ id: "open", name: "Open" }, ...(o?.stages.map((id) => ({ id, name: label(id) })) ?? [])],
    },
  ];
  const active = filters.filter((filter) => get(filter.key));
  return (
    <div className="space-y-2">
      <TableToolbar actions={screen ? <SavedViews screen={screen} url={url} /> : undefined}>
        {targets ? <TargetYear url={url} today={o?.today} /> : (
          <NativeSelect
            aria-label="Effective date"
            value={get("period")}
            onChange={(event) => set({ period: event.target.value })}
          >
            {PERIODS.map((p) => (
              <option key={p.value} value={p.value}>
                {!p.value && start ? `Effective ${formatDate(start)} onward` : p.label}
              </option>
            ))}
          </NativeSelect>
        )}
        {!targets && get("period") === "custom" && (
          <>
            <Input
              type="date"
              aria-label="Effective from"
              className="h-8 w-40"
              value={get("from")}
              onChange={(event) => set({ from: event.target.value })}
            />
            <Input
              type="date"
              aria-label="Effective to"
              className="h-8 w-40"
              value={get("to")}
              onChange={(event) => set({ to: event.target.value })}
            />
          </>
        )}
        <NativeSelect
          aria-label="Underwriter"
          value={get("underwriter")}
          onChange={(event) => set({ underwriter: event.target.value })}
        >
          <option value="">All underwriters</option>
          <option value="unassigned">Unassigned</option>
          {o?.underwriters.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Line of business"
          value={get("line")}
          onChange={(event) => set({ line: event.target.value })}
        >
          <option value="">All lines</option>
          {o?.lines.map((line) => (
            <option key={line} value={line}>
              {label(line)}
            </option>
          ))}
        </NativeSelect>
        <Button variant="outline" size="sm" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          <SlidersHorizontal aria-hidden />
          More filters{active.length > 0 && ` (${active.length})`}
        </Button>
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => set(Object.fromEntries(keys.map((key) => [key, ""])))}
          >
            <RotateCcw aria-hidden />
            Reset
          </Button>
        )}
      </TableToolbar>
      {expanded ? (
        <div role="group" aria-label="More filters" className="flex flex-wrap gap-2 animate-enter">
          {filters.map((filter) => (
            <NativeSelect
              key={filter.key}
              aria-label={filter.title}
              value={get(filter.key)}
              onChange={(event) => set({ ...filter.clear, [filter.key]: event.target.value })}
            >
              <option value="">{filter.all}</option>
              {filter.options?.map((option) => (
                <option key={option.id} value={option.id}>{option.name}</option>
              ))}
            </NativeSelect>
          ))}
        </div>
      ) : active.length > 0 && (
        <div role="group" aria-label="Active filters" className="flex flex-wrap gap-2">
          {active.map((filter) => {
            const value = filter.options?.find((x) => x.id === get(filter.key))?.name ?? "unknown";
            return (
              <Button
                key={filter.key}
                variant="outline"
                size="sm"
                aria-label={`Remove ${filter.title} filter, ${value}`}
                onClick={() => set({ [filter.key]: "" })}
                className="h-auto max-w-full whitespace-normal"
              >
                {filter.title} · {value}<X aria-hidden />
              </Button>
            );
          })}
        </div>
      )}
      {options.isError && (
        <Notice kind="failed" role="alert">
          Could not load the filters: {options.error.message}
        </Notice>
      )}
    </div>
  );
}
