import { useQuery } from "@tanstack/react-query";
import {
  ChartColumn,
  Inbox,
  Lightbulb,
  ListChecks,
  MessageSquare,
  Newspaper,
  PackageOpen,
  LogOut,
  ShieldCheck,
  SlidersHorizontal,
  Stamp,
  type LucideIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink, Outlet } from "react-router";

import { SuggestPanel } from "@/components/SuggestPanel";
import { MarkIcon, Marked, Notice } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type ThemeChoice } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PALETTE_CHOICES, THEME_CHOICES, usePalette, useTheme, type PaletteChoice } from "@/lib/theme";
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
  icon: LucideIcon;
  permission?: string;
  unless?: string;
}[] = [
  { to: "/queue", label: "Work queue", icon: ListChecks, permission: "submission:read" },
  { to: "/brief", label: "Brief", icon: Newspaper },
  { to: "/intake", label: "Intake", icon: Inbox, permission: "submission:read" },
  { to: "/clearance", label: "Clearance", icon: ShieldCheck, permission: "submission:read" },
  { to: "/portfolio", label: "Portfolio", icon: ChartColumn, permission: "portfolio:read" },
  { to: "/cuo", label: <CuoNavLabel />, icon: SlidersHorizontal, permission: "config:read" },
  { to: "/approvals", label: <ApprovalsNavLabel />, icon: Stamp, permission: "config:approve" },
  { to: "/ingestion", label: "Ingestion", icon: PackageOpen, permission: "ingestion:manage" },
  { to: "/feedback", label: "Feedback", icon: MessageSquare, permission: "feedback:read", unless: "config:read" },
  { to: "/suggestions", label: "Suggestions", icon: Lightbulb, permission: "suggestion:read", unless: "config:read" },
];

export function AppShell() {
  const { user, signOut } = useAuth();
  const theme = useTheme();
  const [palette, setPalette] = usePalette();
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
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      {/* A sidebar on a wide screen; on a phone, a bar on top and the account at the foot. */}
      <aside className="contents md:sticky md:top-0 md:flex md:h-screen md:w-56 md:shrink-0 md:flex-col md:border-r md:bg-rail">
        <div className="border-b md:flex md:flex-1 md:flex-col md:border-b-0">
          <div className="px-4 pt-4 pb-2 md:pt-5 md:pb-4">
            <p>Underwriting workbench</p>
            <p className="mt-0.5 text-xs text-faint">{user.organisation.name}</p>
          </div>
          <nav aria-label="Main" className="flex gap-1 px-2 pb-2 md:flex-col md:gap-0.5">
            {NAVIGATION.filter(
              ({ permission, unless }) =>
                (!permission || user.permissions.includes(permission)) &&
                !(unless && user.permissions.includes(unless)),
            ).map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2 rounded-md px-2 py-1.5 text-muted-foreground hover:bg-accent hover:text-foreground",
                    isActive && "bg-accent text-foreground",
                  )
                }
              >
                <Icon className="size-4" aria-hidden />
                {label}
                {counts[to] ? (
                  <span
                    aria-label={`${counts[to]} waiting`}
                    className="ml-auto inline-flex items-center gap-1.5 pl-1 text-xs"
                  >
                    <MarkIcon kind="waiting" className="size-3" />
                    {counts[to]}
                  </span>
                ) : null}
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="order-last border-t p-3 md:order-none">
          <p className="truncate">{user.name}</p>
          <p className="truncate text-xs text-faint">
            {user.roles.map((role) => role.name).join(", ")}
          </p>
          <label className="mt-3 block text-xs">
            <span className="mb-1 block text-faint">Theme</span>
            <NativeSelect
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
          <label className="mt-3 block text-xs">
            <span className="mb-1 block text-faint">Palette</span>
            <NativeSelect
              aria-label="Palette"
              value={palette}
              onChange={(event) => setPalette(event.target.value as PaletteChoice)}
            >
              {PALETTE_CHOICES.map((choice) => (
                <option key={choice.value} value={choice.value}>
                  {choice.label}
                </option>
              ))}
            </NativeSelect>
          </label>
          {theme.error && (
            <p role="alert" className="mt-1 text-xs">
              <Marked kind="failed">Your choice was not saved: {theme.error.message}</Marked>
            </p>
          )}
          {canSuggest && (
            <button
              type="button"
              aria-expanded={suggesting}
              onClick={() => setSuggesting((open) => !open)}
              className="mt-3 flex items-center gap-1.5 rounded text-xs text-muted-foreground hover:text-foreground"
            >
              <Lightbulb className="size-3.5" aria-hidden />
              Suggest
            </button>
          )}
          <button
            type="button"
            onClick={signOut}
            className="mt-3 flex items-center gap-1.5 rounded text-xs text-muted-foreground hover:text-foreground"
          >
            <LogOut className="size-3.5" aria-hidden />
            Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-5 md:px-6">
        {fileChanged && (
          <Notice kind="waiting" role="status" className="mb-4">
            {FILE_CHANGED_MESSAGE}
          </Notice>
        )}
        {suggesting && canSuggest && <SuggestPanel onClose={() => setSuggesting(false)} />}
        <Outlet />
      </main>
    </div>
  );
}
