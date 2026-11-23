import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { useEffect } from "react";
import { Link, useParams } from "react-router";

import { StageBadge } from "@/components/StageBadge";
import { Notice, Tag, Working } from "@/components/ui/marks";
import { api, type SubmissionDetail } from "@/lib/api";
import { formatDate, formatDuration, label, plural } from "@/lib/format";
import { useOpenFile } from "@/lib/open-file";
import { useUrlState } from "@/lib/url-state";

import { useAssignment } from "./assignment";
import { CLEARANCE_TOPICS, RENEWAL_CARD } from "./clearance";
import { address, CoveragesTopic, FILE_CARDS, InsuredTopic, VehiclesTopic } from "./file";
import { HANDOFF_TOPICS } from "./handoff";
import { DocumentsPanel, ExposuresPanel } from "./intake";
import { FileTabs, TopicList, TopicSection, useFileTabs, useHeight, useLongPage, useTopicInAddress } from "./layout";
import { BackLink, byKey, type OverviewCard, type PanelProps, type Topic } from "./shared";
import { PROPERTY_CARD, PROPERTY_TOPICS } from "./property";
import { RISK_TOPICS, WAITING_CARD } from "./risk";
import { WaitingLine } from "./risk/waiting";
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
  const cards = OVERVIEW_CARDS.filter((c) => !c.shows || c.shows(props.submission));
  return (
    <div className="space-y-6">
      {/* The cards packed into balanced columns (at least 340px each, three at most, so they always fill the width), so
          shorter cards stack under each other beside a tall one with no holes. The DOM,
          and so the reading and focus order, stays the registry's: down, then across. */}
      <div className="columns-[340px_3] gap-4">
        {cards.map(({ key, card: CardView }) => (
          <div key={key} className="mb-4 min-w-0 break-inside-avoid">
            <CardView {...props} />
          </div>
        ))}
      </div>
    </div>
  );
}
Overview.queries = (id: string) => OVERVIEW_CARDS.flatMap((c) => c.card.queries?.(id) ?? []);

/**
 * The submission file's topics, down the side in this order. A lane adds its stage's
 * topic with one line here (and its import); the topic lives in the stage's own file.
 * A topic with the same key as an earlier one replaces it in its place (`byKey`).
 */
const TOPICS: Topic[] = byKey([
  { key: "overview", label: "Overview", content: Overview },
  { key: "insured", label: "Insured", content: InsuredTopic },
  NAMED_INSUREDS_TOPIC, // m5d: every organisation under the first named insured
  { key: "coverages", label: "Coverages", content: CoveragesTopic },
  ...CLEARANCE_TOPICS, // m2a: insured with its other submissions, clearance, renewal
  TRIAGE_TOPIC, // m2c: the score explained, the decisions at triage
  {
    key: "vehicles",
    label: "Vehicles",
    content: VehiclesTopic,
    hasData: (s) => s.vehicle_groups.length > 0,
  },
  {
    key: "liability_classes",
    label: "Exposure",
    content: ExposuresPanel,
    hasData: (s) => s.exposures.length > 0,
  },
  ...PROPERTY_TOPICS, // m2i: premises, insured values, construction, grades
  ...RISK_TOPICS, // m2d: loss runs, findings, workplace safety
  EXPOSURE_TOPIC, // m5d: the Exposure topic, in the place of the display-only one above
  DRAFTS_TOPIC, // m5d: what is missing, the prepared ask and drafts to copy
  AGENT_TOPIC, // m5l: the underwriter agents' runs and findings
  ...HANDOFF_TOPICS, // m2e: endorsements and the hand-off, outcomes
  {
    key: "files",
    label: "Files",
    content: DocumentsPanel,
    hasData: (s) => s.document_count > 0,
    attention: (s) =>
      s.attention.length > 0
        ? `${plural(s.attention.length, "thing")} to check`
        : null,
  },
  { key: "activity", label: "Activity", content: ActivityPanel },
]);

export function SubmissionPage() {
  const { id = "" } = useParams();
  const url = useUrlState();
  const queryClient = useQueryClient();
  const submission = useQuery({ queryKey: ["submission", id], queryFn: () => api.submission(id) });
  useOpenFile(id, submission);
  const tabs = useFileTabs(id);
  const { ref: headerRef, height: headerHeight } = useHeight<HTMLElement>();
  const s = submission.data;
  const available = (topic: Topic) => !!s && (!topic.hasData || topic.hasData(s));
  const shown = TOPICS.filter(available);
  const page = useLongPage(
    id,
    shown.map((t) => t.key),
    headerHeight,
  );
  useTopicInAddress(
    id,
    shown.map((t) => t.key),
    page.goTo,
  );
  // Anything scrolled to on the page (a topic, a rule a reason links to) comes to rest
  // below the header that stays in view.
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
  const assignment = useAssignment(id, changed);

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
  if (submission.isError || !s) {
    return (
      <div className="space-y-4">
        {top}
        <Notice kind="failed" role="alert">
          {submission.error?.message ?? "This file could not be opened."}
        </Notice>
      </div>
    );
  }

  // The API says what may be done next; the page never works it out from the stage.
  const can = (name: string) => s.allowed_actions.some((a) => a.name === name && a.allowed);
  const actionError = assignment.error;
  const attention = (topic: Topic) => (available(topic) ? (topic.attention?.(s) ?? null) : null);
  const where = address(s);
  const panel = { submission: s, can, onChanged: changed };

  function choose(key: string) {
    page.goTo(key);
    // The address names the topic, so a link or a reload comes back to it.
    url.update({ topic: key === "overview" ? "" : key });
  }

  return (
    <div>
      <header
        ref={headerRef}
        className="sticky top-0 z-10 -mt-4 space-y-2 border-b bg-background pt-4 pb-3 md:-mt-6 md:pt-6"
      >
        {top}
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
          <div className="min-w-0 flex-1 basis-96">
            <p className="type-meta">
              {[
                s.reference,
                s.assigned_underwriter ? `Assigned to ${s.assigned_underwriter.name}` : "Unassigned",
                `${formatDuration(s.stage_entered_at)} in this stage`,
              ].join(" · ")}
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <h1 className="type-page-title">{s.insured.legal_name}</h1>
              <StageBadge stage={s.stage} label={s.stage_label} />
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
            {assignment.controls(s, can)}
          </div>
        </div>
        <WaitingLine submission={s} /> {/* m5d: who the file waits on, for what, by when */}
        {actionError && (
          <Notice kind="failed" role="alert">
            {actionError.message}
          </Notice>
        )}
      </header>

      <div className="mt-4 flex flex-col gap-6 md:flex-row md:items-start">
        <TopicList
          topics={TOPICS}
          available={available}
          attention={attention}
          reading={page.reading}
          onChoose={choose}
          top={headerHeight}
        />
        <div className="min-w-0 flex-1 space-y-6">
          {shown.map((topic, index) => (
            <TopicSection
              key={`${id}:${topic.key}`}
              topic={topic}
              first={index === 0}
              eager={index === 0 || topic.key === page.reading}
              attention={index === 0 ? null : attention(topic)}
              panel={panel}
            />
          ))}
        </div>
      </div>
    </div>
  );
}
