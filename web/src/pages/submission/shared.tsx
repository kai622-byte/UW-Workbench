/** Pieces every stage's topics in the submission file use. */

import { ArrowLeft } from "lucide-react";
import type { ComponentType, ReactNode } from "react";
import { Link } from "react-router";

import type { SubmissionDetail } from "@/lib/api";

export interface Decided {
  at: number;
  started: boolean;
  already: boolean;
}

/** What each panel on the submission page is given. */
export interface PanelProps {
  submission: SubmissionDetail;
  openedWithFigures?: boolean;
  onDecided?: (decision: Omit<Decided, "at">) => void;
  decided?: Decided | null;
  claim?: (sentence?: string) => ReactNode;
  onTriageForm?: (open: boolean) => void;
  /** Whether the API allows the signed-in person this action now. */
  can: (action: string) => boolean;
  /** Call after an action, with the updated submission if it answered with one. */
  onChanged: (updated?: SubmissionDetail) => void;
}

/** A query a panel needs, started by the page together with the submission itself. */
export interface PanelQuery {
  queryKey: readonly unknown[];
  queryFn: () => Promise<unknown>;
}

/** A panel, and the queries it reads (so the page can start them all at once). */
export type Panel = ComponentType<PanelProps> & { queries?: (id: string) => PanelQuery[] };

/**
 * A topic down the side of the submission file, or one part of a topic. Its key is its
 * place in the address (`?topic=premises`). One with nothing for this submission is shown
 * greyed and cannot be opened; one that needs attention carries the waiting mark and says
 * why.
 */
export interface TopicPart {
  key: string;
  label: string;
  content: Panel;
  /** Whether this submission has anything for it. Defaults to yes. */
  hasData?: (submission: SubmissionDetail) => boolean;
  /** Why it needs a person's attention now, or null. */
  attention?: (submission: SubmissionDetail) => string | null;
  /**
   * What `attention` reads that only its own data says, fetched when the file opens: the
   * list says a topic needs a person before the topic is ever chosen.
   */
  attentionQueries?: (id: string) => PanelQuery[];
}

/**
 * A topic is drawn whole, or as parts chosen by tabs (`topicOfParts`). The address names
 * a part as it names a topic, so a part's key is never a topic's.
 */
export type Topic = TopicPart & {
  /** Earlier keys that still open the topic, from links made before it was renamed. */
  aliases?: string[];
  parts?: TopicPart[];
};

/** Whether the submission has anything for a topic or part. */
export const hasDataFor = (part: TopicPart, s: SubmissionDetail) => !part.hasData || part.hasData(s);

/**
 * A topic of parts: available when any part is, needing attention when an available part
 * does (the first one's reason), and reading what each part's attention reads.
 */
export function topicOfParts(key: string, label: string, parts: TopicPart[]): Topic {
  const Parts: Panel = () => null;
  return {
    key,
    label,
    content: Parts,
    parts,
    hasData: (s) => parts.some((part) => hasDataFor(part, s)),
    attention: (s) =>
      parts.map((part) => (hasDataFor(part, s) ? (part.attention?.(s) ?? null) : null)).find(Boolean) ?? null,
    attentionQueries: (id) => parts.flatMap((part) => part.attentionQueries?.(id) ?? []),
  };
}

/** A card on the overview. `shows` leaves it out for a submission it does not apply to. */
export interface OverviewCard {
  key: string;
  card: Panel;
  shows?: (submission: SubmissionDetail) => boolean;
}

/**
 * A registry keyed by `key`: a later entry with the same key replaces the earlier one in
 * its place. A lane's topic thereby takes over a display-only one with one line.
 */
/** Whether the API offers this action on the submission now, to anyone. */
export const offered = (s: SubmissionDetail, name: string) => s.allowed_actions.some((a) => a.name === name);

/**
 * Why the person may not take one of these actions here although their role may (the
 * submission is not assigned to them, say), in the API's words; null when one of them is
 * allowed, or none is offered to their role.
 */
export function refusedHere(s: SubmissionDetail, names: string[]): string | null {
  const mine = s.allowed_actions.filter((a) => names.includes(a.name) && a.role_allows);
  if (mine.length === 0 || mine.some((a) => a.allowed)) return null;
  return mine[0]!.reason;
}

export function byKey<T extends { key: string }>(entries: T[]): T[] {
  const result: T[] = [];
  const index = new Map<string, number>();
  for (const entry of entries) {
    const at = index.get(entry.key);
    if (at === undefined) {
      index.set(entry.key, result.length);
      result.push(entry);
    } else {
      result[at] = entry;
    }
  }
  return result;
}

export function Field({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="type-label">{name}</dt>
      <dd className="mt-0.5 type-value">{children}</dd>
    </div>
  );
}

export const numeric = "text-right type-value";

export function BackLink() {
  return (
    <Link
      to="/queue"
      className="inline-flex items-center gap-1 text-xs text-faint hover:text-foreground"
    >
      <ArrowLeft className="size-3.5" aria-hidden />
      Work queue
    </Link>
  );
}
