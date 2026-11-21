import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/*
 * Tables (the owner's layout tokens): full width; header cells 8px 16px on the table
 * header surface with the strong border below, in the label role; body cells 10px 16px
 * (8px 16px with `compact`), the subtle border between rows. A wide table scrolls inside
 * its card, never the page. Numbers: `text-right tabular-nums` on the cell.
 */
function Table({ className, ...props }: ComponentProps<"table">) {
  return (
    <div className="w-full overflow-x-auto">
      <table className={cn("w-full caption-bottom border-collapse text-sm", className)} {...props} />
    </div>
  );
}

function TableHeader({ className, ...props }: ComponentProps<"thead">) {
  return <thead className={cn(className)} {...props} />;
}

function TableBody({ className, ...props }: ComponentProps<"tbody">) {
  return <tbody className={cn("[&_tr:last-child]:border-0", className)} {...props} />;
}

// no token yet: the row hover fill is the table-header surface at 60% (hover:bg-muted/60).
function TableRow({ className, ...props }: ComponentProps<"tr">) {
  return (
    <tr className={cn("border-b border-subtle transition-colors hover:bg-muted/60 animate-enter", className)} {...props} />
  );
}

function TableHead({ className, ...props }: ComponentProps<"th">) {
  return (
    <th
      className={cn(
        "border-b border-border bg-muted px-4 py-2 text-left align-middle whitespace-nowrap type-label",
        className,
      )}
      {...props}
    />
  );
}

function TableCell({ className, ...props }: ComponentProps<"td">) {
  return <td className={cn("px-4 py-2.5 align-top", className)} {...props} />;
}

export { Table, TableBody, TableCell, TableHead, TableHeader, TableRow };
