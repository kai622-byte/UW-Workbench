import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ColumnChooser,
  columnHelper,
  Pager,
  SavedViews,
  TableToolbar,
  useDataTable,
} from "@/components/DataTable";
import { api, type SavedView } from "@/lib/api";
import { useUrlState } from "@/lib/url-state";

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

describe("TableToolbar", () => {
  it("renders left and right groups when actions are provided and omits the right wrapper when absent", () => {
    const { container, rerender } = render(
      <TableToolbar actions={<button type="button">Export</button>}>
        <input aria-label="Search" />
      </TableToolbar>,
    );
    const root = container.firstElementChild as HTMLElement;
    expect(root.children).toHaveLength(2);
    expect(screen.getByRole("textbox", { name: "Search" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export" })).toBeInTheDocument();

    rerender(
      <TableToolbar actions={null}>
        <input aria-label="Search" />
      </TableToolbar>,
    );
    expect(root.children).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Export" })).not.toBeInTheDocument();

    rerender(
      <TableToolbar>
        <input aria-label="Search" />
      </TableToolbar>,
    );
    expect(root.children).toHaveLength(1);
  });
});

const sampleHelper = columnHelper<{ id: string; name: string }>();
const sampleColumns = sampleHelper.columns([
  sampleHelper.accessor("name", { header: "Name" }),
]);
const NO_SAMPLE_ROWS: { id: string; name: string }[] = [];

function ColumnChooserHarness() {
  const url = useUrlState();
  const table = useDataTable({ columns: sampleColumns, data: NO_SAMPLE_ROWS, url, defaultSort: "name" });
  return (
    <div>
      <ColumnChooser table={table} />
      <button type="button">Outside</button>
    </div>
  );
}

const TWO_SAMPLE_ROWS = [
  { id: "a1", name: "Alder" },
  { id: "b2", name: "Birch" },
];

function RowIdHarness({ getRowId }: { getRowId?: (row: { id: string }) => string }) {
  const url = useUrlState();
  const table = useDataTable({ columns: sampleColumns, data: TWO_SAMPLE_ROWS, url, defaultSort: "name", getRowId });
  return <output>{table.getRowModel().rows.map((row) => row.id).join(" ")}</output>;
}

describe("useDataTable row identity", () => {
  it("knows a row by its position unless given the row's own key", () => {
    const { unmount } = render(
      <MemoryRouter>
        <RowIdHarness />
      </MemoryRouter>,
    );
    expect(screen.getByRole("status").textContent).toBe("0 1");
    unmount();

    render(
      <MemoryRouter>
        <RowIdHarness getRowId={(row) => row.id} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("status").textContent).toBe("a1 b2");
  });
});

function mockViewportAndTriggerRect(clientWidth: number, left: number, right: number) {
  Object.defineProperty(document.documentElement, "clientWidth", {
    configurable: true,
    value: clientWidth,
  });
  const details = document.querySelector("details") as HTMLDetailsElement;
  vi.spyOn(details, "getBoundingClientRect").mockReturnValue({
    left,
    right,
    top: 80,
    bottom: 112,
    width: right - left,
    height: 32,
    x: left,
    y: 80,
    toJSON: () => ({}),
  });
  return details;
}

describe("ColumnChooser", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    Object.defineProperty(document.documentElement, "clientWidth", {
      configurable: true,
      value: 0,
    });
  });

  it("aligns left when flush-left on a wrapped row and right when near the right edge", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <ColumnChooserHarness />
      </MemoryRouter>,
    );
    const trigger = screen.getByText("Columns");

    // Flush-left wrapped row: popover fits rightward so it aligns left-0.
    mockViewportAndTriggerRect(1024, 24, 120);
    await user.click(trigger);
    expect(screen.getByRole("group", { name: "Columns to show" })).toHaveClass("left-0");
    expect(screen.getByRole("group", { name: "Columns to show" })).not.toHaveClass("right-0");
    await user.click(trigger);

    // Near the right edge on a wide single-row toolbar: flips to right-0.
    mockViewportAndTriggerRect(1024, 900, 1000);
    await user.click(trigger);
    expect(screen.getByRole("group", { name: "Columns to show" })).toHaveClass("right-0");
    expect(screen.getByRole("group", { name: "Columns to show" })).not.toHaveClass("left-0");
    await user.click(trigger);

    // Narrow viewport where neither side has 224 + 16px: chooses the roomier side.
    mockViewportAndTriggerRect(280, 100, 200);
    await user.click(trigger);
    expect(screen.getByRole("group", { name: "Columns to show" })).toHaveClass("right-0");
    await user.click(trigger);

    mockViewportAndTriggerRect(280, 60, 160);
    await user.click(trigger);
    expect(screen.getByRole("group", { name: "Columns to show" })).toHaveClass("left-0");
    await user.click(trigger);

    // jsdom default clientWidth of 0 falls back cleanly to left-0.
    mockViewportAndTriggerRect(0, 0, 0);
    await user.click(trigger);
    expect(screen.getByRole("group", { name: "Columns to show" })).toHaveClass("left-0");
  });

  it("closes on outside pointerdown and closes on Escape returning focus to Columns", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <ColumnChooserHarness />
      </MemoryRouter>,
    );
    const trigger = screen.getByText("Columns");
    const details = document.querySelector("details") as HTMLDetailsElement;

    await user.click(trigger);
    expect(details.open).toBe(true);
    fireEvent.pointerDown(screen.getByRole("button", { name: "Outside" }));
    expect(details.open).toBe(false);

    await user.click(trigger);
    expect(details.open).toBe(true);
    const checkbox = screen.getByRole("checkbox", { name: "Name" });
    checkbox.focus();
    fireEvent.keyDown(checkbox, { key: "Escape" });
    expect(details.open).toBe(false);
    expect(document.activeElement).toBe(trigger);

    // Escape still closes and restores focus when focus has left <details> (for example after tabbing out).
    await user.click(trigger);
    expect(details.open).toBe(true);
    const outside = screen.getByRole("button", { name: "Outside" });
    outside.focus();
    await user.keyboard("{Escape}");
    expect(details.open).toBe(false);
    expect(document.activeElement).toBe(trigger);
  });
});

function SavedViewsHarness({ retiredKeys }: { retiredKeys?: readonly string[] }) {
  const url = useUrlState();
  const location = useLocation();
  return (
    <div>
      <SavedViews screen="queue" url={url} retiredKeys={retiredKeys} />
      <output data-testid="search">{location.search}</output>
    </div>
  );
}

function renderSavedViews(initialEntry: string, retiredKeys?: readonly string[]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <SavedViewsHarness retiredKeys={retiredKeys} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("SavedViews retiredKeys", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("strips retired keys on apply and save while keeping legacy views selectable and deletable", async () => {
    const user = userEvent.setup();
    const views: SavedView[] = [
      {
        id: "v-board",
        screen: "queue",
        name: "Board view",
        state: { tab: "to_work", layout: "board" },
        created_at: "2026-11-25T10:00:00Z",
      },
    ];
    vi.spyOn(api, "views").mockResolvedValue(views);
    const saveSpy = vi.spyOn(api, "saveView").mockResolvedValue({
      id: "v-new",
      screen: "queue",
      name: "Clean",
      state: { tab: "in_review" },
      created_at: "2026-12-10T07:00:00Z",
    });

    renderSavedViews("/queue?tab=in_review&layout=board", ["layout"]);
    const select = await screen.findByRole("combobox", { name: "Saved views" });
    await screen.findByRole("option", { name: "Board view" });

    // Saving from a URL with a retired key omits that key from the stored payload.
    await user.click(screen.getByRole("button", { name: "Save this view" }));
    await user.type(screen.getByRole("textbox", { name: "Name of the view" }), "Clean");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(saveSpy).toHaveBeenCalledWith("queue", "Clean", { tab: "in_review" }));

    // Applying a saved view that carries a retired key removes it from the address bar
    // while keeping the view matched as active so Delete view remains available.
    await user.selectOptions(select, "v-board");
    await waitFor(() => expect(screen.getByTestId("search").textContent).toBe("?tab=to_work"));
    expect(select).toHaveValue("v-board");
    expect(screen.getByRole("button", { name: "Delete view" })).toBeInTheDocument();
  });

  it("deletes the selected view when two views differ only by a retired key", async () => {
    const user = userEvent.setup();
    const views: SavedView[] = [
      {
        id: "v-table",
        screen: "queue",
        name: "My queue",
        state: { tab: "to_work" },
        created_at: "2026-11-25T09:00:00Z",
      },
      {
        id: "v-board",
        screen: "queue",
        name: "My queue (board)",
        state: { tab: "to_work", layout: "board" },
        created_at: "2026-11-25T10:00:00Z",
      },
    ];
    vi.spyOn(api, "views").mockResolvedValue(views);
    const deleteSpy = vi.spyOn(api, "deleteView").mockResolvedValue(undefined);

    renderSavedViews("/queue?tab=in_review", ["layout"]);
    const select = await screen.findByRole("combobox", { name: "Saved views" });
    await screen.findByRole("option", { name: "My queue (board)" });

    await user.selectOptions(select, "v-board");
    await waitFor(() => expect(screen.getByTestId("search").textContent).toBe("?tab=to_work"));
    expect(select).toHaveValue("v-board");

    await user.click(screen.getByRole("button", { name: "Delete view" }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith("v-board"));
  });

  it("keeps a newly saved duplicate view selected and deletes it rather than an earlier matching view", async () => {
    const user = userEvent.setup();
    const views: SavedView[] = [
      {
        id: "v-alpha",
        screen: "queue",
        name: "Alpha queue",
        state: { tab: "to_work" },
        created_at: "2026-11-25T09:00:00Z",
      },
    ];
    vi.spyOn(api, "views").mockImplementation(async () => [...views]);
    vi.spyOn(api, "saveView").mockImplementation(async (_screen, name, state) => {
      const created: SavedView = {
        id: "v-zeta",
        screen: "queue",
        name,
        state,
        created_at: "2026-12-10T09:00:00Z",
      };
      views.push(created);
      return created;
    });
    const deleteSpy = vi.spyOn(api, "deleteView").mockResolvedValue(undefined);

    renderSavedViews("/queue?tab=to_work&layout=board", ["layout"]);
    const select = await screen.findByRole("combobox", { name: "Saved views" });
    await screen.findByRole("option", { name: "Alpha queue" });
    expect(select).toHaveValue("v-alpha");

    await user.click(screen.getByRole("button", { name: "Save this view" }));
    await user.type(screen.getByRole("textbox", { name: "Name of the view" }), "Zeta queue");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await screen.findByRole("option", { name: "Zeta queue" });
    await waitFor(() => expect(select).toHaveValue("v-zeta"));

    await user.click(screen.getByRole("button", { name: "Delete view" }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith("v-zeta"));
  });
});
