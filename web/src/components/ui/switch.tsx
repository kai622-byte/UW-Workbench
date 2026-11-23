import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/*
 * A switch, written by hand (depth contract 18): a button with `role="switch"` and
 * `aria-checked`, so a screen reader says on or off. On and off are routine states and
 * carry no signal colour: the track fills with the control's own ink when on. Focus is
 * the focus ring every control gets (index.css); disabled uses the disabled tokens only
 * in that state. Its name comes from a visible label (`aria-labelledby`) or `aria-label`.
 */

// On the top bar: the chrome text fills the track when on, the muted chrome outlines it.
const CHROME = {
  track: "border-chrome-muted",
  on: "bg-chrome-foreground",
  off: "bg-transparent",
  knobOn: "bg-chrome",
  knobOff: "bg-chrome-muted",
};
// On a page: the primary button's navy when on, the field when off.
const FIELD = {
  track: "border-input",
  on: "border-primary bg-primary",
  off: "bg-field",
  knobOn: "bg-primary-foreground",
  knobOff: "bg-input",
};

type SwitchProps = Omit<ComponentProps<"button">, "onChange" | "role" | "aria-checked"> & {
  checked: boolean;
  onCheckedChange: (next: boolean) => void;
  tone?: "field" | "chrome";
};

function Switch({ checked, onCheckedChange, tone = "field", className, disabled, ...props }: SwitchProps) {
  const ink = tone === "chrome" ? CHROME : FIELD;
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onCheckedChange(!checked)}
      className={cn(
        "relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors motion-reduce:transition-none",
        ink.track,
        checked ? ink.on : ink.off,
        "disabled:border-border-disabled disabled:bg-surface-disabled",
        className,
      )}
      {...props}
    >
      <span
        aria-hidden
        className={cn(
          "inline-block size-3.5 rounded-full transition-transform motion-reduce:transition-none",
          checked ? cn("translate-x-[18px]", ink.knobOn) : cn("translate-x-[2px]", ink.knobOff),
        )}
      />
    </button>
  );
}

export { Switch };
