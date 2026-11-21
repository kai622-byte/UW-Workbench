/**
 * The assistant on an uploaded guide's draft (`m2h-appetite-upload`, second half;
 * docs/screens.md, section 8): its questions about the passages it could not draft with
 * confidence, your answers and questions back, and rules asked for in your own words.
 * What it proposes arrives undecided and is decided here or in the walk-through. All it
 * writes sits inside `WrittenByAI`; the rules themselves are worded by the API.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Notice, Tag, Working } from "@/components/ui/marks";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import {
  api,
  type Guide,
  type Message,
  type NoteStep,
  type PassageStep,
  type RuleStep,
  type VersionDetail,
} from "@/lib/api";
import { useUrlState } from "@/lib/url-state";

import { NoteItem, RuleItem } from "./walkthrough";

interface Proposed {
  rules?: string[];
  notes?: string[];
  fields?: string[];
  problems?: string[];
}

export function Assistant({
  guide,
  version,
  canEdit,
}: {
  guide: Guide;
  version: VersionDetail;
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const url = useUrlState();
  const thread = useQuery({
    queryKey: ["config", "guide-thread", guide.version_id],
    queryFn: () => api.guideThread(guide.version_id),
    refetchInterval: (query) =>
      query.state.data?.state === "asking" || query.state.data?.state === "replying"
        ? 3000
        : false,
  });
  // When the assistant has said something new, its proposals are in the draft: read it.
  const said = thread.data?.messages.length ?? 0;
  const seen = useRef(said);
  useEffect(() => {
    if (said !== seen.current) {
      seen.current = said;
      void queryClient.invalidateQueries({ queryKey: ["config", "guide", guide.version_id] });
      void queryClient.invalidateQueries({ queryKey: ["config", "version", guide.version_id] });
    }
  }, [said, guide.version_id, queryClient]);

  const editable = canEdit && version.status === "draft";
  const [answering, setAnswering] = useState<Message | null>(null);
  const [text, setText] = useState("");
  const send = useMutation({
    mutationFn: () =>
      api.sayToAssistant(guide.version_id, text, answering ? answering.passage_ids : []),
    onSuccess: (chat) => {
      setText("");
      setAnswering(null);
      queryClient.setQueryData(["config", "guide-thread", guide.version_id], chat);
    },
  });
  const askAgain = useMutation({
    mutationFn: () => api.askAgain(guide.version_id),
    onSuccess: (chat) =>
      queryClient.setQueryData(["config", "guide-thread", guide.version_id], chat),
  });

  const passages = new Map<string, { passage: PassageStep; step: number }>();
  guide.steps.forEach((s, index) =>
    s.passages.forEach((p) => passages.set(p.id, { passage: p, step: index + 1 })),
  );
  const rules = new Map<string, RuleStep>();
  const notes = new Map<string, NoteStep>();
  for (const s of guide.steps) {
    for (const r of [...s.passages.flatMap((p) => p.rules), ...s.rules]) rules.set(r.id, r);
    for (const n of [...s.passages.flatMap((p) => p.notes), ...s.notes]) notes.set(n.id, n);
  }
  const fields = new Map(guide.proposed_fields.map((f) => [f.id, f]));
  const state = thread.data?.state;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) send.mutate();
  }

  return (
    <section aria-label="Assistant" id="assistant" className="space-y-3">
      <h3 className="type-section-header">Assistant</h3>
      {thread.isError && (
        <Notice kind="failed" role="alert">
          Could not load the conversation: {thread.error.message}
        </Notice>
      )}
      {thread.data && thread.data.messages.length === 0 && state === "idle" && (
        <p className="text-muted-foreground">
          The assistant has no questions on this draft. You can still ask it for a rule in your
          own words.
        </p>
      )}
      <ol className="space-y-3">
        {thread.data?.messages.map((m) => {
          const proposed = m.proposed as Proposed;
          const about = m.passage_ids.map((id) => passages.get(id)).filter((x) => !!x);
          const question = m.author === "model" && !("rules" in proposed) && about.length > 0;
          return (
            <li key={m.id} aria-label={m.author === "model" ? "From the assistant" : "From you"}>
              {about.map(({ passage, step }) => (
                <p key={passage.id} className="text-xs text-faint">
                  About “{passage.column ? `${passage.column}: ` : ""}
                  {passage.text}”{" "}
                  <button
                    type="button"
                    className="link"
                    onClick={() => url.update({ every: "1", step: step === 1 ? "" : String(step) })}
                  >
                    step {step}
                  </button>
                </p>
              ))}
              {m.author === "model" ? (
                <WrittenByAI model={m.model ?? "the model"} writtenAt={m.created_at}>
                  <p>{m.body}</p>
                  {(proposed.fields?.length ?? 0) > 0 && (
                    <ul className="mt-2 space-y-1">
                      {proposed.fields?.map((id) => {
                        const field = fields.get(id);
                        return field ? (
                          <li key={id} className="text-muted-foreground">
                            Proposes a new field: {field.label} ({field.type.replace("_", " ")},{" "}
                            {field.scope === "line" ? `on ${field.line ?? "each"} line` : "on the submission"})
                          </li>
                        ) : null;
                      })}
                    </ul>
                  )}
                  {(proposed.problems?.length ?? 0) > 0 && (
                    <ul className="mt-2 space-y-1">
                      {proposed.problems?.map((p) => (
                        <li key={p}>
                          <Notice kind="waiting">Not taken: {p}</Notice>
                        </li>
                      ))}
                    </ul>
                  )}
                </WrittenByAI>
              ) : (
                <p>
                  <span className="text-muted-foreground">{m.user?.name ?? "You"}: </span>
                  {m.body}
                </p>
              )}
              {((proposed.rules?.length ?? 0) > 0 || (proposed.notes?.length ?? 0) > 0) && (
                <ul aria-label="Proposed" className="mt-2 space-y-2 border-l pl-3">
                  {proposed.rules?.map((id) => {
                    const rule = rules.get(id);
                    return rule ? (
                      <RuleItem key={id} rule={rule} version={version} editable={editable} />
                    ) : null;
                  })}
                  {proposed.notes?.map((id) => {
                    const note = notes.get(id);
                    return note ? (
                      <NoteItem key={id} note={note} guide={guide} editable={editable} />
                    ) : null;
                  })}
                </ul>
              )}
              {question && editable && answering?.id !== m.id && (
                <Button variant="ghost" size="sm" onClick={() => setAnswering(m)}>
                  Answer
                </Button>
              )}
            </li>
          );
        })}
      </ol>

      {state === "asking" && <Working>The assistant is reading the draft for questions</Working>}
      {state === "replying" && <Working>The assistant is replying</Working>}
      {state === "failed" && (
        <div className="flex flex-wrap items-center gap-2">
          <Notice kind="failed">
            {thread.data?.failed === "ask"
              ? "The assistant could not ask its questions"
              : "The assistant could not reply"}
            : {thread.data?.failure}
          </Notice>
          {thread.data?.failed === "ask" && editable && (
            <Button
              variant="outline"
              size="sm"
              disabled={askAgain.isPending}
              onClick={() => askAgain.mutate()}
            >
              Ask again
            </Button>
          )}
        </div>
      )}

      {editable && state !== "asking" && (
        <form onSubmit={submit} aria-label="Write to the assistant" className="space-y-2">
          {answering && (
            <p className="flex flex-wrap items-center gap-2 text-muted-foreground">
              <Tag>Answering</Tag>
              <span className="min-w-0 flex-1">{answering.body}</span>
              <Button type="button" variant="ghost" size="sm" onClick={() => setAnswering(null)}>
                Ask something else
              </Button>
            </p>
          )}
          <textarea
            aria-label={answering ? "Your answer" : "Ask the assistant, or ask for a rule"}
            className="min-h-20 w-full rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring"
            placeholder={
              answering
                ? "Your answer"
                : "Ask, or say what rule you want: “flag restaurants where liquor is more than half of sales”"
            }
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <div className="flex items-center gap-2">
            <Button
              type="submit"
              variant="outline"
              disabled={send.isPending || state === "replying" || !text.trim()}
            >
              Send
            </Button>
            <span className="text-faint">What it proposes arrives undecided, for you to decide.</span>
          </div>
          {send.error && (
            <Notice kind="failed" role="alert">
              {send.error.message}
            </Notice>
          )}
        </form>
      )}
    </section>
  );
}
