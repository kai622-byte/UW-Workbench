/**
 * The page side of the version guard (`lib/api/client.ts`): a page that shows a
 * submission file says so while it is mounted, and the shell reloads on a refusal.
 */

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useLocation } from "react-router";

import { api, openFile, type SubmissionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { lastChange } from "@/lib/what-changed";

/**
 * While this page is mounted, `id` is the open file. `query` is the page's submission
 * query: its version is taken each time it is fetched.
 */
export function useOpenFile(id: string, query: { data?: SubmissionDetail; dataUpdatedAt: number }) {
  useEffect(() => openFile.open(id), [id]);
  // Each screen that shows the file records the opening once (the submission file, the
  // review page, which Intake and Email open directly): not on each refetch, and the ref
  // outlives StrictMode's second mount.
  const noted = useRef<string | null>(null);
  useEffect(() => {
    if (noted.current === id) return;
    noted.current = id;
    api.fileOpened(id).catch(() => {
      // Only the operations record misses it; the file itself is unaffected.
    });
  }, [id]);
  const file = query.data;
  const fetchedAt = query.dataUpdatedAt;
  useEffect(() => {
    if (!file) return;
    openFile.saw(id, file.version);
    lastChange.check(file);
  }, [id, file, fetchedAt]);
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
