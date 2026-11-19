import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, useParams } from "react-router";

import { StageBadge } from "@/components/StageBadge";
import { Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { api, type SubmissionDetail } from "@/lib/api";
import { formatDate, formatDuration, label } from "@/lib/format";
import { useOpenFile } from "@/lib/open-file";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

import { useAssignment } from "./assignment";
import { CLEARANCE_TOPICS, RENEWAL_CARD } from "./clearance";
import { address, CoveragesTopic, FILE_CARDS, InsuredTopic, VehiclesTopic } from "./file";
import { HANDOFF_TOPICS } from "./handoff";
import { DocumentsPanel, ExposuresPanel, LocationsPanel, LossesPanel } from "./intake";
import { BackLink, byKey, type OverviewCard, type PanelProps, type Topic } from "./shared";
import { PROPERTY_CARD, PROPERTY_TOPICS } from "./property";
import { RISK_TOPICS, WAITING_CARD } from "./risk";
import { ActivityPanel } from "./submission";
import { SUMMARY_CARD } from "./summary";
import { SCORE_CARD, TRIAGE_TOPIC } from "./triage";

/**
 * The overview's cards, in order. A lane adds its card with one line here (and its
 * import); the card lives in the stage's own file.
 */
const OVERVIEW_CARDS: OverviewCard[] = byKey([SCORE_CARD, SUMMARY_CARD, ...FILE_CARDS, RENEWAL_CARD, WAITING_CARD, PROPERTY_CARD]);

function Overview(props: PanelProps) {
  const cards = OVERVIEW_CARDS.filter((c) => !c.shows || c.shows(props.submission));
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {cards.map(({ key, card: CardView }) => (
        <CardView key={key} {...props} />
      ))}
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
    label: "Liability classes",
    content: ExposuresPanel,
    hasData: (s) => s.liability_exposures.length > 0,
  },
  {
    key: "premises",
    label: "Premises",
    content: LocationsPanel,
    hasData: (s) => s.locations.length > 0,
  },
  ...PROPERTY_TOPICS, // m2i: premises (replacing the one above), insured values, construction, grades
  {
    key: "loss_runs",
    label: "Loss runs",
    content: LossesPanel,
    // A loss run with no claims still says which years are covered.
    hasData: (s) => s.losses.length > 0 || s.loss_periods.length > 0,
  },
  ...RISK_TOPICS, // m2d: loss runs (replacing the one above), findings, workplace safety
  ...HANDOFF_TOPICS, // m2e: endorsements and the hand-off, outcomes
  {
    key: "files",
    label: "Files",
    content: DocumentsPanel,
    hasData: (s) => s.document_count > 0,
    attention: (s) =>
      s.attention.length > 0
        ? `${s.attention.length} thing${s.attention.length === 1 ? "" : "s"} to check`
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
  // Once per opening, not on each refetch; the ref outlives StrictMode's second mount.
  const noted = useRef<string | null>(null);
  useEffect(() => {
    if (noted.current === id) return;
    noted.current = id;
    api.fileOpened(id).catch(() => {
      // Only the operations record misses it; the file itself is unaffected.
    });
  }, [id]);
  // Every topic's own data loads at the same time as the submission, not after it.
  useQueries({ queries: TOPICS.flatMap((topic) => topic.content.queries?.(id) ?? []) });

  // Every action answers with the updated submission; the queue and log are refreshed.
  function changed(updated?: SubmissionDetail) {
    if (updated) queryClient.setQueryData(["submission", id], updated);
    void queryClient.invalidateQueries({ queryKey: ["activity", id] });
    void queryClient.invalidateQueries({ queryKey: ["submissions"] });
  }
  const assignment = useAssignment(id, changed);

  if (submission.isPending) {
    return (
      <p className="text-muted-foreground">
        <Working>Loading…</Working>
      </p>
    );
  }
  if (submission.isError) {
    return (
      <div>
        <BackLink />
        <Notice kind="failed" role="alert" className="mt-4">
          {submission.error.message}
        </Notice>
      </div>
    );
  }

  const s = submission.data;
  // The API says what may be done next; the page never works it out from the stage.
  const can = (name: string) => s.allowed_actions.some((a) => a.name === name && a.allowed);
  const actionError = assignment.error;
  const available = (topic: Topic) => !topic.hasData || topic.hasData(s);
  const asked = TOPICS.find((t) => t.key === url.get("topic"));
  const open = asked && available(asked) ? asked : TOPICS[0]!;
  const Content = open.content;
  const where = address(s);

  return (
    <div className="space-y-4">
      <BackLink />

      <header className="space-y-2">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl tracking-tight">{s.insured.legal_name}</h1>
            <StageBadge stage={s.stage} label={s.stage_label} />
            {s.is_renewal && <Tag>Renewal</Tag>}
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
        <p className="text-muted-foreground">
          {[
            s.reference,
            s.lines.map(label).join(", "),
            `Effective ${formatDate(s.effective_date)}`,
            where,
            s.producer ? `${s.broker.name}, ${s.producer.name}` : s.broker.name,
            s.assigned_underwriter ? `Assigned to ${s.assigned_underwriter.name}` : "Unassigned",
            `${formatDuration(s.stage_entered_at)} in this stage`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
        {s.waiting_on_broker_since && (
          <Marked kind="waiting" className="text-muted-foreground">
            Waiting on the broker since {formatDate(s.waiting_on_broker_since)}
            {s.waiting_reason ? `: ${s.waiting_reason}` : ""}
          </Marked>
        )}
      </header>
      {actionError && (
        <Notice kind="failed" role="alert">
          {actionError.message}
        </Notice>
      )}

      <div className="flex flex-col gap-6 md:flex-row md:items-start">
        <nav aria-label="Topics" className="shrink-0 md:w-52">
          <ul className="space-y-0.5">
            {TOPICS.map((topic) => {
              const enabled = available(topic);
              const why = enabled ? (topic.attention?.(s) ?? null) : null;
              const current = topic.key === open.key;
              return (
                <li key={topic.key}>
                  <button
                    type="button"
                    disabled={!enabled}
                    aria-current={current ? "page" : undefined}
                    title={enabled ? (why ?? undefined) : "Nothing here for this submission"}
                    onClick={() => url.update({ topic: topic.key === "overview" ? "" : topic.key })}
                    className={cn(
                      "flex w-full flex-col items-start gap-0.5 rounded-md px-3 py-1.5 text-left",
                      current ? "bg-accent text-foreground" : "text-muted-foreground",
                      "hover:text-foreground disabled:cursor-default disabled:text-disabled",
                    )}
                  >
                    <span>{topic.label}</span>
                    {why && (
                      <Marked kind="waiting" className="text-xs text-muted-foreground">
                        {why}
                      </Marked>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <section aria-label={open.label} className="min-w-0 flex-1 space-y-4 animate-enter" key={open.key}>
          {open.key !== "overview" && open.attention?.(s) && (
            <Notice kind="waiting">{open.attention(s)}</Notice>
          )}
          <Content submission={s} can={can} onChanged={changed} />
        </section>
      </div>
    </div>
  );
}
