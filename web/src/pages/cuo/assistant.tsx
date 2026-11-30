/**
 * The triage design assistant panel of the CUO view (plan Step 5): the CUO
 * or the head of the profit centre discusses what triage should rest on, with supporting
 * files. The model proposes appetite rules and score settings numbers as a draft, each
 * reply shown with its replay over the closed history. The draft is decided, submitted
 * and approved like any other, in the Appetite rules and Score settings panels: nothing
 * the model proposes applies before approval. Text the model wrote sits in WrittenByAI;
 * the rules are worded by the API.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Paperclip, X } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import { Marked, Notice, Working } from "@/components/ui/marks";
import { WrittenByAI } from "@/components/ui/written-by-ai";
import { api, type AssistantMessage } from "@/lib/api";
import { formatDateTime, plural, VERSION_STATUS_WORDS } from "@/lib/format";

import { Counts } from "./replay";

const DECISION_WORDS = { undecided: "undecided", confirmed: "confirmed", rejected: "rejected" } as const;

function Proposals({ m, versionId }: { m: AssistantMessage; versionId: string }) {
  const changed = Object.entries(m.settings);
  return (
    <div className="space-y-3">
      {m.rules.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs text-faint">
            Proposed rules, worded by code ·{" "}
            <Link to={`/cuo/rules?version=${versionId}`} className="link">
              decide them in Appetite rules
            </Link>
          </p>
          <ul className="space-y-1">
            {m.rules.map((r) => (
              <li key={r.id}>
                {r.decision === "undecided" ? <Marked kind="waiting">{r.words}</Marked> : r.words}{" "}
                <span className="text-xs text-faint">{DECISION_WORDS[r.decision]}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {changed.length > 0 && (
        <p>
          Score settings{m.settings_version ? ` draft v${m.settings_version}` : ""}:{" "}
          {changed.map(([k, v]) => `${k.replaceAll("_", " ")} ${v}`).join(", ")} ·{" "}
          <Link to="/cuo/score" className="link">
            decide them in Score settings
          </Link>
        </p>
      )}
      {m.problems.length > 0 && (
        <Notice kind="held" plain>
          Not kept: {m.problems.join("; ")}
        </Notice>
      )}
      {m.replay && (
        <div className="space-y-1">
          <p className="text-xs text-faint">
            The draft replayed over the closed history ·{" "}
            <Link to={`/cuo/replays?run=${m.replay.id}`} className="link">
              open the replay
            </Link>
          </p>
          <Counts run={m.replay} />
        </div>
      )}
    </div>
  );
}

function Message({ m, versionId }: { m: AssistantMessage; versionId: string }) {
  if (m.author === "model") {
    return (
      <li className="animate-enter">
        <WrittenByAI model={m.who ?? "the model"} writtenAt={m.at}>
          <p className="measure">{m.body}</p>
          {m.notes.length > 0 && (
            <div className="space-y-1">
              <p className="text-xs text-faint">Proposed notes, undecided until a person decides them</p>
              <ul className="list-inside list-disc">
                {m.notes.map((n, i) => (
                  <li key={i}>{n}</li>
                ))}
              </ul>
            </div>
          )}
        </WrittenByAI>
        <div className="mt-2">
          <Proposals m={m} versionId={versionId} />
        </div>
      </li>
    );
  }
  return (
    <li className="animate-enter">
      <p className="text-xs text-faint">
        {m.who ?? "Someone"} · {formatDateTime(m.at)}
      </p>
      <p className="measure">{m.body}</p>
      {m.files.length > 0 && <p className="text-xs text-faint">With {m.files.join(", ")}</p>}
    </li>
  );
}

function Compose() {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const input = useRef<HTMLInputElement>(null);
  const write = useMutation({
    mutationFn: () => api.writeToAssistant(text.trim(), files),
    onSuccess: (answer) => {
      queryClient.setQueryData(["config", "assistant"], answer);
      setText("");
      setFiles([]);
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) write.mutate();
  }
  return (
    <form onSubmit={submit} className="space-y-2" aria-label="Write to the assistant">
      <textarea
        aria-label="Message"
        rows={3}
        placeholder="What should triage rest on?"
        value={text}
        onChange={(e) => setText(e.target.value)}
        className="w-full rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring"
      />
      <input
        ref={input}
        type="file"
        multiple
        accept=".pdf,.txt,.csv,.md"
        aria-label="Supporting files"
        className="sr-only"
        onChange={(e) => {
          setFiles([...files, ...Array.from(e.target.files ?? [])].slice(0, 5));
          e.target.value = "";
        }}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" size="sm" onClick={() => input.current?.click()}>
          <Paperclip aria-hidden />
          Add a file
        </Button>
        {files.map((f) => (
          <span key={f.name} className="inline-flex items-center gap-1 text-muted-foreground">
            {f.name}
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label={`Remove ${f.name}`}
              onClick={() => setFiles(files.filter((x) => x !== f))}
            >
              <X aria-hidden />
            </Button>
          </span>
        ))}
        <Button type="submit" size="sm" disabled={!text.trim() || write.isPending} className="ml-auto">
          Send
        </Button>
      </div>
      {write.error && (
        <Notice kind="failed" role="alert">
          {write.error.message}
        </Notice>
      )}
    </form>
  );
}

export function AssistantPanel() {
  const queryClient = useQueryClient();
  const thread = useQuery({
    queryKey: ["config", "assistant"],
    queryFn: api.assistant,
    refetchInterval: (q) => (q.state.data?.state === "replying" ? 2000 : false),
  });
  const start = useMutation({
    mutationFn: api.startAssistant,
    onSuccess: (answer) => queryClient.setQueryData(["config", "assistant"], answer),
  });
  if (thread.isPending) return <Working>Loading the conversation…</Working>;
  if (thread.isError) return <Notice kind="failed">Could not load the conversation: {thread.error.message}</Notice>;
  const t = thread.data;
  return (
    <div className="space-y-6">
      <div>
        <h2 className="type-section-header">Triage design assistant</h2>
        <p className="measure text-muted-foreground">
          Discuss what triage should rest on. The assistant proposes appetite rules and the numbers of the score
          settings as a draft, and each reply is replayed over the closed history. It proposes no new factor and no
          new structure for the score. Nothing applies until the draft is decided, submitted and approved by someone
          else.
        </p>
      </div>
      {!t.version && (
        <div className="space-y-2">
          <p className="text-faint">No conversation is open.</p>
          {t.can_start && (
            <Button size="sm" disabled={start.isPending} onClick={() => start.mutate()}>
              Start a conversation
            </Button>
          )}
          {start.error && (
            <Notice kind="failed" role="alert">
              {start.error.message}
            </Notice>
          )}
        </div>
      )}
      {t.version && (
        <>
          <p className="text-muted-foreground">
            On appetite rules{" "}
            <Link to={`/cuo/rules?version=${t.version.id}`} className="link">
              version {t.version.number}
            </Link>
            , copied from the approved rules · {VERSION_STATUS_WORDS[t.version.status]}
            {t.undecided > 0 && ` · ${plural(t.undecided, "proposal")} undecided`}
          </p>
          {t.blockers.length > 0 && (
            <p className="text-xs text-faint">Before it can be submitted: {t.blockers.join("; ")}.</p>
          )}
          <ol className="space-y-5">
            {t.messages.map((m) => (
              <Message key={m.id} m={m} versionId={t.version!.id} />
            ))}
          </ol>
          {t.state === "replying" && <Working>The assistant is replying and replaying the draft</Working>}
          {t.state === "failed" && (
            <Notice kind="failed" role="alert">
              The assistant could not reply: {t.failure ?? "unknown"}
            </Notice>
          )}
          {t.can_post && t.state !== "replying" && <Compose />}
        </>
      )}
    </div>
  );
}
