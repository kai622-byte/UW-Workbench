import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, createEvent, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SuggestPanel } from "@/components/SuggestPanel";
import { session, type Suggestion } from "@/lib/api";

const WITH_MAIL =
  "Say it in your own words. It is emailed as you wrote it to the workbench's suggestion inbox and listed for the people who read suggestions. Nobody rewrites it. Screenshots go in the email and are not kept in the workbench.";
const WHOSE_NAME =
  "The email carries the name you are signed in as here. Add your own name if you want an answer.";
const WITHOUT_MAIL =
  "Say it in your own words. This copy of the workbench has no mail set up, so nothing is emailed: your words are listed for the people who read suggestions, and screenshots are not kept.";
const COULD_NOT_TELL = "Could not tell whether suggestions are emailed on this copy.";
const PASTE_LINE = "Paste or drop screenshots here: at most 4, PNG or JPEG, 10 MB together.";
const NEEDS_WORDS = "Add a few words: a screenshot is not sent without them.";
const MB = 1024 * 1024;

type Mail = "smtp" | "not_configured" | "unreadable" | "unanswered";

let mail: Mail;
let mine: Suggestion[];
let answer: (said: string) => Response | Promise<Response>;
let posted: { path: string; body: FormData | null }[];
let made: string[];
let revoked: string[];

function suggestion(overrides: Partial<Suggestion> = {}): Suggestion {
  return {
    id: "g1",
    user: { id: "u1", name: "Priya Raman", title: null },
    screen: "/queue",
    said: "Show the broker's office on the file",
    restated: "Show the broker's office on the file",
    model: null,
    status: "kept",
    created_at: "2026-12-09T10:00:00Z",
    kept_at: "2026-12-09T10:00:00Z",
    email: { state: "sent", reason: null },
    ...overrides,
  };
}

const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });

beforeEach(() => {
  mail = "not_configured";
  mine = [];
  posted = [];
  made = [];
  revoked = [];
  answer = (said) => json(suggestion({ said, restated: said }), 201);
  session.set("test-token");
  vi.stubGlobal(
    "URL",
    Object.assign(URL, {
      createObjectURL: vi.fn(() => {
        const url = `blob:shot-${made.length + 1}`;
        made.push(url);
        return url;
      }),
      revokeObjectURL: vi.fn((url: string) => void revoked.push(url)),
    }),
  );
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = new URL(String(input), "http://localhost").pathname;
      if (init?.method === "POST") {
        posted.push({ path, body: init.body instanceof FormData ? init.body : null });
      }
      if (path === "/api/health") {
        if (mail === "unanswered") return new Promise<Response>(() => {});
        if (mail === "unreadable") return json({ detail: "unavailable" }, 503);
        return json({ status: "ok", database: "ok", storage: "ok", model: "ok", model_route: "anthropic", suggestion_mail: mail });
      }
      if (path === "/api/suggestions" && init?.method === "POST") {
        return answer(String((init.body as FormData).get("said")));
      }
      if (path === "/api/suggestions/mine") return json(mine);
      const withdrawn = /^\/api\/suggestions\/(\w+)\/withdraw$/.exec(path);
      if (withdrawn) {
        mine = mine.map((s) => (s.id === withdrawn[1] ? { ...s, status: "withdrawn" } : s));
        return json(mine.find((s) => s.id === withdrawn[1]));
      }
      return json([]);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderPanel({ strict = false } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/queue"]}>
        <SuggestPanel onClose={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
    { reactStrictMode: strict },
  );
  return userEvent.setup();
}

const panel = () => screen.getByRole("region", { name: "Suggest" });
const box = () => screen.getByLabelText("Your suggestion");
const sendButton = () => screen.getByRole("button", { name: "Send suggestion" });
const thumbnails = () => within(panel()).queryAllByRole("img", { name: /^Screenshot \d+ of \d+$/ });
const announced = () => screen.getByRole("status");

function png(name = "image.png", size = 64): File {
  return new File([new Uint8Array(size)], name, { type: "image/png" });
}

/**
 * What a browser hands a paste or a drop: the kinds of data on the clipboard, the files
 * among them, and the text of each text kind.
 */
function clipboard(contents: { text?: string; html?: string; files?: File[] }): DataTransfer {
  const strings = [
    ...(contents.text === undefined ? [] : [["text/plain", contents.text]]),
    ...(contents.html === undefined ? [] : [["text/html", contents.html]]),
  ] as [string, string][];
  const files = contents.files ?? [];
  return {
    types: [...strings.map(([type]) => type), ...(files.length ? ["Files"] : [])],
    files,
    items: [
      ...strings.map(([type]) => ({ kind: "string", type, getAsFile: () => null })),
      ...files.map((file) => ({ kind: "file", type: file.type, getAsFile: () => file })),
    ],
    getData: (format: string) => strings.find(([type]) => type === (format === "text" ? "text/plain" : format))?.[1] ?? "",
  } as unknown as DataTransfer;
}

async function pasteInto(user: ReturnType<typeof userEvent.setup>, target: HTMLElement, data: DataTransfer) {
  act(() => target.focus());
  await user.paste(data);
}

describe("the Suggest panel: screenshots", () => {
  it("adds a screenshot taken to the clipboard as a numbered thumbnail, and announces it", async () => {
    const user = renderPanel();
    await pasteInto(user, box(), clipboard({ files: [png()] }));
    expect(await screen.findByRole("img", { name: "Screenshot 1 of 1" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove screenshot 1" })).toBeInTheDocument();
    expect(announced()).toHaveTextContent("Screenshot added. 1 attached.");
    expect(box()).toHaveValue("");
  });

  it("shows the picture from a live address under StrictMode, as on the development server", async () => {
    const user = renderPanel({ strict: true });
    await pasteInto(user, box(), clipboard({ files: [png()] }));
    const thumbnail = await screen.findByRole("img", { name: "Screenshot 1 of 1" });
    await waitFor(() => expect(thumbnail.getAttribute("src")).toMatch(/^blob:/));
    expect(revoked).not.toContain(thumbnail.getAttribute("src"));
  });

  it("puts pasted plain text in the box and adds no thumbnail", async () => {
    const user = renderPanel();
    await pasteInto(user, box(), clipboard({ text: "The queue is slow" }));
    expect(box()).toHaveValue("The queue is slow");
    expect(thumbnails()).toHaveLength(0);
  });

  it.each([
    ["a screenshot taken to the clipboard", { files: [png()] }],
    ["an image copied in a browser", { html: '<img src="https://pictures.example/chart.png">', files: [png()] }],
    ["an image file copied in the file manager", { text: "Screen Shot 2026-12-09.png", files: [png("Screen Shot 2026-12-09.png")] }],
  ])("takes %s as a screenshot, and pastes no text", async (_case, contents) => {
    const user = renderPanel();
    await pasteInto(user, box(), clipboard(contents));
    expect(await screen.findByRole("img", { name: "Screenshot 1 of 1" })).toBeInTheDocument();
    expect(box()).toHaveValue("");
  });

  it.each([
    [
      "copied spreadsheet cells",
      { text: "GL\t1,000\nAuto\t2,000", html: "<table><tr><td>GL</td><td>1,000</td></tr></table>", files: [png()] },
      "GL\t1,000\nAuto\t2,000",
    ],
    [
      "a passage copied in a word processor",
      { text: "The loss runs open on the oldest year.", html: "<p>The loss runs open on the oldest year.</p>", files: [png()] },
      "The loss runs open on the oldest year.",
    ],
  ])("pastes %s as text and ignores the picture", async (_case, contents, text) => {
    const user = renderPanel();
    await pasteInto(user, box(), clipboard(contents));
    expect(box()).toHaveValue(text);
    expect(thumbnails()).toHaveLength(0);
  });

  it("adds a screenshot pasted while the focus is on the Send button", async () => {
    const user = renderPanel();
    await user.type(box(), "The queue is slow");
    await pasteInto(user, sendButton(), clipboard({ files: [png()] }));
    expect(await screen.findByRole("img", { name: "Screenshot 1 of 1" })).toBeInTheDocument();
  });

  it("adds a PNG dropped on the panel, and keeps the browser on the page", async () => {
    renderPanel();
    const drop = createEvent.drop(panel(), { dataTransfer: clipboard({ files: [png()] }) });
    fireEvent(panel(), drop);
    expect(drop.defaultPrevented).toBe(true);
    expect(await screen.findByRole("img", { name: "Screenshot 1 of 1" })).toBeInTheDocument();
  });

  it("renumbers the screenshots after a removal and moves the focus to the next remove button", async () => {
    const user = renderPanel();
    await pasteInto(user, box(), clipboard({ files: [png("first.png")] }));
    await pasteInto(user, box(), clipboard({ files: [png("second.png")] }));
    expect(await screen.findByRole("img", { name: "Screenshot 2 of 2" })).toBeInTheDocument();
    const first = screen.getByRole("img", { name: "Screenshot 1 of 2" }).getAttribute("src");
    const second = screen.getByRole("img", { name: "Screenshot 2 of 2" }).getAttribute("src");

    await user.click(screen.getByRole("button", { name: "Remove screenshot 1" }));
    expect(screen.getByRole("img", { name: "Screenshot 1 of 1" })).toHaveAttribute("src", second);
    expect(thumbnails()).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Remove screenshot 1" })).toHaveFocus();
    expect(announced()).toHaveTextContent("Screenshot removed. 1 attached.");
    expect(revoked).toContain(first);

    await user.click(screen.getByRole("button", { name: "Remove screenshot 1" }));
    expect(thumbnails()).toHaveLength(0);
    expect(box()).toHaveFocus();
  });

  it("refuses a fifth screenshot, one over 10 MB together and a GIF, and keeps those attached", async () => {
    const user = renderPanel();
    await user.type(box(), "Four is enough");
    for (let n = 1; n <= 4; n += 1) await pasteInto(user, box(), clipboard({ files: [png(`${n}.png`)] }));
    expect(await screen.findByRole("img", { name: "Screenshot 4 of 4" })).toBeInTheDocument();

    await pasteInto(user, box(), clipboard({ files: [png("5.png")] }));
    expect(within(panel()).getByRole("alert")).toHaveTextContent("At most 4 screenshots");
    expect(thumbnails()).toHaveLength(4);

    await user.click(screen.getByRole("button", { name: "Remove screenshot 4" }));
    await user.click(screen.getByRole("button", { name: "Remove screenshot 3" }));
    await user.click(screen.getByRole("button", { name: "Remove screenshot 2" }));
    await user.click(screen.getByRole("button", { name: "Remove screenshot 1" }));
    await pasteInto(user, box(), clipboard({ files: [png("big.png", 6 * MB)] }));
    expect(await screen.findByRole("img", { name: "Screenshot 1 of 1" })).toBeInTheDocument();
    await pasteInto(user, box(), clipboard({ files: [png("bigger.png", 5 * MB)] }));
    expect(within(panel()).getByRole("alert")).toHaveTextContent("Screenshots can be 10 MB together at most");
    expect(thumbnails()).toHaveLength(1);

    await pasteInto(user, box(), clipboard({ files: [new File([new Uint8Array(8)], "moving.gif", { type: "image/gif" })] }));
    expect(within(panel()).getByRole("alert")).toHaveTextContent("Only PNG and JPEG screenshots can be sent");
    expect(thumbnails()).toHaveLength(1);
    expect(posted).toEqual([]);
  });

  it("with a screenshot and no words, cannot send and says words are needed", async () => {
    const user = renderPanel();
    await pasteInto(user, box(), clipboard({ files: [png()] }));
    expect(await screen.findByText(NEEDS_WORDS)).toBeInTheDocument();
    expect(sendButton()).toBeDisabled();
    await user.type(box(), "   ");
    expect(sendButton()).toBeDisabled();
    await user.type(box(), "See the header");
    expect(sendButton()).toBeEnabled();
    expect(screen.queryByText(NEEDS_WORDS)).not.toBeInTheDocument();
  });

  it.each(["smtp", "not_configured"] as const)("says a screenshot can be pasted or dropped, with its limits (%s)", async (word) => {
    mail = word;
    renderPanel();
    expect(await screen.findByText(word === "smtp" ? WITH_MAIL : WITHOUT_MAIL)).toBeInTheDocument();
    expect(screen.getByText(PASTE_LINE)).toBeInTheDocument();
  });
});

describe("the Suggest panel: sending", () => {
  it("posts the text exactly as typed, the screen and each screenshot", async () => {
    const user = renderPanel();
    await user.type(box(), "  Show the broker's office.  {Enter}");
    const first = png("first.png");
    const second = png("second.png");
    await pasteInto(user, box(), clipboard({ files: [first] }));
    await pasteInto(user, box(), clipboard({ files: [second] }));
    await user.click(sendButton());
    await waitFor(() => expect(posted).toHaveLength(1));
    const { path, body } = posted[0]!;
    expect(path).toBe("/api/suggestions");
    expect(body?.get("said")).toBe("  Show the broker's office.  \n");
    expect(body?.get("screen")).toBe("/queue");
    const screenshots = body?.getAll("screenshots") ?? [];
    expect(screenshots).toHaveLength(2);
    expect(screenshots[0]).toBe(first);
    expect(screenshots[1]).toBe(second);
  });

  it("says an emailed suggestion was emailed, announces it, and clears the box and thumbnails", async () => {
    const user = renderPanel();
    await user.type(box(), "Show the broker's office");
    await pasteInto(user, box(), clipboard({ files: [png()] }));
    await user.click(sendButton());
    await within(panel()).findByText("Emailed. Thank you.", { selector: ":not([role=status])" });
    expect(panel().querySelector('[data-mark="done"]')?.parentElement).toHaveTextContent("Emailed. Thank you.");
    expect(announced()).toHaveTextContent("Emailed. Thank you.");
    expect(box()).toHaveValue("");
    expect(thumbnails()).toHaveLength(0);
  });

  it("says plainly when this copy has no mail set up, and clears the box", async () => {
    answer = (said) => json(suggestion({ said, email: { state: "not_set_up", reason: null } }), 201);
    const user = renderPanel();
    await user.type(box(), "Show the broker's office");
    await user.click(sendButton());
    const words = "Listed. Not emailed: this copy has no mail set up.";
    await within(panel()).findByText(words, { selector: ":not([role=status])" });
    expect(panel().querySelector("[data-mark], [data-notice]")).toBeNull();
    expect(announced()).toHaveTextContent(words);
    expect(box()).toHaveValue("");
  });

  it("after a failed email keeps the words and screenshots, says why, and can send again", async () => {
    answer = (said) =>
      json(suggestion({ said, email: { state: "failed", reason: "the mail server refused the sign-in" } }), 201);
    const user = renderPanel();
    await user.type(box(), "Show the broker's office");
    await pasteInto(user, box(), clipboard({ files: [png()] }));
    await user.click(sendButton());
    const alert = await within(panel()).findByRole("alert");
    expect(alert).toHaveTextContent(
      "Listed, but the email was not sent: the mail server refused the sign-in. The screenshots were not kept. Press Send to try again.",
    );
    expect(alert.querySelector('[data-mark="failed"]')).not.toBeNull();
    expect(box()).toHaveValue("Show the broker's office");
    expect(thumbnails()).toHaveLength(1);
    expect(sendButton()).toBeEnabled();

    await user.click(sendButton());
    await waitFor(() => expect(posted.filter((p) => p.path === "/api/suggestions")).toHaveLength(2));
  });

  it("shows the API's refusal in its words and keeps the draft", async () => {
    answer = () => json({ detail: "Screenshots can be 10 MB together at most" }, 409);
    const user = renderPanel();
    await user.type(box(), "Show the broker's office");
    await pasteInto(user, box(), clipboard({ files: [png()] }));
    await user.click(sendButton());
    const alert = await within(panel()).findByRole("alert");
    expect(alert).toHaveTextContent("Screenshots can be 10 MB together at most");
    expect(alert.querySelector('[data-mark="failed"]')).not.toBeNull();
    expect(box()).toHaveValue("Show the broker's office");
    expect(thumbnails()).toHaveLength(1);
  });

  it("shows the word Send on a button named Send suggestion", () => {
    renderPanel();
    expect(sendButton()).toHaveTextContent(/^Send$/);
  });
});

describe("the Suggest panel: while a send is in flight", () => {
  const SENT = "Show the broker's office";

  /** Types the words, pastes one screenshot and presses Send; the API answers only when
   * the returned function is called, and then answers that it was emailed. */
  async function sendHeldOpen() {
    let answerNow = () => {};
    answer = (said) =>
      new Promise<Response>((resolve) => {
        answerNow = () => resolve(json(suggestion({ said, restated: said }), 201));
      });
    const user = renderPanel();
    await user.type(box(), SENT);
    await pasteInto(user, box(), clipboard({ files: [png("sent.png")] }));
    await user.click(sendButton());
    await waitFor(() => expect(posted).toHaveLength(1));
    await waitFor(() => expect(sendButton()).toBeDisabled());
    return { user, answerNow: () => answerNow() };
  }

  async function emailedAndCleared(answerNow: () => void) {
    act(() => answerNow());
    await within(panel()).findByText("Emailed. Thank you.", { selector: ":not([role=status])" });
    expect(box()).toHaveValue("");
    expect(thumbnails()).toHaveLength(0);
  }

  it("takes no typing in the box, and keeps it readable", async () => {
    const { user, answerNow } = await sendHeldOpen();
    await user.type(box(), " and the producer");
    expect(box()).toHaveValue(SENT);
    expect(box()).toHaveAttribute("readonly");
    expect(box()).toBeEnabled();
    await emailedAndCleared(answerNow);
  });

  it("adds no thumbnail for a pasted screenshot", async () => {
    const { user, answerNow } = await sendHeldOpen();
    await pasteInto(user, box(), clipboard({ files: [png("pasted.png")] }));
    expect(thumbnails()).toHaveLength(1);
    expect(within(panel()).queryByRole("alert")).toBeNull();
    await emailedAndCleared(answerNow);
  });

  it("adds no thumbnail for a dropped screenshot, and keeps the browser on the page", async () => {
    const { answerNow } = await sendHeldOpen();
    for (const target of [panel(), box()]) {
      const drop = createEvent.drop(target, { dataTransfer: clipboard({ files: [png("dropped.png")] }) });
      fireEvent(target, drop);
      expect(drop.defaultPrevented).toBe(true);
    }
    expect(thumbnails()).toHaveLength(1);
    await emailedAndCleared(answerNow);
  });

  it("cannot remove a screenshot", async () => {
    const { answerNow } = await sendHeldOpen();
    expect(screen.getByRole("button", { name: "Remove screenshot 1" })).toBeDisabled();
    await emailedAndCleared(answerNow);
  });
});

describe("the Suggest panel: where it goes", () => {
  it("on a copy without mail, says nothing is emailed there", async () => {
    mail = "not_configured";
    renderPanel();
    expect(await screen.findByText(WITHOUT_MAIL)).toBeInTheDocument();
    expect(screen.queryByText(WITH_MAIL)).not.toBeInTheDocument();
    expect(screen.queryByText(WHOSE_NAME)).not.toBeInTheDocument();
  });

  it("on a copy with mail, says it is emailed as written and whose name the email carries", async () => {
    mail = "smtp";
    renderPanel();
    expect(await screen.findByText(WITH_MAIL)).toBeInTheDocument();
    expect(screen.getByText(WHOSE_NAME)).toBeInTheDocument();
    expect(screen.queryByText(WITHOUT_MAIL)).not.toBeInTheDocument();
  });

  it("says neither before it knows", async () => {
    mail = "unanswered";
    renderPanel();
    await waitFor(() => expect(screen.getByText(PASTE_LINE)).toBeInTheDocument());
    expect(screen.queryByText(WITH_MAIL)).not.toBeInTheDocument();
    expect(screen.queryByText(WITHOUT_MAIL)).not.toBeInTheDocument();
    expect(screen.queryByText(COULD_NOT_TELL)).not.toBeInTheDocument();
  });

  it("says so when it cannot find out", async () => {
    mail = "unreadable";
    renderPanel();
    expect(await screen.findByText(COULD_NOT_TELL)).toBeInTheDocument();
    expect(screen.queryByText(WITH_MAIL)).not.toBeInTheDocument();
    expect(screen.queryByText(WITHOUT_MAIL)).not.toBeInTheDocument();
  });

  it("puts the focus in the box when it opens", async () => {
    renderPanel();
    await waitFor(() => expect(box()).toHaveFocus());
  });

  it("takes at most 4,000 characters in the box, so the screen cannot send one the API refuses for length", () => {
    renderPanel();
    expect(box()).toHaveAttribute("maxlength", "4000");
  });
});

describe("the Suggest panel: your suggestions", () => {
  it("says what happened to each, and withdraws one", async () => {
    mine = [
      suggestion({ id: "a1", said: "Emailed one" }),
      suggestion({ id: "a2", said: "Failed one", email: { state: "failed", reason: "the mail server could not be reached" } }),
      suggestion({ id: "a3", said: "Unsent one", email: { state: "not_set_up", reason: null } }),
      suggestion({ id: "a4", said: "Older one", email: { state: "none", reason: null } }),
      suggestion({ id: "a5", said: "Draft one", status: "drafted", kept_at: null, email: { state: "none", reason: null } }),
      suggestion({ id: "a6", said: "Withdrawn one", status: "withdrawn" }),
    ];
    const user = renderPanel();
    await user.click(screen.getByRole("button", { name: "Your suggestions" }));
    const list = await screen.findByRole("list", { name: "Your suggestions" });
    const rows = within(list).getAllByRole("listitem");
    const said = [
      ["Emailed one", "Emailed"],
      ["Failed one", "Not emailed: the mail server could not be reached"],
      ["Unsent one", "Not emailed: no mail set up"],
      ["Older one", "No email on record"],
      ["Draft one", "Never confirmed"],
      ["Withdrawn one", "Withdrawn"],
    ];
    said.forEach(([text, words], index) => {
      expect(rows[index]).toHaveTextContent(text!);
      expect(rows[index]).toHaveTextContent(words!);
    });
    expect(list).not.toHaveTextContent("Awaiting confirmation");
    expect(rows.slice(0, 5).map((row) => within(row).queryByRole("button", { name: "Withdraw" }))).not.toContain(null);
    expect(within(rows[5]!).queryByRole("button", { name: "Withdraw" })).toBeNull();
    expect(
      within(panel()).getByText("Takes it off the list the readers see. An email already sent stays sent."),
    ).toBeInTheDocument();

    await user.click(within(rows[0]!).getByRole("button", { name: "Withdraw" }));
    await waitFor(() =>
      expect(within(screen.getByRole("list", { name: "Your suggestions" })).getAllByRole("listitem")[0]).toHaveTextContent(
        "Withdrawn",
      ),
    );
    expect(posted.map((p) => p.path)).toContain("/api/suggestions/a1/withdraw");
  });
});
