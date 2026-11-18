import { MarkIcon } from "@/components/ui/marks";
import { cn } from "@/lib/utils";

/*
 * The tabs over a queue (work queue, clearance): each tab is a button that changes the
 * address, so they are a navigation with the current one marked, not an ARIA tab list.
 * A tab whose rows wait on the reader shows its count with the ochre dot when there are
 * any, so what needs a person can be seen before the tab is opened.
 */
export interface TabNavItem {
  key: string;
  label: string;
  count?: number;
  /** Its rows wait on the reader: the count gets the waiting mark when above zero. */
  waiting?: boolean;
}

export function TabNav({
  label,
  items,
  current,
  onSelect,
  className,
}: {
  label: string;
  items: TabNavItem[];
  current: string;
  onSelect: (key: string) => void;
  className?: string;
}) {
  return (
    <nav aria-label={label} className={cn("flex flex-wrap gap-1 border-b", className)}>
      {items.map((t) => {
        const marked = t.waiting && (t.count ?? 0) > 0;
        return (
          <button
            key={t.key}
            type="button"
            aria-current={t.key === current ? "page" : undefined}
            onClick={() => onSelect(t.key)}
            className={cn(
              "-mb-px inline-flex items-center gap-1.5 rounded-t-md px-3 py-1.5",
              t.key === current
                ? "border border-b-0 bg-accent text-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
            {/* A space, so the name reads "To work 30" and not "To work30". */}
            {t.count !== undefined && " "}
            {t.count !== undefined && (
              <span className="inline-flex items-center gap-1 text-faint tabular-nums">
                {marked && <MarkIcon kind="waiting" className="size-3" />}
                {t.count}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );
}
