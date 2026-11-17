import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Notice, Working } from "@/components/ui/marks";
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
    <div className="flex min-h-screen items-center justify-center bg-background p-4 sm:p-6">
      <div className="w-full max-w-md rounded-lg border bg-card p-6">
        <h1 className="text-lg tracking-tight">Underwriting workbench</h1>
        <p className="mt-1 text-muted-foreground">
          Development sign-in. Choose who to work as; there is no password.
        </p>

        {users.isPending && (
          <p className="mt-6 text-muted-foreground">
            <Working>Loading users…</Working>
          </p>
        )}
        {users.isError && (
          <Notice kind="failed" role="alert" className="mt-6">
            Could not reach the API. Is it running?
          </Notice>
        )}
        {users.data?.length === 0 && (
          <p className="mt-6 text-muted-foreground">
            No users yet. Seed the database first (see the README).
          </p>
        )}

        <ul className="mt-5 divide-y">
          {users.data?.map((user) => (
            <li key={user.email}>
              <button
                type="button"
                disabled={pending !== null}
                onClick={() => choose(user)}
                className="group -mx-3 flex w-[calc(100%+1.5rem)] flex-col gap-1 rounded-md px-3 py-2.5 text-left hover:bg-accent disabled:text-disabled sm:flex-row sm:items-center sm:justify-between sm:gap-3"
              >
                <span className="min-w-0">
                  <span className="block">{user.name}</span>
                  <span className="block text-xs break-all text-faint group-disabled:text-disabled">{user.email}</span>
                </span>
                <span className="shrink-0 text-xs text-muted-foreground group-disabled:text-disabled sm:text-right">
                  {pending === user.email ? (
                    <Working>Signing in…</Working>
                  ) : (
                    user.roles.map((r) => r.name).join(", ")
                  )}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {error && (
          <Notice kind="failed" role="alert" className="mt-4">
            {error}
          </Notice>
        )}
      </div>
    </div>
  );
}
