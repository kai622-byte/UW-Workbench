/**
 * Risk analysis in the submission file (docs/screens.md sections 3 and 5):
 * the Loss runs topic (the grid of line by policy year, the claims table beside the
 * loss run each claim was read from), the Findings topic (what the rules found, notes,
 * what is missing, documents that have not arrived, waiting on the broker), and the
 * Workplace safety topic. Every figure and every word about a rule comes from the API;
 * every action is the API's to allow.
 */

import { plural } from "@/lib/format";

import { offered, type OverviewCard, type Topic } from "../shared";
import { FindingsPanel, WaitingCard } from "./findings";
import { LossRunsPanel } from "./loss-runs";
import { known } from "./pieces";
import { WorkplaceSafetyPanel } from "./workplace-safety";

export const WAITING_CARD: OverviewCard = {
  key: "waiting",
  card: WaitingCard,
  // Shown while the file waits on the broker; a wait on anyone shows in the header line.
  shows: (s) => s.waiting_on_broker_since !== null,
};

// -- the topics ------------------------------------------------------------------------------

export const RISK_TOPICS: Topic[] = [
  {
    key: "loss_runs",
    label: "Loss runs",
    content: LossRunsPanel,
    // A loss run with no claims still says which years are covered.
    hasData: (s) => s.losses.length > 0 || s.loss_periods.length > 0 || offered(s, "add_claim"),
  },
  {
    key: "findings",
    label: "Findings",
    content: FindingsPanel,
    attention: (s) => {
      if (s.waiting_on_broker_since) {
        return `Waiting on the broker${s.waiting_reason ? `: ${s.waiting_reason}` : ""}`;
      }
      const count = known.get(`findings:${s.id}`);
      return typeof count === "number" && count > 0
        ? `${plural(count, "thing")} for a person to look at`
        : null;
    },
    attentionQueries: FindingsPanel.queries,
  },
  {
    key: "workplace_safety",
    label: "Workplace safety",
    content: WorkplaceSafetyPanel,
    // Greyed until something has been fetched, unless it can be looked up now.
    hasData: (s) => offered(s, "request_outside_data") || known.get(`safety:${s.id}`) === true,
  },
];
