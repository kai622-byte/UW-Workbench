import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { Link, useParams } from "react-router";

import { NextScope } from "@/components/next";
import { Failed } from "@/components/ui/states";
import { StageBadge } from "@/components/StageBadge";
import { Tag, Working } from "@/components/ui/marks";
import { Marks, Unsaved, WhatChanged } from "@/components/what-changed";
import { assignee } from "@/lib/what-changed";
import { api, ApiError, type SubmissionDetail } from "@/lib/api";
import { formatDate, formatDuration, label, plural } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import { useNextLabels } from "@/lib/knows-way";
import { menuLabel } from "@/lib/next-step";
import { useOpenFile } from "@/lib/open-file";
import { useUrlState } from "@/lib/url-state";

import { FirstCard } from "./first-card";
import { useAssignment } from "./assignment";
import { CLEARANCE_TOPICS, RENEWAL_CARD } from "./clearance";
import { address, CoveragesTopic, FILE_CARDS } from "./file";
import { HANDOFF_TOPICS } from "./handoff";
import { DocumentsPanel } from "./intake";
import { FileTabs, TopicList, TopicSection, useBoxesBesideName, useFileTabs, useHeight, useShownTopic } from "./layout";
import { OverviewAttention } from "./overview-attention";
import { RequestedLines } from "./lines";
import { BackLink, byKey, hasDataFor, type Decided, type OverviewCard, type PanelProps, type Topic, type TopicPart } from "./shared";
import { PROPERTY_CARD, PROPERTY_EXPOSURES_TOPIC } from "./property";
import { RISK_TOPICS, WAITING_CARD } from "./risk";
import { known } from "./risk/pieces";
import { WaitingLine, waitingQuery } from "./risk/waiting";
import { AiCheckWatch } from "./ai-check";
import { AGENT_TOPIC } from "./agent";
import { DRAFTS_TOPIC } from "./drafts";
import { EXPOSURE_TOPIC } from "./exposure";
import { NAMED_INSUREDS_TOPIC } from "./named-insureds";
import { KEY_FIGURES_CARD } from "./key-figures";
import { ActivityPanel } from "./submission";
import { SUMMARY_CARD } from "./summary";
import { SCORE_CARD, TRIAGE_TOPIC } from "./triage";

/**
 * The overview's cards, in order. A lane adds its card with one line here (and its
 * import); the card lives in the stage's own file.
 */
const OVERVIEW_CARDS: OverviewCard[] = byKey([SCORE_CARD, KEY_FIGURES_CARD, SUMMARY_CARD, ...FILE_CARDS, PROPERTY_CARD, RENEWAL_CARD, WAITING_CARD]);

function Overview(props: PanelProps) {
  // Give the first cards a frame before mounting the summary and the other cards.
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  const cards = OVERVIEW_CARDS.filter((c) => !c.shows || c.shows(props.submission));
  const leading = (c: OverviewCard) => c.key === SCORE_CARD.key || c.key === KEY_FIGURES_CARD.key;
  const firstCards = cards.filter(leading);
  const rest = cards.filter((c) => !leading(c) && !(props.submission.stage === "in_review" && c === WAITING_CARD));
  const card = ({ key, card: CardView }: OverviewCard) => (
    <div key={key} className="mb-4 min-w-0 break-inside-avoid">
      <CardView {...props} />
    </div>
  );
  return (
    <div className="space-y-4">
      <FirstCard {...props} />
      {props.submission.stage !== "in_review" && <OverviewAttention {...props} />}
      {/* Keep the two readings side by side when they fit. Expanding a summary
          below them must not shift the figures into a different column. */}
      <div className={firstCards.length > 1 ? "columns-[340px_2] gap-4" : undefined}>
        {firstCards.map(card)}
      </div>
      {ready && rest.length > 0 && <div className="columns-[340px_3] gap-4">{rest.map(card)}</div>}
    </div>
  );
}

/**
 * The file's topics, in the order used within each disclosure. A lane adds its stage's
 * topic with one line here (and its import); the topic lives in the stage's own file.
 * A topic with the same key as an earlier one replaces it in its place (`byKey`).
 * Clearance and Renewal come last: a file read here has most likely been cleared.
 */
const TOPICS: Topic[] = byKey([
  { key: "overview", label: "Overview", content: Overview },
  NAMED_INSUREDS_TOPIC, // the first named insured, the organisations under it, its other submissions
  { key: "coverages", label: "Coverages", content: CoveragesTopic },
  TRIAGE_TOPIC, // the score explained, the decisions at triage
  EXPOSURE_TOPIC, // Casualty exposures: the exposure by line and the vehicles, as tabs
  PROPERTY_EXPOSURES_TOPIC, // premises, insured values, construction, grades, as tabs
  ...RISK_TOPICS, // loss runs, findings, workplace safety
  DRAFTS_TOPIC, // what is missing, the prepared ask and drafts to copy
  AGENT_TOPIC, // the underwriter agents' runs and findings
  ...HANDOFF_TOPICS, // endorsements and the hand-off, outcomes
  {
    key: "files",
    label: "Files",
    content: DocumentsPanel,
    hasData: (s) => s.document_count > 0,
    attention: (s) => {
      const count = s.attention.filter((a) => !a.settled).length;
      return count > 0 ? `${plural(count, "thing")} to check` : null;
    },
  },
  { key: "activity", label: "Activity", content: ActivityPanel },
  ...CLEARANCE_TOPICS, // clearance, renewal
]);

export function SubmissionPage() {
  const { user } = useAuth();
  const labels = useNextLabels(user);
  const { id = "" } = useParams();
  const url = useUrlState();
  const queryClient = useQueryClient();
  const overview = !url.get("topic") || url.get("topic") === "overview";
  const [openedWithFigures, setOpenedWithFigures] = useState<SubmissionDetail>();
  const submission = useQuery({
    queryKey: ["submission", id],
    queryFn: async ({ client, queryKey }) => {
      // Deep links and refetches keep their own query lifetimes and version checks.
      if (!overview || client.getQueryData(queryKey)) return api.submission(id);
      try {
        const result = await api.overview(id);
        known.set(`findings:${id}`, result.findings.needs_attention);
        client.setQueryData(["findings", id], result.findings);
        client.setQueryData(["waiting", id], result.waiting);
        client.setQueryData(["triage", id], result.triage);
        client.setQueryData(["key-figures", id], result.key_figures);
        client.setQueryData(["ai-check", id], result.ai_check);
        setOpenedWithFigures(result.submission);
        return result.submission;
      } catch (error) {
        // A failed card must not prevent opening the rest of the file.
        if (!(error instanceof ApiError) || error.status < 500) throw error;
        return api.submission(id);
      }
    },
    // Somebody else can end the hold while the page is open.
    refetchInterval: ({ state: { data } }) => data?.hold ? 30_000 : false,
  });
  useOpenFile(id, submission);
  const tabs = useFileTabs(id);
  const { ref: headerRef, height: headerHeight } = useHeight<HTMLElement>();
  const s = submission.data;
  // WaitingLine in the file header already asks. Follow the same answer, including its
  // reset when a person records or clears a wait, without starting a second read.
  const waiting = useQuery({ ...waitingQuery(id), enabled: false });
  const available = (topic: TopicPart) => !!s && hasDataFor(topic, s);
  const topics = TOPICS.filter(available);
  const page = useShownTopic(id, topics, available);
  // Observe the read that can replace the assignment row with an error, without starting it here.
  const claimRead = page.shown === "triage" ? "triage" : "findings";
  const claimReadFailed = useSyncExternalStore(
    useCallback((notify: () => void) => queryClient.getQueryCache().subscribe(({ type, query }) => {
      if (type !== "updated" && type !== "removed") return;
      const [read, file] = query.queryKey;
      if (read === claimRead && file === id) notify();
    }), [claimRead, id, queryClient]),
    () => queryClient.getQueryState([claimRead, id])?.status === "error",
  );
  const { ref: boxesRef, padding: boxesPadding } = useBoxesBesideName(id, page.shown, page.part);
  // A topic is fetched when it is first chosen, but the list says now whether it needs a
  // person, and a name that gains a line later would move the names under it.
  useQueries({ queries: topics.flatMap((topic) => topic.attentionQueries?.(id) ?? []) });
  // A place scrolled to inside a topic (a rule a reason links to) comes to rest below the
  // header that stays in view.
  useEffect(() => {
    const root = document.documentElement;
    root.style.scrollPaddingTop = `${headerHeight + 16}px`;
    return () => {
      root.style.scrollPaddingTop = "";
    };
  }, [headerHeight]);
  useEffect(() => {
    document.title = s ? `${s.insured.legal_name} · UW analysis` : "UW analysis";
    return () => {
      document.title = "Underwriting workbench";
    };
  }, [s]);

  // Every action answers with the updated submission; the queue and log are refreshed.
  function changed(updated?: SubmissionDetail) {
    if (updated) queryClient.setQueryData(["submission", id], updated);
    void queryClient.invalidateQueries({ queryKey: ["activity", id] });
    void queryClient.invalidateQueries({ queryKey: ["submissions"] });
  }
  const [landing, setLanding] = useState<Decided & { id: string }>();
  const decided = landing?.id === id ? landing : null;
  const focused = useRef<Decided | null>(null);
  const [triageForm, setTriageForm] = useState(false);
  const [pause, setPause] = useState<{ id: string }>();
  const settle = () => setPause({ id });
  useEffect(() => {
    if (!pause) return;
    const timer = window.setTimeout(() => setPause(undefined), 600);
    return () => window.clearTimeout(timer);
  }, [pause]);
  useLayoutEffect(() => {
    if (!decided || focused.current === decided || page.shown !== "overview") return;
    const heading = boxesRef.current?.querySelector<HTMLElement>("#topic-overview h2[tabindex]");
    if (!heading) return;
    focused.current = decided;
    heading.focus({ preventScroll: true });
    heading.scrollIntoView({ block: "nearest" });
  }, [decided, page.shown, s, boxesRef]);
  const inTopic = s && !s.assigned_underwriter && (
    (page.shown === "overview" && (s.stage === "triaged" || (s.stage === "in_review" && !claimReadFailed)))
    || (page.shown === "triage" && s.stage === "triaged" && !claimReadFailed)
  );
  const at = !inTopic ? "header" : page.shown === "overview" ? "overview" : "triage/decisions";
  const assignment = useAssignment(id, s?.assigned_underwriter?.name, at, changed, settle);

  const top = (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <BackLink />
      <FileTabs current={id} tabs={tabs} />
    </div>
  );

  if (submission.isPending) {
    return (
      <div className="space-y-4">
        {top}
        <p className="text-muted-foreground">
          <Working>Loading…</Working>
        </p>
      </div>
    );
  }
  const error = submission.error;
  const failed = error && <Failed error={error} retry={submission.refetch} />;
  if (!s || (error instanceof ApiError && [403, 404].includes(error.status))) {
    return <div className="space-y-4">{top}{failed}</div>;
  }

  // The API says what may be done next; the page never works it out from the stage.
  const can = (name: string) => s.allowed_actions.some((a) => a.name === name && a.allowed);
  const actionError = assignment.error;
  const attention = (topic: Topic) => (available(topic) ? (topic.attention?.(s) ?? null) : null);
  const where = address(s);
  // Only the initial combined read replaces the card's on-mount refresh. A link to
  // another topic may already have older figures in the cache when Overview is chosen.
  const claim = can("claim") ? assignment.claim : undefined;
  const panel: PanelProps = {
    claim: inTopic ? claim : undefined,
    onTriageForm: setTriageForm,
    decided,
    onDecided: (result) => {
      setLanding({ ...result, id, at: Date.now() });
      settle();
      choose("overview");
    },
    submission: s, can,
    onChanged: page.shown === "outcomes" ? (file) => { changed(file); settle(); } : changed,
    openedWithFigures: submission.isFetchedAfterMount && openedWithFigures === s,
  };

  function choose(key: string) {
    // The address names the topic or its part, so a link or a reload comes back to it.
    url.update({ topic: key === "overview" ? "" : key });
    window.scrollTo?.(0, 0);
  }
  const parts = { part: page.part, drawn: page.drawn, available, onChoose: choose };

  return (
    <div data-settling={pause?.id === id || undefined} style={pause?.id === id ? { pointerEvents: "none" } : undefined}
      onKeyDownCapture={(event) => {
        if (event.repeat && (event.key === "Enter" || event.key === " ") && event.target instanceof HTMLButtonElement)
          event.preventDefault();
      }}
    >
      <header
        ref={headerRef}
        className="sticky top-0 z-10 -mx-3 -mt-4 space-y-2 border-b bg-background px-3 pt-4 pb-3 md:-mt-6 md:ml-0 md:pt-6 md:pl-0"
      >
        {top}
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <div className="min-w-0 flex-1 basis-96">
            <p className="type-meta">
              {s.reference} · {s.assigned_underwriter && "Assigned to "}
              <Marks file={id} of="assigned" now={assignee(s)} /> · {formatDuration(s.stage_entered_at)} in this stage
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <h1 className="type-page-title">{s.insured.legal_name}</h1>
              <Marks file={id} of="stage" now={s.stage_label}><StageBadge stage={s.stage} label={s.stage_label} /></Marks>
              <RequestedLines lines={s.lines} tiers={s.line_tiers ?? []} />
              {s.is_renewal && <Tag>Renewal</Tag>}
              {/* A demonstration case naming a real business (A20): plain words, no mark. */}
              {s.simulated && <span className="text-muted-foreground">Simulated</span>}
            </div>
            <p className="mt-0.5 text-body">
              {[
                s.lines.map(label).join(", "),
                `Effective ${formatDate(s.effective_date)}`,
                where,
                s.producer ? `${s.broker.name}, ${s.producer.name}` : s.broker.name,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to={`/submissions/${id}/review`}
              className="link inline-flex items-center gap-1.5"
            >
              <FileText className="size-4" aria-hidden />
              Review values against their source
            </Link>
            {!inTopic && claim?.()}
            {assignment.controls(s, can)}
          </div>
        </div>
        <WaitingLine submission={s} /> {/* who the file waits on, for what, by when */}
        <Unsaved error={actionError} />
        <WhatChanged file={id} at="header" />
      </header>
      <AiCheckWatch key={id} submission={s} shown={page.shown} />
      {failed}

      <div className="mt-4 flex flex-col gap-6 md:flex-row md:items-start md:gap-3">
        <TopicList
          file={id}
          key={id}
          stage={s.stage}
          next={labels && !error && !(page.shown === "triage" && triageForm)
            ? menuLabel(s, user?.id, page.shown, waiting) : null}
          topics={TOPICS}
          available={available}
          attention={attention}
          reading={page.shown}
          onChoose={choose}
          top={headerHeight}
        />
        <div
          ref={boxesRef}
          className="flex min-w-0 flex-1 flex-col"
          style={boxesPadding ? { paddingTop: boxesPadding } : undefined}
        >
          {topics.filter((topic) => page.drawn(topic.key)).map((topic) => (
            <NextScope key={`${id}:${topic.key}`} visible={!error && topic.key === page.shown}>
              <TopicSection
                topic={topic}
                shown={topic.key === page.shown}
                attention={topic.key === "overview" || topic.key === "drafts" ? null : attention(topic)}
                panel={panel}
                parts={topic.parts ? parts : undefined}
              />
            </NextScope>
          ))}
        </div>
      </div>
    </div>
  );
}
