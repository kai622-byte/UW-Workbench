import { ChevronDown } from "lucide-react";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

function NativeSelect({ className, children, ...props }: ComponentProps<"select">) {
  return (
    <div className={cn("relative", className)}>
      <select
        className="peer h-9 w-full appearance-none rounded-md border border-input bg-card py-1 pr-8 pl-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:border-border disabled:text-disabled"
        {...props}
      >
        {children}
      </select>
      <ChevronDown
        aria-hidden
        className="pointer-events-none absolute top-1/2 right-2.5 size-4 -translate-y-1/2 text-muted-foreground peer-disabled:text-disabled"
      />
    </div>
  );
}

export { NativeSelect };
