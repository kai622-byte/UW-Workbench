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
  /** Monochrome or Ciel; saved on the account. Absent from older answers. */
  palette?: PaletteChoice;
}
export type ThemeChoice = "light" | "dark" | "device";
export type PaletteChoice = "monochrome" | "ciel";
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

export const accountApi = {
  devUsers: () => request<DevUser[]>("/auth/dev-users"),
  devLogin: (email: string) => post<Session>("/auth/dev-login", { email }),
  me: () => request<Me>("/me"),
  updateMe: (changes: { theme?: ThemeChoice; palette?: PaletteChoice }) =>
    request<Me>("/me", { method: "PATCH", body: JSON.stringify(changes) }),
};
