import { useMutation } from "@tanstack/react-query";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Marked, Notice } from "@/components/ui/marks";
import { api, type FeedbackSubject, type Verdict } from "@/lib/api";
import { cn } from "@/lib/utils";

/**
 * Thumbs up or down on a score, a summary or an outside finding, with an optional
 * comment (contract P25). It is stored for the configuration owner to read and changes
 * nothing by itself. Giving it again replaces what the person gave before.
 */
export function FeedbackControl({
  subjectType,
  subjectId,
  given,
  className,
}: {
  subjectType: FeedbackSubject;
  subjectId: string;
  /** What this person gave before, if anything. */
  given?: Verdict | null;
  className?: string;
}) {
  const [verdict, setVerdict] = useState<Verdict | null>(given ?? null);
  const [comment, setComment] = useState("");
  const [asking, setAsking] = useState(false);
  const send = useMutation({
    mutationFn: (args: { verdict: Verdict; comment?: string }) =>
      api.giveFeedback(subjectType, subjectId, args.verdict, args.comment),
    onSuccess: (saved, sentWith) => {
      setVerdict(saved.verdict);
      // The comment box stays open after a thumbs, and closes once a comment is added.
      if (sentWith.comment) {
        setAsking(false);
        setComment("");
      }
    },
  });

  function choose(next: Verdict) {
    setVerdict(next);
    setAsking(true);
    send.mutate({ verdict: next });
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (verdict && comment.trim()) send.mutate({ verdict, comment: comment.trim() });
  }

  return (
    <div className={cn("space-y-2", className)}>
      <div className="flex items-center gap-1" role="group" aria-label="Feedback">
        <Button
          variant="ghost"
          size="icon"
          aria-label="Thumbs up"
          aria-pressed={verdict === "up"}
          className={verdict === "up" ? "bg-accent" : undefined}
          onClick={() => choose("up")}
          disabled={send.isPending}
        >
          <ThumbsUp aria-hidden />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label="Thumbs down"
          aria-pressed={verdict === "down"}
          className={verdict === "down" ? "bg-accent" : undefined}
          onClick={() => choose("down")}
          disabled={send.isPending}
        >
          <ThumbsDown aria-hidden />
        </Button>
        {verdict && !asking && !send.isPending && (
          <Marked kind="done" className="text-xs text-muted-foreground">
            Thank you
          </Marked>
        )}
      </div>
      {asking && (
        <form onSubmit={submit} className="flex items-center gap-2 animate-enter">
          <Input
            aria-label="What was right or wrong (optional)"
            placeholder="What was right or wrong (optional)"
            className="h-8"
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
          <Button type="submit" variant="outline" size="sm" disabled={!comment.trim()}>
            Add
          </Button>
        </form>
      )}
      {send.error && (
        <Notice kind="failed" role="alert">
          Could not save your feedback: {send.error.message}
        </Notice>
      )}
    </div>
  );
}
