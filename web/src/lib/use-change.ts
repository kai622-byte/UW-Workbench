import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { api, ApiError, failureWords, FILE_CHANGED, FILE_CHANGED_MESSAGE, openFile, type ActivityEvent, type Findings, type Handoff, type SubmissionDetail, type Triage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { changed, figures, followed, lastChange, openItems, type Change, type Seen, type Words } from "@/lib/what-changed";
import { loadFindings } from "@/pages/submission/risk/pieces";

type Saved = Pick<Change, "at" | "did"> & Partial<Pick<Change, "marks" | "started" | "by" | "entry" | "version" | "trigger">> & { follows?: boolean | "unscored" | Words };

function count(h?: Handoff) {
  // A known, pending run still needs a fresh read for warnings, but has no count.
  if (!h) return undefined;
  if (!h.ran_at) return null;
  return h.lines.flatMap((l) => l.selections).filter((s) => s.selection.selected).length;
}

export function seen(client: QueryClient, file: string): Seen {
  function read<T>(key: string) {
    const state = client.getQueryState<T>([key, file]);
    return state?.isInvalidated ? undefined : state?.data;
  }
  const findings = read<Findings>("findings");
  return {
    triage: read<Triage>("triage"), open: findings?.needs_attention, items: openItems(findings),
    endorsements: count(read<Handoff>("handoff")),
    warnings: read<Handoff>("handoff")?.warnings?.filter((w) => !w.stays).length,
  };
}

// Entering a value, changing a line or deciding a flag records the new scoring
// under the same person's name. An explicit Re-score is a separate action.
export function fromScoring(e: ActivityEvent) {
  return (e.action === "triage.scored" || e.action === "rules.evaluated") && e.details.trigger === "fact_changed";
}

function own(events: ActivityEvent[], { entry, by, consequence }: Pick<Change, "entry" | "by" | "consequence">) {
  const latest = events.find((e) => e.actor_type === "user" && (e.actor_name !== by || !consequence?.(e)));
  return latest && latest.actor_name === by && entry?.test(latest.action) ? latest : undefined;
}

export async function follow(client: QueryClient, change: Change, refresh = false) {
  const { file, seen: before } = change;
  async function fresh<T>(key: string, read: (id: string) => Promise<T>) {
    const queryKey = [key, file];
    // Even an in-flight read can predate the save. Its answer must not win.
    await client.cancelQueries({ queryKey, exact: true });
    return client.fetchQuery({ queryKey, queryFn: () => read(file), staleTime: 0 });
  }
  try {
    const event = refresh ? own(await api.activity(file), change) : undefined;
    if (refresh && !event) {
      lastChange.add(change, { followed: [" The file has been changed again since."] });
      return;
    }
    const [triage, findings, handoff] = await Promise.all([
      fresh("triage", api.triage), fresh("findings", loadFindings),
      before.endorsements === undefined ? undefined : fresh("handoff", api.handoff),
    ]);
    if (change.followed === "unscored") {
      const previous = before.triage?.score;
      const now = triage.score;
      // Without a prior score, only a retry computed after this edit proves recovery.
      if (!now) return;
      const newer = previous ? now.id !== previous.id : event && Date.parse(now.computed_at) > Date.parse(event.occurred_at);
      if (!newer) return;
    }
    const result = figures(before, { triage, open: findings.needs_attention, items: openItems(findings), endorsements: count(handoff) });
    lastChange.add(change, { marks: { ...change.marks, ...changed(result[0]) }, followed: followed(...result) });
  } catch {
    if (change.followed !== "unscored") lastChange.add(change, { followed: "failed" });
  }
}

export function showChange(client: QueryClient, file: string, before: Seen, saved: Saved) {
  const { follows, marks, ...rest } = saved;
  const change: Change = {
    file, time: Date.now(), seen: before, marks: changed(marks ?? {}), ...rest,
    followed: follows === true ? "waiting" : follows || [],
  };
  lastChange.set(change);
  if (follows === true) void follow(client, change);
}

export class NotSaved extends Error {
  constructor(message: string, readonly again?: () => void) { super(message); }
}

type Action<Input, Answer> = {
  send: (input: Input) => Promise<Answer>;
  read: (file: SubmissionDetail) => Promise<Answer> | Answer;
  entry: RegExp;
  consequence?: (input: Input) => Change["consequence"];
  matches?: (event: ActivityEvent, input: Input) => boolean;
  shows: (answer: Answer, input: Input, before: Seen) => boolean | Promise<boolean>;
  done?: (answer: Answer, input: Input) => unknown;
  saved: (answer: Answer, input: Input, before: Seen) => Saved;
};

export function useChange<Input, Answer>(file: string, action: Action<Input, Answer>) {
  const client = useQueryClient();
  const { user } = useAuth();
  const by = user?.name;
  const { entry } = action;
  function refuse(reason: string, reload = false): never {
    if (reload) void client.invalidateQueries();
    throw new NotSaved(`Nothing changed. ${reason}`);
  }
  const locked = useRef(false);
  const mutation = useMutation<void, NotSaved, () => Promise<void>>({
    mutationFn: (execute) => execute(), networkMode: "always", retry: false,
    onSettled: () => { locked.current = false; },
  });
  function run(execute: () => Promise<void>) {
    if (locked.current) return;
    locked.current = true;
    mutation.mutate(execute);
  }
  function mutate(input: Input) {
    const before = seen(client, file);
    const active = document.activeElement;
    const trigger = active instanceof HTMLButtonElement ? new WeakRef(active) : undefined;
    const log = { entry, by, trigger, consequence: action.consequence?.(input) };
    const version = openFile.current?.version;
    async function saved(answer: Answer) {
      const result = action.saved(answer, input, before);
      await action.done?.(answer, input);
      if (version !== undefined && openFile.current?.id !== file) return;
      showChange(client, file, before, { version: openFile.current?.version ?? undefined, ...log, ...result });
    }
    async function confirm() {
      let answer: Answer;
      try {
        const now = await api.submission(file);
        if (now.version === version) refuse("The workbench did not answer.");
        const event = own(await api.activity(file), log);
        if (!event || (action.matches && !action.matches(event, input))) refuse(FILE_CHANGED_MESSAGE, true);
        answer = await action.read(now);
        if (!await action.shows(answer, input, before)) refuse(FILE_CHANGED_MESSAGE, true);
      } catch (error) {
        if (error instanceof NotSaved) throw error;
        throw new NotSaved(`Could not confirm whether this was saved. ${failureWords(error)}`, () => run(confirm));
      }
      await saved(answer);
    }
    run(async () => {
      let answer: Answer;
      try {
        answer = await action.send(input);
      } catch (error) {
        if (error instanceof ApiError && error.status < 500) refuse(failureWords(error), error.code === FILE_CHANGED);
        return confirm();
      }
      await saved(answer);
    });
  }
  return { ...mutation, mutate };
}
