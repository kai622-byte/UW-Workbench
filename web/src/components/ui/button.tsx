import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:text-disabled aria-disabled:pointer-events-none aria-disabled:text-disabled [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        // The one dark button on a screen: its main action.
        default:
          "bg-primary text-primary-foreground hover:bg-primary/85 disabled:border disabled:bg-accent",
        outline: "border bg-card hover:bg-accent hover:text-accent-foreground",
        // A secondary action on the page itself: the hairline so it reads as a button
        // (Step 3b); an icon-only one stays bare (see compoundVariants).
        ghost: "border hover:bg-accent hover:text-accent-foreground",
        link: "link",
      },
      size: {
        default: "h-9 px-4",
        sm: "h-8 px-3 text-xs",
        icon: "size-9",
      },
    },
    compoundVariants: [{ variant: "ghost", size: "icon", class: "border-transparent" }],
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
