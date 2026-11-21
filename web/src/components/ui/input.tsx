import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

function Input({ className, type, ...props }: ComponentProps<"input">) {
  return (
    <input
      type={type}
      className={cn(
        "flex h-9 w-full rounded-md border border-input bg-field text-foreground hover:border-input-hover aria-[invalid=true]:border-input-invalid disabled:border-border-disabled disabled:bg-surface-disabled disabled:text-disabled px-3 py-1 text-sm placeholder:text-faint",
        className,
      )}
      {...props}
    />
  );
}

export { Input };
