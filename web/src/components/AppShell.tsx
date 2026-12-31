import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Lightbulb, LogOut } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, Outlet } from "react-router";

import { SpokenChange } from "@/components/what-changed";
import { NextBar } from "@/components/next";
import { SuggestPanel } from "@/components/SuggestPanel";
import { Button } from "@/components/ui/button";
import { Marked, Notice, TierLegend, WaitingCount, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Switch } from "@/components/ui/switch";
import { api, type Me, type ThemeChoice } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { showNextStep, useKnowsWay } from "@/lib/knows-way";
import { NEEDS_YOU, needsCount, useNeedsYou } from "@/lib/needs-you";
import { saveStartPage, startPage, startPages } from "@/lib/start-page";
import { THEME_CHOICES, useTheme } from "@/lib/theme";
import { FILE_CHANGED_MESSAGE } from "@/lib/api";
import { useFileChanged, useForgetChange } from "@/lib/open-file";
import { cn } from "@/lib/utils";
import { ApprovalsNavLabel } from "@/pages/Approvals";
import { briefWaits, STANDING_SWITCH, useStandingSwitch, useTodaysBrief } from "@/pages/Brief";
import { CuoNavLabel } from "@/pages/cuo";

// Main navigation. An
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
  { to: "/operations", label: "Operations", permission: "operations:read" },
  { to: "/cuo", label: <CuoNavLabel />, permission: "config:read" },
  { to: "/approvals", label: <ApprovalsNavLabel />, permission: "config:approve" },
  { to: "/ingestion", label: "Ingestion", permission: "ingestion:manage" },
  { to: "/factors", label: "Factors", permission: "factors:load" }, // the pricing actuary's
  { to: "/outcome-imports", label: "Outcome imports", permission: "outcome:import" },
  { to: "/feedback", label: "Feedback", permission: "feedback:read", unless: "config:read" },
  { to: "/suggestions", label: "Suggestions", permission: "suggestion:read", unless: "config:read" },
];

export function AppShell() {
  const { user } = useAuth();
  const theme = useTheme();
  const [suggesting, setSuggesting] = useState(false);
  const fileChanged = useFileChanged();
  useForgetChange();
  const { justOff } = useKnowsWay(user);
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
    queryFn: api.clearanceWaitingCount,
    enabled: readsSubmissions,
    refetchInterval: 30_000,
  });
  const needs = useNeedsYou(user);
  const client = useQueryClient();
  // This hears a person's request end, not the job that the request may have started. A page
  // that watches a job to its end asks for the number itself (`refresh` in
  // `pages/submission/ai-check.tsx`); without that the number can be 30 seconds old.
  useEffect(() => client.getMutationCache().subscribe(event => {
    if (event.type === "updated" && (event.action.type === "success" || event.action.type === "error")) {
      const refetchType = document.visibilityState === "hidden" ? "none" : "active";
      // The page's own `onSuccess` may have asked already: that request is enough.
      void client.invalidateQueries({ queryKey: NEEDS_YOU, refetchType }, { cancelRefetch: false });
    }
  }), [client]);
  // Today's brief, written and not yet opened, waits on the reader.
  const brief = useTodaysBrief(user !== null);
  if (!user) return null;
  const counts: Record<string, number | undefined> = {
    "/intake": waiting.data?.needs_review,
    "/clearance": flags.data,
    "/brief": briefWaits(brief.data) ? 1 : undefined,
  };
  const canSuggest = user.permissions.includes("suggestion:give");
  // Controls on the top bar: chrome text with the muted chrome outline. no token yet:
  // their hover is the chrome text at 10% (hover:bg-chrome-foreground/10).
  const barButton =
    "inline-flex h-8 items-center gap-1.5 rounded-md border border-chrome-muted px-3 text-xs font-medium text-chrome-foreground hover:bg-chrome-foreground/10";
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex min-h-[52px] flex-wrap items-center gap-x-2 gap-y-1 bg-chrome px-4 py-2 text-chrome-foreground sm:gap-x-4 md:px-6">
        <p className="text-sm font-medium">
          <span className="hidden sm:inline">Underwriting workbench</span>
          <span className="sm:hidden">Workbench</span>
        </p>
        <span aria-hidden className="hidden h-5 w-px bg-chrome-muted/50 lg:block" />
        <p className="hidden text-sm text-chrome-muted lg:block">{user.organisation.name}</p>
        <div className="order-last w-full sm:order-none sm:ml-auto sm:w-auto">
          <StandingSwitchControl />
        </div>
        <div className="ml-auto flex min-w-0 items-center gap-2 sm:ml-0 sm:gap-3">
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
          <AccountSettings user={user} key={user.id} />
        </div>
      </header>
      {justOff && (
        <p role="status" className="px-4 pt-4 md:px-6">
          You know the way now, so the “Next” labels are off. You can switch them on again in your menu.
        </p>
      )}
      {theme.error && (
        <p role="alert" className="w-full px-4 pt-4 text-xs md:px-6">
          <Marked kind="failed">Your choice was not saved: {theme.error.message}</Marked>
        </p>
      )}
      <div className="flex w-full flex-1 flex-col gap-3 p-4 md:flex-row md:gap-6 md:p-6">
        {/* The menu, on the ground, with the key to a line's colour at its foot: down the side
            on a wide screen, wrapped on a phone. */}
        <div className="flex flex-col gap-2 md:sticky md:gap-4 md:top-6 md:w-max md:max-w-[200px] md:shrink-0 md:self-start">
          <nav aria-label="Main" className="flex flex-wrap gap-0.5 md:flex-col md:flex-nowrap">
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
                    "flex items-center gap-1 rounded-md px-2 py-1.5 md:gap-2.5 md:px-3 md:py-2 hover:bg-accent/60 hover:text-foreground",
                    isActive ? "bg-accent font-semibold text-foreground" : "text-body",
                  )
                }
              >
                <span>{label}</span>
                {to === "/queue" ? needs.data?.on && <NeedsCount count={needsCount(needs.data.files)} />
                  : counts[to] ? <WaitingCount count={counts[to]} aria-label={`${counts[to]} waiting`} /> : null}
              </NavLink>
            ))}
          </nav>
          {readsSubmissions && <TierLegend className="px-2 md:px-3" />}
        </div>
        <main className="min-w-0 flex-1">
          {fileChanged && (
            <Notice kind="waiting" role="status" className="mb-6">
              {FILE_CHANGED_MESSAGE}
            </Notice>
          )}
          {suggesting && canSuggest && <SuggestPanel onClose={() => setSuggesting(false)} />}
          <Outlet />
          <SpokenChange />
          <NextBar />
        </main>
      </div>
    </div>
  );
}

/** How many files need the reader. When there is one more, the number fades in once. */
function NeedsCount({ count }: { count: number }) {
  const [last, setLast] = useState({ count, rose: false });
  if (count !== last.count) setLast({ count, rose: count > last.count });
  if (!count) return null;
  return <WaitingCount key={count} count={count} aria-label={count === 1 ? "1 file needs you" : `${count} files need you`}
    className={last.rose ? "animate-[appear_700ms_ease-out]" : undefined} />;
}

function AccountSettings({ user }: { user: Me }) {
  const { signOut } = useAuth();
  const { labels } = useKnowsWay(user);
  const theme = useTheme();
  const ref = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [home, setHome] = useState(() => startPage(user));
  const [error, setError] = useState(false);
  const choices = startPages(user);

  useEffect(() => {
    if (!open) return;
    function closeOutside(event: Event) {
      if (!ref.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("focusin", closeOutside);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("focusin", closeOutside);
    };
  }, [open]);

  return (
    <div
      ref={ref}
      className="relative min-w-0"
      onKeyDown={(event) => {
        if (open && event.key === "Escape") {
          setOpen(false);
          trigger.current?.focus();
        }
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-label={`Account settings for ${user.name}`}
        aria-expanded={open}
        aria-controls={open ? "account-settings" : undefined}
        className="flex max-w-full items-center gap-1 rounded-md px-1 py-0.5 text-right text-xs hover:bg-chrome-foreground/10"
        onClick={() => setOpen(!open)}
      >
        <span className="min-w-0 max-w-32 sm:max-w-60">
          <span className="block truncate font-medium">{user.name}</span>
          <span className="block truncate text-chrome-muted">{user.roles.map((role) => role.name).join(", ")}</span>
        </span>
        <ChevronDown aria-hidden className="size-4 shrink-0" />
      </button>
      {open && (
        <div
          id="account-settings"
          className="absolute right-0 z-40 mt-2 w-72 max-w-[calc(100vw-2rem)] animate-enter space-y-3 rounded-lg border bg-card p-4 text-foreground"
        >
          <div className="break-words">
            <p className="type-value">{user.name}</p>
            <p className="type-label">{user.roles.map((role) => role.name).join(", ")}</p>
            <p className="type-label">{user.organisation.name}</p>
          </div>
          {choices.length > 1 && (
            <div className="space-y-1">
              <label className="type-label" htmlFor="start-page">Start page on this browser</label>
              <NativeSelect
                id="start-page"
                value={home}
                onChange={(event) => {
                  const page = event.target.value;
                  const saved = saveStartPage(user, page);
                  setError(!saved);
                  if (saved) setHome(page);
                }}
              >
                {choices.map(({ path, label }) => <option key={path} value={path}>{label}</option>)}
              </NativeSelect>
              {error && <Notice kind="failed" role="alert">This browser could not save your start page.</Notice>}
            </div>
          )}
          {user.permissions.includes("submission:read") && (
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="next-labels" className="type-label">Show the next step on this browser</label>
              <Switch id="next-labels" checked={labels} onCheckedChange={(on) => showNextStep(user, on)} />
            </div>
          )}
          <div className="space-y-1">
            <label className="type-label" htmlFor="theme">Theme</label>
            <NativeSelect
              id="theme"
              value={theme.choice}
              onChange={(event) => theme.setChoice(event.target.value as ThemeChoice)}
            >
              {THEME_CHOICES.map((choice) => (
                <option key={choice.value} value={choice.value}>{choice.label}</option>
              ))}
            </NativeSelect>
          </div>
          <Button variant="outline" size="sm" onClick={signOut}>
            <LogOut className="size-3.5" aria-hidden />
            Sign out
          </Button>
        </div>
      )}
    </div>
  );
}

/**
 * "File status and follow-ups" on the top bar (docs/screens.md, "The shell"): a switch for
 * a person who may change it, for the whole organisation, and the plain words "on" or
 * "off" for everyone else. Switching off asks once, in place, since it is for everyone;
 * switching on does not ask. Either acts at once, so the brief, the follow-ups and the
 * tick's numbers are read again.
 */
function StandingSwitchControl() {
  const queryClient = useQueryClient();
  const found = useStandingSwitch();
  const [asking, setAsking] = useState(false);
  const control = useRef<HTMLButtonElement>(null);
  const change = useMutation({
    mutationFn: (on: boolean) => api.setStandingSwitch(on),
    onSuccess: (next) => {
      setAsking(false);
      queryClient.setQueryData(STANDING_SWITCH, next);
      for (const key of [["brief"], ["follow-ups"], ["follow-up"], ["file-follow-up"], ["tick", "settings"]]) {
        void queryClient.invalidateQueries({ queryKey: key });
      }
      control.current?.focus();
    },
  });
  // Close the question (or a failure) and give focus back to the switch.
  const close = () => {
    setAsking(false);
    change.reset();
    control.current?.focus();
  };
  if (!found.data) return null;
  const { label, on, can_change: canChange, organisation } = found.data;
  if (!canChange) {
    return (
      <p className="text-xs text-chrome-muted" data-standing-switch={on ? "on" : "off"}>
        {label}: <span className="font-medium text-chrome-foreground">{on ? "on" : "off"}</span>
      </p>
    );
  }
  const open = asking || change.isError;
  return (
    <div className="relative">
      <div className="inline-flex items-center gap-2 text-xs text-chrome-muted">
        <span id="standing-switch-label">{label}</span>
        <Switch
          ref={control}
          tone="chrome"
          aria-labelledby="standing-switch-label"
          aria-controls={open ? "standing-switch-question" : undefined}
          checked={on}
          disabled={change.isPending}
          onCheckedChange={(next) => (next ? change.mutate(true) : setAsking(true))}
        />
        <span aria-hidden className="w-5 text-chrome-foreground">
          {on ? "on" : "off"}
        </span>
      </div>
      {open && (
        <div
          id="standing-switch-question"
          role="group"
          aria-label="Switch off file status and follow-ups"
          onKeyDown={(event) => {
            if (event.key === "Escape" && !change.isPending) close();
          }}
          className="absolute top-full left-0 z-20 mt-2 w-[min(20rem,calc(100vw-2rem))] space-y-3 rounded-lg border bg-card p-4 text-sm text-foreground animate-enter md:right-0 md:left-auto"
        >
          {asking && (
            <>
              <p>
                Switch off for everyone at {organisation}? Follow-ups prepared and not yet copied are withdrawn, and
                the brief stops saying where files stand.
              </p>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" onClick={() => change.mutate(false)} disabled={change.isPending}>
                  {change.isPending ? <Working>Switching off</Working> : "Switch off"}
                </Button>
                {/* The question opens on the choice that changes nothing. */}
                <Button size="sm" variant="ghost" onClick={close} disabled={change.isPending} autoFocus>
                  Keep it on
                </Button>
              </div>
            </>
          )}
          {change.isError && (
            <>
              <Notice kind="failed" role="alert">
                Not changed: {change.error.message}
              </Notice>
              {!asking && (
                <Button size="sm" variant="ghost" onClick={close} autoFocus>
                  Close
                </Button>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
