/**
 * The portfolio (docs/screens.md, section 10; `m2g-portfolio`): one filter bar over five
 * views. The bar and each view's own choices live in the address, so a view can be
 * bookmarked or saved by name. Every count opens the work queue with the same filters.
 */

import { useQuery } from "@tanstack/react-query";
import { RotateCcw } from "lucide-react";
import type { ReactNode } from "react";
import { Navigate, NavLink, useParams } from "react-router";

import { SavedViews } from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type PortfolioQuery } from "@/lib/api";
import { label } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { TIER_WORDS } from "../submission/triage";
import { BAR_KEYS, barQuery, PERIODS } from "./filters";
import { ExposuresView } from "./exposures";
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
];

export function PortfolioPage() {
  const { view } = useParams();
  const url = useUrlState();
  const current = VIEWS.find((v) => v.key === view);
  if (!current) return <Navigate to={`/portfolio/overview${window.location.search}`} replace />;
  const bar = barQuery(url);
  const search = url.params.toString();
  return (
    <div className="space-y-4">
      <h1 className="text-xl tracking-tight">Portfolio</h1>
      <FilterBar url={url} />
      <nav aria-label="Portfolio views" className="flex flex-wrap gap-1 border-b">
        {VIEWS.map((v) => (
          <NavLink
            key={v.key}
            to={`/portfolio/${v.key}${search ? `?${search}` : ""}`}
            className={({ isActive }) =>
              cn(
                "-mb-px rounded-t-md px-3 py-1.5",
                isActive
                  ? "border border-b-0 bg-accent text-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )
            }
          >
            {v.label}
          </NavLink>
        ))}
      </nav>
      <div className="animate-enter" key={current.key}>
        {current.render({ bar, url })}
      </div>
    </div>
  );
}

function FilterBar({ url }: { url: UrlState }) {
  const { get, update } = url;
  const options = useQuery({ queryKey: ["portfolio", "filters"], queryFn: api.portfolioFilters });
  const o = options.data;
  const broker = get("broker");
  const producers = o?.producers.filter((p) => !broker || p.broker_id === broker) ?? [];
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
          onChange={(event) => set({ broker: event.target.value, producer: "" })}
        >
          <option value="">All brokers</option>
          {o?.brokers.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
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
        <span className="ml-auto">
          <SavedViews screen="portfolio" url={url} />
        </span>
      </div>
      {options.isError && (
        <Notice kind="failed" role="alert">
          Could not load the filters: {options.error.message}
        </Notice>
      )}
    </div>
  );
}
