import { useQuery } from "@tanstack/react-query";
import { Inbox, ListChecks, LogOut } from "lucide-react";
import { NavLink, Outlet } from "react-router";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";

// Screens are added here as their milestones land (clearance, referrals, portfolio…).
const NAVIGATION = [
  { to: "/queue", label: "Work queue", icon: ListChecks },
  { to: "/intake", label: "Intake", icon: Inbox },
];

export function AppShell() {
  const { user, signOut } = useAuth();
  // How many emails are waiting for a person, shown beside the intake link.
  const waiting = useQuery({
    queryKey: ["emails", "waiting"],
    queryFn: () => api.emails(["needs_review", "failed"]),
    enabled: user !== null,
    refetchInterval: 30_000,
  });
  if (!user) return null;
  const counts: Record<string, number | undefined> = { "/intake": waiting.data?.needs_review };
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-56 shrink-0 flex-col bg-sidebar text-sidebar-foreground">
        <div className="px-4 py-5">
          <p className="text-sm font-semibold tracking-tight">Underwriting workbench</p>
          <p className="mt-0.5 text-xs text-sidebar-muted">{user.organisation.name}</p>
        </div>
        <nav aria-label="Main" className="flex-1 px-2">
          {NAVIGATION.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2 rounded-md px-2 py-1.5 text-sm text-sidebar-muted hover:bg-sidebar-accent hover:text-sidebar-foreground",
                  isActive && "bg-sidebar-accent text-sidebar-foreground",
                )
              }
            >
              <Icon className="size-4" aria-hidden />
              {label}
              {counts[to] ? (
                <span
                  aria-label={`${counts[to]} waiting`}
                  className="ml-auto rounded-full bg-sidebar-accent px-1.5 text-xs text-sidebar-foreground"
                >
                  {counts[to]}
                </span>
              ) : null}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-white/10 p-3">
          <p className="truncate text-sm font-medium">{user.name}</p>
          <p className="truncate text-xs text-sidebar-muted">
            {user.roles.map((role) => role.name).join(", ")}
          </p>
          <button
            type="button"
            onClick={signOut}
            className="mt-2 flex items-center gap-1.5 rounded text-xs text-sidebar-muted hover:text-sidebar-foreground"
          >
            <LogOut className="size-3.5" aria-hidden />
            Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-6 py-5">
        <Outlet />
      </main>
    </div>
  );
}
