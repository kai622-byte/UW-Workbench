/**
 * The likelihood to bind panel of the CUO view (depth contract D6, DP15):
 * the likelihood model in versions (load a fitted model file as a draft, submit it; the
 * head of the profit centre approves it in Approvals), and the hit ratio by broker, by
 * office and by industry type, each with its counts. The likelihood to bind reads the broker's
 * (plan section 9b) until a model is approved. Nothing here fits a model.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Tag, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { api, type GroupRecord, type ModelVersion } from "@/lib/api";
import { formatDate, formatNumber, VERSION_STATUS_WORDS } from "@/lib/format";
import { useUrlState } from "@/lib/url-state";

import { RecordsTable } from "../submission/triage";

const GROUPS: { value: GroupRecord["by"]; label: string }[] = [
  { value: "broker", label: "By broker" },
  { value: "office", label: "By office" },
  { value: "industry_type", label: "By industry type" },
];

const percent = (value: string | null) => (value === null ? "unknown" : `${Math.round(Number(value) * 100)}%`);

function HitRatios() {
  const url = useUrlState();
  const by = (url.get("by") || "broker") as GroupRecord["by"];
  const ratios = useQuery({ queryKey: ["config", "hit-ratios", by], queryFn: () => api.hitRatios(by) });
  return (
    <section className="space-y-3" aria-label="Hit ratio">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="type-section-header">Hit ratio</h3>
        <NativeSelect aria-label="Hit ratio grouped" value={by} onChange={(e) => url.update({ by: e.target.value })}>
          {GROUPS.map((g) => (
            <option key={g.value} value={g.value}>
              {g.label}
            </option>
          ))}
        </NativeSelect>
      </div>
      {ratios.isPending && <Working>Loading</Working>}
      {ratios.isError && <Notice kind="failed">Could not load the hit ratio: {ratios.error.message}</Notice>}
      {ratios.data && (
        <>
          <p className="measure text-muted-foreground">
            Quotes bound of quotes issued from {formatDate(ratios.data.since)} to {formatDate(ratios.data.until)}:
            the book bound {ratios.data.book_binds} of {ratios.data.book_quotes} ({percent(ratios.data.book_average)}).
            Each ratio is adjusted toward the book's with k = {Number(ratios.data.k)}; below{" "}
            {ratios.data.min_quotes} quotes it is not enough history.
            {ratios.data.book_synthetic > 0 &&
              ` ${ratios.data.book_synthetic} of the quotes are from the synthetic closed history.`}
          </p>
          <RecordsTable records={ratios.data.items} caption={GROUPS.find((g) => g.value === by)?.label} />
        </>
      )}
    </section>
  );
}

function ModelCard({ model, children }: { model: ModelVersion; children?: React.ReactNode }) {
  const f = model.fitted_on;
  return (
    <div className="space-y-3 rounded-md border p-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p className="type-section-header">
          Version {model.version.number}: {model.name}
        </p>
        <span className="text-muted-foreground">{VERSION_STATUS_WORDS[model.version.status]}</span>
        {model.synthetic && <Tag>Synthetic</Tag>}
      </div>
      <p className="measure text-muted-foreground">{model.description}</p>
      <p className="text-xs text-faint">
        Fitted on {formatNumber(f.outcomes)} quoted outcomes, {formatNumber(f.bound)} bound, quoted from{" "}
        {formatDate(f.from)} to {formatDate(f.to)}; {f.source}
        {f.method ? `. ${f.method}` : ""}
        {model.hit_ratio &&
          `. Hit ratios over ${model.hit_ratio.window_months} months with k = ${model.hit_ratio.k}`}
        {model.filename && ` · ${model.filename}`}
      </p>
      <table className="w-full text-left">
        <caption className="sr-only">The model's inputs</caption>
        <thead>
          <tr className="border-b">
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Input</th>
            <th className="border-b border-border bg-muted px-4 py-2 text-left type-label">Effect on the log-odds of binding</th>
          </tr>
        </thead>
        <tbody>
          <tr className="border-b">
            <td className="px-4 py-2.5 text-muted-foreground">Starting point</td>
            <td className="px-4 py-2.5 tabular-nums">{model.intercept}</td>
          </tr>
          {model.inputs.map((i) => (
            <tr key={i.name} className="border-b border-subtle last:border-0">
              <td className="px-4 py-2.5">{i.label}</td>
              <td className="px-4 py-2.5 tabular-nums">{i.words}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {children}
    </div>
  );
}

function WaitingModel({ model, canEdit }: { model: ModelVersion; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const [note, setNote] = useState("");
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["config"] });
  const submit = useMutation({ mutationFn: () => api.submitVersion(model.version.id, note), onSuccess: refresh });
  const discard = useMutation({ mutationFn: () => api.discardVersion(model.version.id), onSuccess: refresh });
  const draft = model.version.status === "draft";
  return (
    <ModelCard model={model}>
      {draft && canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          <Input
            aria-label="Note for the approver"
            placeholder="Note for the approver (optional)"
            className="w-72"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <Button size="sm" disabled={submit.isPending || model.blockers.length > 0} onClick={() => submit.mutate()}>
            Submit for approval
          </Button>
          <Button variant="ghost" size="sm" disabled={discard.isPending} onClick={() => discard.mutate()}>
            Discard
          </Button>
        </div>
      )}
      {!draft && <p className="text-muted-foreground">Submitted: it waits in Approvals for someone else to decide.</p>}
      {(submit.error ?? discard.error) && (
        <Notice kind="failed" role="alert">
          {(submit.error ?? discard.error)?.message}
        </Notice>
      )}
    </ModelCard>
  );
}

function LoadModel() {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const load = useMutation({
    mutationFn: (file: File) => api.loadLikelihoodModel(file),
    onSuccess: (answer) => queryClient.setQueryData(["config", "likelihood-models"], answer),
  });
  return (
    <div className="space-y-2">
      <input
        ref={input}
        type="file"
        accept=".json,application/json"
        aria-label="Likelihood model file"
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) load.mutate(file);
          event.target.value = "";
        }}
      />
      <Button variant="outline" size="sm" disabled={load.isPending} onClick={() => input.current?.click()}>
        <Upload aria-hidden />
        Load a fitted model file
      </Button>
      {load.isPending && <Working>Checking the file</Working>}
      {load.error && (
        <Notice kind="failed" role="alert">
          The file was not loaded: {load.error.message}
        </Notice>
      )}
    </div>
  );
}

function Models() {
  const models = useQuery({ queryKey: ["config", "likelihood-models"], queryFn: api.likelihoodModels });
  if (models.isPending) return <Working>Loading</Working>;
  if (models.isError) return <Notice kind="failed">Could not load the likelihood models: {models.error.message}</Notice>;
  const m = models.data;
  return (
    <section className="space-y-3" aria-label="Likelihood model">
      <h3 className="type-section-header">Likelihood model</h3>
      <p className="measure text-muted-foreground">
        A model fitted elsewhere, on recorded outcomes, loaded as a draft and approved like the score settings. While a
        version is approved its probability takes the place of the broker&apos;s adjusted ratio in the score, capped as
        before; a submission it cannot read every input for keeps the adjusted ratio. A draft changes no score. The
        workbench never fits or refits a model.
      </p>
      {m.current ? (
        <ModelCard model={m.current} />
      ) : (
        <p className="text-faint">No likelihood model is approved: the broker&apos;s adjusted hit ratio stands.</p>
      )}
      {m.waiting && <WaitingModel model={m.waiting} canEdit={m.can_edit} />}
      {m.can_edit && !m.waiting && <LoadModel />}
      {m.earlier.length > 0 && (
        <p className="text-xs text-faint">
          Earlier: {m.earlier.map((v) => `version ${v.number} (${VERSION_STATUS_WORDS[v.status]})`).join(", ")}
        </p>
      )}
    </section>
  );
}

export function LikelihoodPanel() {
  return (
    <div className="space-y-6">
      <div>
        <h2 className="type-section-header">Likelihood to bind</h2>
        <p className="measure text-muted-foreground">
          A submission&apos;s likelihood to bind comes from the approved likelihood model, or else the broker&apos;s adjusted
          hit ratio (plan section 9b). It is shown beside the score, and is part of it only when the hit ratio is
          ticked in how the score is worked out. The office&apos;s and the industry type&apos;s hit ratios are shown
          beside it.
        </p>
      </div>
      <Models />
      <HitRatios />
    </div>
  );
}
