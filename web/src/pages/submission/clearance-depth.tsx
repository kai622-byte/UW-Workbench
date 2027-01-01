/**
 * The clearance depth pieces of the Clearance topic: how long the clearance
 * holds (cleared until, lapsed, revoked) with escalating and revoking it; the broker of
 * record letters with recording, rejecting and rescinding one; and OFAC screening with a
 * person's decision on a possible match. Every decision is the API's: a form is shown
 * only when the API offers its action.
 */

import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";

import { Next } from "@/components/next";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Marked, Notice, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import {
  api,
  type BrokerOfRecordLetter,
  type Line,
  type SanctionsMatch,
  type SanctionsResolution,
  type SubmissionClearance,
  type SubmissionDetail,
} from "@/lib/api";
import { aRole, formatDate, formatDateTime, label } from "@/lib/format";
import { cn } from "@/lib/utils";

type Done = (updated: SubmissionDetail) => void;

/** The reason and the choices of one decision. In the file, `next` frames the one that holds the hand-off. */
export function Deciding({ what, name, next, decide, children }: {
  what: "flag" | "match";
  name: string;
  next?: boolean;
  decide: { isPending: boolean; isSuccess: boolean; isError: boolean };
  children: ReactNode;
}) {
  const box = (thing?: object) => (
    <div {...thing} role="group" aria-label={name} tabIndex={next ? -1 : undefined}
      className={cn("min-w-0 flex-1 space-y-2", next && "rounded-lg border border-input p-2")}>
      {children}
    </div>
  );
  if (next === undefined) return box();
  return (
    <Next on={next && !decide.isPending && !decide.isSuccess} reserve={next}
      bar={{ sentence: `Decide the ${what}, with a reason.`, go: `Go to the ${what}` }}>
      {({ tag, thing }) => <div className="flex items-center gap-2">{tag}{box(thing)}</div>}
    </Next>
  );
}

/** A reason box and one button: escalate, revoke, reject. */
export function ReasonAction({
  name,
  button,
  placeholder,
  act,
  onDone,
}: {
  name: string;
  button: string;
  placeholder: string;
  act: (reason: string) => Promise<SubmissionDetail>;
  onDone: Done;
}) {
  const [reason, setReason] = useState("");
  const run = useMutation({ mutationFn: () => act(reason.trim()), onSuccess: onDone });
  return (
    <div role="group" aria-label={name} className="space-y-2">
      <label className="block text-xs">
        <span className="mb-1 block text-faint">Reason (required)</span>
        <Input
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder={placeholder}
          maxLength={4000}
        />
      </label>
      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!reason.trim() || run.isPending}
          onClick={() => run.mutate()}
        >
          {button}
        </Button>
        {run.isPending && <Working>Saving</Working>}
      </div>
      {run.isError && <Notice kind="failed" role="alert">{run.error.message}</Notice>}
    </div>
  );
}

// -- how long the clearance holds ------------------------------------------------------

export function ClearanceStatus({
  submission: s,
  clearance: c,
  can,
  onDone,
}: {
  submission: SubmissionDetail;
  clearance: SubmissionClearance;
  can: (action: string) => boolean;
  onDone: Done;
}) {
  const st = c.status;
  const escalated = st.escalated_at !== null && !st.revoked;
  if (!st.status && !st.escalated_at && !can("escalate_clearance")) return null;
  return (
    <div className="space-y-3 border-b pb-4" aria-label="How long the clearance holds">
      {st.revoked ? (
        <Notice kind="held">
          Clearance revoked by {st.revoked_by ?? "unknown"}
          {st.revoked_at ? `, ${formatDateTime(st.revoked_at)}` : ""}: {st.revocation_reason}. It stays open and no
          longer holds the insured; a person may end it.
        </Notice>
      ) : st.lapsed ? (
        <Notice kind="waiting">
          Clearance lapsed: no reply from the broker since it was cleared until {formatDate(st.cleared_until)}. It
          no longer holds the insured. A reply from the broker may clear it again; if it doesn’t,{" "}
          {aRole(st.manager_role)} can say why.
        </Notice>
      ) : st.cleared_until ? (
        <p>
          Cleared until <span className="type-value">{formatDate(st.cleared_until)}</span>
          <span className="text-muted-foreground">: any reply from the broker moves the date on.</span>
        </p>
      ) : null}
      {escalated && (
        <Notice kind="waiting">
          Escalated by {st.escalated_by ?? "unknown"}
          {st.escalated_at ? `, ${formatDateTime(st.escalated_at)}` : ""}: {st.escalation_reason}. Waiting on a
          person who may revoke the clearance, or leave it.
        </Notice>
      )}
      {can("escalate_clearance") && (
        <details>
          <summary className="link cursor-pointer text-xs">
            Escalate: kept alive without substance
          </summary>
          <div className="mt-2">
            <ReasonAction
              name="Escalate the clearance"
              button="Escalate the clearance"
              placeholder="What the replies have lacked"
              act={(reason) => api.escalateClearance(s.id, reason)}
              onDone={onDone}
            />
          </div>
        </details>
      )}
      {can("revoke_clearance") && (
        <ReasonAction
          name="Revoke the clearance"
          button="Revoke the clearance"
          placeholder="Why the clearance no longer holds"
          act={(reason) => api.revokeClearance(s.id, reason, s.version)}
          onDone={onDone}
        />
      )}
    </div>
  );
}

// -- broker of record letters -------------------------------------------------------------

const LETTER_MARK: Record<BrokerOfRecordLetter["status"], "waiting" | "done" | null> = {
  pending: "waiting",
  effective: "done",
  rescinded: null,
  rejected: null,
};

function letterState(letter: BrokerOfRecordLetter): string {
  if (letter.status === "pending") return `Pending: takes effect on ${formatDate(letter.effective_on)} unless rescinded`;
  if (letter.status === "effective") return `Effective since ${formatDate(letter.effective_on)}`;
  if (letter.status === "rescinded") return letter.status_reason ?? "Rescinded";
  return letter.status_reason ?? "Rejected";
}

function Letter({
  submissionId,
  letter,
  documents,
  can,
  onDone,
}: {
  submissionId: string;
  letter: BrokerOfRecordLetter;
  documents: SubmissionClearance["file_documents"];
  can: (action: string) => boolean;
  onDone: Done;
}) {
  const mine = letter.on_this_file && letter.status === "pending";
  return (
    <li className="space-y-2 border-t border-subtle pt-3 first:border-t-0 first:pt-0">
      <p>
        {letter.to_broker} for {letter.lines.map((x) => label(x).toLowerCase()).join(", ")}
        {letter.from_broker ? <span className="text-muted-foreground"> in place of {letter.from_broker}</span> : null}
      </p>
      <Marked kind={LETTER_MARK[letter.status]}>{letterState(letter)}</Marked>
      <p className="text-xs text-muted-foreground">
        {letter.document_name ?? "document removed"} · received {formatDate(letter.received_at)}
        {letter.signed_by ? ` · signed by ${letter.signed_by}${letter.signer_title ? `, ${letter.signer_title}` : ""}` : " · not signed"}
        {letter.on_letterhead ? " · on letterhead" : " · not on letterhead"}
        {letter.recorded_by ? ` · recorded by ${letter.recorded_by}` : ""}
        {!letter.on_this_file && letter.submission_reference ? ` · on ${letter.submission_reference}` : ""}
      </p>
      {mine && can("record_rescission") && (
        <details>
          <summary className="link cursor-pointer text-xs">Record a rescinding letter</summary>
          <RescissionForm submissionId={submissionId} letter={letter} documents={documents} onDone={onDone} />
        </details>
      )}
      {mine && can("reject_letter") && (
        <details>
          <summary className="link cursor-pointer text-xs">Reject the letter</summary>
          <div className="mt-2">
            <ReasonAction
              name="Reject the letter"
              button="Reject the letter"
              placeholder="What is wrong with it"
              act={(reason) => api.rejectLetter(submissionId, letter.id, reason)}
              onDone={onDone}
            />
          </div>
        </details>
      )}
    </li>
  );
}

function RescissionForm({
  submissionId,
  letter,
  documents,
  onDone,
}: {
  submissionId: string;
  letter: BrokerOfRecordLetter;
  documents: SubmissionClearance["file_documents"];
  onDone: Done;
}) {
  const choices = documents.filter((d) => d.id !== letter.document_id);
  const [documentId, setDocumentId] = useState(choices[0]?.id ?? "");
  const [received, setReceived] = useState(choices[0]?.received_at.slice(0, 10) ?? "");
  const run = useMutation({
    mutationFn: () => api.recordRescission(submissionId, letter.id, { document_id: documentId, received_on: received }),
    onSuccess: onDone,
  });
  if (choices.length === 0) return <p className="mt-2 text-xs text-faint">No other document on this file to record it from.</p>;
  return (
    <div role="group" aria-label="Record a rescinding letter" className="mt-2 flex flex-wrap items-end gap-2">
      <label className="text-xs">
        <span className="mb-1 block text-faint">Rescinding letter</span>
        <NativeSelect value={documentId} onChange={(event) => setDocumentId(event.target.value)}>
          {choices.map((d) => (
            <option key={d.id} value={d.id}>
              {d.filename}
            </option>
          ))}
        </NativeSelect>
      </label>
      <label className="text-xs">
        <span className="mb-1 block text-faint">Received on</span>
        <Input type="date" value={received} onChange={(event) => setReceived(event.target.value)} className="w-44" />
      </label>
      <Button type="button" variant="outline" size="sm" disabled={!documentId || !received || run.isPending} onClick={() => run.mutate()}>
        Record the rescission
      </Button>
      {run.isPending && <Working>Saving</Working>}
      {run.isError && <Notice kind="failed" role="alert">{run.error.message}</Notice>}
    </div>
  );
}

function RecordLetterForm({
  submission: s,
  clearance: c,
  onDone,
}: {
  submission: SubmissionDetail;
  clearance: SubmissionClearance;
  onDone: Done;
}) {
  const first = c.letter_documents[0];
  const [documentId, setDocumentId] = useState(first?.id ?? "");
  const [letterhead, setLetterhead] = useState(false);
  const [signed, setSigned] = useState(false);
  const [signedBy, setSignedBy] = useState("");
  const [title, setTitle] = useState("");
  const [letterDate, setLetterDate] = useState("");
  const [received, setReceived] = useState(first?.received_at.slice(0, 10) ?? "");
  const [lines, setLines] = useState<Line[]>(s.lines);
  const [replaces, setReplaces] = useState(c.brokers[0]?.id ?? "");
  const record = useMutation({
    mutationFn: () =>
      api.recordLetter(s.id, {
        document_id: documentId,
        on_letterhead: letterhead,
        signed,
        signed_by: signed ? signedBy.trim() : undefined,
        signer_title: title.trim() || undefined,
        letter_date: letterDate || undefined,
        received_on: received || undefined,
        lines,
        from_broker_id: replaces || undefined,
      }),
    onSuccess: onDone,
  });
  const ready = documentId && lines.length > 0 && (!signed || signedBy.trim());
  function submit(event: FormEvent) {
    event.preventDefault();
    if (ready) record.mutate();
  }
  return (
    <form onSubmit={submit} aria-label="Record a broker of record letter" className="space-y-3 rounded-lg border p-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-xs">
          <span className="mb-1 block text-faint">Letter</span>
          <NativeSelect
            value={documentId}
            onChange={(event) => {
              setDocumentId(event.target.value);
              const d = c.letter_documents.find((x) => x.id === event.target.value);
              if (d) setReceived(d.received_at.slice(0, 10));
            }}
          >
            {c.letter_documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.filename}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-faint">Received on</span>
          <Input type="date" value={received} onChange={(event) => setReceived(event.target.value)} className="w-44" />
        </label>
        <label className="text-xs">
          <span className="mb-1 block text-faint">Dated</span>
          <Input type="date" value={letterDate} onChange={(event) => setLetterDate(event.target.value)} className="w-44" />
        </label>
        {c.brokers.length > 0 && (
          <label className="text-xs">
            <span className="mb-1 block text-faint">In place of</span>
            <NativeSelect value={replaces} onChange={(event) => setReplaces(event.target.value)}>
              {c.brokers.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
              <option value="">Not named</option>
            </NativeSelect>
          </label>
        )}
      </div>
      <fieldset className="flex flex-wrap gap-3 text-sm">
        <legend className="mb-1 text-xs text-faint">Lines it covers</legend>
        {s.lines.map((line) => (
          <label key={line} className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={lines.includes(line)}
              onChange={(event) => setLines(event.target.checked ? [...lines, line] : lines.filter((x) => x !== line))}
            />
            {label(line)}
          </label>
        ))}
      </fieldset>
      <fieldset className="space-y-2 text-sm">
        <legend className="mb-1 text-xs text-faint">As you see it on the letter</legend>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={letterhead} onChange={(event) => setLetterhead(event.target.checked)} />
          On the insured&apos;s letterhead
        </label>
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={signed} onChange={(event) => setSigned(event.target.checked)} />
          Signed
        </label>
        {signed && (
          <div className="flex flex-wrap gap-2">
            <label className="text-xs">
              <span className="mb-1 block text-faint">Signed by</span>
              <Input value={signedBy} onChange={(event) => setSignedBy(event.target.value)} maxLength={200} />
            </label>
            <label className="text-xs">
              <span className="mb-1 block text-faint">Title</span>
              <Input value={title} onChange={(event) => setTitle(event.target.value)} maxLength={200} />
            </label>
          </div>
        )}
        {(!letterhead || !signed) && (
          <p className="text-xs text-faint">A letter not on letterhead, or not signed, is recorded as rejected.</p>
        )}
      </fieldset>
      <div className="flex items-center gap-2">
        <Button type="submit" variant="outline" size="sm" disabled={!ready || record.isPending}>
          Record the letter
        </Button>
        {record.isPending && <Working>Saving</Working>}
      </div>
      {record.isError && <Notice kind="failed" role="alert">{record.error.message}</Notice>}
    </form>
  );
}

export function LettersCard({
  submission: s,
  clearance: c,
  can,
  onDone,
}: {
  submission: SubmissionDetail;
  clearance: SubmissionClearance;
  can: (action: string) => boolean;
  onDone: Done;
}) {
  if (c.letters.length === 0 && !can("record_letter")) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Broker of record letters</CardTitle>
        <span className="text-xs text-muted-foreground">
          the only way to displace the incumbent or the cleared broker
        </span>
      </CardHeader>
      <CardContent className="space-y-4">
        {c.letters.length === 0 ? (
          <p className="text-muted-foreground">No letter recorded on this submission.</p>
        ) : (
          <ul aria-label="Letters" className="space-y-3">
            {c.letters.map((letter) => (
              <Letter
                key={letter.id}
                submissionId={s.id}
                letter={letter}
                documents={c.file_documents}
                can={can}
                onDone={onDone}
              />
            ))}
          </ul>
        )}
        {can("record_letter") && <RecordLetterForm submission={s} clearance={c} onDone={onDone} />}
      </CardContent>
    </Card>
  );
}

// -- OFAC screening --------------------------------------------------------------------------

/** What a possible match says of the entry: on OFAC's lists its kind, programmes, list and
 * number; on the stand-in its invented country, programme and day. */
function entryWords(match: SanctionsMatch): string {
  if (match.list_name) {
    const programmes = match.programmes.length
      ? `${match.programmes.length === 1 ? "programme" : "programmes"} ${match.programmes.join(", ")}`
      : "programmes unknown";
    return [match.kind ?? "kind unknown", programmes, `${match.list_name}, entry ${match.number ?? "unknown"}`].join(" · ");
  }
  return [
    match.country ?? "country unknown",
    match.program ?? "programme unknown",
    ...(match.listed_on ? [`listed ${formatDate(match.listed_on)}`] : []),
    ...(match.synthetic ? ["synthetic list"] : []),
  ].join(" · ");
}

function entryName(match: SanctionsMatch): string {
  return match.alternate_name ? `${match.matched_name} (${match.alternate_type} ${match.alternate_name})` : match.matched_name;
}

function SanctionsDecision({ submissionId, version, match, next, onDone }: { submissionId: string; version: number; match: SanctionsMatch; next?: boolean; onDone: Done }) {
  const [reason, setReason] = useState("");
  const decide = useMutation({
    mutationFn: (resolution: SanctionsResolution) => api.resolveSanctions(submissionId, match.id, resolution, reason.trim(), version),
    onSuccess: onDone,
  });
  return (
    <Deciding what="match" name={`Decide: ${match.screened_name}`} next={next} decide={decide}>
      <label className="block text-xs">
        <span className="mb-1 block text-faint">Reason (required)</span>
        <Input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Why, for the log" maxLength={4000} />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        {(["not_a_match", "confirmed_match"] as const).map((resolution) => (
          <Button
            key={resolution}
            type="button"
            variant="outline"
            size="sm"
            disabled={!reason.trim() || decide.isPending}
            onClick={() => decide.mutate(resolution)}
          >
            {resolution === "not_a_match" ? "Not a match" : "Confirmed match"}
          </Button>
        ))}
        {decide.isPending && <Working>Saving</Working>}
      </div>
      {decide.isError && <Notice kind="failed" role="alert">{decide.error.message}</Notice>}
    </Deciding>
  );
}

export function SanctionsMatchView({
  submissionId,
  version,
  match,
  canDecide,
  next,
  onDone,
}: {
  submissionId: string;
  version: number;
  match: SanctionsMatch;
  canDecide: boolean;
  next?: boolean;
  onDone: Done;
}) {
  const open = match.resolution === null;
  return (
    <div className="space-y-2">
      {open ? (
        <Marked kind="held">
          Possible match, hand-off held: {match.screened_name} reads {Math.round(match.closeness * 100)}% alike with{" "}
          {entryName(match)}
        </Marked>
      ) : match.resolution === "confirmed_match" ? (
        <Marked kind="held">
          Confirmed match: {match.screened_name} is {entryName(match)}. A person decides what follows.
        </Marked>
      ) : (
        <p className="text-muted-foreground">
          Not a match: {match.screened_name} and {entryName(match)}
        </p>
      )}
      <p className="text-xs text-muted-foreground">
        {entryWords(match)} · found {formatDateTime(match.screened_at)}, last screened{" "}
        {formatDateTime(match.last_screened_at)}
      </p>
      {!open && (
        <p className="text-xs text-muted-foreground">
          {match.resolution_label} · {match.resolved_by ?? "unknown"}
          {match.resolved_at ? `, ${formatDateTime(match.resolved_at)}` : ""}: {match.reason}
        </p>
      )}
      {open && canDecide && <SanctionsDecision submissionId={submissionId} version={version} match={match} next={next} onDone={onDone} />}
    </div>
  );
}

export function SanctionsCard({
  submission: s,
  clearance: c,
  can,
  next,
  onDone,
}: {
  submission: SubmissionDetail;
  clearance: SubmissionClearance;
  can: (action: string) => boolean;
  next?: boolean;
  onDone: Done;
}) {
  const first = next && c.sanctions.find((match) => match.resolution === null);
  const screening = c.screening;
  if (!screening && c.sanctions.length === 0) return null;
  const names = screening ? (screening.names.length === 1 ? "1 name" : `${screening.names.length} names`) : "";
  const notCompared = screening?.not_compared ?? [];
  const compared = (screening?.names.length ?? 0) - notCompared.length;
  return (
    <Card aria-label="OFAC screening">
      <CardHeader>
        <CardTitle>OFAC screening</CardTitle>
        {screening?.synthetic && <Tag>Synthetic</Tag>}
      </CardHeader>
      <CardContent className="space-y-4">
        {screening && (
          <p className="text-body">
            {screening.answered_by.charAt(0).toUpperCase() + screening.answered_by.slice(1)}
          </p>
        )}
        {screening?.not_screened ? (
          <Notice kind="held">Not screened, hand-off held: {screening.not_screened}</Notice>
        ) : (
          screening && (
            <p className="text-muted-foreground">
              {names} screened {formatDateTime(screening.screened_at)}: the insured and every named insured. Screened
              again when a name changes or one is added
              {screening.synthetic ? "." : ", and when OFAC publishes newer lists."}
            </p>
          )
        )}
        {!screening?.not_screened &&
          notCompared.map((words) => (
            <Notice key={words} kind="waiting">
              {words}.
            </Notice>
          ))}
        {c.sanctions.length === 0 ? (
          !screening?.not_screened &&
          compared > 0 && (
            <Marked kind="done">
              {notCompared.length ? "No possible match among the names compared." : "No possible match."}
            </Marked>
          )
        ) : (
          <ul aria-label="Possible sanctions matches" className="space-y-4">
            {c.sanctions.map((match) => (
              <li key={match.id}>
                <SanctionsMatchView
                  submissionId={s.id}
                  version={s.version}
                  match={match}
                  canDecide={can("resolve_sanctions_match")}
                  next={match === first}
                  onDone={onDone}
                />
              </li>
            ))}
          </ul>
        )}
        <p className="text-xs text-faint">Nothing is blocked or ended by a match; a person decides.</p>
      </CardContent>
    </Card>
  );
}
