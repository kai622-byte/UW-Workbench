import type { Page } from "@playwright/test";
import type { SkillVersion, SkillVersionSummary } from "../src/lib/api/agent";
import { sessionOf, signIn } from "./helpers";

/** A real seeded skill file, with the sequence of rounds controlled by the test. */
export async function pendingSkill(page: Page) {
  await signIn(page, "Silas Thorvaldsen");
  const headers = await sessionOf(page, "Silas Thorvaldsen");
  const [skill] = await (await page.request.get("/api/agent/skill-files", { headers })).json() as SkillVersionSummary[];
  if (!skill) throw new Error("Missing seeded skill file");
  const detail = await (await page.request.get("/api/agent/skill-files/" + skill.id, { headers })).json() as SkillVersion;
  const version: SkillVersion = { ...detail, number: detail.number + 1, status: "submitted", approvals: [] };
  const advance = () => {
    const previous = version.approvals.at(-1);
    if (previous) previous.decision = "returned";
    const round = version.approvals.length + 1;
    version.approvals.push({
      id: "round-" + round, round, decision: "pending", decided_by: null, decided_at: null,
      comment: null, submitted_at: detail.created_at, submitter_note: "Review revision " + round,
      submitted_by: { id: "maker", name: "Margarethe Oyelaran", title: null },
    });
  };
  advance();
  await page.route("**/api/config/approvals", (route) =>
    route.fulfill({ json: version.status === "submitted" ? [version] : [] }));
  await page.route("**/api/agent/skill-files", (route) => route.fulfill({
    json: [version, { ...detail, id: "previous", status: "superseded" }],
  }));
  for (const path of ["agent/skill-files", "config/versions"]) {
    await page.route("**/api/" + path + "/" + version.id, (route) => route.fulfill({ json: version }));
  }
  return { version, advance };
}
