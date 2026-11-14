import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, FileText, TriangleAlert } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useParams } from "react-router";

import { StageBadge } from "@/components/StageBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { NativeSelect } from "@/components/ui/native-select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { api, type ActivityEvent, type SubmissionDetail } from "@/lib/api";
import {
  formatDate,
  formatDateTime,
  formatDuration,
  formatMoney,
  formatNumber,
  label,
} from "@/lib/format";

function Field({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{name}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}

const numeric = "text-right tabular-nums";

export function SubmissionPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const submission = useQuery({ queryKey: ["submission", id], queryFn: () => api.submission(id) });
  const activity = useQuery({ queryKey: ["activity", id], queryFn: () => api.activity(id) });

  // Every action answers with the updated submission; the queue and log are refreshed.
  function changed(updated?: SubmissionDetail) {
    if (updated) queryClient.setQueryData(["submission", id], updated);
    void queryClient.invalidateQueries({ queryKey: ["activity", id] });
    void queryClient.invalidateQueries({ queryKey: ["submissions"] });
  }
  const documents = useQuery({ queryKey: ["documents", id], queryFn: () => api.documents(id) });
  const claim = useMutation({ mutationFn: () => api.claim(id), onSuccess: changed });
  const assign = useMutation({
    mutationFn: (underwriterId: string | null) => api.assign(id, underwriterId),
    onSuccess: changed,
  });

  if (submission.isPending) return <p className="text-muted-foreground">Loading…</p>;
  if (submission.isError) {
    return (
      <div>
        <BackLink />
        <p role="alert" className="mt-4 text-destructive">
          {submission.error.message}
        </p>
      </div>
    );
  }

  const s = submission.data;
  // The API says what may be done next; the page never works it out from the stage.
  const can = (name: string) => s.allowed_actions.some((a) => a.name === name && a.allowed);
  const hasProperty = s.lines.includes("property");
  const coverage = s.requested_coverage;
  const actionError = claim.error ?? assign.error;

  return (
    <div className="space-y-4">
      <BackLink />

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-semibold tracking-tight">{s.insured.legal_name}</h1>
            <StageBadge stage={s.stage} label={s.stage_label} />
          </div>
          <p className="mt-1 text-muted-foreground">
            {s.reference} · in this stage for {formatDuration(s.stage_entered_at)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {can("claim") && (
            <Button onClick={() => claim.mutate()} disabled={claim.isPending}>
              Assign to me
            </Button>
          )}
          {can("assign") && (
            <AssignControl
              current={s.assigned_underwriter?.id ?? ""}
              disabled={assign.isPending}
              onChange={(value) => assign.mutate(value || null)}
            />
          )}
        </div>
      </header>
      {actionError && (
        <p role="alert" className="text-destructive">
          {actionError.message}
        </p>
      )}

      <Card>
        <CardContent>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
            <Field name="Lines">
              <div className="flex flex-wrap gap-1">
                {s.lines.map((line) => (
                  <Badge key={line} variant="outline">
                    {label(line)}
                  </Badge>
                ))}
              </div>
            </Field>
            <Field name="Effective">
              {formatDate(s.effective_date)} to {formatDate(s.expiration_date)}
            </Field>
            <Field name="Assigned underwriter">
              {s.assigned_underwriter?.name ?? (
                <span className="text-muted-foreground">Unassigned</span>
              )}
            </Field>
            <Field name="Received">{formatDateTime(s.received_at)}</Field>
            <Field name="Broker">
              {s.broker.name}
              {!s.broker.appointed && (
                <Badge variant="secondary" className="ml-2">
                  Not appointed
                </Badge>
              )}
            </Field>
            <Field name="Producer">
              {s.producer ? (
                <>
                  {s.producer.name}
                  <span className="block text-xs text-muted-foreground">{s.producer.email}</span>
                </>
              ) : (
                "-"
              )}
            </Field>
            <Field name="Industry">
              {s.insured.industry_description ?? "-"}
              <span className="block text-xs text-muted-foreground">
                NAICS {s.insured.industry_code ?? "-"}
              </span>
            </Field>
            <Field name="Prior carrier">{s.prior_carrier ?? "-"}</Field>
            <Field name="Insured address">
              {s.insured.street ?? <span className="text-muted-foreground">Not yet read</span>}
              {s.insured.city && (
                <span className="block">
                  {s.insured.city}, {s.insured.state} {s.insured.postal_code}
                </span>
              )}
            </Field>
            <Field name="Annual revenue">{formatMoney(s.insured.annual_revenue)}</Field>
            {hasProperty && (
              <Field name="Total insured value">{formatMoney(s.total_insured_value)}</Field>
            )}
            {coverage.property && (
              <Field name="Property deductible">
                {formatMoney(coverage.property.deductible)}
                <span className="block text-xs text-muted-foreground">
                  {label(coverage.property.valuation)}
                </span>
              </Field>
            )}
            {coverage.general_liability && (
              <Field name="Liability limits requested">
                {formatMoney(coverage.general_liability.each_occurrence)} each occurrence
                <span className="block text-xs text-muted-foreground">
                  {formatMoney(coverage.general_liability.general_aggregate)} aggregate
                </span>
              </Field>
            )}
          </dl>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Documents and extracted values</CardTitle>
          <Link
            to={`/submissions/${id}/review`}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            <FileText className="size-4" aria-hidden />
            Review values against their source
          </Link>
        </CardHeader>
        <CardContent className="space-y-3">
          <p>
            {s.fact_counts.proposed} proposed, {s.fact_counts.confirmed} confirmed and{" "}
            {s.fact_counts.overridden} corrected values.{" "}
            <span className="text-muted-foreground">
              {s.document_count === 0
                ? "No documents: this submission did not come in through intake."
                : `${s.document_count} document${s.document_count === 1 ? "" : "s"}.`}
            </span>
          </p>
          {documents.data && documents.data.length > 0 && (
            <ul className="space-y-1">
              {documents.data.map((document) => {
                const run = document.latest_run;
                const failed = run?.findings.filter((f) => f.severity === "error").length ?? 0;
                return (
                  <li key={document.id} className="flex flex-wrap items-center gap-2">
                    <Badge variant="outline">{label(document.type)}</Badge>
                    {document.filename}
                    <span className="text-xs text-muted-foreground">
                      {!run
                        ? "not read"
                        : run.status === "succeeded"
                          ? `${run.value_count} values read by ${run.provider}`
                          : `not read: ${run.error}`}
                    </span>
                    {failed > 0 && (
                      <Badge variant="danger">
                        {failed} check{failed === 1 ? "" : "s"} failed
                      </Badge>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
          {s.attention.length > 0 && (
            <ul aria-label="Disagreements between documents" className="space-y-0.5 text-destructive">
              {s.attention.map((item, index) => (
                <li key={index}>
                  <TriangleAlert className="mr-1 inline size-3.5" aria-hidden />
                  {item.message}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Locations</CardTitle>
          <span className="text-xs text-muted-foreground">
            {s.locations.length} location{s.locations.length === 1 ? "" : "s"}
          </span>
        </CardHeader>
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>#</TableHead>
              <TableHead>Address</TableHead>
              <TableHead>Occupancy</TableHead>
              <TableHead>Construction</TableHead>
              <TableHead className={numeric}>Built</TableHead>
              <TableHead className={numeric}>Sq ft</TableHead>
              <TableHead className={numeric}>Protection class</TableHead>
              <TableHead>Sprinklers</TableHead>
              <TableHead className={numeric}>Building</TableHead>
              <TableHead className={numeric}>Contents</TableHead>
              <TableHead className={numeric}>Business income</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {s.locations.flatMap((location) =>
              location.buildings.map((building) => (
                <TableRow key={building.id}>
                  <TableCell className="tabular-nums">
                    {location.number}.{building.number}
                  </TableCell>
                  <TableCell>
                    {location.street}
                    <span className="block text-xs text-muted-foreground">
                      {location.city}, {location.state} {location.postal_code}
                    </span>
                  </TableCell>
                  <TableCell>{building.occupancy ?? "-"}</TableCell>
                  <TableCell>{label(building.construction_type)}</TableCell>
                  <TableCell className={numeric}>{building.year_built ?? "-"}</TableCell>
                  <TableCell className={numeric}>{formatNumber(building.square_feet)}</TableCell>
                  <TableCell className={numeric}>{building.protection_class ?? "-"}</TableCell>
                  <TableCell>
                    {building.sprinklered === null ? "-" : building.sprinklered ? "Yes" : "No"}
                  </TableCell>
                  <TableCell className={numeric}>{formatMoney(building.building_value)}</TableCell>
                  <TableCell className={numeric}>{formatMoney(building.contents_value)}</TableCell>
                  <TableCell className={numeric}>
                    {formatMoney(building.business_income_value)}
                  </TableCell>
                </TableRow>
              )),
            )}
          </TableBody>
        </Table>
      </Card>

      {s.liability_exposures.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Liability exposures</CardTitle>
          </CardHeader>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Class</TableHead>
                <TableHead>Description</TableHead>
                <TableHead>Exposure basis</TableHead>
                <TableHead className={numeric}>Exposure</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {s.liability_exposures.map((exposure) => (
                <TableRow key={exposure.id}>
                  <TableCell className="tabular-nums">{exposure.class_code}</TableCell>
                  <TableCell>{exposure.class_description ?? "-"}</TableCell>
                  <TableCell>{label(exposure.exposure_basis)}</TableCell>
                  <TableCell className={numeric}>
                    {exposure.exposure_basis === "area"
                      ? formatNumber(exposure.exposure_amount)
                      : formatMoney(exposure.exposure_amount)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Loss history</CardTitle>
          <span className="text-xs text-muted-foreground">
            {s.losses.length === 0
              ? "No losses reported in the last five years"
              : `${s.losses.length} claim${s.losses.length === 1 ? "" : "s"}, ${formatMoney(
                  s.losses.reduce((sum, l) => sum + Number(l.paid) + Number(l.reserved), 0),
                )} incurred`}
          </span>
        </CardHeader>
        {s.losses.length > 0 && (
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Date of loss</TableHead>
                <TableHead>Reported</TableHead>
                <TableHead>Line</TableHead>
                <TableHead>Description</TableHead>
                <TableHead>Claim</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className={numeric}>Paid</TableHead>
                <TableHead className={numeric}>Reserved</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {s.losses.map((loss) => (
                <TableRow key={loss.id}>
                  <TableCell className="tabular-nums">{formatDate(loss.date_of_loss)}</TableCell>
                  <TableCell className="tabular-nums">{formatDate(loss.date_reported)}</TableCell>
                  <TableCell>{label(loss.line)}</TableCell>
                  <TableCell>{loss.description ?? "-"}</TableCell>
                  <TableCell className="tabular-nums">{loss.claim_number ?? "-"}</TableCell>
                  <TableCell>{label(loss.status)}</TableCell>
                  <TableCell className={numeric}>{formatMoney(loss.paid)}</TableCell>
                  <TableCell className={numeric}>{formatMoney(loss.reserved)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Activity</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {can("add_note") && <NoteForm submissionId={id} onAdded={() => changed()} />}
          {activity.isPending && <p className="text-muted-foreground">Loading…</p>}
          <ol className="space-y-3">
            {activity.data?.map((event) => (
              <ActivityItem key={event.id} event={event} />
            ))}
          </ol>
        </CardContent>
      </Card>
    </div>
  );
}

function BackLink() {
  return (
    <Link
      to="/queue"
      className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
    >
      <ArrowLeft className="size-3.5" aria-hidden />
      Work queue
    </Link>
  );
}

function AssignControl(props: {
  current: string;
  disabled: boolean;
  onChange: (underwriterId: string) => void;
}) {
  const filters = useQuery({ queryKey: ["queue-filters"], queryFn: api.queueFilters });
  return (
    <NativeSelect
      aria-label="Assign underwriter"
      value={props.current}
      disabled={props.disabled || !filters.data}
      onChange={(event) => props.onChange(event.target.value)}
    >
      <option value="">Unassigned</option>
      {filters.data?.underwriters.map((u) => (
        <option key={u.id} value={u.id}>
          {u.name}
        </option>
      ))}
    </NativeSelect>
  );
}

function NoteForm({ submissionId, onAdded }: { submissionId: string; onAdded: () => void }) {
  const [text, setText] = useState("");
  const add = useMutation({
    mutationFn: () => api.addNote(submissionId, text),
    onSuccess: () => {
      setText("");
      onAdded();
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) add.mutate();
  }
  return (
    <form onSubmit={submit} className="flex items-start gap-2">
      <textarea
        aria-label="Note"
        placeholder="Add a note to the file"
        rows={2}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="min-h-9 flex-1 rounded-md border border-input bg-card px-3 py-2 text-sm shadow-xs outline-none placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring"
      />
      <Button type="submit" variant="outline" disabled={!text.trim() || add.isPending}>
        Add note
      </Button>
      {add.error && (
        <p role="alert" className="text-destructive">
          {add.error.message}
        </p>
      )}
    </form>
  );
}

function ActivityItem({ event }: { event: ActivityEvent }) {
  const note = typeof event.details.note === "string" ? event.details.note : null;
  return (
    <li className="flex gap-3">
      <span
        aria-hidden
        className={
          event.actor_type === "user"
            ? "mt-1.5 size-2 shrink-0 rounded-full bg-primary"
            : "mt-1.5 size-2 shrink-0 rounded-full border border-muted-foreground"
        }
      />
      <div className="min-w-0">
        <p>
          <span className="font-medium">{event.actor_name}</span>
          {event.actor_type !== "user" && (
            <span className="text-muted-foreground"> ({event.actor_type})</span>
          )}
          <span className="text-muted-foreground"> · {formatDateTime(event.occurred_at)}</span>
        </p>
        <p className="text-muted-foreground">{event.summary}</p>
        {note && <p className="mt-1 rounded-md bg-muted px-3 py-2">{note}</p>}
      </div>
    </li>
  );
}
