import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

// 36px tall, 0 14px, 6px radius (the owner's layout tokens). Focus: the 2px focus ring
// every control gets (index.css). Disabled: the disabled tokens, only in that state.
const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm transition-colors disabled:pointer-events-none disabled:text-disabled aria-disabled:pointer-events-none aria-disabled:text-disabled [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        // The one primary button on a screen: its main action. no token yet: its hover is
        // the button colour at 90% (hover:bg-primary/90); the others hover to the selected surface.
        default:
          "border border-primary bg-primary font-semibold text-primary-foreground hover:bg-primary/90 disabled:border-border-disabled disabled:bg-surface-disabled",
        // Secondary: the panel with its border.
        outline:
          "border bg-card font-medium text-foreground hover:bg-accent disabled:border-border-disabled disabled:bg-surface-disabled",
        // A secondary action on the page itself: the border, no fill; an icon-only one
        // stays bare (see compoundVariants).
        ghost: "border font-medium text-foreground hover:bg-accent disabled:border-border-disabled",
        link: "link",
      },
      size: {
        default: "h-9 px-3.5",
        sm: "h-8 px-3 text-xs",
        icon: "size-9",
      },
    },
    compoundVariants: [{ variant: "ghost", size: "icon", class: "border-transparent text-muted-foreground hover:text-foreground" }],
    defaultVariants: { variant: "default", size: "default" },
  },
);

type ButtonProps = ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean };

function Button({ className, variant, size, asChild = false, ...props }: ButtonProps) {
  const Comp = asChild ? Slot : "button";
  return <Comp className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}

export { Button, buttonVariants };
