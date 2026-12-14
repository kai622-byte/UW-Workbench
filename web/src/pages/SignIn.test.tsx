import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { api, session, type Me } from "@/lib/api";
import { AuthProvider, useAuth } from "@/lib/auth";
import { SignInPage } from "@/pages/SignIn";

function person(name: string, permissions: string[]): Me {
  return {
    id: name,
    name,
    title: "",
    email: `${name.toLowerCase()}@quillfeather.example`,
    roles: [],
    authority_limits: [],
    organisation: { id: "o1", name: "Quillfeather Insurance Company" },
    permissions,
    theme: "light",
  };
}

const actuary = person("Ignatius", ["submission:read", "factors:load"]);
actuary.roles = [{ key: "pricing_actuary", name: "Loss specialist" }];
const underwriter = person("Priya", ["submission:read"]);
underwriter.roles = [{ key: "underwriter", name: "Risk reviewer" }];

beforeEach(() => {
  session.set("actuary-token");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      if (url.pathname === "/api/auth/dev-users") {
        return Response.json([actuary, underwriter]);
      }
      if (url.pathname === "/api/auth/dev-login") {
        const { email } = JSON.parse(String(init?.body)) as { email: string };
        const user = email === underwriter.email ? underwriter : actuary;
        return new Response(JSON.stringify({ access_token: `${user.id}-token`, user }), { status: 200 });
      }
      if (url.pathname === "/api/me") return new Response(JSON.stringify(actuary), { status: 200 });
      return new Response("{}", { status: 404 });
    }),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  session.clear();
});

/** A stand-in for the app: the sign-in screen, or who is signed in and where. */
function Shell() {
  const { user, signOut } = useAuth();
  const location = useLocation();
  if (!user) return <SignInPage />;
  return (
    <>
      <p>
        {user.name} at {location.pathname}
      </p>
      <button type="button" onClick={signOut}>
        Sign out
      </button>
    </>
  );
}

function renderAt(path: string, queryClient: QueryClient) {
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <Routes>
            <Route path="*" element={<Shell />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

it("starts whoever signs in at the home page, not the page the last person left", async () => {
  renderAt("/factors", new QueryClient({ defaultOptions: { queries: { retry: false } } }));

  expect(await screen.findByText("Ignatius at /factors")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await userEvent.click(await screen.findByRole("button", { name: "Risk reviewer" }));
  // "/" is the index route, which sends each person on to their own home page.
  expect(await screen.findByText("Priya at /")).toBeInTheDocument();
});

it("drops what was cached for the last person when a session ran out", async () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  queryClient.setQueryData(["queue", "to_work"], ["Ignatius's rows"]);
  session.clear(); // the session ran out: the sign-in screen shows, the cache stays
  renderAt("/queue", queryClient);

  await userEvent.click(await screen.findByRole("button", { name: "Risk reviewer" }));
  expect(await screen.findByText("Priya at /")).toBeInTheDocument();
  expect(queryClient.getQueryData(["queue", "to_work"])).toBeUndefined();
});

function renderPicker() {
  session.clear();
  renderAt("/", new QueryClient({ defaultOptions: { queries: { retry: false } } }));
}

it("uses the current role names and signs in from More roles with the keyboard", async () => {
  const user = userEvent.setup();
  renderPicker();
  const more = await screen.findByRole("button", { name: "More roles" });
  expect(screen.queryByRole("button", { name: "Loss specialist" })).toBeNull();
  expect(screen.queryByText(/Priya|Ignatius|@/)).toBeNull();
  more.focus();
  await user.keyboard("{Enter}");
  expect(more).toHaveAttribute("aria-expanded", "true");
  await user.tab();
  expect(screen.getByRole("button", { name: "Loss specialist" })).toHaveFocus();
  await user.keyboard("{Enter}");
  expect(await screen.findByText("Ignatius at /")).toBeVisible();
});

it("offers a retry without technical details when loading roles fails or returns none", async () => {
  vi.spyOn(api, "devUsers").mockRejectedValueOnce(new Error("NetworkError")).mockResolvedValueOnce([]);
  renderPicker();
  expect(await screen.findByRole("alert")).toHaveTextContent("We couldn’t load the roles.");
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("No demo roles are available right now.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("button", { name: "Risk reviewer" })).toBeVisible();
});

it("lets the person try signing in again without showing an email address", async () => {
  vi.spyOn(api, "devLogin").mockRejectedValueOnce(new Error(underwriter.email));
  renderPicker();
  const choice = await screen.findByRole("button", { name: "Risk reviewer" });
  await userEvent.click(choice);
  expect(await screen.findByRole("alert")).toHaveTextContent("We couldn’t sign you in. Please try again.");
  expect(screen.queryByText(/@/)).toBeNull();
  await userEvent.click(choice);
  expect(await screen.findByText("Priya at /")).toBeVisible();
});
