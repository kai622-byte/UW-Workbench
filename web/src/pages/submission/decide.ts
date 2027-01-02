import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { inWarnings, missingNames } from "@/lib/next-step";
import { seen, showChange } from "@/lib/use-change";
import { fullStop, pair, stageChange as stageWords, type Change, type Words } from "@/lib/what-changed";
import { api, ApiError, failureWords, FILE_CHANGED, FILE_CHANGED_MESSAGE, type ActivityEvent, type Findings, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";

import type { PanelProps } from "./shared";

const decisions = {
  start: ["in_review", "Review was not started.", "the review started"],
  send_on: ["in_review", "Not sent on.", "the file was sent on"],
  decline: ["declined", "Not declined.", "the file was declined"],
  withdraw: ["withdrawn", "Not withdrawn.", "the file was withdrawn"],
  hand_off: ["ready_for_rating", "Not handed off.", "the file was handed off"],
} as const;
type Decision = { what: keyof typeof decisions; words?: string };
type Clicked = { input: Decision; from: string } & Pick<Change, "trigger">;

function send({ id, version }: SubmissionDetail, { what, words = "" }: Decision) {
  switch (what) {
    case "start": return api.moveToReview(id, undefined, version);
    case "send_on": return api.sendOnToReview(id, words, version);
    case "decline": return api.decline(id, words, version);
    case "withdraw": return api.withdraw(id, words, version);
    case "hand_off": return api.handOff(id, words, version);
  }
}

export function stageChange(events: ActivityEvent[] | undefined, stage: string) {
  return events?.find((e) => e.action === "submission.stage_changed" && e.details.to_stage === stage);
}

class Refused extends Error {
  constructor(message: string, readonly changed = false) {
    super(message);
  }
}

const here = () => location.pathname + "?" + new URLSearchParams(location.search).get("topic");

export function useDecision({ submission: s, onChanged, onDecided }: PanelProps) {
  const { user } = useAuth();
  const client = useQueryClient();
  const locked = useRef(false);
  const uncertain = useRef<number | null>(null);

  async function decide({ input, from, trigger }: Clicked) {
    const [target, refused, result] = decisions[input.what];
    const changed = () => new Refused(`${refused} ${FILE_CHANGED_MESSAGE}`, true);
    const version = uncertain.current;
    uncertain.current = null;
    if (version !== null && version !== s.version) {
      onChanged(s);
      throw changed();
    }

    const before = seen(client, s.id);
    const named = inWarnings(client.getQueryData<Findings>(["findings", s.id]));
    let file: SubmissionDetail;
    let already = false;
    let mine = true;
    try {
      file = await send(s, input);
    } catch (error) {
      try {
        file = await api.submission(s.id);
      } catch (readError) {
        uncertain.current = s.version;
        if (readError instanceof ApiError && [403, 404].includes(readError.status))
          void client.invalidateQueries({ queryKey: ["submission", s.id] });
        const retry = input.what === "start" ? "You can try again: a review starts only once." : "You can try again.";
        throw new Refused(`Could not confirm that ${result}. ${failureWords(readError)} ${retry}`);
      }
      const handedOff = ["ready_for_rating", "bound", "lost"].includes(file.stage);
      if (handedOff && (input.what === "decline" || input.what === "withdraw")) {
        onChanged(file);
        throw new Refused(`${refused} This file was handed off meanwhile.`);
      }
      if (file.stage !== target && !handedOff) {
        onChanged(file);
        if (file.stage === "declined" || file.stage === "withdrawn")
          throw new Refused(`${refused} This file was ${file.stage} meanwhile.`);
        if (file.version !== s.version || (error instanceof ApiError && error.code === FILE_CHANGED)) throw changed();
        throw new Refused(`${refused} ${failureWords(error)}`);
      }
      mine = false;
      if (file.stage === target) {
        const event = stageChange(await api.activity(s.id).catch(() => undefined), target);
        if (event?.actor_type === "user") {
          mine = event.actor_name === user?.name;
          already = target === "in_review" && !mine;
        }
      }
    }
    if (mine && file.stage === target) {
      const missing = missingNames(before.triage);
      const words = {
        start: "You started the review.",
        send_on: missing ? `You sent the file on to review without ${missing}${fullStop(missing)}` : "You sent the file on to review.",
        decline: "You declined this file.", withdraw: "You withdrew this file.", hand_off: "You handed the file off.",
      };
      const open = input.what === "hand_off" && before.open && before.open - named;
      const extra: Words = input.what === "hand_off" && before.warnings
        ? [" Warnings: ", pair(before.warnings, 0), ", kept in Activity."] : [];
      if (open) extra.push(open === 1 ? " The open item stays listed in Findings."
        : ` The ${open} open items stay listed in Findings.`);
      const { did, marks } = stageWords(s, file, extra);
      const started = target === "in_review";
      if (started) {
        // The review's panels share these queries. No read begun before the save can report its results.
        const results = { predicate: ({ queryKey: [name, id] }: { queryKey: readonly unknown[] }) =>
          id === s.id && ["triage", "findings", "summary", "handoff"].includes(String(name)) };
        await client.cancelQueries(results);
        void client.invalidateQueries({ ...results, refetchType: "none" });
      }
      showChange(client, s.id, before, {
        started, trigger,
        version: file.version, at: ["declined", "withdrawn"].includes(target) ? "triage/decisions" : "overview",
        did: [words[input.what], ...did], marks,
      });
    }
    onChanged(file);
    if (here() === from && file.stage !== "declined" && file.stage !== "withdrawn")
      onDecided?.({ started: target === "in_review", already });
  }

  const mutation = useMutation<void, Refused, Clicked>({
    networkMode: "always",
    retry: false,
    mutationFn: decide,
    onSettled: () => { locked.current = false; },
  });
  function mutate(input: Decision) {
    // Two clicks can arrive before React draws the disabled button.
    if (locked.current) return;
    locked.current = true;
    // The row that says what changed can come before the form goes, which still holds the keyboard then.
    const active = document.activeElement;
    mutation.mutate({ input, from: here(), trigger: active instanceof HTMLElement ? new WeakRef(active) : undefined });
  }
  return { ...mutation, mutate };
}
