import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "@/components/AppShell";
import { session, type Me, type ThemeChoice } from "@/lib/api";
import { AuthProvider } from "@/lib/auth";
import { resolveTheme, THEME_KEY, ThemeProvider } from "@/lib/theme";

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
};

let saved: ThemeChoice[];
let deviceIsDark: boolean;

beforeEach(() => {
  saved = [];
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
        const changes = JSON.parse(String(init.body)) as { theme?: ThemeChoice };
        if (changes.theme) saved.push(changes.theme);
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
    await userEvent.setup().click(await screen.findByRole("button", { name: /Account settings/ }));
    expect(await screen.findByLabelText("Theme")).toHaveValue("dark");
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
  });

  it("saves a new choice on the account", async () => {
    const user = userEvent.setup();
    renderShell();
    await userEvent.setup().click(await screen.findByRole("button", { name: /Account settings/ }));
    await user.selectOptions(await screen.findByLabelText("Theme"), "Light");
    await waitFor(() => expect(saved).toEqual(["light"]));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });

  it("offers no palette or signal setting, and sets no signal mode on the page", async () => {
    renderShell();
    await userEvent.setup().click(await screen.findByRole("button", { name: /Account settings/ }));
    await screen.findByLabelText("Theme");
    expect(screen.queryByLabelText("Palette")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Color-vision-safe exception signals")).not.toBeInTheDocument();
    expect(document.documentElement.dataset.signals).toBeUndefined();
  });

  it("matches the device when asked to", async () => {
    deviceIsDark = true;
    expect(resolveTheme("device")).toBe("dark");
    deviceIsDark = false;
    expect(resolveTheme("device")).toBe("light");
    expect(resolveTheme("dark")).toBe("dark");
  });
});
