import { useQuery } from "@tanstack/react-query";
import { BookOpenCheck, ChartNoAxesCombined, ChevronDown, ChevronRight, ClipboardList, UsersRound } from "lucide-react";
import { useId, useState } from "react";
import { useNavigate } from "react-router";

import { Button } from "@/components/ui/button";
import { Notice, Working } from "@/components/ui/marks";
import { Input } from "@/components/ui/input";
import { api, installed, type DevUser } from "@/lib/api";
import { useAuth } from "@/lib/auth";

// These shortcuts describe the demo. Titles come from the organisation's role records.
const shortcuts = [
  { key: "underwriter", icon: ClipboardList, task: "Review and decide on submissions" },
  { key: "underwriting_manager", icon: UsersRound, task: "Assign work and track progress" },
  { key: "configuration_approver", icon: ChartNoAxesCombined, task: "Track results and approve changes" },
  { key: "configuration_owner", icon: BookOpenCheck, task: "Set appetite and portfolio targets" },
];

function roleChoices(users: DevUser[]) {
  const main = shortcuts.flatMap((shortcut) => {
    const user = users.find(({ roles }) => roles.length === 1 && roles[0]?.key === shortcut.key);
    return user ? [{ user, shortcut }] : [];
  });
  const more = users.filter((user) => !main.some((choice) => choice.user === user));
  return { main, more };
}

export function SignInPage() {
  return installed ? <InstalledSignIn /> : <DemoSignIn />;
}

function InstalledSignIn() {
  const { signIn } = useAuth();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);
  const rehearsal = import.meta.env.MODE !== "databricks" && installed === "rehearsal";
  return (
    <div className="flex min-h-dvh flex-col bg-background">
      <header className="flex min-h-[52px] items-center bg-chrome px-6 font-medium text-chrome-foreground">
        Underwriting workbench
      </header>
      <main className="flex flex-1 items-center justify-center p-6">
        <form
          className="w-full max-w-md space-y-4 rounded-lg border bg-card p-6"
          autoComplete="off"
          onSubmit={async (event) => {
            event.preventDefault();
            const proof = new FormData(event.currentTarget).get("proof");
            event.currentTarget.reset();
            setPending(true);
            setError(false);
            try {
              await signIn(String(proof ?? "").trim());
            } catch {
              setError(true);
            } finally {
              setPending(false);
            }
          }}
        >
          <h1 className="type-page-title">{rehearsal ? "Sign in to the rehearsal" : "Sign in to Workbench"}</h1>
          {rehearsal ? (
            <>
              <p className="type-body">Use synthetic records only. Get a one-use code for your account from the Windows launcher or the person who installed Workbench.</p>
              <label className="type-label block space-y-2">
                Sign-in code
                <Input name="proof" type="password" required autoComplete="one-time-code" />
              </label>
            </>
          ) : (
            <p className="type-body">Continue with the work account verified by your organisation.</p>
          )}
          {error && (
            <Notice role="alert" kind="failed">
              {rehearsal ? "Check the code. Each code works once and expires after 15 minutes."
                : "We could not verify your account. Ask IT to check your access."}
            </Notice>
          )}
          <Button type="submit" disabled={pending}>{pending ? "Signing in…" : "Continue"}</Button>
        </form>
      </main>
    </div>
  );
}

function DemoSignIn() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const users = useQuery({ queryKey: ["dev-users"], queryFn: api.devUsers, select: roleChoices });
  const [error, setError] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);
  const { main = [], more = [] } = users.data ?? {};
  const showToggle = main.length > 0 && more.length > 0;

  async function choose(user: DevUser) {
    setError(false);
    setPending(user.email);
    // Leave the previous person's page before the new session can render.
    navigate("/", { replace: true });
    try {
      await signIn(user.email);
    } catch {
      setError(true);
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col bg-background">
      <header className="flex min-h-[52px] items-center gap-3 bg-chrome px-4 text-sm font-medium text-chrome-foreground md:px-6">
        Underwriting workbench
        <span className="border-l border-chrome-muted/50 pl-3 text-chrome-muted">Demo</span>
      </header>
      <main className="flex flex-1 items-center justify-center p-4 sm:p-6">
        <div className="w-full max-w-md rounded-lg border bg-card px-4 py-5 sm:px-6 sm:py-6">
          <h1 className="type-page-title mb-3">Choose a role</h1>
          {users.isPending ? (
            <Working>Loading roles…</Working>
          ) : users.isError || (!main.length && !more.length) ? (
            <div className="space-y-3">
              <Notice kind="failed" role="alert">
                {users.isError ? "We couldn’t load the roles." : "No demo roles are available right now."}
              </Notice>
              <Button variant="outline" disabled={users.isFetching} onClick={() => void users.refetch()}>
                Try again
              </Button>
            </div>
          ) : (
            <>
              {main.map(({ user, shortcut }) => (
                <RoleButton key={user.email} user={user} shortcut={shortcut} pending={pending} choose={choose} />
              ))}
              {showToggle && (
                <button
                  type="button"
                  aria-expanded={expanded}
                  aria-controls="more-roles"
                  disabled={pending !== null}
                  onClick={() => setExpanded(!expanded)}
                  className="mt-1 flex min-h-11 w-full items-center justify-between rounded-md px-2 font-medium text-link hover:bg-accent disabled:text-disabled"
                >
                  More roles
                  <ChevronDown aria-hidden className={expanded ? "size-4 rotate-180" : "size-4"} />
                </button>
              )}
              <div id="more-roles" className="animate-enter" hidden={showToggle && !expanded}>
                {more.map((user) => (
                  <RoleButton key={user.email} user={user} pending={pending} choose={choose} />
                ))}
              </div>
            </>
          )}
          {error && (
            <Notice kind="failed" role="alert" className="mt-3">
              We couldn’t sign you in. Please try again.
            </Notice>
          )}
        </div>
      </main>
    </div>
  );
}

function RoleButton({ user, shortcut, pending, choose }: {
  user: DevUser;
  shortcut?: (typeof shortcuts)[number];
  pending: string | null;
  choose: (user: DevUser) => void;
}) {
  const label = useId();
  const description = useId();
  const signingIn = pending === user.email;
  return (
    <div className="border-b border-subtle py-1 last:border-b-0">
      <button
        type="button"
        aria-labelledby={label}
        aria-describedby={shortcut || signingIn ? description : undefined}
        disabled={pending !== null}
        onClick={() => choose(user)}
        className="group flex min-h-11 w-full items-center gap-3 rounded-md px-2 py-2.5 text-left hover:bg-accent focus-visible:bg-accent disabled:text-disabled"
      >
        {shortcut && (
          <shortcut.icon aria-hidden className="hidden size-5 shrink-0 text-muted-foreground group-disabled:text-disabled min-[360px]:block" />
        )}
        <span className="min-w-0 flex-1 wrap-anywhere">
          <span id={label} className="type-section-header block group-disabled:text-disabled">
            {user.roles.map((role) => role.name).join(", ")}
          </span>
          {signingIn ? (
            <span id={description} role="status"><Working>Signing in…</Working></span>
          ) : shortcut && (
            <span id={description} className="type-body block group-disabled:text-disabled">{shortcut.task}</span>
          )}
        </span>
        <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground group-disabled:text-disabled" />
      </button>
    </div>
  );
}
