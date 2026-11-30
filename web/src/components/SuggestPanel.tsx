/**
 * The "Suggest" panel in the shell (docs/screens.md, section 12): a person writes a
 * suggestion about the workbench in their own words; a model restates it in the
 * workbench's words under a subject, and the person confirms or edits the wording before
 * it is kept. With no model the words are kept as written. Nothing acts on a suggestion.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useLocation } from "react-router";

import { Button } from "@/components/ui/button";
import { Marked, Notice, Working } from "@/components/ui/marks";
import { NativeSelect } from "@/components/ui/native-select";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import { api, SUGGESTION_SUBJECTS, type Suggestion, type SuggestionSubject } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { subjectLabel } from "@/pages/Suggestions";

const FIELD =
  "min-h-9 w-full rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring";

const MINE = ["suggestions", "mine"] as const;

export function SuggestPanel({ onClose }: { onClose: () => void }) {
  const { pathname } = useLocation();
  const queryClient = useQueryClient();
  const [said, setSaid] = useState("");
  const [draft, setDraft] = useState<Suggestion | null>(null);
  const [wording, setWording] = useState("");
  const [subject, setSubject] = useState<SuggestionSubject>("other");
  const [ended, setEnded] = useState<Suggestion | null>(null);
  const [showMine, setShowMine] = useState(false);

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["suggestions"] });
  const send = useMutation({
    mutationFn: () => api.suggest(said.trim(), pathname),
    onSuccess: (suggestion) => {
      setDraft(suggestion);
      setWording(suggestion.restated);
      setSubject(suggestion.subject);
      setEnded(null);
      refresh();
    },
  });
  const keep = useMutation({
    mutationFn: (id: string) => api.keepSuggestion(id, { restated: wording.trim(), subject }),
    onSuccess: finish,
  });
  const withdraw = useMutation({
    mutationFn: (id: string) => api.withdrawSuggestion(id),
    onSuccess: finish,
  });
  function finish(suggestion: Suggestion) {
    setEnded(suggestion);
    setDraft(null);
    setSaid("");
    refresh();
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (said.trim()) send.mutate();
  }
  const error = send.error ?? keep.error ?? withdraw.error;
  const busy = keep.isPending || withdraw.isPending;

  return (
    <section aria-label="Suggest" className="mb-5 space-y-3 rounded-lg border p-4 animate-enter">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="type-section-header">Suggest something about the workbench</h2>
          <p className="text-muted-foreground">
            Say it in your own words. It is listed for the people who read suggestions, and
            nothing changes by itself.
          </p>
        </div>
        <Button type="button" variant="ghost" size="icon" aria-label="Close" onClick={onClose}>
          <X aria-hidden />
        </Button>
      </div>

      {!draft && (
        <form onSubmit={submit} className="space-y-2">
          <textarea
            aria-label="Your suggestion"
            placeholder="What would make this screen or the workbench better?"
            rows={3}
            value={said}
            onChange={(event) => setSaid(event.target.value)}
            className={FIELD}
          />
          <Button type="submit" variant="ghost" disabled={!said.trim() || send.isPending}>
            {send.isPending ? <Working>Sending</Working> : "Send"}
          </Button>
        </form>
      )}

      {draft && (
        <div className="space-y-3">
          {draft.model ? (
            <WrittenByAI model={draft.model} writtenAt={draft.created_at}>
              <p className="mb-2 text-muted-foreground">
                Restated in the workbench's words. Check it, change it if it is not what you
                meant, then keep it.
              </p>
              <Wording value={wording} onChange={setWording} />
            </WrittenByAI>
          ) : (
            <div className="space-y-2">
              <p className="text-muted-foreground">
                No model was available to restate it, so your words are kept as written.
              </p>
              <Wording value={wording} onChange={setWording} />
            </div>
          )}
          <label className="block max-w-56 text-xs">
            <span className="mb-1 block text-faint">Subject</span>
            <NativeSelect
              aria-label="Subject"
              value={subject}
              onChange={(event) => setSubject(event.target.value as SuggestionSubject)}
            >
              {SUGGESTION_SUBJECTS.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </NativeSelect>
          </label>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="ghost"
              disabled={!wording.trim() || busy}
              onClick={() => keep.mutate(draft.id)}
            >
              Keep
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => withdraw.mutate(draft.id)}>
              Withdraw
            </Button>
          </div>
        </div>
      )}

      {ended && (
        <Marked kind="done" className="text-muted-foreground">
          {ended.status === "kept" ? "Kept. Thank you." : "Withdrawn."}
        </Marked>
      )}
      {error && (
        <Notice kind="failed" role="alert">
          {error.message}
        </Notice>
      )}

      <div>
        <button
          type="button"
          className="link text-xs"
          aria-expanded={showMine}
          onClick={() => setShowMine((open) => !open)}
        >
          {showMine ? "Hide your suggestions" : "Your suggestions"}
        </button>
        {showMine && <MySuggestions />}
      </div>
    </section>
  );
}

function Wording({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <textarea
      aria-label="Wording to keep"
      rows={3}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className={FIELD}
    />
  );
}

const STATUS_WORDS: Record<Suggestion["status"], string> = {
  drafted: "Awaiting confirmation",
  kept: "Kept",
  withdrawn: "Withdrawn",
};

function MySuggestions() {
  const mine = useQuery({ queryKey: MINE, queryFn: api.mySuggestions });
  if (mine.isPending) {
    return (
      <p className="mt-2 text-muted-foreground">
        <Working>Loading…</Working>
      </p>
    );
  }
  if (mine.isError) {
    return (
      <Notice kind="failed" role="alert" className="mt-2">
        Could not load your suggestions: {mine.error.message}
      </Notice>
    );
  }
  if (mine.data.length === 0) {
    return <p className="mt-2 text-muted-foreground">You have not suggested anything yet.</p>;
  }
  return (
    <ul aria-label="Your suggestions" className="mt-2 divide-y rounded-lg border">
      {mine.data.map((s) => (
        <li key={s.id} className="space-y-0.5 px-3 py-2">
          <p className="text-xs text-faint">
            {formatDateTime(s.created_at)} · {subjectLabel(s.subject)} · {STATUS_WORDS[s.status]}
          </p>
          {/* Only a kept wording is the person's own; until then, show what they wrote. */}
          <p className="whitespace-pre-line">{s.status === "kept" ? s.restated : s.said}</p>
        </li>
      ))}
    </ul>
  );
}
