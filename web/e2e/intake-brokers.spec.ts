import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import { sessionOf, signIn } from "./helpers";

/*
 * A colleague's referral: an email from one of the organisation's own people with the
 * broker's email attached. With no model it waits ("has not been read"); with one it may
 * be read as not a submission, or as a new submission from a sender who is no broker.
 * Either way a person treats it as a submission. The attached email is from a seeded
 * broker's contact, so the form starts on that broker; the person adds another on the
 * spot and chooses it instead.
 */

/** The seeded person who holds the configuration owner's role, who may remove a broker. */
const REMOVER = "Margarethe Oyelaran";

const BROKER_EMAIL = readFileSync(
  fileURLToPath(new URL("./fixtures/broker-email.eml", import.meta.url)),
);
const ATTACHED_SENDER = /^From: .*<([^>]+)>\r?$/m.exec(BROKER_EMAIL.toString("utf8"))![1]!.toLowerCase();
const ATTACHED_FILES = [...BROKER_EMAIL.toString("utf8").matchAll(/filename="([^"]+)"/g)].map(
  (match) => match[1]!,
);

/** A new message each run: the same bytes uploaded twice are stored once. */
function referral(stamp: string, subject: string): Buffer {
  const boundary = `referral-${stamp}`;
  const head = [
    "From: Priya Venkataraman <priya.venkataraman@quillfeather.example>",
    "To: Dexter Lindgren <dexter.lindgren@quillfeather.example>",
    `Subject: ${subject}`,
    `Date: ${new Date().toUTCString()}`,
    `Message-ID: <${stamp}@quillfeather.example>`,
    "MIME-Version: 1.0",
    `Content-Type: multipart/mixed; boundary="${boundary}"`,
    "",
    `--${boundary}`,
    'Content-Type: text/plain; charset="utf-8"',
    "",
    "Dexter, a broker sent me this one. Could you set it up as a submission?",
    "",
    "Priya",
    "",
    `--${boundary}`,
    "Content-Type: message/rfc822",
    'Content-Disposition: attachment; filename="broker-email.eml"',
    "",
    "",
  ].join("\r\n");
  return Buffer.concat([
    Buffer.from(head, "utf8"),
    BROKER_EMAIL,
    Buffer.from(`\r\n--${boundary}--\r\n`, "utf8"),
  ]);
}

test("a colleague's referral is treated as a submission, with its broker added on the spot", async ({
  page,
}) => {
  test.setTimeout(360_000);
  expect(ATTACHED_FILES.length).toBeGreaterThan(0);
  const stamp = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
  // Not "Fwd:": a forward is listed under the attached email's sender and subject.
  const subject = `Referral from Priya ${stamp}`;
  const brokerName = `Referral Test Brokers ${stamp}`;
  const insured = `Referral Test Insured ${stamp}`;

  await signIn(page, "Dexter Lindgren");
  const headers = await sessionOf(page, "Dexter Lindgren");
  await page.getByRole("link", { name: "Intake" }).click();
  const uploaded = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/intake/emails" &&
      response.request().method() === "POST",
  );
  await page.getByLabel("Email files to upload").setInputFiles({
    name: `referral-${stamp}.eml`,
    mimeType: "message/rfc822",
    buffer: referral(stamp, subject),
  });
  const emailId = ((await (await uploaded).json()) as { id: string }).id;

  try {
    const row = page.getByRole("row").filter({ hasText: subject });
    // The first email a fresh app reads takes longer while it warms up.
    await expect(
      row.getByRole("button", { name: /^(Resolve|Treat as a submission)$/ }),
    ).toBeVisible({ timeout: 90_000 });
    await row.getByRole("link", { name: subject }).click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText(subject);

    const attachments = page
      .locator("section")
      .filter({ has: page.getByRole("heading", { name: "Attachments", exact: true }) });
    for (const name of ATTACHED_FILES) {
      await expect(attachments.getByText(name, { exact: true })).toBeVisible();
    }

    // Each control sits inside its label, so its name starts with the label's words and goes
    // on with what it holds (a select's chosen option, a field's value).
    const resolve = page.getByRole("form", { name: "Resolve email" });
    const kind = resolve.getByRole("combobox", { name: /^This email is/ });

    // Said to be no submission (as a model may read a referral), it is offered as one again.
    await kind.selectOption({ label: "Not a submission" });
    await resolve.getByRole("button", { name: "Save decision" }).click();
    await expect(page.getByRole("heading", { name: "Treat this email as a submission" })).toBeVisible();
    await expect(page.getByText(/^Read as not a submission\. If it is one/)).toBeVisible();

    await expect(kind).toHaveValue("new_submission");
    // The attached email's sender is a known broker's contact: that broker is suggested.
    const brokerSelect = resolve.getByRole("combobox", { name: /^Broker/ });
    const suggestion = resolve.getByText(
      new RegExp(
        `^The attached email is from ${ATTACHED_SENDER.replace(/[.]/g, "\\.")}, which is (.+)'s\\. \\1 is chosen; change it if that is wrong\\.$`,
      ),
    );
    await expect(suggestion).toBeVisible();
    const suggested = /, which is (.+)'s\. /.exec((await suggestion.textContent()) ?? "")?.[1];
    expect(suggested).toBeTruthy();
    await expect(brokerSelect.locator("option:checked")).toHaveText(suggested!);
    await expect(resolve.getByRole("button", { name: "Save decision" })).toBeEnabled();

    // The person decides it is another broker's, one not yet in the list, and adds it.
    await resolve.getByRole("button", { name: "Add a broker" }).click();
    const add = page.getByRole("form", { name: "Add a broker" });
    await add.getByRole("textbox", { name: /^Broker name/ }).fill(brokerName);
    await add.getByRole("textbox", { name: /^Office name/ }).fill("Head office");
    await add.getByRole("textbox", { name: /^City/ }).fill("Toledo");
    await add.getByRole("textbox", { name: /^State/ }).fill("oh");
    await expect(add.getByRole("textbox", { name: /^State/ })).toHaveValue("OH");
    await add.getByRole("button", { name: "Add to the list of brokers" }).click();

    await expect(page.getByText(`${brokerName} was added to the list of brokers.`)).toBeVisible();
    await expect(add).toHaveCount(0);
    await expect(brokerSelect.locator("option:checked")).toHaveText(brokerName);
    await expect(suggestion).toHaveCount(0);

    await resolve.getByRole("textbox", { name: /^Insured/ }).fill(insured);
    await resolve.getByRole("button", { name: "Save decision" }).click();
    const opened = page.getByRole("link", { name: /: review documents and extracted values$/ });
    // With a model configured, the attached documents are read before the submission is
    // listed, one after the other.
    await expect(opened).toBeVisible({ timeout: 150_000 });
    const submissionId = (await opened.getAttribute("href"))?.split("/")[2];
    expect((await page.request.get(`/api/submissions/${submissionId}`, { headers })).status()).toBe(200);

    // Deleting the email takes the submission it opened with it, so specs that read the
    // queue never meet it.
    await page.getByRole("button", { name: "Delete this email" }).click();
    await page.getByLabel("Reason for deleting").fill("Browser test clean-up");
    await page.getByRole("button", { name: "Delete for good" }).click();
    await expect(page.getByText("The email was deleted, with its documents and every value read from it.")).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: subject })).toHaveCount(0);
    expect((await page.request.get(`/api/submissions/${submissionId}`, { headers })).status()).toBe(404);

    // With nothing left that refers to it, the broker the run added is removed by a person
    // who may remove one.
    await signIn(page, REMOVER, { signOutFirst: true });
    await page.goto("/cuo/brokers");
    const listed = page.getByRole("listitem", { name: brokerName, exact: true });
    await listed.getByRole("button", { name: "Remove", exact: true }).click();
    await expect(listed.getByLabel("Reason for removing")).toBeFocused();
    await listed.getByLabel("Reason for removing").fill("Browser test clean-up");
    await listed.getByRole("button", { name: "Remove for good" }).click();
    await expect(page.getByText(`${brokerName} was removed from the list of brokers.`)).toBeVisible();
    await expect(listed).toHaveCount(0);
  } finally {
    // A run that stops part-way still deletes its email, and with it any submission the
    // email opened, then removes the broker it added, which nothing refers to once the
    // email has gone. After a clean run both are gone already: the email answers 404 and
    // the broker is no longer listed. An email is not deleted while intake is reading it
    // (409), and a run may stop while its email is still being read: wait for it.
    test.setTimeout(test.info().timeout + 240_000);
    const until = Date.now() + 210_000;
    for (;;) {
      const deleted = await page.request.post(`/api/intake/emails/${emailId}/delete`, {
        headers,
        data: { reason: "Browser test clean-up" },
      });
      if (deleted.status() !== 409 || Date.now() > until) break;
      await page.waitForTimeout(3_000);
    }
    const remover = await sessionOf(page, REMOVER);
    const brokers = (await (await page.request.get("/api/brokers", { headers: remover })).json()) as {
      id: string;
      name: string;
    }[];
    for (const broker of brokers.filter((b) => b.name === brokerName)) {
      await page.request.post(`/api/brokers/${broker.id}/remove`, {
        headers: remover,
        data: { reason: "Browser test clean-up" },
      });
    }
  }
});
