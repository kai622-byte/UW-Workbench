import { WaitingCount } from "@/components/ui/marks";
import { cn } from "@/lib/utils";

/*
 * The tabs over a queue (work queue, clearance): each tab is a button that changes the
 * address, so they are a navigation with the current one marked, not an ARIA tab list.
 * A tab whose rows wait on the reader shows its count in the refer ink with the small
 * triangle when there are any, so what needs a person can be seen before the tab is
 * opened. The selected tab is the selected surface, in the T1 ink at 600.
 */
export interface TabNavItem {
  key: string;
  label: string;
  count?: number;
  /** Its rows wait on the reader: the count is drawn as waiting when above zero. */
  waiting?: boolean;
}

// no token yet: a tab's hover is the selected surface at 60% (hover:bg-accent/60), as in
// the side menu.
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
    <nav aria-label={label} className={cn("flex flex-wrap gap-0.5", className)}>
      {items.map((t) => {
        const marked = t.waiting && (t.count ?? 0) > 0;
        return (
          <button
            key={t.key}
            type="button"
            aria-current={t.key === current ? "page" : undefined}
            onClick={() => onSelect(t.key)}
            className={cn(
              "inline-flex items-center gap-2 rounded-md px-3 py-2",
              t.key === current
                ? "bg-accent font-semibold text-foreground"
                : "text-body hover:bg-accent/60 hover:text-foreground",
            )}
          >
            {t.label}
            {/* A space, so the name reads "To work 30" and not "To work30". */}
            {t.count !== undefined && " "}
            {t.count !== undefined &&
              (marked ? (
                <WaitingCount count={t.count ?? 0} />
              ) : (
                <span className="text-xs font-normal text-faint tabular-nums">{t.count}</span>
              ))}
          </button>
        );
      })}
    </nav>
  );
}
