/** Underwriter agent settings, skill versions, runs and findings (depth contract section 17). */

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

// -- the run --------------------------------------------------------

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
  needs_review?: boolean;
  can_stop?: boolean;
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
  submission_version: number;
  agents: AgentSection[];
  has_runs: boolean;
  not_available_steps: number[];
}

export type CheckPart = AgentKind | "playbook" | "summary";
export interface AiCheckPart {
  part: CheckPart;
  state: "working" | "waiting" | "failed" | "review" | "limit" | "done" | "missing" | "unavailable" | "empty" | "deleted";
  reason: string | null;
  unavailable: string | null;
  latest: boolean;
  stands: boolean;
  findings: number | null;
}

export interface AiCheck {
  version: number;
  running: boolean;
  id: string | null;
  started_by: UserSummary | null;
  started_at: string | null;
  finished_at: string | null;
  /** The underwriter in whose "Needs you" the file stands again when the check ends. */
  comes_back_to: UserSummary | null;
  parts: AiCheckPart[];
  gap: string | null;
  gap_words: string | null;
  unchecked: string | null;
  before_first: string | null;
  before: string | null;
  after: string | null;
  red_moved: number;
  green_moved: number;
  red: number;
  green: number;
  undecided: number;
  run_cap: string;
  ai_on: boolean;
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
  reviewRun: (id: string, run: string, decision: "accept" | "cancel", version: number) =>
    post<AgentView>(`${base(id)}/runs/${run}/review`, { decision }, version),
  aiCheck: (id: string) => request<AiCheck>(`/submissions/${id}/ai-check`),
  startAiCheck: (id: string, parts: CheckPart[], seen: string | null, again: boolean) =>
    post<AiCheck>(`/submissions/${id}/ai-check`, { parts, seen, again }),
  hideAgentFinding: (id: string, findingId: string, hidden: boolean, reason: string) =>
    post<AgentView>(`${base(id)}/findings/${findingId}/hide`, { hidden, reason }),
};
