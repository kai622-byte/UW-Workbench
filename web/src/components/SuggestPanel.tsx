/**
 * The "Suggest" panel in the shell (docs/screens.md, section 12): a person writes a
 * suggestion about the workbench in their own words, pastes or drops screenshots, and
 * sends it once. The API keeps the words as typed and emails them, with the screenshots,
 * to the one inbox its settings name; the panel says what happened. Nothing acts on a
 * suggestion.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type ClipboardEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import { useLocation } from "react-router";

import { Button } from "@/components/ui/button";
import { Marked, Notice, Working } from "@/components/ui/marks";
import { api, type Suggestion } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { emailWords, WENT_WRONG } from "@/pages/Suggestions";

const FIELD =
  "min-h-9 w-full rounded-md border border-input bg-card px-3 py-2 text-sm outline-none placeholder:text-faint focus-visible:ring-2 focus-visible:ring-ring";

const MINE = ["suggestions", "mine"] as const;

const MOST_CHARACTERS = 4000;
const MOST_SCREENSHOTS = 4;
const MOST_BYTES = 10 * 1024 * 1024;
const SCREENSHOT_TYPES = new Set(["image/png", "image/jpeg"]);

interface Screenshot {
  key: number;
  file: File;
}

/**
 * The files a paste or a drop carries, when they are screenshots. Copied spreadsheet
 * cells and a passage copied in a word processor arrive as plain text, HTML and a picture
 * of themselves, and are text. A screenshot (the image alone), an image copied in a
 * browser (HTML and the image, no plain text) and an image file copied in the file
 * manager (the file, perhaps its name as plain text, no HTML) are pictures.
 */
function screenshotsIn(data: DataTransfer | null): File[] {
  if (!data) return [];
  const types = Array.from(data.types);
  if (types.includes("text/plain") && types.includes("text/html")) return [];
  return Array.from(data.items)
    .filter((item) => item.kind === "file")
    .map((item) => item.getAsFile())
    .filter((file): file is File => file !== null);
}

function refusal(attached: Screenshot[], added: File[]): string | null {
  if (added.some((file) => !SCREENSHOT_TYPES.has(file.type))) return "Only PNG and JPEG screenshots can be sent";
  if (attached.length + added.length > MOST_SCREENSHOTS) return `At most ${MOST_SCREENSHOTS} screenshots`;
  const bytes = [...attached.map((shot) => shot.file), ...added].reduce((sum, file) => sum + file.size, 0);
  if (bytes > MOST_BYTES) return `Screenshots can be ${MOST_BYTES / (1024 * 1024)} MB together at most`;
  return null;
}

function outcomeWords({ state, reason }: Suggestion["email"]): string {
  switch (state) {
    case "sent":
      return "Emailed. Thank you.";
    case "not_set_up":
      return "Listed. Not emailed: this copy has no mail set up.";
    case "failed":
      return `Listed, but the email was not sent: ${reason ?? WENT_WRONG}. The screenshots were not kept. Press Send to try again.`;
    case "none":
      return "Listed. No email on record.";
  }
}

export function SuggestPanel({ onClose }: { onClose: () => void }) {
  const { pathname } = useLocation();
  const queryClient = useQueryClient();
  const box = useRef<HTMLTextAreaElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const focusAfterRemoval = useRef<number | null>(null);
  const nextKey = useRef(0);
  const [said, setSaid] = useState("");
  const [screenshots, setScreenshots] = useState<Screenshot[]>([]);
  const [refused, setRefused] = useState<string | null>(null);
  const [announced, setAnnounced] = useState("");
  const [showMine, setShowMine] = useState(false);
  const mail = useQuery({ queryKey: ["health", "suggestion_mail"], queryFn: api.suggestionMail });

  useEffect(() => {
    box.current?.focus();
  }, []);
  useEffect(() => {
    const at = focusAfterRemoval.current;
    if (at === null) return;
    focusAfterRemoval.current = null;
    (list.current?.querySelectorAll("button")[at] ?? box.current)?.focus();
  }, [screenshots]);

  const send = useMutation({
    mutationFn: (draft: { said: string; files: File[] }) => api.suggest(draft.said, pathname, draft.files),
    onSuccess: ({ email }) => {
      if (email.state !== "failed") {
        setSaid("");
        setScreenshots([]);
        setAnnounced(outcomeWords(email));
      }
      void queryClient.invalidateQueries({ queryKey: ["suggestions"] });
    },
  });

  function attach(files: File[]) {
    if (send.isPending) return;
    const why = refusal(screenshots, files);
    setRefused(why);
    if (why) return;
    const next = [...screenshots, ...files.map((file) => ({ key: nextKey.current++, file }))];
    setScreenshots(next);
    setAnnounced(`Screenshot added. ${next.length} attached.`);
  }
  function remove(index: number) {
    const next = screenshots.filter((_, at) => at !== index);
    focusAfterRemoval.current = index;
    setScreenshots(next);
    setRefused(null);
    setAnnounced(`Screenshot removed. ${next.length} attached.`);
  }
  function onPaste(event: ClipboardEvent) {
    const files = screenshotsIn(event.clipboardData);
    if (files.length === 0) return;
    event.preventDefault();
    attach(files);
  }
  function onDrop(event: DragEvent) {
    const files = screenshotsIn(event.dataTransfer);
    if (files.length === 0 && event.target === box.current && !send.isPending) return;
    event.preventDefault();
    if (files.length > 0) attach(files);
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!said.trim() || send.isPending) return;
    setRefused(null);
    setAnnounced("");
    send.mutate({ said, files: screenshots.map((shot) => shot.file) });
  }
  const outcome = send.data?.email;

  return (
    <section
      aria-label="Suggest"
      className="mb-5 space-y-3 rounded-lg border p-4 animate-enter"
      onPaste={onPaste}
      onDragOver={(event) => event.preventDefault()}
      onDrop={onDrop}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1">
          <h2 className="type-section-header">Suggest something about the workbench</h2>
          {mail.data === "smtp" && (
            <>
              <p className="text-muted-foreground">
                Say it in your own words. It is emailed as you wrote it to the workbench's
                suggestion inbox and listed for the people who read suggestions. Nobody rewrites
                it. Screenshots go in the email and are not kept in the workbench.
              </p>
              <p className="text-muted-foreground">
                The email carries the name you are signed in as here. Add your own name if you
                want an answer.
              </p>
            </>
          )}
          {mail.data === "not_configured" && (
            <p className="text-muted-foreground">
              Say it in your own words. This copy of the workbench has no mail set up, so
              nothing is emailed: your words are listed for the people who read suggestions, and
              screenshots are not kept.
            </p>
          )}
          {mail.isError && (
            <p className="text-muted-foreground">
              Could not tell whether suggestions are emailed on this copy.
            </p>
          )}
        </div>
        <Button type="button" variant="ghost" size="icon" aria-label="Close" onClick={onClose}>
          <X aria-hidden />
        </Button>
      </div>

      <form onSubmit={submit} className="space-y-2">
        <textarea
          ref={box}
          aria-label="Your suggestion"
          placeholder="What would make this screen or the workbench better?"
          rows={3}
          maxLength={MOST_CHARACTERS}
          value={said}
          readOnly={send.isPending}
          onChange={(event) => setSaid(event.target.value)}
          className={FIELD}
        />
        <p className="type-meta">
          {`Paste or drop screenshots here: at most ${MOST_SCREENSHOTS}, PNG or JPEG, ${MOST_BYTES / (1024 * 1024)} MB together.`}
        </p>
        {screenshots.length > 0 && (
          <ul ref={list} aria-label="Screenshots" className="flex flex-wrap gap-2">
            {screenshots.map((shot, index) => (
              <li key={shot.key} className="flex items-start gap-1">
                <Thumbnail file={shot.file} label={`Screenshot ${index + 1} of ${screenshots.length}`} />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={`Remove screenshot ${index + 1}`}
                  disabled={send.isPending}
                  onClick={() => remove(index)}
                >
                  <X aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
        )}
        {screenshots.length > 0 && !said.trim() && (
          <p className="text-muted-foreground">Add a few words: a screenshot is not sent without them.</p>
        )}
        {refused && (
          <Notice kind="failed" role="alert" data-refused>
            {refused}
          </Notice>
        )}
        <div className="flex justify-end">
          <Button
            type="submit"
            variant="ghost"
            aria-label="Send suggestion"
            disabled={!said.trim() || send.isPending}
          >
            {send.isPending ? <Working>Sending</Working> : "Send"}
          </Button>
        </div>
      </form>

      <p role="status" className="sr-only">
        {announced}
      </p>
      {outcome?.state === "sent" && <Marked kind="done">{outcomeWords(outcome)}</Marked>}
      {outcome?.state === "failed" && (
        <Notice kind="failed" role="alert" data-refused>
          {outcomeWords(outcome)}
        </Notice>
      )}
      {(outcome?.state === "not_set_up" || outcome?.state === "none") && <p>{outcomeWords(outcome)}</p>}
      {send.error && (
        <Notice kind="failed" role="alert">
          {send.error.message}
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

/**
 * The address is made in the effect that revokes it, so the mount, clean-up and mount
 * again that StrictMode runs in development leave a live address on the image.
 */
function Thumbnail({ file, label }: { file: File; label: string }) {
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const url = URL.createObjectURL(file);
    if (image.current) image.current.src = url;
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return <img ref={image} alt={label} className="h-16 w-auto rounded-md border border-border object-contain" />;
}

function stateWords(suggestion: Suggestion): string {
  if (suggestion.status === "drafted") return "Never confirmed";
  if (suggestion.status === "withdrawn") return "Withdrawn";
  return emailWords(suggestion.email);
}

function MySuggestions() {
  const queryClient = useQueryClient();
  const hint = useId();
  const mine = useQuery({ queryKey: MINE, queryFn: api.mySuggestions });
  const withdraw = useMutation({
    mutationFn: api.withdrawSuggestion,
    onSuccess: (withdrawn) => {
      queryClient.setQueryData<Suggestion[]>(MINE, (rows) =>
        rows?.map((row) => (row.id === withdrawn.id ? withdrawn : row)),
      );
      void queryClient.invalidateQueries({ queryKey: ["suggestions"] });
    },
  });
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
    <div className="mt-2 space-y-2">
      <ul aria-label="Your suggestions" className="divide-y rounded-lg border">
        {mine.data.map((s) => (
          <li key={s.id} className="flex items-start justify-between gap-3 px-3 py-2">
            <div className="min-w-0 space-y-0.5">
              <p className="type-meta">
                {formatDateTime(s.created_at)} · {stateWords(s)}
              </p>
              <p className="whitespace-pre-line">{s.said}</p>
            </div>
            {s.status !== "withdrawn" && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-describedby={hint}
                disabled={withdraw.isPending}
                onClick={() => withdraw.mutate(s.id)}
              >
                Withdraw
              </Button>
            )}
          </li>
        ))}
      </ul>
      {mine.data.some((s) => s.status !== "withdrawn") && (
        <p id={hint} className="type-meta">
          Takes it off the list the readers see. An email already sent stays sent.
        </p>
      )}
      {withdraw.error && (
        <Notice kind="failed" role="alert">
          {withdraw.error.message}
        </Notice>
      )}
    </div>
  );
}
