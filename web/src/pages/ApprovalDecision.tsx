import { useQueryClient } from "@tanstack/react-query";
import { Component, createRef, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Notice, Working } from "@/components/ui/marks";
import { api, ApiError, session, type VersionDetail } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { VERSION_STATUS_WORDS } from "@/lib/format";
import { reconcileWaiting } from "./approval-queue";
import { SettingsChange } from "@/pages/cuo/score";

const CHANGED = "An approval changed. Review the new round before deciding.";
const ENDED = "This version is no longer awaiting a decision.";
type Cause = "background" | "refused" | "unconfirmed";
type Recovery = { cause: Cause; failed: boolean; note?: { id: string; round: number; text: string } };
interface Props<V extends VersionDetail> {
  version: V;
  read: (id: string) => Promise<V>;
  missing?: boolean;
  readError?: Error | null;
  onConfirmed?: (version: V) => void;
  onStart?: () => void;
  onSuccess?: (version: VersionDetail) => void;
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

function recovered<V extends VersionDetail>(state: State<V>, shown: V, cause: Cause, failed = false) {
  const previous = pending(state.shown);
  const note = state.comment && previous
    ? { id: previous.id, round: previous.round, text: state.comment }
    : state.recovery?.note;
  const entitled = note && shown.approvals.some(a => a.id === note.id && a.round === note.round);
  return {
    shown, comment: "", busy: false, checking: false, reviewed: false,
    recovery: { cause, failed, note: entitled ? note : undefined },
  };
}

function explanation({ cause, failed }: Recovery, round: number | undefined) {
  if (cause === "unconfirmed" && failed)
    return "We couldn’t confirm your decision or refresh the status. Don’t submit again.";
  if (cause === "background" && round && !failed) return `An approval changed. Review round ${round} before deciding.`;
  const lead = cause === "refused" ? "Your decision wasn’t applied. " :
    cause === "unconfirmed" && round ? "We couldn’t confirm your decision. " : "";
  if (failed) return lead + "We couldn’t refresh the status.";
  return lead + (round ? `Round ${round} is awaiting a decision. Review it before deciding.` : ENDED);
}

export function ApprovalDecision<V extends VersionDetail>(props: Props<V>) {
  const { user } = useAuth();
  const client = useQueryClient();
  const viewer = user?.permissions.includes("config:approve") ? user.id : null;
  if (!viewer) return props.children(props.version, null, false);
  return <Decision key={viewer} {...props} viewer={viewer} onConfirmed={version => {
    reconcileWaiting(client, version);
    props.onConfirmed?.(version);
  }} onSuccess={version => {
    props.onSuccess?.(version);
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
    busy: false, checking: false, reviewed: true, recovery: null,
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
    const note = state.recovery?.note;
    const lost = note && !version.approvals.some(a => a.id === note.id && a.round === note.round);
    return { shown: version, received: version, ...(lost && { recovery: { ...state.recovery, note: undefined } }) };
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
    if (missing && !before.missing && !this.running && pending(shown) && !recovery?.failed) {
      this.start(true);
      void this.refresh("background");
      return;
    }
    if (this.state.recovery === previous.recovery) return;
    if (recovery && !recovery.failed) this.props.onConfirmed?.(shown);
    const live = this.live.current;
    live?.replaceChildren();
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

  private decide = async (action: "approve" | "return") => {
    const { shown, comment, reviewed } = this.state;
    const round = pending(shown);
    if (this.running || !reviewed || !round) return;
    this.start();
    let result: VersionDetail;
    try {
      const decide = action === "approve" ? api.approveVersion : api.returnVersion;
      result = await decide(shown.id, round.round, comment);
      const decision = result.approvals.find(a => a.id === round.id && a.round === round.round);
      if (result.id !== shown.id || decision?.decision !== (action === "approve" ? "approved" : "returned"))
        throw new Error("Unconfirmed decision");
    } catch (error) {
      if (this.left || !session.current()) return;
      await this.refresh(error instanceof ApiError && error.status < 500 && error.status !== 408
        ? "refused" : "unconfirmed");
      return;
    }
    if (this.left || !session.current()) return;
    this.finish();
    this.setState({ shown: { ...shown, ...result }, comment: "", recovery: null, reviewed: true, busy: false });
    this.props.onSuccess?.(result);
  };

  private async refresh(cause: Cause) {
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
    this.finish();
    this.setState(recovered(this.state, next, cause));
  }

  render() {
    const { shown, recovery, busy, reviewed, comment } = this.state;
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
        <Notice kind="waiting" role="heading" aria-level={3} ref={this.heading} tabIndex={-1}>
          {explanation(recovery, round?.round)}
        </Notice>
      )}
      {recovery?.failed && (
        <Button variant="outline" disabled={busy} onClick={() => {
          if (this.running) return;
          this.start();
          void this.refresh(recovery.cause);
        }}>Check status</Button>
      )}
      {recovery?.note && !recovery.failed && this.props.viewer && (
        <div className="space-y-1">
          <p className="type-label">Unsent note from round {recovery.note.round} (read only)</p>
          <p className="whitespace-pre-wrap break-words">{recovery.note.text}</p>
        </div>
      )}
      {shown.kind === "score_settings" && round && !recovery?.failed
        ? <SettingsChange versionId={shown.id} round={round.round}>{actions}</SettingsChange>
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
