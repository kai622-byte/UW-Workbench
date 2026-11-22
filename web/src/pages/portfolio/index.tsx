/**
 * The portfolio (docs/screens.md, sections 10 and 12; `m2g-portfolio`, `m5g-portfolio`):
 * one filter bar over its views. The bar and each view's own choices live in the address, so a view can be
 * bookmarked or saved by name. Every count opens the work queue with the same filters.
 */

import { useQuery } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import type { ReactNode } from "react";
import { Navigate, NavLink, useParams } from "react-router";

import { SavedViews } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type PortfolioQuery } from "@/lib/api";
import { label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { TIER_WORDS } from "../submission/triage";
import { BAR_KEYS, barQuery, PERIODS } from "./filters";
import { ExposuresView } from "./exposures";
import { OverTimeView } from "./over-time";
import { OverviewView } from "./overview";
import { ProducersView } from "./producers";
import { TargetsView } from "./targets";
import { TeamView } from "./team";

type UrlState = ReturnType<typeof useUrlState>;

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

/** The filter bar as the API reads it, its periods counted from the organisation's
 * today (`app.clock`), which the filter options carry. */
export function useBar(url: UrlState): { bar: PortfolioQuery; ready: boolean } {
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const today = options.data ? new Date(`${options.data.today}T12:00:00Z`) : undefined;
  return { bar: barQuery(url, today), ready: !options.isPending };
}

export function PortfolioPage() {
  const { view } = useParams();
  const url = useUrlState();
  const current = VIEWS.find((v) => v.key === view);
  const { bar, ready } = useBar(url);
  if (!current) return <Navigate to={`/portfolio/overview${window.location.search}`} replace />;
  const search = url.params.toString();
  return (
    <div className="space-y-4">
      <h1 className="type-page-title">Portfolio</h1>
      <FilterBar url={url} />
      <nav aria-label="Portfolio views" className="flex flex-wrap gap-0.5">
        {VIEWS.map((v) => (
          <NavLink
            key={v.key}
            to={`/portfolio/${v.key}${search ? `?${search}` : ""}`}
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
      <div className="animate-enter" key={current.key}>
        {ready ? current.render({ bar, url }) : <Working>Loading the portfolio</Working>}
      </div>
    </div>
  );
}

/** The portfolio's filter bar; the Operations page shares it (`screen` names whose saved
 * views it offers, none when the screen has none). */
export function FilterBar({ url, screen = "portfolio" }: { url: UrlState; screen?: "portfolio" | null }) {
  const { get, update } = url;
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const o = options.data;
  const broker = get("broker");
  const producers = o?.producers.filter((p) => !broker || p.broker_id === broker) ?? [];
  const offices = o?.offices.filter((p) => !broker || p.broker_id === broker) ?? [];
  const filtered = BAR_KEYS.some((key) => get(key));
  const set = (changes: Record<string, string>) => update({ ...changes, page: "" });
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <NativeSelect
          aria-label="Effective date"
          value={get("period")}
          onChange={(event) => set({ period: event.target.value })}
        >
          {PERIODS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </NativeSelect>
        {get("period") === "custom" && (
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
          aria-label="Assigned to"
          value={get("underwriter")}
          onChange={(event) => set({ underwriter: event.target.value })}
        >
          <option value="">Anyone</option>
          <option value="unassigned">Unassigned</option>
          {o?.underwriters.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Broker"
          value={broker}
          onChange={(event) => set({ broker: event.target.value, producer: "", office: "" })}
        >
          <option value="">All brokers</option>
          {o?.brokers.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Office"
          value={get("office")}
          onChange={(event) => set({ office: event.target.value })}
        >
          <option value="">All offices</option>
          {offices.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Producer"
          value={get("producer")}
          onChange={(event) => set({ producer: event.target.value })}
        >
          <option value="">All producers</option>
          {producers.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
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
        <NativeSelect
          aria-label="Segment"
          value={get("segment")}
          onChange={(event) => set({ segment: event.target.value, industry_type: "" })}
        >
          <option value="">All segments</option>
          {o?.segments.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label="Industry type"
          value={get("industry_type")}
          onChange={(event) => set({ industry_type: event.target.value })}
        >
          <option value="">All industry types</option>
          {o?.industry_types
            .filter((i) => !get("segment") || i.segment === get("segment"))
            .map((i) => (
              <option key={i.key} value={i.key}>
                {i.name}
              </option>
            ))}
          <option value="unknown">Unknown industry type</option>
        </NativeSelect>
        <NativeSelect
          aria-label="Governing state"
          value={get("state")}
          onChange={(event) => set({ state: event.target.value })}
        >
          <option value="">All states</option>
          {o?.states.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
          <option value="unknown">Unknown state</option>
        </NativeSelect>
        <NativeSelect
          aria-label="Tier"
          value={get("tier")}
          onChange={(event) => set({ tier: event.target.value })}
        >
          <option value="">Any tier</option>
          {(["attractive", "caution", "adverse", "none"] as const).map((tier) => (
            <option key={tier} value={tier}>
              {TIER_WORDS[tier]}
            </option>
          ))}
          <option value="not_triaged">Not yet triaged</option>
        </NativeSelect>
        <NativeSelect
          aria-label="Stage"
          value={get("stage")}
          onChange={(event) => set({ stage: event.target.value })}
        >
          <option value="">Any stage</option>
          <option value="open">Open</option>
          {o?.stages.map((s) => (
            <option key={s} value={s}>
              {label(s)}
            </option>
          ))}
        </NativeSelect>
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => set(Object.fromEntries(BAR_KEYS.map((key) => [key, ""])))}
          >
            <RotateCcw aria-hidden />
            Reset
          </Button>
        )}
        {screen && (
          <span className="ml-auto">
            <SavedViews screen={screen} url={url} />
          </span>
        )}
      </div>
      {options.isError && (
        <Notice kind="failed" role="alert">
          Could not load the filters: {options.error.message}
        </Notice>
      )}
    </div>
  );
}
