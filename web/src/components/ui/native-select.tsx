import { ChevronDown } from "lucide-react";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const FIELD =
  "border border-input bg-field text-foreground hover:border-input-hover aria-[invalid=true]:border-input-invalid disabled:border-border-disabled disabled:bg-surface-disabled disabled:text-disabled";
// On the top bar: chrome text with the muted chrome outline; the open list in the panel's inks.
const CHROME =
  "border border-chrome-muted bg-transparent text-chrome-foreground [&_option]:bg-card [&_option]:text-foreground";

function NativeSelect({
  className,
  children,
  tone = "field",
  ...props
}: ComponentProps<"select"> & { tone?: "field" | "chrome" }) {
  return (
    <div className={cn("relative min-w-0 max-w-full", className)}>
      <select
        className={cn(
          "peer w-full appearance-none rounded-md py-1 pr-8 pl-3 text-sm",
          tone === "chrome" ? cn("h-8", CHROME) : cn("h-9", FIELD),
        )}
        {...props}
      >
        {children}
      </select>
      <ChevronDown
        aria-hidden
        className={cn(
          "pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2 peer-disabled:text-disabled",
          tone === "chrome" ? "text-chrome-muted" : "text-muted-foreground",
        )}
      />
    </div>
  );
}

export { NativeSelect };
