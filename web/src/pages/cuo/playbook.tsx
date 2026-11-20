/**
 * The playbook panel (`m5h-playbook`; depth contract D4, plan design decision 19): the
 * experienced underwriter's knowledge of what to look for in each industry and line, a
 * document of its own beside the appetite guide. Uploaded, drafted, walked through,
 * submitted and approved as the appetite guide is (`./guide.tsx`): each passage becomes a
 * rule that returns a flag or a comment, a "look for" a model reads a submission's
 * documents for, or a note.
 */

import { GuidePanel } from "./guide";

export function PlaybookPanel() {
  return <GuidePanel kind="playbook" />;
}
