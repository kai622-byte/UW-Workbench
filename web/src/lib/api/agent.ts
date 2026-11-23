/**
 * The underwriter agents' calls (lane `m5l-agent`; depth contract section 17). First pull
 * request: the skill files and the agent's settings, for the configuration owner's view.
 * Submitting, approving and returning a version use the calls every version uses
 * (`./config.ts`).
 */

import { request } from "./client";
import type { VersionDetail } from "./config";
import type { UserSummary } from "./account";

export type AgentKind = "casualty" | "property";

export interface SkillVersionSummary extends VersionDetail {
  skills: number;
  files: number;
  /** Lines that hold a figure with a unit: a currency amount, a percentage, points. */
  figure_lines: number;
}

export interface SkillFile {
  path: string;
  content: string;
  sha256: string;
  characters: number;
}

export interface Skill {
  name: string;
  description: string;
  files: SkillFile[];
}

export interface FigureLine {
  agent: AgentKind;
  skill: string;
  path: string;
  line: number;
  text: string;
  kinds: ("currency" | "percentage" | "points")[];
  /** Worded by code: agent, skill, file, line number and the line. */
  words: string;
}

export interface SkillVersion extends SkillVersionSummary {
  agents: { agent: AgentKind; skills: Skill[] }[];
  figures: FigureLine[];
}

export interface AgentSettings {
  /** Dollars and cents, as a string: the model's cost at list prices, never a premium. */
  run_cap: string;
  web_enabled: boolean;
  run_cap_minimum: string;
  run_cap_maximum: string;
  run_cap_default: string;
  web_enabled_default: boolean;
  changed_by: UserSummary | null;
  changed_at: string | null;
  can_edit: boolean;
}

export const agentApi = {
  skillVersions: () => request<SkillVersionSummary[]>("/agent/skill-files"),
  skillVersion: (id: string) => request<SkillVersion>(`/agent/skill-files/${id}`),
  /** One zip of the two agents' folders; every problem is named with its file. */
  uploadSkillFiles: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<SkillVersion>("/agent/skill-files", { method: "POST", body });
  },
  agentSettings: () => request<AgentSettings>("/agent/settings"),
  setAgentSettings: (changes: { run_cap?: string; web_enabled?: boolean }) =>
    request<AgentSettings>("/agent/settings", { method: "PUT", body: JSON.stringify(changes) }),
};
