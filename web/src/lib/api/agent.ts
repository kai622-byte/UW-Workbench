/**
 * The underwriter agents' calls (lane `m5l-agent`; depth contract section 17). First pull
 * request: the skill files and the agent's settings, for the configuration owner's view.
 * Submitting, approving and returning a version use the calls every version uses
 * (`./config.ts`). Second: a submission's runs, their steps and findings, starting a run,
 * and hiding a finding of the agent's. The agent writes readings, never facts: what it
 * found is worded by code from its sides, and its own sentence is shown as written by a
 * model.
 */

import { post, request } from "./client";
import type { VersionDetail } from "./config";
import type { UserSummary } from "./account";
import type { Verdict } from "./contract";

export type AgentKind = "casualty" | "property";

export interface SkillVersionSummary extends VersionDetail {
  skills: number;
  files: number;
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
  /** Lines that hold a figure with a unit: a currency amount, a percentage, points. */
  figure_lines: number;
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

// -- the run (second pull request) --------------------------------------------------------

export type AgentRunStatus = "working" | "finished" | "failed" | "stopped_at_cap";
export type StepState = "not_started" | "working" | "done" | "not_done" | "not_available";
export type SideEvidence = "verified" | "not_found" | "unevidenced";

export interface AgentStep {
  title: string;
  state: StepState;
  reason?: string;
  counts?: Record<string, number>;
}

export interface AgentSide {
  label: string;
  value: unknown;
  source: {
    kind: string;
    link?: { document_id?: string; page?: number | null; topic?: string; fact_id?: string | null };
    [key: string]: unknown;
  };
  source_words: string;
  evidence: SideEvidence;
  why: string | null;
}

export interface AgentFinding {
  id: string;
  kind: string;
  line: string | null;
  field: string | null;
  sides: AgentSide[];
  /** Worded by code from the sides. */
  worded: string;
  /** The agent's own sentence: written by a model. */
  statement: string;
  evidence: SideEvidence;
  /** A premium, shown as the submission reports it. */
  as_reported: boolean;
  hidden: boolean;
  hidden_reason: string | null;
  hidden_by: { name: string } | null;
  is_current: boolean;
  stale_since: string | null;
  my_feedback: Verdict | null;
  created_at: string;
}

export interface AgentWebFinding {
  id: string;
  url: string | null;
  title: string | null;
  quote: string | null;
  statement: string;
  matched_name: string | null;
  matched_is_insured: boolean;
  evidence: string | null;
  why: string | null;
  hidden: boolean;
  hidden_reason: string | null;
}

export interface AgentWebAnswer {
  outcome: "nothing_found" | "not_reached";
  question: string;
  words: string;
  statement: string | null;
}

export interface AgentRun {
  id: string;
  agent: AgentKind;
  status: AgentRunStatus;
  steps: Record<string, AgentStep>;
  requested_by: { name: string } | null;
  requested_at: string;
  finished_at: string | null;
  seconds: number | null;
  run_cap: string;
  /** Unknown until the platform reports it: never zero. */
  list_cost: string | null;
  failure: string | null;
  skill_files_version: number | null;
  definition: { version: string; model: string; effort: string; web: boolean; platform_version: number | null } | null;
  is_current: boolean;
  findings: AgentFinding[];
  web_findings: AgentWebFinding[];
  web_answers: AgentWebAnswer[];
  searches: number;
}

export interface AgentSection {
  agent: AgentKind;
  label: string;
  lines: string[];
  runs: AgentRun[];
}

export interface AgentView {
  agents: AgentSection[];
  has_runs: boolean;
  not_available_steps: number[];
  not_started: { agent: AgentKind; reason: string }[];
}

const base = (id: string) => `/submissions/${id}/agent`;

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
  agentView: (id: string) => request<AgentView>(base(id)),
  runAgent: (id: string, agent?: AgentKind) => post<AgentView>(`${base(id)}/runs`, agent ? { agent } : {}),
  hideAgentFinding: (id: string, findingId: string, hidden: boolean, reason: string) =>
    post<AgentView>(`${base(id)}/findings/${findingId}/hide`, { hidden, reason }),
};
