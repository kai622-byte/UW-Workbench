/**
 * Ingestion (`m2f-ingestion`): the senders an outside ingestion product delivers as, their
 * keys (shown once, when issued), and the deliveries they made with what the checks
 * found. A delivery that waits for a person (its broker contact is not known) is placed
 * with a broker here and taken in again.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, Search } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import {
  ColumnChooser,
  columnHelper,
  DataTable,
  ExportButton,
  Pager,
  SavedViews,
  useDataTable,
} from "@/components/DataTable";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice, NoticeList, rowTint, Tag } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type DeliveryQuery, type DeliveryRow, type Sender } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { DELIVERY_STATUS_MARK, findingMark } from "@/lib/status";
import { useUrlState } from "@/lib/url-state";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 25;
const NO_SENDERS: Sender[] = [];
const NO_ROWS: DeliveryRow[] = [];

const STATUS_WORDS: Record<DeliveryRow["status"], string> = {
  received: "Waits for a person",
  processed: "Landed",
  rejected: "Rejected",
  failed: "Failed",
};
const STATUS_FILTERS: { value: string; label: string }[] = [
  { value: "", label: "Any status" },
  { value: "received", label: STATUS_WORDS.received },
  { value: "processed", label: STATUS_WORDS.processed },
  { value: "rejected", label: STATUS_WORDS.rejected },
  { value: "failed", label: STATUS_WORDS.failed },
];

function product(row: { product: string; product_version: string | null }) {
  return row.product_version ? `${row.product} ${row.product_version}` : row.product;
}

function problems(row: DeliveryRow) {
  return row.findings.filter((f) => f.severity === "error").length;
}

export function IngestionPage() {
  return (
    <div className="space-y-8">
      <header>
        <h1 className="type-page-title">Ingestion</h1>
        <p className="mt-1 max-w-3xl text-muted-foreground">
          An outside ingestion product delivers submissions here as structured data, signed with a sender&apos;s
          key. Each delivery is stored as received, then its values go through the same checks as the built-in
          reader&apos;s and become proposed facts naming the product that delivered them.
        </p>
      </header>
      <SendersSection />
      <DeliveriesSection />
    </div>
  );
}

// -- senders ------------------------------------------------------------------------------

function SendersSection() {
  const queryClient = useQueryClient();
  const senders = useQuery({ queryKey: ["ingestion", "senders"], queryFn: api.senders });
  // The key just issued, shown once: it is stored only as a hash.
  const [issued, setIssued] = useState<Sender | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["ingestion", "senders"] });
  const onIssued = (sender: Sender) => {
    setIssued(sender);
    void refresh();
  };
  const issue = useMutation({ mutationFn: api.issueSenderKey, onSuccess: onIssued });
  const revoke = useMutation({
    mutationFn: api.revokeSenderKey,
    onSuccess: (sender) => {
      if (issued?.id === sender.id) setIssued(null);
      void refresh();
    },
  });
  const busy = issue.isPending || revoke.isPending;

  const helper = columnHelper<Sender>();
  const columns = helper.columns([
    // Ids of their own: the deliveries' table below shares the address bar's sort and
    // hidden columns.
    helper.accessor((s) => s.name, { id: "sender", header: "Sender", enableSorting: false }),
    helper.accessor((s) => s.product, { id: "sender_product", header: "Product", enableSorting: false }),
    helper.accessor((s) => s.key_prefix, {
      id: "sender_key",
      header: "Key",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.active ? (
          <span className="font-mono text-xs">{row.original.key_prefix}…</span>
        ) : (
          <Tag>Revoked</Tag>
        ),
    }),
    helper.accessor((s) => s.last_delivery_at, {
      id: "sender_last_delivery",
      header: "Last delivery",
      enableSorting: false,
      cell: ({ getValue }) => {
        const value = getValue();
        return value ? formatDateTime(value) : <span className="text-faint">None yet</span>;
      },
    }),
    helper.display({
      id: "sender_actions",
      header: () => <span className="sr-only">Key</span>,
      cell: ({ row }) => (
        <span className="flex justify-end gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={busy}
            onClick={() => issue.mutate(row.original.id)}
            aria-label={`Issue a new key to ${row.original.name}`}
          >
            <KeyRound aria-hidden />
            Issue a new key
          </Button>
          {row.original.active && (
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => revoke.mutate(row.original.id)}
              aria-label={`Revoke the key of ${row.original.name}`}
            >
              Revoke
            </Button>
          )}
        </span>
      ),
    }),
  ]);
  const url = useUrlState();
  const table = useDataTable({ columns, data: senders.data ?? NO_SENDERS, url, defaultSort: "sender" });

  return (
    <section aria-labelledby="senders-heading" className="space-y-3">
      <div>
        <h2 id="senders-heading" className="type-section-header">
          Senders
        </h2>
        <p className="text-muted-foreground">
          Who may deliver. A key is shown once, when it is issued; issuing a new one or revoking it stops the old
          key at once. Deliveries already taken in are kept.
        </p>
      </div>
      <SenderForm onCreated={onIssued} />
      {issued?.key && <IssuedKey sender={issued} onDone={() => setIssued(null)} />}
      {(issue.error ?? revoke.error) && (
        <Notice kind="failed" role="alert">
          The key was not changed: {(issue.error ?? revoke.error)?.message}
        </Notice>
      )}
      <DataTable
        table={table}
        label="Senders"
        error={senders.isError ? `Could not load the senders: ${senders.error.message}` : null}
        empty={senders.isLoading ? "Loading…" : "No sender yet."}
      />
    </section>
  );
}

function SenderForm({ onCreated }: { onCreated: (sender: Sender) => void }) {
  const [name, setName] = useState("");
  const [productName, setProductName] = useState("");
  const create = useMutation({
    mutationFn: () => api.createSender({ name: name.trim(), product: productName.trim() }),
    onSuccess: (sender) => {
      setName("");
      setProductName("");
      onCreated(sender);
    },
  });
  const valid = name.trim() !== "" && productName.trim() !== "";
  function submit(event: FormEvent) {
    event.preventDefault();
    if (valid) create.mutate();
  }
  return (
    <form onSubmit={submit} aria-label="Create a sender" className="space-y-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="space-y-1">
          <span className="block text-xs text-faint">Sender</span>
          <Input
            aria-label="Sender"
            placeholder="Who delivers, for the list"
            className="h-8 w-60"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-faint">Product</span>
          <Input
            aria-label="Product"
            placeholder="The ingestion product's name"
            className="h-8 w-60"
            value={productName}
            onChange={(event) => setProductName(event.target.value)}
          />
        </label>
        <Button type="submit" size="sm" disabled={!valid || create.isPending}>
          Create a sender
        </Button>
      </div>
      {create.error && (
        <Notice kind="failed" role="alert">
          The sender was not created: {create.error.message}
        </Notice>
      )}
    </form>
  );
}

function IssuedKey({ sender, onDone }: { sender: Sender; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(sender.key ?? "");
    setCopied(true);
  };
  return (
    <div role="region" aria-label="The new key" className="space-y-2 rounded-lg border p-3 animate-enter">
      <Notice kind="waiting">
        The key for {sender.name}. Copy it now: it is not shown again, and the workbench keeps only a hash of it.
      </Notice>
      <div className="flex flex-wrap items-center gap-2">
        <code aria-label="Key" className="rounded-sm border bg-muted px-2 py-1 font-mono text-xs break-all select-all">
          {sender.key}
        </code>
        <Button variant="outline" size="sm" onClick={() => void copy()}>
          <Copy aria-hidden />
          Copy
        </Button>
        {copied && <Marked kind="done">Copied</Marked>}
        <Button variant="ghost" size="sm" onClick={onDone}>
          I have copied it
        </Button>
      </div>
      <p className="text-xs text-faint">
        An outside product sends it in the <code className="font-mono">X-Workbench-Sender-Key</code> header. To send
        the synthetic samples: <code className="font-mono">make deliver KEY=…</code>
      </p>
    </div>
  );
}

// -- deliveries -----------------------------------------------------------------------------

function DeliveriesSection() {
  const url = useUrlState();
  const { get, update } = url;
  const page = Number(get("page")) || 1;
  const q = get("q");
  const [search, setSearch] = useState(q);
  const [shownQ, setShownQ] = useState(q);
  if (q !== shownQ) {
    setShownQ(q);
    setSearch(q);
  }
  const searchTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(searchTimer.current), []);
  function onSearch(value: string) {
    setSearch(value);
    clearTimeout(searchTimer.current);
    const replacedAt = url.replacements();
    searchTimer.current = setTimeout(() => {
      if (url.replacements() === replacedAt) update({ q: value.trim(), page: "" });
    }, 250);
  }

  const query: DeliveryQuery = {
    status: get("status"),
    q,
    sort: get("sort") || "received_at",
    order: get("order") === "asc" ? "asc" : "desc",
    page,
    page_size: PAGE_SIZE,
  };
  const deliveries = useQuery({
    queryKey: ["ingestion", "deliveries", query],
    queryFn: () => api.deliveries(query),
    placeholderData: keepPreviousData,
  });
  const selectedId = get("delivery");
  const rows = deliveries.data?.items ?? NO_ROWS;
  const selected = rows.find((row) => row.id === selectedId) ?? null;

  const helper = columnHelper<DeliveryRow>();
  const columns = helper.columns([
    helper.accessor("received_at", {
      header: "Received",
      cell: ({ getValue }) => <span className="whitespace-nowrap">{formatDateTime(getValue())}</span>,
    }),
    helper.accessor("external_id", {
      header: "Sender's reference",
      cell: ({ row }) => (
        <button
          type="button"
          className="link text-left"
          aria-expanded={row.original.id === selectedId}
          onClick={() => update({ delivery: row.original.id === selectedId ? "" : row.original.id })}
        >
          {row.original.external_id}
        </button>
      ),
    }),
    helper.accessor("sender_name", { header: "Sender", enableSorting: false }),
    helper.accessor("product", { header: "Product", cell: ({ row }) => product(row.original) }),
    helper.accessor("status", {
      header: "Status",
      cell: ({ getValue }) => <Tag kind={DELIVERY_STATUS_MARK[getValue()]}>{STATUS_WORDS[getValue()]}</Tag>,
    }),
    helper.accessor("value_count", {
      header: "Values",
      cell: ({ getValue }) => <span className="tabular-nums">{getValue()}</span>,
    }),
    helper.display({
      id: "findings",
      header: "What the checks found",
      cell: ({ row }) => {
        const failed = problems(row.original);
        const total = row.original.findings.length;
        if (total === 0) return <span className="text-faint">Nothing</span>;
        return (
          <Marked kind={failed ? "failed" : "waiting"}>
            {failed ? `${failed} failed` : ""}
            {failed && total > failed ? ", " : ""}
            {total > failed ? `${total - failed} to note` : ""}
          </Marked>
        );
      },
    }),
    helper.display({
      id: "submission",
      header: "Submission",
      cell: ({ row }) =>
        row.original.submission_id ? (
          <Link to={`/submissions/${row.original.submission_id}`} className="link">
            {row.original.submission_reference}
            <span className="text-muted-foreground"> · {row.original.insured_name}</span>
          </Link>
        ) : (
          <span className="text-faint">None</span>
        ),
    }),
  ]);
  const table = useDataTable({ columns, data: rows, url, defaultSort: "received_at" });
  const total = deliveries.data?.total;

  // A sender writes its own reference and product: a spreadsheet must not read them as formulas.
  const safe = (text: string) => (/^[=+\-@\t\r]/.test(text) ? `'${text}` : text);

  async function exportRows(): Promise<string[][]> {
    const all: DeliveryRow[] = [];
    for (let next = 1; ; next++) {
      const result = await api.deliveries({ ...query, page: next, page_size: 200 });
      all.push(...result.items);
      if (all.length >= result.total || result.items.length === 0) break;
    }
    return [
      ["Received", "Sender's reference", "Sender", "Product", "Status", "Values", "Failed checks", "Findings", "Submission"],
      ...all.map((r) => [
        r.received_at,
        safe(r.external_id),
        safe(r.sender_name),
        safe(product(r)),
        STATUS_WORDS[r.status],
        String(r.value_count),
        String(problems(r)),
        String(r.findings.length),
        r.submission_reference ?? "",
      ]),
    ];
  }

  return (
    <section aria-labelledby="deliveries-heading" className="space-y-3">
      <div className="flex items-baseline justify-between gap-4">
        <h2 id="deliveries-heading" className="type-section-header">
          Deliveries
        </h2>
        <p className="text-muted-foreground" aria-live="polite">
          {total === undefined
            ? "Loading…"
            : `${total} ${total === 1 ? "delivery" : "deliveries"}` +
              (deliveries.data?.waiting ? `, ${deliveries.data.waiting} waiting for a person` : "")}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-72">
          <Search aria-hidden className="absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            aria-label="Search reference, sender, submission or insured"
            placeholder="Search reference, sender, submission or insured"
            className="pl-8"
            value={search}
            onChange={(event) => onSearch(event.target.value)}
          />
        </div>
        <NativeSelect
          aria-label="Status"
          value={get("status")}
          onChange={(event) => update({ status: event.target.value, page: "" })}
        >
          {STATUS_FILTERS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </NativeSelect>
        <span className="ml-auto inline-flex flex-wrap items-center gap-2">
          <SavedViews screen="deliveries" url={url} />
          <ColumnChooser table={table} />
          <ExportButton filename="deliveries.csv" load={exportRows} />
        </span>
      </div>
      <DataTable
        table={table}
        label="Deliveries"
        // A delivery that failed or was rejected is itself the exception.
        rowClassName={(row) =>
          rowTint(row.status === "failed" ? "failed" : row.status === "rejected" ? "held" : null)
        }
        error={deliveries.isError ? `Could not load the deliveries: ${deliveries.error.message}` : null}
        empty={q || get("status") ? "Nothing matches." : "No delivery yet."}
      />
      {total !== undefined && (
        <Pager
          page={page}
          pageSize={PAGE_SIZE}
          total={total}
          onPage={(next) => update({ page: next === 1 ? "" : String(next) })}
        />
      )}
      {selected && <DeliveryDetail key={selected.id} row={selected} onClose={() => update({ delivery: "" })} />}
    </section>
  );
}

function DeliveryDetail({ row, onClose }: { row: DeliveryRow; onClose: () => void }) {
  const queryClient = useQueryClient();
  const placeable = row.status === "received" || row.status === "failed";
  const brokers = useQuery({
    queryKey: ["ingestion", "brokers"],
    queryFn: api.ingestionBrokers,
    enabled: row.waiting,
  });
  const [brokerId, setBrokerId] = useState("");
  const takeIn = useMutation({
    mutationFn: () => api.takeDeliveryInAgain(row.id, brokerId || undefined),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["ingestion"] }),
  });
  const byDocument = new Map<string, DeliveryRow["findings"]>();
  for (const finding of row.findings) {
    const where = finding.document ?? "Values sent without a document";
    byDocument.set(where, [...(byDocument.get(where) ?? []), finding]);
  }
  return (
    <div role="region" aria-label={`Delivery ${row.external_id}`} className="space-y-3 rounded-lg border p-4 animate-enter">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-foreground">
          Delivery {row.external_id}
          <span className="text-muted-foreground">
            {" "}
            · {product(row)} · {row.sender_name} · {formatDateTime(row.received_at)}
          </span>
        </h3>
        <Button variant="ghost" size="sm" onClick={onClose}>
          Close
        </Button>
      </div>
      {row.error && (
        <Notice kind={row.status === "failed" ? "failed" : row.status === "rejected" ? "held" : "waiting"}>
          {row.error}
        </Notice>
      )}
      {row.submission_id && (
        <p className="text-muted-foreground">
          Landed as{" "}
          <Link to={`/submissions/${row.submission_id}`} className="link">
            {row.submission_reference}
          </Link>{" "}
          ({row.insured_name}) with {row.value_count} values.{" "}
          <Link to={`/submissions/${row.submission_id}/review`} className="link">
            Review the values
          </Link>
        </p>
      )}
      {row.findings.length === 0 ? (
        <p className="text-muted-foreground">The checks found nothing.</p>
      ) : (
        <div className="space-y-3">
          <h4 className="text-sm font-semibold text-foreground">What the checks found</h4>
          {[...byDocument.entries()].map(([where, findings]) => (
            <div key={where} className="space-y-1">
              <p className="text-xs text-faint">{where}</p>
              <NoticeList
                aria-label={`Findings: ${where}`}
                items={findings.map((f) => ({
                  kind: findingMark(f),
                  text: (
                    <span>
                      {f.message}
                      {f.fields.length > 0 && f.fields.length <= 6 && (
                        <span className="text-faint"> · {f.fields.join(", ")}</span>
                      )}
                    </span>
                  ),
                }))}
              />
            </div>
          ))}
        </div>
      )}
      {placeable && (
        <div className={cn("flex flex-wrap items-end gap-2 border-t pt-3")}>
          {row.waiting && (
            <label className="space-y-1">
              <span className="block text-xs text-faint">Broker</span>
              <NativeSelect aria-label="Broker" value={brokerId} onChange={(event) => setBrokerId(event.target.value)}>
                <option value="">Choose the broker…</option>
                {brokers.data?.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                    {b.email_domain ? ` (${b.email_domain})` : ""}
                  </option>
                ))}
              </NativeSelect>
            </label>
          )}
          <Button
            variant="outline"
            size="sm"
            disabled={takeIn.isPending || (row.waiting && !brokerId)}
            onClick={() => takeIn.mutate()}
          >
            Take in again
          </Button>
          {takeIn.error && (
            <Notice kind="failed" role="alert">
              Not taken in: {takeIn.error.message}
            </Notice>
          )}
        </div>
      )}
    </div>
  );
}
