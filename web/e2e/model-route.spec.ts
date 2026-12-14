import { expect, test } from "@playwright/test";

import { signIn } from "./helpers";

/*
 * The model's route (`docs/lanes/bg-foundry-route.md`, D3): the API says which route it
 * calls, and the Intake page names the model and its route, or says there is no model.
 * Runs on any stack: the test twin (the Anthropic route, no key) and a stack on a
 * Foundry route alike.
 */

test("the Intake page names the model's route, as the API reports it", async ({
  page,
  request,
}) => {
  const health = await (await request.get("/api/health")).json();
  expect(["anthropic", "foundry-claude", "foundry-gpt"]).toContain(health.model_route);

  await signIn(page, "Dexter Lindgren");
  await page.getByRole("link", { name: "Intake" }).click();
  await expect(page.getByRole("heading", { name: "Intake" })).toBeVisible();
  if (health.model === "not_configured") {
    await expect(page.getByRole("status").first()).toContainText(
      "Automatic reading is unavailable",
    );
  } else {
    await page.getByText("How documents are read").click();
    const line = new RegExp(`^Model .+, route ${health.model_route}`);
    await expect(page.getByText(line)).toBeVisible();
  }
});
