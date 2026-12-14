import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { PortfolioReturn } from "./PortfolioReturn";

const permissions = ["portfolio:read"];
vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { permissions } }) }));

function renderReturn(target: string) {
  render(
    <MemoryRouter initialEntries={["/queue?returnTo=" + encodeURIComponent(target)]}>
      <PortfolioReturn />
    </MemoryRouter>,
  );
}

describe("Returning from a portfolio count", () => {
  it("preserves the selected period, underwriter and grouping", () => {
    const origin = "/portfolio/over-time?underwriter=u2&period=last_quarter&by=quarter";
    renderReturn(origin);
    expect(screen.getByRole("link", { name: "Back to Portfolio" })).toHaveAttribute("href", origin);
  });

  it.each(["/operations?by=stage", "/queue", "/portfolio/../cuo", "//outside.example", "https://outside.example/portfolio"])(
    "ignores a foreign, unrelated or unauthorized destination (%s)",
    (target) => {
      renderReturn(target);
      expect(screen.queryByRole("link")).not.toBeInTheDocument();
    },
  );
});
