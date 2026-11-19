import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "@/components/AppShell";
import { session, type Me, type ThemeChoice } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { PALETTE_KEY, resolveTheme, THEME_KEY, ThemeProvider } from "@/lib/theme";

const me: Me = {
  id: "u1",
  name: "Dexter Lindgren",
  title: "Underwriting Assistant",
  email: "dexter@quillfeather.example",
  roles: [{ key: "underwriting_assistant", name: "Underwriting assistant" }],
  authority_limits: [],
  organisation: { id: "o1", name: "Quillfeather Insurance Company" },
  permissions: ["intake:manage"],
  theme: "dark",
  palette: "ciel",
};

let saved: ThemeChoice[];
let savedPalettes: string[];
let deviceIsDark: boolean;

beforeEach(() => {
  saved = [];
  savedPalettes = [];
  deviceIsDark = false;
  session.set("test-token");
  delete document.documentElement.dataset.theme;
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => ({
      matches: deviceIsDark,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/me" && init?.method === "PATCH") {
        const changes = JSON.parse(String(init.body)) as { theme?: ThemeChoice; palette?: string };
        if (changes.theme) saved.push(changes.theme);
        if (changes.palette) savedPalettes.push(changes.palette);
        return new Response(JSON.stringify({ ...me, ...changes }), { status: 200 });
      }
      if (url.pathname === "/api/me") return new Response(JSON.stringify(me), { status: 200 });
      return new Response(
        JSON.stringify({ items: [], total: 0, page: 1, page_size: 50, needs_review: 0 }),
        { status: 200 },
      );
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderShell() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/queue"]}>
        <AuthProvider>
          <ThemeProvider>
            <Routes>
              <Route element={<AppShell />}>
                <Route path="/queue" element={<p>Queue</p>} />
              </Route>
            </Routes>
          </ThemeProvider>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("theme", () => {
  it("follows the account, and remembers it in the browser for the sign-in page", async () => {
    renderShell();
    expect(await screen.findByLabelText("Theme")).toHaveValue("dark");
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
  });

  it("saves a new choice on the account", async () => {
    const user = userEvent.setup();
    renderShell();
    await user.selectOptions(await screen.findByLabelText("Theme"), "Light");
    await waitFor(() => expect(saved).toEqual(["light"]));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });

  it("takes the palette from the account, saves a new one there, and keeps the browser copy", async () => {
    const user = userEvent.setup();
    renderShell();
    expect(await screen.findByLabelText("Palette")).toHaveValue("ciel");
    await waitFor(() => expect(document.documentElement.dataset.palette).toBe("ciel"));
    expect(localStorage.getItem(PALETTE_KEY)).toBe("ciel");
    await user.selectOptions(screen.getByLabelText("Palette"), "Monochrome");
    await waitFor(() => expect(savedPalettes).toEqual(["monochrome"]));
    expect(document.documentElement.dataset.palette).toBeUndefined();
    expect(localStorage.getItem(PALETTE_KEY)).toBe("monochrome");
  });

  it("matches the device when asked to", async () => {
    deviceIsDark = true;
    expect(resolveTheme("device")).toBe("dark");
    deviceIsDark = false;
    expect(resolveTheme("device")).toBe("light");
    expect(resolveTheme("dark")).toBe("dark");
  });
});
