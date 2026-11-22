import { useQuery } from "@tanstack/react-query";
import { Lightbulb, LogOut } from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink, Outlet } from "react-router";

import { SuggestPanel } from "@/components/SuggestPanel";
import { Marked, Notice, WaitingCount } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type ThemeChoice } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { THEME_CHOICES, useTheme } from "@/lib/theme";
import { FILE_CHANGED_MESSAGE } from "@/lib/api";
import { useFileChanged } from "@/lib/open-file";
import { cn } from "@/lib/utils";
import { ApprovalsNavLabel } from "@/pages/Approvals";
import { briefWaits, useTodaysBrief } from "@/pages/Brief";
import { CuoNavLabel } from "@/pages/cuo";

// Screens are added here as their lanes land (clearance, portfolio…), one line each. An
// entry with a permission shows only to people whose roles hold it; one with `unless`
// is left out for people who reach the same list another way (inside the configuration
// owner's view).
const NAVIGATION: {
  to: string;
  label: ReactNode;
  permission?: string;
  unless?: string;
}[] = [
  { to: "/queue", label: "Work queue", permission: "submission:read" },
  { to: "/brief", label: "Brief" },
  { to: "/intake", label: "Intake", permission: "submission:read" },
  { to: "/clearance", label: "Clearance", permission: "submission:read" },
  { to: "/portfolio", label: "Portfolio", permission: "portfolio:read" },
  { to: "/operations", label: "Operations", permission: "operations:read" }, // m5g
  { to: "/cuo", label: <CuoNavLabel />, permission: "config:read" },
  { to: "/approvals", label: <ApprovalsNavLabel />, permission: "config:approve" },
  { to: "/ingestion", label: "Ingestion", permission: "ingestion:manage" },
  { to: "/factors", label: "Factors", permission: "factors:load" }, // m5d: the pricing actuary's
  { to: "/outcome-imports", label: "Outcome imports", permission: "outcome:import" }, // m5e
  { to: "/feedback", label: "Feedback", permission: "feedback:read", unless: "config:read" },
  { to: "/suggestions", label: "Suggestions", permission: "suggestion:read", unless: "config:read" },
];

export function AppShell() {
  const { user, signOut } = useAuth();
  const theme = useTheme();
  const [suggesting, setSuggesting] = useState(false);
  const fileChanged = useFileChanged();
  const readsSubmissions = user?.permissions.includes("submission:read") ?? false;
  // How many emails are waiting for a person, shown beside the intake link.
  const waiting = useQuery({
    queryKey: ["emails", "waiting"],
    queryFn: () => api.emails(["needs_review", "failed"]),
    enabled: readsSubmissions,
    refetchInterval: 30_000,
  });
  // How many clearance flags wait on a person, beside the clearance link.
  const flags = useQuery({
    queryKey: ["clearance", "waiting-count"],
    queryFn: () => api.clearanceQueue({ tab: "waiting", page_size: 1 }),
    enabled: readsSubmissions,
    refetchInterval: 30_000,
  });
  // Today's brief, written and not yet opened, waits on the reader.
  const brief = useTodaysBrief(user !== null);
  if (!user) return null;
  const counts: Record<string, number | undefined> = {
    "/intake": waiting.data?.needs_review,
    "/clearance": flags.data?.tabs?.find((t) => t.key === "waiting")?.count,
    "/brief": briefWaits(brief.data) ? 1 : undefined,
  };
  const canSuggest = user.permissions.includes("suggestion:give");
  // Controls on the top bar: chrome text with the muted chrome outline. no token yet:
  // their hover is the chrome text at 10% (hover:bg-chrome-foreground/10).
  const barButton =
    "inline-flex h-8 items-center gap-1.5 rounded-md border border-chrome-muted px-3 text-xs font-medium text-chrome-foreground hover:bg-chrome-foreground/10";
  return (
    <div className="flex min-h-screen flex-col">
      {/* The top bar: the product and organisation; the person and their account controls. */}
      <header className="flex min-h-[52px] flex-wrap items-center gap-x-4 gap-y-2 bg-chrome px-4 py-2 text-chrome-foreground md:px-6">
        <p className="text-sm font-medium">Underwriting workbench</p>
        <span aria-hidden className="hidden h-5 w-px bg-chrome-muted/50 sm:block" />
        <p className="text-sm text-chrome-muted">{user.organisation.name}</p>
        <div className="flex w-full flex-wrap items-center gap-x-3 gap-y-2 md:w-auto md:flex-1 md:justify-end">
          <div className="min-w-0 leading-4 md:text-right">
            <p className="truncate text-xs font-medium">{user.name}</p>
            <p className="truncate text-xs text-chrome-muted">{user.roles.map((role) => role.name).join(", ")}</p>
          </div>
          <label className="inline-flex items-center gap-2 text-xs text-chrome-muted">
            Theme
            <NativeSelect
              tone="chrome"
              className="w-44"
              aria-label="Theme"
              value={theme.choice}
              onChange={(event) => theme.setChoice(event.target.value as ThemeChoice)}
            >
              {THEME_CHOICES.map((choice) => (
                <option key={choice.value} value={choice.value}>
                  {choice.label}
                </option>
              ))}
            </NativeSelect>
          </label>
          {canSuggest && (
            <button
              type="button"
              aria-expanded={suggesting}
              onClick={() => setSuggesting((open) => !open)}
              className={barButton}
            >
              <Lightbulb className="size-3.5" aria-hidden />
              Suggest
            </button>
          )}
          <button type="button" onClick={signOut} className={barButton}>
            <LogOut className="size-3.5" aria-hidden />
            Sign out
          </button>
        </div>
      </header>
      {theme.error && (
        <p role="alert" className="w-full px-4 pt-4 text-xs md:px-6">
          <Marked kind="failed">Your choice was not saved: {theme.error.message}</Marked>
        </p>
      )}
      <div className="flex w-full flex-1 flex-col gap-4 p-4 md:flex-row md:gap-6 md:p-6">
        {/* The menu, on the ground: down the side on a wide screen, wrapped on a phone. */}
        <nav
          aria-label="Main"
          className="flex flex-wrap gap-0.5 md:sticky md:top-6 md:w-max md:max-w-[200px] md:shrink-0 md:flex-col md:flex-nowrap md:self-start"
        >
          {NAVIGATION.filter(
            ({ permission, unless }) =>
              (!permission || user.permissions.includes(permission)) &&
              !(unless && user.permissions.includes(unless)),
          ).map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2.5 rounded-md px-3 py-2 hover:bg-accent/60 hover:text-foreground",
                  isActive ? "bg-accent font-semibold text-foreground" : "text-body",
                )
              }
            >
              <span>{label}</span>
              {counts[to] ? <WaitingCount count={counts[to]} aria-label={`${counts[to]} waiting`} /> : null}
            </NavLink>
          ))}
        </nav>
        <main className="min-w-0 flex-1">
          {fileChanged && (
            <Notice kind="waiting" role="status" className="mb-6">
              {FILE_CHANGED_MESSAGE}
            </Notice>
          )}
          {suggesting && canSuggest && <SuggestPanel onClose={() => setSuggesting(false)} />}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
