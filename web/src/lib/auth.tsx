import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from "react";

import { api, session, type Me } from "@/lib/api";

interface AuthState {
  user: Me | null;
  loading: boolean;
  signIn: (email: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => (session.token ? api.me() : Promise.resolve(null)),
    retry: false,
    staleTime: Infinity,
  });

  const signOut = useCallback(() => {
    session.clear();
    queryClient.setQueryData(["me"], null);
    // Drop everything fetched for the previous user.
    queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
  }, [queryClient]);

  useEffect(() => {
    session.onUnauthorised(() => queryClient.setQueryData(["me"], null));
    const sync = () => {
      if (session.changed()) window.location.reload();
    };
    window.addEventListener("storage", sync);
    window.addEventListener("pageshow", sync);
    sync();
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener("pageshow", sync);
    };
  }, [queryClient]);

  const signIn = useCallback(
    async (email: string) => {
      const result = await api.devLogin(email);
      session.set(result.access_token);
      // Start clean: a session that ran out leaves the last person's data cached, and
      // the next person must not see it while their own loads.
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
      queryClient.setQueryData(["me"], result.user);
    },
    [queryClient],
  );

  const value = useMemo(
    () => ({ user: me.data ?? null, loading: me.isPending, signIn, signOut }),
    [me.data, me.isPending, signIn, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
