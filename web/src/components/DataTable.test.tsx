import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { Pager } from "@/components/DataTable";

describe("Pager", () => {
  it("shows where this page sits and hides itself for one page", () => {
    const { rerender } = render(<Pager page={2} pageSize={50} total={120} onPage={vi.fn()} />);
    expect(screen.getByText("51 to 100 of 120")).toBeInTheDocument();
    rerender(<Pager page={1} pageSize={50} total={20} onPage={vi.fn()} />);
    expect(screen.queryByRole("navigation", { name: "Pages" })).not.toBeInTheDocument();
  });

  it("moves to the last page when the list shrinks under the current one", () => {
    const onPage = vi.fn();
    render(<Pager page={3} pageSize={50} total={60} onPage={onPage} />);
    expect(onPage).toHaveBeenCalledWith(2);
  });

  it("moves to the first page when the list now fits on one", () => {
    const onPage = vi.fn();
    render(<Pager page={2} pageSize={50} total={10} onPage={onPage} />);
    expect(onPage).toHaveBeenCalledWith(1);
  });
});
