import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary text-primary-foreground",
        secondary: "border-transparent bg-secondary text-secondary-foreground",
        outline: "border-border text-foreground",
        // Review states: accepted, needs a look, wrong.
        success: "border-success/30 bg-success/10 text-success",
        warning: "border-warning/30 bg-warning/10 text-warning",
        danger: "border-destructive/30 bg-destructive/10 text-destructive",
        // One tone per stage of the pipeline, cool to warm as work progresses.
        received: "border-slate-200 bg-slate-100 text-slate-700",
        extracted: "border-sky-200 bg-sky-50 text-sky-800",
        cleared: "border-indigo-200 bg-indigo-50 text-indigo-800",
        triaged: "border-violet-200 bg-violet-50 text-violet-800",
        in_review: "border-amber-200 bg-amber-50 text-amber-900",
        rated: "border-teal-200 bg-teal-50 text-teal-800",
        quoted: "border-emerald-200 bg-emerald-50 text-emerald-800",
        bound: "border-emerald-300 bg-emerald-100 text-emerald-900",
        ended: "border-stone-200 bg-stone-100 text-stone-600",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

type BadgeProps = ComponentProps<"span"> & VariantProps<typeof badgeVariants>;

function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
