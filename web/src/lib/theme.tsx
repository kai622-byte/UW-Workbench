import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api, type Me, type ThemeChoice } from "@/lib/api";
import { useAuth } from "@/lib/auth";

/*
 * Light, dark or match the device. The choice is saved on the person's account, so it
 * follows them to any device, and kept in this browser too, so the sign-in page matches
 * before anyone has signed in. index.html applies the stored choice before the first
 * paint; this keeps it current.
 */

export const THEME_KEY = "uw-theme";
export const THEME_CHOICES: { value: ThemeChoice; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "device", label: "Match my device" },
];

const DARK_QUERY = "(prefers-color-scheme: dark)";

function stored(): ThemeChoice {
  try {
    const value = localStorage.getItem(THEME_KEY);
    if (value === "light" || value === "dark" || value === "device") return value;
  } catch {
    // storage blocked; fall back to the device
  }
  return "device";
}

function remember(choice: ThemeChoice) {
  try {
    localStorage.setItem(THEME_KEY, choice);
  } catch {
    // storage blocked; the account still has it
  }
}

/** Light or dark, after asking the device when the choice is to match it. */
export function resolveTheme(choice: ThemeChoice): "light" | "dark" {
  if (choice !== "device") return choice;
  return window.matchMedia?.(DARK_QUERY).matches ? "dark" : "light";
}

function apply(choice: ThemeChoice) {
  document.documentElement.dataset.theme = resolveTheme(choice);
}

interface ThemeState {
  choice: ThemeChoice;
  setChoice: (choice: ThemeChoice) => void;
  error: Error | null;
}

const ThemeContext = createContext<ThemeState | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [local, setLocal] = useState<ThemeChoice>(stored);
  // The account's choice wins once someone is signed in, and stays after they sign
  // out, so the sign-in page keeps the look they last had.
  const [fromAccount, setFromAccount] = useState(user?.theme);
  if (user?.theme && user.theme !== fromAccount) {
    setFromAccount(user.theme);
    setLocal(user.theme);
  }
  const choice = user?.theme ?? local;

  useEffect(() => {
    remember(choice);
    apply(choice);
    if (choice !== "device") return;
    const media = window.matchMedia?.(DARK_QUERY);
    const follow = () => apply("device");
    media?.addEventListener("change", follow);
    return () => media?.removeEventListener("change", follow);
  }, [choice]);

  const save = useMutation({
    // One save at a time, in the order chosen: two quick choices sent together could
    // reach the account in the other order and leave the earlier one saved.
    scope: { id: "account-display" },
    mutationFn: (changes: { theme?: ThemeChoice }) => api.updateMe(changes),
    onSuccess: (me) => queryClient.setQueryData(["me"], me),
    // Put back what the account really holds.
    onError: () => void queryClient.invalidateQueries({ queryKey: ["me"] }),
  });
  const { mutate } = save;

  const setChoice = useCallback(
    (next: ThemeChoice) => {
      setLocal(next);
      if (!user) return;
      queryClient.setQueryData<Me | null>(["me"], (me) => (me ? { ...me, theme: next } : me));
      mutate({ theme: next });
    },
    [user, queryClient, mutate],
  );

  const value = useMemo(
    () => ({ choice, setChoice, error: save.error }),
    [choice, setChoice, save.error],
  );
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeState {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("useTheme must be used inside ThemeProvider");
  return value;
}

/*
 * Retired settings (the owner, 20 and 21 November 2026): the palettes and the
 * color-vision-safe signal mode are gone; forget what this browser kept of them, once.
 */
try {
  localStorage.removeItem("uw-palette");
  localStorage.removeItem("uw-signals");
  delete document.documentElement.dataset.signals;
} catch {
  // storage blocked; nothing kept
}
