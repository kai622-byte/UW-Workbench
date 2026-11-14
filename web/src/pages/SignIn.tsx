import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, type DevUser } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export function SignInPage() {
  const { signIn } = useAuth();
  const users = useQuery({ queryKey: ["dev-users"], queryFn: api.devUsers });
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<string | null>(null);

  async function choose(user: DevUser) {
    setError(null);
    setPending(user.email);
    try {
      await signIn(user.email);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not sign in");
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-muted p-6">
      <div className="w-full max-w-md rounded-lg border bg-card p-6 shadow-sm">
        <h1 className="text-lg font-semibold tracking-tight">Underwriting workbench</h1>
        <p className="mt-1 text-muted-foreground">
          Development sign-in. Choose who to work as; there is no password.
        </p>

        {users.isPending && <p className="mt-6 text-muted-foreground">Loading users…</p>}
        {users.isError && (
          <p role="alert" className="mt-6 text-destructive">
            Could not reach the API. Is it running?
          </p>
        )}
        {users.data?.length === 0 && (
          <p className="mt-6 text-muted-foreground">
            No users yet. Seed the database first (see the README).
          </p>
        )}

        <ul className="mt-5 divide-y rounded-md border">
          {users.data?.map((user) => (
            <li key={user.email}>
              <button
                type="button"
                disabled={pending !== null}
                onClick={() => choose(user)}
                className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left hover:bg-accent disabled:opacity-60"
              >
                <span>
                  <span className="block font-medium">{user.name}</span>
                  <span className="block text-xs text-muted-foreground">{user.email}</span>
                </span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {pending === user.email ? "Signing in…" : user.roles.map((r) => r.name).join(", ")}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {error && (
          <p role="alert" className="mt-4 text-destructive">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
