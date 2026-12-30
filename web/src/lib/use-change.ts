import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, ApiError, failureWords, FILE_CHANGED, FILE_CHANGED_MESSAGE, openFile, type ActivityEvent, type Findings, type Handoff, type SummaryView, type Triage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { changed, figures, followed, lastChange, type Change, type Seen } from "@/lib/what-changed";
import { loadFindings } from "@/pages/submission/risk/pieces";

type Saved = Pick<Change, "at" | "did"> & Partial<Pick<Change, "marks" | "started" | "by" | "entry" | "version">> & { follows?: boolean | "unscored" };

function count(h?: Handoff) {
  return h?.lines.flatMap((l) => l.selections).filter((s) => s.selection.selected).length;
}

export function seen(client: QueryClient, file: string): Seen {
  function read<T>(key: string) {
    const state = client.getQueryState<T>([key, file]);
    return state?.isInvalidated ? undefined : state?.data;
  }
  return {
    triage: read<Triage>("triage"),
    summary: read<SummaryView>("summary")?.summary?.id,
    open: read<Findings>("findings")?.needs_attention,
    endorsements: count(read<Handoff>("handoff")),
  };
}

// A scoring can be the action itself or the consequence of another action.
function own(events: ActivityEvent[], entry?: RegExp, by?: string) {
  const latest = events.find((e) => e.actor_type === "user" && (e.action !== "triage.scored" || entry?.test(e.action)));
  return latest && latest.actor_name === by && entry?.test(latest.action);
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
    if (refresh && !own(await api.activity(file), change.entry, change.by)) {
      lastChange.add(change, { followed: [" The file has been changed again since."] });
      return;
    }
    const [triage, findings, handoff] = await Promise.all([
      fresh("triage", api.triage), fresh("findings", loadFindings),
      before.endorsements == null ? undefined : fresh("handoff", api.handoff),
    ]);
    const result = figures(before, { triage, open: findings.needs_attention, endorsements: count(handoff) });
    lastChange.add(change, { marks: { ...change.marks, ...changed(result[0]) }, followed: followed(...result) });
  } catch {
    lastChange.add(change, { followed: "failed" });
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
  read: () => Promise<Answer>;
  entry: RegExp;
  shows?: (answer: Answer, input: Input) => boolean;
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
  const mutation = useMutation<void, NotSaved, () => Promise<void>>({
    mutationFn: (execute) => execute(), networkMode: "always", retry: false,
  });
  function mutate(input: Input) {
    const before = seen(client, file);
    const version = openFile.current?.version;
    async function saved(answer: Answer) {
      const result = action.saved(answer, input, before);
      await action.done?.(answer, input);
      if (version !== undefined && openFile.current?.id !== file) return;
      showChange(client, file, before, { version: openFile.current?.version ?? undefined, entry, by, ...result });
    }
    async function confirm() {
      let answer: Answer;
      try {
        const now = await api.submission(file);
        if (now.version === version) refuse("The workbench did not answer.");
        if (!own(await api.activity(file), entry, by)) refuse(FILE_CHANGED_MESSAGE, true);
        answer = await action.read();
        if (action.shows && !action.shows(answer, input)) refuse(FILE_CHANGED_MESSAGE, true);
      } catch (error) {
        if (error instanceof NotSaved) throw error;
        throw new NotSaved(`Could not confirm whether this was saved. ${failureWords(error)}`, () => mutation.mutate(confirm));
      }
      await saved(answer);
    }
    mutation.mutate(async () => {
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
