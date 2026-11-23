import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { Switch } from "@/components/ui/switch";

function Labelled({ start }: { start: boolean }) {
  const [on, setOn] = useState(start);
  return (
    <>
      <span id="label">File status and follow-ups</span>
      <Switch aria-labelledby="label" checked={on} onCheckedChange={setOn} />
    </>
  );
}

describe("Switch", () => {
  it("is a switch named by its label that says on or off and turns with a click or a key", async () => {
    const user = userEvent.setup();
    render(<Labelled start />);
    const control = screen.getByRole("switch", { name: "File status and follow-ups" });
    expect(control).toHaveAttribute("aria-checked", "true");
    await user.click(control);
    expect(control).toHaveAttribute("aria-checked", "false");
    control.focus();
    await user.keyboard(" ");
    expect(control).toHaveAttribute("aria-checked", "true");
  });

  it("does nothing while disabled", async () => {
    const user = userEvent.setup();
    let turned = false;
    render(<Switch aria-label="Off" checked={false} disabled onCheckedChange={() => (turned = true)} />);
    await user.click(screen.getByRole("switch", { name: "Off" }));
    expect(turned).toBe(false);
  });
});
