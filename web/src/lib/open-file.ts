/**
 * The page side of the version guard (`lib/api/client.ts`): a page that shows a
 * submission file says so while it is mounted, and the shell reloads on a refusal.
 */

import { focusManager, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState, useSyncExternalStore } from "react";
import { useLocation } from "react-router";

import { api, openFile, type Opened, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { plural } from "@/lib/format";
import { NEEDS_YOU, useNeedsYou } from "@/lib/needs-you";
import { lastChange, type Change, type Words } from "@/lib/what-changed";

/** What is new to the file's underwriter, for the row that says what a click changed. */
function arrived(file: string, { replied, documents, emails, email_documents: brought, changed }: Opened): Change {
  const did: Words = changed.flatMap(({ label, was, now, by }) =>
    [`${label}: `, { was, now }, `, changed by ${by ?? "a document"} after the hand-off. `]);
  if (replied) did.push(documents ? `The broker replied. ${plural(documents, "document")} arrived. `
    : documents === 0 ? "The broker replied without a document. " : "The broker replied. ");
  if (emails) {
    const came = emails === 1 ? "An email arrived" : `${emails} emails arrived`;
    did.push(brought ? `${came} with ${plural(brought, "document")}.`
      : `${came}. ${emails === 1 ? "It has" : "They have"} no document for this file.`);
  }
  // On another topic it stands at the lower edge, as the end of an AI check does.
  const bar = did.map((word) => typeof word === "string" ? word : `${word.was}, now ${word.now}`).join("").trim();
  // One that was taken off the file is not on the page of the values.
  const [first, ...more] = changed.filter(({ now }) => now !== "unknown");
  const value = first && `/submissions/${file}/review?field=${encodeURIComponent(first.field)}&subjects=${first.subject_id}`;
  return { file, time: Date.now(), at: "overview", did, bar, seen: {}, marks: {}, followed: [], value, several: more.length > 0, documents: !!(documents || brought) };
}

/** What was kept of the file from before `time` is read anew. What somebody typed stays. */
const readAnew = (client: QueryClient, id: string, time: number) => void client.invalidateQueries({
  predicate: ({ queryKey, state }) => queryKey[1] === id && state.dataUpdatedAt < time,
});

const onShown = (changed: () => void) => focusManager.subscribe(changed);
const isShown = () => focusManager.isFocused();

/**
 * While this page is mounted, `id` is the open file. `query` is the page's submission
 * query: its version is taken each time it is fetched.
 */
export function useOpenFile(id: string, query: { data?: SubmissionDetail; dataUpdatedAt: number }) {
  useEffect(() => openFile.open(id), [id]);
  // Each screen that shows the file records the opening once (the submission file, the
  // review page, which Intake and Email open directly): not on each refetch, and the ref
  // outlives StrictMode's second mount. A window in the background opens nothing yet, and
  // what comes back while the file is in front of its underwriter is one more opening.
  const client = useQueryClient();
  const shown = useSyncExternalStore(onShown, isShown);
  const news = useNeedsYou(useAuth().user, false).data?.files.find((f) => f.id === id && f.new)?.at;
  const noted = useRef<{ id: string; news?: string | null }>(null);
  useEffect(() => {
    const before = noted.current;
    if (!shown || (before?.id === id && (!news || news === before.news))) return;
    noted.current = { id, news };
    const began = Date.now();
    api.fileOpened(id).then((answer) => {
      const came = answer.replied || answer.emails > 0 || answer.changed.length > 0;
      if (came && openFile.current?.id === id) lastChange.set(arrived(id, answer));
      void client.invalidateQueries({ queryKey: NEEDS_YOU });
      // What was kept of the file from before the news does not know of it.
      if (came || news) readAnew(client, id, began);
    }).catch(() => {
      // Its underwriter's list still says that it is new; the file itself is unaffected.
    });
  }, [id, client, news, shown]);
  const file = query.data;
  const fetchedAt = query.dataUpdatedAt;
  const before = useRef<SubmissionDetail>(undefined);
  useEffect(() => {
    if (!file) return;
    openFile.saw(id, file.version);
    lastChange.check(file);
    const was = before.current;
    before.current = file;
    // What holds the file can change or end without news: a match, or for who is not its underwriter.
    if (was?.id === file.id && was.version !== file.version && (was.hold || file.hold)) readAnew(client, id, fetchedAt);
  }, [id, client, file, fetchedAt]);
}

/**
 * For the shell: whether a change was just refused because the file had changed. On a
 * refusal every query is fetched again; after a change whose answer did not carry the
 * new version, the file is. The notice goes when the person moves to another page.
 */
export function useFileChanged(): boolean {
  const queryClient = useQueryClient();
  const { pathname } = useLocation();
  const [refusedOn, setRefusedOn] = useState<string | null>(null);
  const refused = useEffectEvent(() => {
    setRefusedOn(pathname);
    void queryClient.invalidateQueries();
  });
  useEffect(() => {
    const stopChanged = openFile.onChanged((_, decision) => {
      // A decision reads the file back and explains the result beside its button.
      if (!decision) refused();
    });
    const stopTouched = openFile.onTouched((id) =>
      queryClient.invalidateQueries({ queryKey: ["submission", id] }),
    );
    return () => {
      stopChanged();
      stopTouched();
    };
  }, [queryClient]);
  return refusedOn !== null && refusedOn === pathname;
}

export function useForgetChange() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const file = pathname.match(/^\/submissions\/([^/]+)/)?.[1];
  useEffect(() => () => lastChange.set(null), [file, user?.id]);
}
