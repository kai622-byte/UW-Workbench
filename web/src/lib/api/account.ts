/** Signing in and the signed-in person. */

import { post, request } from "./client";
import type { Line } from "./submission";

export interface Role {
  key: string;
  name: string;
}
export interface UserSummary {
  id: string;
  name: string;
  title: string | null;
}
export interface AuthorityLimit {
  line: Line;
  kind: string;
  amount: string;
}
export interface Me extends UserSummary {
  email: string;
  roles: Role[];
  authority_limits: AuthorityLimit[];
  organisation: { id: string; name: string };
  permissions: string[];
  /** Light, dark or match the device; saved on the account. Absent from older answers. */
  theme?: ThemeChoice;
}
export type ThemeChoice = "light" | "dark" | "device";
export interface DevUser {
  email: string;
  name: string;
  title: string | null;
  roles: Role[];
}
export interface Session {
  access_token: string;
  expires_at: string;
  user: Me;
}

const workspace = import.meta.env.MODE === "databricks";

export const accountApi = {
  installedLogin: (proof: string) =>
    request<Session>("/auth/session", {
      method: "POST",
      headers: !workspace && proof ? { "X-Workbench-Login": proof } : {},
    }),
  devUsers: () => workspace ? Promise.reject(new Error("Unavailable")) : request<DevUser[]>("/auth/dev-users"),
  devLogin: (email: string) => workspace ? Promise.reject(new Error("Unavailable")) : post<Session>("/auth/dev-login", { email }),
  logout: () => post<void>("/auth/logout"),
  authorizeExport: () => post<void>("/me/export"),
  me: () => request<Me>("/me"),
  updateMe: (changes: { theme?: ThemeChoice }) =>
    request<Me>("/me", { method: "PATCH", body: JSON.stringify(changes) }),
};
