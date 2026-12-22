import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, type ReactNode } from "react";

import { api, installed, session, type Me } from "@/lib/api";

interface AuthState {
  user: Me | null;
  loading: boolean;
  signIn: (proof: string) => Promise<void>;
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

  useLayoutEffect(() => {
    const root = document.getElementById("root");
    function shield() {
      if (root) root.hidden = true;
    }
    const unsubscribe = session.onChanged(() => {
      shield();
      session.forgetFiles();
      queryClient.clear();
      // A new document also discards drafts outside the query cache. The index
      // chooses the new account's authorized start page after loading /me.
      window.location.replace("/");
    });
    if (installed) return unsubscribe;
    function check() {
      if (session.current() && root) root.hidden = false;
    }
    window.addEventListener("storage", check);
    window.addEventListener("pagehide", shield);
    window.addEventListener("pageshow", check);
    check();
    return () => {
      unsubscribe();
      window.removeEventListener("storage", check);
      window.removeEventListener("pagehide", shield);
      window.removeEventListener("pageshow", check);
    };
  }, [queryClient]);

  const signOut = useCallback(() => {
    if (installed && session.token) void api.logout().catch(() => undefined);
    session.clear();
    queryClient.getMutationCache().clear();
    if (installed) window.history.replaceState(null, "", "/");
    queryClient.setQueryData(["me"], null);
    // Drop everything fetched for the previous user.
    queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
  }, [queryClient]);

  useEffect(() => {
    session.onUnauthorised(signOut);
    if (!installed || !me.data) return;
    let timer: number;
    const verify = window.setInterval(() => {
      const issued = session.token;
      if (!issued) return;
      void api.me().catch(() => {
        if (session.token === issued) signOut();
      });
    }, 60_000);
    function reset() {
      window.clearTimeout(timer);
      timer = window.setTimeout(signOut, 15 * 60_000);
    }
    const channel = new BroadcastChannel("uw-sign-in");
    channel.onmessage = signOut;
    const events = ["pointerdown", "keydown", "scroll"];
    events.forEach((name) => window.addEventListener(name, reset));
    window.addEventListener("pagehide", signOut);
    reset();
    return () => {
      channel.close();
      window.clearInterval(verify);
      window.clearTimeout(timer);
      events.forEach((name) => window.removeEventListener(name, reset));
      window.removeEventListener("pagehide", signOut);
    };
  }, [signOut, me.data]);

  const signIn = useCallback(
    async (proof: string) => {
      const result = await (installed ? api.installedLogin(proof) : api.devLogin(proof));
      if (installed) {
        const channel = new BroadcastChannel("uw-sign-in");
        channel.postMessage("changed");
        channel.close();
      }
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
