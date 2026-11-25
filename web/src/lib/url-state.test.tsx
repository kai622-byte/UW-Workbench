import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { MemoryRouter, useLocation, useNavigate } from "react-router";
import { describe, expect, it } from "vitest";

import { useUrlSearch, useUrlState } from "@/lib/url-state";

/** A screen with a search box, and the things that change the address around it. */
function Screen() {
  const url = useUrlState();
  const search = useUrlSearch(url);
  return (
    <>
      <input aria-label="Search" value={search.text} onChange={(event) => search.type(event.target.value)} />
      <button
        onClick={() => {
          search.clear();
          url.update({ q: "", line: "" });
        }}
      >
        Clear filters
      </button>
      <button onClick={() => url.replace({ q: "view" })}>Apply the view</button>
      <button
        onClick={() => {
          // The view is applied and a key lands on the old text before the screen shows it.
          url.replace({ q: "view" });
          search.type("typed before the view showed");
        }}
      >
        Apply the view under a keystroke
      </button>
    </>
  );
}

/** Another part of the page with its own address state (the rules page's version select). */
function Outside() {
  const url = useUrlState();
  const navigate = useNavigate();
  return (
    <>
      <output data-testid="address">{useLocation().search}</output>
      <button onClick={() => url.update({ version: "2", q: "" })}>Another version</button>
      <button onClick={() => void navigate("/queue")}>Menu link</button>
      <button onClick={() => void navigate(-1)}>Back</button>
    </>
  );
}

function Page() {
  const [open, setOpen] = useState(true);
  return (
    <>
      <Outside />
      <button onClick={() => setOpen(false)}>Leave the screen</button>
      {open && <Screen />}
    </>
  );
}

function renderPage(search = "") {
  render(
    <MemoryRouter initialEntries={[`/queue${search}`]}>
      <Page />
    </MemoryRouter>,
  );
}
const box = () => screen.getByLabelText("Search");
const q = () => new URLSearchParams(screen.getByTestId("address").textContent ?? "").get("q");
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
/** Longer than the box waits before it writes to the address. */
const afterTheDelay = () => new Promise((resolve) => setTimeout(resolve, 400));

describe("useUrlSearch", () => {
  it("searches a moment after typing stops, and leaves the text as typed", async () => {
    renderPage("?page=3");
    fireEvent.change(box(), { target: { value: "roof " } });
    expect(q()).toBeNull();
    await waitFor(() => expect(q()).toBe("roof"));
    expect(screen.getByTestId("address")).not.toHaveTextContent("page");
    expect(box()).toHaveValue("roof ");
  });

  it("shows a search of its own again when the address comes back to it", async () => {
    renderPage();
    fireEvent.change(box(), { target: { value: "roof" } });
    await waitFor(() => expect(q()).toBe("roof"));
    // The main menu's link to the page one is on: the same screen, without its search.
    press("Menu link");
    await waitFor(() => expect(box()).toHaveValue(""));
    press("Back");
    await waitFor(() => expect(q()).toBe("roof"));
    expect(box()).toHaveValue("roof");
  });

  it("drops a search that waits when something else changes the address's search", async () => {
    renderPage("?q=roof");
    fireEvent.change(box(), { target: { value: "roofing" } });
    press("Another version");
    await afterTheDelay();
    expect(q()).toBeNull();
    expect(box()).toHaveValue("");
  });

  it("drops a search that waits when a saved view is applied, and shows the view's", async () => {
    renderPage();
    fireEvent.change(box(), { target: { value: "roof" } });
    press("Apply the view");
    await afterTheDelay();
    expect(q()).toBe("view");
    expect(box()).toHaveValue("view");
    // What is typed after the view is a search like any other.
    fireEvent.change(box(), { target: { value: "viewed" } });
    await waitFor(() => expect(q()).toBe("viewed"));
  });

  it("drops a keystroke that landed on the text from before the view", async () => {
    renderPage();
    press("Apply the view under a keystroke");
    await afterTheDelay();
    expect(q()).toBe("view");
    expect(box()).toHaveValue("view");
  });

  it("clears at once: a search that waits, which the address never held, is not applied", async () => {
    renderPage("?line=property");
    fireEvent.change(box(), { target: { value: "roof" } });
    press("Clear filters");
    expect(box()).toHaveValue("");
    await afterTheDelay();
    expect(screen.getByTestId("address")).toHaveTextContent("");
  });

  it("leaves nothing waiting when the screen is left", async () => {
    renderPage();
    fireEvent.change(box(), { target: { value: "roof" } });
    press("Leave the screen");
    await afterTheDelay();
    expect(q()).toBeNull();
  });
});
