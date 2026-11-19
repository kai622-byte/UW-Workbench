/** The claims table of the Loss runs topic: its columns, the place a claim was read from, and the form to add a claim. */

import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { columnHelper } from "@/components/DataTable";
import { DocumentView } from "@/components/DocumentView";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { Loading, Unknown } from "@/components/ui/states";
import { api, type Claim, type ClaimInput, type ClaimSort, type Losses, type SubmissionDetail } from "@/lib/api";
import { formatDate, label } from "@/lib/format";
import { cn } from "@/lib/utils";

import { Amount, Clipped, Known } from "./pieces";

// -- the claims table ------------------------------------------------------------------------

const claimHelper = columnHelper<Claim>();

export function claimColumns(selected: string, onSelect: (id: string) => void, canExclude: boolean,
  onExclude: (claim: Claim) => void) {
  return claimHelper.columns([
    claimHelper.accessor("claim_number", {
      header: "Claim",
      enableHiding: false,
      cell: ({ row }) => {
        const c = row.original;
        return (
          <span className="block min-w-28 space-y-0.5">
            <span className={cn("block whitespace-nowrap", c.excluded && "text-muted-foreground line-through")}>
              {c.claim_number ?? <Unknown />}
            </span>
            {c.excluded ? (
              <span className="block max-w-52 text-xs text-muted-foreground">
                Excluded: {c.excluded_reason}
                {c.excluded_by ? ` (${c.excluded_by})` : ""}
              </span>
            ) : (
              c.proposed.length > 0 && (
                // Routine: every value read from a loss run starts proposed. Plain words, so
                // the ochre stays for what needs a person (Step 3b).
                <span className="block text-xs whitespace-nowrap text-faint">{c.proposed.length} unconfirmed</span>
              )
            )}
            {canExclude && (
              <Button variant="link" size="sm" className="block h-auto px-0 text-xs" onClick={() => onExclude(c)}>
                {c.excluded ? "Include" : "Exclude"}
              </Button>
            )}
          </span>
        );
      },
    }),
    claimHelper.accessor("line", { header: "Line", cell: ({ getValue }) => <Known value={getValue()} /> }),
    claimHelper.accessor("date_of_loss", {
      header: "Loss date",
      cell: ({ getValue }) => (
        <span className="whitespace-nowrap tabular-nums">
          {getValue() === null ? <Unknown /> : formatDate(getValue())}
        </span>
      ),
    }),
    claimHelper.accessor("status", { header: "Status", cell: ({ getValue }) => <Known value={getValue()} /> }),
    claimHelper.accessor("paid", {
      header: "Paid",
      cell: ({ getValue }) => <span className="whitespace-nowrap tabular-nums"><Amount value={getValue()} /></span>,
    }),
    claimHelper.accessor("reserved", {
      header: "Reserved",
      cell: ({ getValue }) => <span className="whitespace-nowrap tabular-nums"><Amount value={getValue()} /></span>,
    }),
    claimHelper.accessor("incurred", {
      header: "Incurred",
      cell: ({ getValue }) => <span className="whitespace-nowrap tabular-nums"><Amount value={getValue()} /></span>,
    }),
    claimHelper.accessor("description", {
      header: "Description",
      cell: ({ getValue }) => <Clipped text={getValue()} />,
    }),
    claimHelper.accessor((c) => c.source.label, {
      id: "source",
      header: "Source",
      cell: ({ row }) => {
        const c = row.original;
        const current = selected === c.id;
        return (
          <button
            type="button"
            aria-pressed={current}
            onClick={() => onSelect(current ? "" : c.id)}
            className={cn("link text-left", current && "rounded-sm bg-accent px-1")}
            title="Show where this claim came from"
          >
            {c.source.label}
          </button>
        );
      },
    }),
  ]);
}

export const NO_CLAIMS: Claim[] = [];
export const CLAIMS_PAGE = 25;
export const SORTS: ClaimSort[] = [
  "claim_number", "line", "date_of_loss", "status", "paid", "reserved", "incurred", "source",
  "description",
]; // prettier-ignore

/** The place a claim was read from, beside the table. */
export function ClaimSourcePanel({ claim, submissionId }: { claim: Claim; submissionId: string }) {
  const documents = useQuery({
    queryKey: ["documents", submissionId],
    queryFn: () => api.documents(submissionId),
    enabled: claim.source.kind === "document",
  });
  const source = claim.source;
  const document = documents.data?.find((d) => d.id === source.document_id);
  const place = useRef<HTMLElement>(null);
  // Beside the table on a wide screen, below it otherwise: bring it into view.
  useEffect(() => {
    void place.current?.scrollIntoView({ block: "nearest" });
  }, []);
  return (
    <aside
      ref={place}
      aria-label="Where the claim came from"
      className={cn("flex flex-col rounded-lg border bg-card animate-enter", source.kind === "document" && "min-h-80")}
    >
      <div className="border-b px-3 py-2">
        <p>
          Claim {claim.claim_number ?? "(no number)"}{" "}
          <span className="text-muted-foreground">· {source.label}</span>
        </p>
        {source.quote && (
          <p className="text-xs text-faint">
            Read as "{source.quote}"{source.page ? ` on page ${source.page}` : ""}
            {source.cell ? ` in ${source.cell}` : ""}
          </p>
        )}
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        {source.kind === "document" ? (
          document ? (
            <DocumentView
              document={document}
              place={{ page: source.page, quote: source.quote, cell: source.cell }}
              anchors={source.anchors}
            />
          ) : documents.isError ? (
            <Notice kind="failed" role="alert" className="p-4">
              {documents.error.message}
            </Notice>
          ) : (
            <Loading what="the loss run" className="p-4" />
          )
        ) : (
          <p className="p-4 text-muted-foreground">
            {source.kind === "person"
              ? `${source.label}: there is no document behind it.`
              : source.kind === "provider"
                ? `${source.label}: not read from a loss run, so there is no page to show.`
                : `${source.label}: there is no page to show.`}
          </p>
        )}
      </div>
    </aside>
  );
}

export function AddClaimForm({
  submission: s,
  onDone,
  onCancel,
}: {
  submission: SubmissionDetail;
  onDone: (losses: Losses) => void;
  onCancel: () => void;
}) {
  const [claim, setClaim] = useState<ClaimInput>({ claim_number: "", line: s.lines[0] ?? null });
  const add = useMutation({ mutationFn: () => api.addClaim(s.id, clean(claim)), onSuccess: onDone });
  const set = (key: keyof ClaimInput) => (event: { target: { value: string } }) =>
    setClaim({ ...claim, [key]: event.target.value });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (claim.claim_number.trim()) add.mutate();
  }
  const field = "block text-xs";
  const caption = "mb-1 block text-faint";
  return (
    <form onSubmit={submit} aria-label="Add a claim" className="space-y-3 rounded-lg border bg-card p-3 animate-enter">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className={field}>
          <span className={caption}>Claim number (required)</span>
          <Input value={claim.claim_number} onChange={set("claim_number")} autoFocus maxLength={60} />
        </label>
        <label className={field}>
          <span className={caption}>Line</span>
          <NativeSelect value={claim.line ?? ""} onChange={set("line")}>
            <option value="">Not stated</option>
            {["general_liability", "commercial_auto", "workers_compensation", "excess", "property"].map(
              (line) => (
                <option key={line} value={line}>
                  {label(line)}
                </option>
              ),
            )}
          </NativeSelect>
        </label>
        <label className={field}>
          <span className={caption}>Date of loss</span>
          <Input type="date" value={claim.date_of_loss ?? ""} onChange={set("date_of_loss")} />
        </label>
        <label className={field}>
          <span className={caption}>Status</span>
          <NativeSelect value={claim.status ?? ""} onChange={set("status")}>
            <option value="">Not stated</option>
            {["open", "closed", "reopened"].map((status) => (
              <option key={status} value={status}>
                {label(status)}
              </option>
            ))}
          </NativeSelect>
        </label>
        <label className={field}>
          <span className={caption}>Paid (empty if not known)</span>
          <Input inputMode="decimal" value={claim.paid ?? ""} onChange={set("paid")} />
        </label>
        <label className={field}>
          <span className={caption}>Reserved (empty if not known)</span>
          <Input inputMode="decimal" value={claim.reserved ?? ""} onChange={set("reserved")} />
        </label>
        <label className={cn(field, "sm:col-span-2")}>
          <span className={caption}>Description</span>
          <Input value={claim.description ?? ""} onChange={set("description")} maxLength={500} />
        </label>
      </div>
      <p className="text-xs text-faint">
        An amount left empty is unknown, not zero. The claim is recorded as given by you.
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" variant="outline" disabled={!claim.claim_number.trim() || add.isPending}>
          Add the claim
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        {add.isPending && <Working>Saving</Working>}
      </div>
      {add.error && (
        <Notice kind="failed" role="alert">
          {add.error.message}
        </Notice>
      )}
    </form>
  );
}

function clean(claim: ClaimInput): ClaimInput {
  const kept = Object.entries(claim).filter(([, v]) => v !== null && v !== undefined && String(v).trim() !== "");
  return Object.fromEntries(kept.map(([k, v]) => [k, String(v).trim()])) as unknown as ClaimInput;
}
