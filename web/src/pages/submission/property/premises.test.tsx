import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { PremisesRow } from "@/lib/api";

import { AddressCell } from "./premises";

const row = (street: string, city: string) =>
  ({ location_id: "l1", number: 1, street, city, state: "IA", postal_code: "50309" }) as PremisesRow;

describe("the premises' address", () => {
  it("opens Google Maps in satellite view in a new tab, and does not reach the row", async () => {
    const onRow = vi.fn();
    render(
      <div onClick={onRow}>
        <AddressCell row={row("6803 Market Blvd", "Des Moines")} />
      </div>,
    );
    const link = screen.getByRole("link", {
      name: "Open 6803 Market Blvd, Des Moines, IA 50309 in Google Maps, satellite view (opens a new tab)",
    });
    expect(link).toHaveAttribute("href", "https://www.google.com/maps?q=6803%20Market%20Blvd%2C%20Des%20Moines%2C%20IA%2050309&t=k");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveClass("link");
    link.addEventListener("click", (event) => event.preventDefault());
    await userEvent.click(link);
    expect(onRow).not.toHaveBeenCalled();
  });

  it("is no link with no street and no city", () => {
    render(<AddressCell row={row("", "")} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("IA 50309", { exact: false })).toBeInTheDocument();
  });
});
