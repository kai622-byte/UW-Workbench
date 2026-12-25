import { useQueryClient } from "@tanstack/react-query";
import { Component, createRef, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Notice, Working } from "@/components/ui/marks";
import { api, ApiError, session, type VersionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, VERSION_STATUS_WORDS } from "@/lib/format";
import { reconcileWaiting } from "./approval-queue";
import { SettingsChange } from "@/pages/cuo/score";

const CHANGED = "An approval changed. Review the new round before deciding.";
const ENDED = "This version is no longer awaiting a decision.";
const MAX_COMMENT = 4000; // the API's limit
type Cause = "background" | "refused" | "unconfirmed";
type Round = { id: string; round: number };
type Note = Round & { text: string };
type Recovery = {
  cause: Cause;
  failed: boolean;
  /** The round a decision was sent for, and why the API refused it. */
  sent?: Round;
  reason?: string;
  /** Held while reads fail; it goes back in the box if its round is still the one waiting. */
  kept?: Note;
  /** Reads failed before a new round was reviewed: it still has to be. */
  unreviewed?: boolean;
};
type Decided = Pick<Recovery, "sent" | "reason">;
interface Props<V extends VersionDetail> {
  version: V;
  read: (id: string) => Promise<V>;
  missing?: boolean;
  readError?: Error | null;
  onConfirmed?: (version: V) => void;
  onStart?: () => void;
  /** A decision is recorded; `focus` unless the reader has moved elsewhere meanwhile. */
  onSuccess?: (version: VersionDetail, focus: boolean) => void;
  children: (version: V, controls: ReactNode, statusOnly: boolean) => ReactNode;
}
interface State<V extends VersionDetail> {
  shown: V;
  received: V;
  comment: string;
  busy: boolean;
  checking: boolean;
  reviewed: boolean;
  recovery: Recovery | null;
  /** Comments that will not go back in the box, read only. None replaces another. */
  notes: Note[];
}

function pending(version: VersionDetail) {
  const latest = version.approvals.at(-1);
  return version.status === "submitted" && latest?.decision === "pending" && latest.round > 0
    ? latest : undefined;
}

function confirmsStatus(shown: VersionDetail, next: VersionDetail) {
  if (next.id !== shown.id || next.kind !== shown.kind || !Array.isArray(next.approvals)) return false;
  if (next.status === "submitted") return !!pending(next);
  return Object.hasOwn(VERSION_STATUS_WORDS, next.status) && next.approvals.at(-1)?.decision !== "pending";
}

const same = (a: Round, b: Round) => a.id === b.id && a.round === b.round;

/** The notes whose round the version still shows. */
const stillShown = (notes: Note[], version: VersionDetail) =>
  notes.filter(note => version.approvals.some(a => same(a, note)));

function recovered<V extends VersionDetail>(
  state: State<V>, shown: V, cause: Cause, failed = false, decision?: Decided,
) {
  const previous = pending(state.shown);
  const typed = state.comment && previous
    ? { id: previous.id, round: previous.round, text: state.comment }
    : state.recovery?.kept;
  // Checking the status again keeps what was sent; a later change of round does not.
  const earlier = state.recovery?.cause === cause ? state.recovery : undefined;
  const sent = decision?.sent ?? earlier?.sent;
  const reason = decision?.reason ?? earlier?.reason;
  const next = pending(shown);
  const unreviewed = state.recovery?.failed ? !!state.recovery.unreviewed : !state.reviewed;
  // A refusal or a new round asks for a fresh choice with an empty box. Otherwise a round
  // read again unchanged leaves the reader where they were.
  const unchanged = !failed && !unreviewed && cause !== "refused" &&
    !!previous && !!next && same(next, previous);
  const back = unchanged && typed && same(next, typed) ? typed : undefined;
  const aside = !failed && !back && typed &&
    !state.notes.some(note => same(note, typed) && note.text === typed.text);
  return {
    shown, comment: back?.text ?? "", busy: false, checking: false, reviewed: unchanged,
    notes: stillShown(aside ? [...state.notes, typed] : state.notes, shown),
    // Nothing changed behind a background read, so there is nothing to say about it.
    recovery: unchanged && cause === "background"
      ? null
      : { cause, failed, sent, reason, kept: failed ? typed : undefined, unreviewed: failed && unreviewed },
  };
}

function explanation({ cause, failed, sent, reason }: Recovery, version: VersionDetail) {
  const round = pending(version)?.round;
  if (cause === "unconfirmed" && failed)
    return "We couldn’t confirm your decision or refresh the status. Don’t submit again.";
  if (cause === "background" && round && !failed) return `An approval changed. Review round ${round} before deciding.`;
  const lead = cause === "refused" ? "Your decision wasn’t applied. " :
    cause === "unconfirmed" && round ? "We couldn’t confirm your decision. " : "";
  if (failed) return lead + "We couldn’t refresh the status.";
  const read = sent && version.approvals.find(a => same(a, sent));
  if (read && !round && read.decision !== "pending" && read.decided_by && read.decided_at)
    return `Your decision wasn’t applied. ${read.decided_by.name} ${read.decision} this version on ` +
      `${formatDateTime(read.decided_at)}.`;
  const waiting = pending(version);
  if (reason && sent && waiting && same(waiting, sent)) return `Your decision wasn’t applied. ${reason}`;
  return lead + (round ? `Round ${round} is awaiting a decision. Review it before deciding.` : ENDED);
}

/** Why the API refused. A 422 brings no sentence; a comment over its limit is the one it can be. */
function refusalWords(error: ApiError, comment: string) {
  if (error.status !== 422) return error.message;
  return comment.length > MAX_COMMENT ? "A comment can be at most 4,000 characters." : undefined;
}

export function ApprovalDecision<V extends VersionDetail>(props: Props<V>) {
  const { user } = useAuth();
  const client = useQueryClient();
  const viewer = user?.permissions.includes("config:approve") ? user.id : null;
  if (!viewer) return props.children(props.version, null, false);
  return <Decision key={viewer} {...props} viewer={viewer} onConfirmed={version => {
    reconcileWaiting(client, version);
    props.onConfirmed?.(version);
  }} onSuccess={(version, focus) => {
    props.onSuccess?.(version, focus);
    reconcileWaiting(client, version);
    void client.invalidateQueries({ queryKey: ["config"] });
  }} />;
}

type CardProps<V extends VersionDetail> = Props<V> & { viewer: string | null };
type Focus = { inside: boolean; scroll: number } | null;

// The last instant before React replaces the controls is the point at which we
// know whether the reader was still typing here, or had already moved elsewhere.
class Decision<V extends VersionDetail> extends Component<CardProps<V>, State<V>, Focus> {
  state: State<V> = {
    shown: this.props.version, received: this.props.version, comment: "",
    busy: false, checking: false, reviewed: true, recovery: null, notes: [],
  };
  private card = createRef<HTMLDivElement>();
  private heading = createRef<HTMLParagraphElement>();
  private live = createRef<HTMLSpanElement>();
  private comment = createRef<HTMLTextAreaElement>();
  private running = false;
  private left = false;
  private moved = false;

  static getDerivedStateFromProps<T extends VersionDetail>({ version }: CardProps<T>, state: State<T>) {
    if (state.received === version || state.busy) return null;
    const before = state.shown.approvals.at(-1);
    const after = version.approvals.at(-1);
    if (before && after && (after.round < before.round ||
        (after.round === before.round && before.decision !== "pending" && after.decision === "pending")))
      return { received: version };
    const prior = pending(state.shown);
    const next = pending(version);
    if (prior && (prior.id !== next?.id || prior.round !== next.round))
      return { received: version, ...recovered(state, version, "background") };
    if (state.recovery && after && (!before || after.round > before.round))
      return { received: version, ...recovered(state, version, "background") };
    return { shown: version, received: version, notes: stillShown(state.notes, version) };
  }

  componentDidMount() {
    this.left = false;
  }

  componentWillUnmount() {
    this.left = true;
    document.removeEventListener("focusin", this.trackFocus);
  }

  private contains(target: Node | null) {
    // On the skill page the file reader is outside the decision card.
    const card = this.card.current;
    return (card?.querySelector("[data-approval-card]") ?? card)?.contains(target) ?? false;
  }

  private trackFocus = (event: FocusEvent) => {
    if (event.target instanceof Node && !this.contains(event.target)) this.moved = true;
  };

  getSnapshotBeforeUpdate(_: CardProps<V>, previous: State<V>): Focus {
    const { recovery } = this.state;
    if (!recovery || previous.recovery === recovery || document.visibilityState === "hidden") return null;
    const inside = recovery.cause === "background" && !previous.busy
      ? this.contains(document.activeElement) : !this.moved;
    return { inside, scroll: window.scrollY };
  }

  componentDidUpdate(before: CardProps<V>, previous: State<V>, focus: Focus) {
    const { shown, recovery } = this.state;
    const { readError, missing } = this.props;
    if (readError && readError !== before.readError) {
      if (readError instanceof ApiError && readError.status === 404) {
        session.leave();
        return;
      }
      if (!this.running && pending(shown) && !recovery?.failed) {
        this.setState(recovered(this.state, shown, "background", true));
        return;
      }
    }
    if (before.readError && !readError && !this.running &&
        recovery?.failed && recovery.cause === "background") {
      this.setState(recovered(this.state, this.props.version, "background"));
      return;
    }
    if (missing && !before.missing && !this.running && pending(shown) && !recovery?.failed) {
      this.start(true);
      void this.refresh("background");
      return;
    }
    // A row that left the list and reads as still waiting goes back into the count.
    if (previous.checking && !this.state.checking && !recovery) {
      this.props.onConfirmed?.(shown);
      if (!this.moved) this.comment.current?.focus();
    }
    if (this.state.recovery === previous.recovery) return;
    // With nothing left to say after a failed read, the comment is back in its box.
    const restored = !recovery && previous.recovery?.failed;
    if (restored || (recovery && !recovery.failed)) this.props.onConfirmed?.(shown);
    const live = this.live.current;
    live?.replaceChildren();
    if (restored && previous.busy && !this.moved) this.comment.current?.focus();
    if (!focus) return;
    if (focus.inside) this.heading.current?.focus();
    else {
      if (window.scrollY !== focus.scroll) window.scrollTo(window.scrollX, focus.scroll);
      live?.replaceChildren(pending(this.state.shown) && !this.state.recovery?.failed
        ? CHANGED : this.heading.current?.textContent ?? "");
    }
  }

  private start(checking = false) {
    this.running = true;
    this.moved = checking && !this.contains(document.activeElement);
    document.addEventListener("focusin", this.trackFocus);
    this.props.onStart?.();
    this.setState({ busy: true, checking });
  }

  private finish() {
    this.running = false;
    document.removeEventListener("focusin", this.trackFocus);
  }

  /** A decision of this person's is recorded: clear the card and let the page say so. */
  private done(shown: V, version: VersionDetail) {
    this.finish();
    const focus = !this.moved;
    this.setState({ shown, comment: "", recovery: null, notes: [], reviewed: true, busy: false, checking: false });
    this.props.onConfirmed?.(shown);
    this.props.onSuccess?.(version, focus);
  }

  private decide = async (action: "approve" | "return") => {
    const { shown, comment, reviewed } = this.state;
    const round = pending(shown);
    if (this.running || !reviewed || !round) return;
    this.start();
    const sent = { id: round.id, round: round.round };
    let result: VersionDetail;
    try {
      const decide = action === "approve" ? api.approveVersion : api.returnVersion;
      result = await decide(shown.id, round.round, comment);
      const decision = result.approvals.find(a => a.id === round.id && a.round === round.round);
      if (result.id !== shown.id || decision?.decision !== (action === "approve" ? "approved" : "returned"))
        throw new Error("Unconfirmed decision");
    } catch (error) {
      if (this.left || !session.current()) return;
      const refused = error instanceof ApiError && error.status < 500 && error.status !== 408;
      await this.refresh(refused ? "refused" : "unconfirmed",
        { sent, reason: refused ? refusalWords(error, comment) : undefined });
      return;
    }
    if (!session.current()) return;
    // Recorded all the same when the reader has left: the count and the lists must catch up.
    if (this.left) this.props.onSuccess?.(result, false);
    else this.done({ ...shown, ...result }, result);
  };

  private async refresh(cause: Cause, decision?: Decided) {
    const { shown } = this.state;
    let next: V;
    try {
      next = await this.props.read(shown.id);
      if (!confirmsStatus(shown, next)) throw new Error("Incomplete version");
    } catch (error) {
      if (this.left || !session.current()) return;
      if (error instanceof ApiError && error.status === 404) {
        session.leave();
        return;
      }
      this.finish();
      this.setState(recovered(this.state, shown, cause, true));
      return;
    }
    if (this.left || !session.current()) return;
    // The answer was lost or refused, and the version read shows this person decided it.
    const sent = decision?.sent ?? (this.state.recovery?.cause === cause ? this.state.recovery.sent : undefined);
    const own = sent && !pending(next) && next.approvals.find(a =>
      same(a, sent) && a.decision !== "pending" && a.decided_by?.id === this.props.viewer);
    if (own) {
      this.done(next, next);
      return;
    }
    this.finish();
    this.setState(recovered(this.state, next, cause, false, decision));
  }

  render() {
    const { shown, recovery, busy, reviewed, comment, notes } = this.state;
    const round = pending(shown);
    const canDecide = this.props.viewer && round && round.submitted_by.id !== this.props.viewer;
    const actions = canDecide && !recovery?.failed && (
      <>
        {!reviewed && recovery && (
          <Button variant="outline" disabled={busy}
            onClick={() => this.setState({ reviewed: true }, () => this.comment.current?.focus())}>
            Review round {round.round}
          </Button>
        )}
        <div className="flex flex-wrap items-start gap-2">
          <textarea ref={this.comment} aria-label="Comment" rows={2} value={comment}
            placeholder="Comment (needed to return it)" disabled={busy || !reviewed}
            onChange={event => this.setState({ comment: event.target.value })}
            className="min-h-9 flex-1 rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring"
          />
          <Button variant="outline" disabled={busy || !reviewed || !comment.trim()}
            onClick={() => void this.decide("return")}>Return</Button>
          <Button disabled={busy || !reviewed} onClick={() => void this.decide("approve")}>Approve</Button>
        </div>
      </>
    );
    const controls = <>
      {recovery && (
        <Notice kind={recovery.failed ? "failed" : "waiting"} role="heading" aria-level={3}
          ref={this.heading} tabIndex={-1}>
          {explanation(recovery, shown)}
        </Notice>
      )}
      {recovery?.failed && recovery.kept && <p>Your comment is kept.</p>}
      {recovery?.failed && (
        <Button variant="outline" disabled={busy} onClick={() => {
          if (this.running) return;
          this.start();
          void this.refresh(recovery.cause);
        }}>Check status</Button>
      )}
      {!recovery?.failed && this.props.viewer && notes.map((note, index) => (
        <div key={index} className="space-y-1">
          <p className="type-label">Unsent note from round {note.round} (read only)</p>
          <p className="whitespace-pre-wrap break-words">{note.text}</p>
        </div>
      ))}
      {shown.kind === "score_settings" && round && !recovery?.failed
        ? <SettingsChange versionId={shown.id} round={round.round} kept={!!comment}>{actions}</SettingsChange>
        : actions}
    </>;
    return (
      <div ref={this.card}>
        <span ref={this.live} aria-live="polite" className="sr-only" />
        {this.state.checking
          ? <Working>Checking status</Working>
          : this.props.children(shown, controls, !!recovery && (recovery.failed || !round))}
      </div>
    );
  }
}
