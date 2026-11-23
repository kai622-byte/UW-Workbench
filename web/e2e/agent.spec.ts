import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Locator, type Page } from "@playwright/test";

import { signIn, topic } from "./helpers";

/*
 * The underwriter agents (lane `m5l-agent`), on the test twin, which never has a model key.
 *
 * First pull request, the skill files' path the owner clicks: the configuration owner opens
 * "Skill files", where the seeded version is current; a zip holding a script is refused
 * and says why; the repository's skill files with one line that holds a figure load as a
 * draft that lists that line; the owner submits it and cannot approve it; the approver
 * opens it from Approvals and approves it. The cap on a run and the web switch are changed
 * and put back. Each run adds a version, so nothing here reads a list by its place: a
 * version is found by the number its upload answered with.
 *
 * Second pull request, the run, with no key: an underwriter opens a triaged submission;
 * the "Underwriter agent" topic offers the run, and the press is refused in words, with
 * nothing written. The submission is found through the API by its stage.
 */

const SKILLS = fileURLToPath(new URL("../../synth/uw_synth/inputs/skills", import.meta.url));
const FIGURE = "A claim reserved over $250,000 is read with its notes.";

test.use({ trace: "retain-on-failure" });

/** Every file of a folder, by its path relative to the folder. */
function folder(root: string): Record<string, Buffer> {
  const out: Record<string, Buffer> = {};
  const walk = (dir: string) => {
    for (const name of readdirSync(dir)) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else out[relative(root, path).split("\\").join("/")] = readFileSync(path);
    }
  };
  walk(root);
  return out;
}

const CRC_TABLE = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});

function crc32(data: Buffer): number {
  let c = 0xffffffff;
  for (const byte of data) c = CRC_TABLE[(c ^ byte) & 0xff]! ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

/** A zip of `files`, stored without compression: what a person uploads. */
function zip(files: Record<string, Buffer>): Buffer {
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const [name, data] of Object.entries(files)) {
    const path = Buffer.from(name, "utf8");
    const crc = crc32(data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(0x0800, 6); // names in UTF-8
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(data.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(path.length, 26);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x0800, 8);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(data.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(path.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(local, path, data);
    centrals.push(central, path);
    offset += local.length + path.length + data.length;
  }
  const directory = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(Object.keys(files).length, 8);
  end.writeUInt16LE(Object.keys(files).length, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, directory, end]);
}

/** Save the cap and wait for the API to hold it. */
async function saveCap(page: Page, settings: Locator, cap: string) {
  const saved = page.waitForResponse(
    (r) => r.url().endsWith("/api/agent/settings") && r.request().method() === "PUT",
  );
  await settings.getByRole("button", { name: "Save the cap" }).click();
  const answer = await saved;
  expect(answer.status()).toBe(200);
  expect(((await answer.json()) as { run_cap: string }).run_cap).toBe(cap);
}

async function openSkillFiles(page: Page) {
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: / view$/ }).click();
  await page.getByRole("navigation", { name: "Panels" }).getByRole("link", { name: "Skill files" }).click();
  await expect(page.getByRole("heading", { level: 2, name: "Skill files" })).toBeVisible();
}

async function upload(page: Page, name: string, files: Record<string, Buffer>) {
  const answered = page.waitForResponse(
    (r) => r.url().endsWith("/api/agent/skill-files") && r.request().method() === "POST",
  );
  await page.getByLabel("Skill files zip").setInputFiles({ name, mimeType: "application/zip", buffer: zip(files) });
  return answered;
}

test("the skill files: read, upload, a refusal, submit, approve; the agent's settings", async ({ page }) => {
  await signIn(page, "Margarethe Oyelaran");
  await openSkillFiles(page);
  // A version is current (the one open, or one in the list of versions), and each of the
  // two agents' skills can be read.
  await expect(
    page
      .getByRole("option", { name: /\(current\)$/ })
      .or(page.getByText("Current", { exact: true }))
      .first(),
  ).toBeAttached();
  const skills = page.getByRole("navigation", { name: "Skills" });
  await expect(skills.getByText(/^Casualty agent/)).toBeVisible();
  await expect(skills.getByText(/^Property agent/)).toBeVisible();

  const repository = folder(SKILLS);
  // A zip holding a script is refused, and says which file and why.
  const refused = await upload(page, "with-a-script.zip", {
    ...repository,
    "casualty/reading-loss-runs/references/count.py": Buffer.from("print(1)\n"),
  });
  expect(refused.status()).toBe(422);
  await expect(page.getByText(/count\.py: not Markdown\. A skill holds only \.md files/)).toBeVisible();

  // The repository's skill files with one line that holds a figure: a draft that lists it.
  const main = "casualty/reading-loss-runs/SKILL.md";
  const loaded = await upload(page, "with-a-figure.zip", {
    ...repository,
    [main]: Buffer.concat([repository[main]!, Buffer.from(`\n${FIGURE}\n`)]),
  });
  expect(loaded.status()).toBe(201);
  const draft = (await loaded.json()) as { id: string; number: number };
  const summary = page.getByRole("region", { name: `Skill files v${draft.number}` });
  await expect(summary.getByText("Draft", { exact: true })).toBeVisible();
  const figures = page.getByRole("region", { name: "Lines that hold a figure" });
  await expect(figures.getByText(`holds a currency amount: ${FIGURE}`)).toBeVisible();

  // A file is read as plain text.
  await skills.getByRole("button", { name: "references/patterns-by-line.md" }).click();
  await expect(page.getByRole("region", { name: "casualty/reading-loss-runs/references/patterns-by-line.md" })).toBeVisible();

  await summary.getByRole("button", { name: "Submit for approval" }).click();
  await expect(summary.getByText("Waiting for approval", { exact: true })).toBeVisible();
  await expect(summary.getByText("You submitted it, so someone else decides.")).toBeVisible();
  await expect(summary.getByRole("button", { name: "Approve" })).toHaveCount(0);

  // The agent's settings, changed without approval and put back.
  const settings = page.getByRole("region", { name: "The agent's settings" });
  const cap = settings.getByRole("textbox", { name: "The cap on a run" });
  const before = await cap.inputValue();
  const other = before === "4.25" ? "4.50" : "4.25";
  await cap.fill("30");
  await expect(settings.getByText(/An amount in dollars and cents from \$0\.10 to \$25\.00/)).toBeVisible();
  await cap.fill(other);
  await saveCap(page, settings, other);
  await expect(settings.getByText(/^Last changed by Margarethe Oyelaran/)).toBeVisible();
  const web = settings.getByRole("switch", { name: "The web search" });
  const webBefore = await web.getAttribute("aria-checked");
  await web.click();
  await expect(web).toHaveAttribute("aria-checked", webBefore === "true" ? "false" : "true");
  await web.click();
  await expect(web).toHaveAttribute("aria-checked", webBefore ?? "true");
  await cap.fill(before);
  await saveCap(page, settings, before);

  // The approver opens it from Approvals and approves it.
  await signIn(page, "Silas Thorvaldsen", { signOutFirst: true });
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: /^Approvals/ }).click();
  const waiting = page.getByRole("listitem").filter({ hasText: `Skill files v${draft.number}` });
  await waiting.getByRole("link", { name: "Open" }).click();
  await expect(page).toHaveURL(new RegExp(`/cuo/skills\\?version=${draft.id}`));
  const opened = page.getByRole("region", { name: `Skill files v${draft.number}` });
  await opened.getByRole("button", { name: "Approve" }).click();
  await expect(opened.getByText("Current", { exact: true })).toBeVisible();
});

async function triagedSubmission(page: import("@playwright/test").Page): Promise<string> {
  return page.evaluate(async () => {
    const token = localStorage.getItem("uw.session.token") ?? "";
    const response = await fetch("/api/submissions?tab=to_work&underwriter=anyone&page_size=200", {
      headers: { "X-Workbench-Session": token },
    });
    const body = (await response.json()) as { items: { id: string; stage: string }[] };
    const found = body.items.find((s) => s.stage === "triaged");
    if (!found) throw new Error("no triaged submission in the seeded book");
    return found.id;
  });
}

test("the agent's topic offers the run, and with no model it is refused in words", async ({ page }) => {
  await signIn(page, "Priya Venkataraman");
  const id = await triagedSubmission(page);
  await page.goto(`/submissions/${id}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  await topic(page, "Underwriter agent").click();
  const panel = page.getByRole("region", { name: "Underwriter agent" });
  await expect(panel.getByText("Not run yet.").first()).toBeVisible();

  const run = panel.getByRole("button", { name: /^Run (the casualty agent|the property agent|both agents)$/ });
  const answered = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/agent/runs"));
  await run.click();
  expect((await answered).status()).toBe(409);
  await expect(panel.getByRole("alert")).toHaveText(/No model is configured|No version of the skill files is approved/);
  await expect(panel.getByText("Not run yet.").first()).toBeVisible();
});
