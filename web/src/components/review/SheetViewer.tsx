import { useEffect, useRef, useState } from "react";

import { Notice } from "@/components/ui/marks";
import type { Sheet } from "@/lib/api";
import { columnLetter, parseCell } from "@/lib/locate";
import { cn } from "@/lib/utils";

import { scrollToSource } from "./scrollToSource";

/** A workbook as a grid, with the cell a value was read from marked. */
export function SheetViewer({ sheets, cell }: { sheets: Sheet[]; cell: string | null }) {
  const target = cell ? parseCell(cell) : null;
  const [chosen, setChosen] = useState<string | null>(null);
  const [followed, setFollowed] = useState<string | null>(null);
  // Selecting a value switches to its sheet; after that the tabs are the reader's.
  if (cell !== followed) {
    setFollowed(cell);
    if (target) setChosen(target.sheet);
  }
  const active = sheets.find((sheet) => sheet.name === chosen) ?? sheets[0];
  const grid = useRef<HTMLDivElement>(null);
  const mark = useRef<HTMLTableCellElement>(null);

  useEffect(() => {
    if (mark.current) scrollToSource(mark.current, grid.current);
  }, [cell, active?.name]);

  if (!active) return <p className="p-4 text-muted-foreground">This workbook has no sheets.</p>;
  const width = Math.max(1, ...active.rows.map((row) => row.length));
  const marked = target && target.sheet === active.name ? target : null;

  return (
    <div className="p-3">
      <div role="tablist" aria-label="Sheets" className="mb-2 flex flex-wrap gap-1">
        {sheets.map((sheet) => (
          <button
            key={sheet.name}
            role="tab"
            type="button"
            aria-selected={sheet.name === active.name}
            onClick={() => setChosen(sheet.name)}
            className={cn(
              "rounded-md border px-2 py-1 text-xs",
              sheet.name === active.name
                ? "border-transparent bg-accent text-foreground"
                : "bg-card hover:bg-accent",
            )}
          >
            {sheet.name}
          </button>
        ))}
      </div>
      <div ref={grid} className="overflow-auto rounded-md bg-card ring-1 ring-border">
        <table className="border-collapse text-xs tabular-nums">
          <thead>
            <tr>
              <th className="sticky left-0 bg-muted" />
              {Array.from({ length: width }, (_, column) => (
                <th
                  key={column}
                  className="border-b border-l bg-muted px-2 py-1 text-muted-foreground"
                >
                  {columnLetter(column)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {active.rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                <th className="sticky left-0 border-t bg-muted px-2 py-1 text-right text-muted-foreground">
                  {rowIndex + 1}
                </th>
                {Array.from({ length: width }, (_, column) => {
                  const here = marked?.row === rowIndex && marked.column === column;
                  return (
                    <td
                      key={column}
                      ref={here ? mark : undefined}
                      data-testid={here ? "source-highlight" : undefined}
                      className={cn(
                        "border-t border-l px-2 py-1 whitespace-nowrap",
                        here && "bg-highlight/45 ring-2 ring-highlight ring-inset",
                      )}
                    >
                      {row[column] ?? ""}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {target && !marked && (
        <Notice kind="failed" className="mt-2 text-xs">
          Sheet {target.sheet} was not found.
        </Notice>
      )}
    </div>
  );
}
