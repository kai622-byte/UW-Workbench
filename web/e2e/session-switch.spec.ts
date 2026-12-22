import { expect, test } from "@playwright/test";
import { pendingSkill } from "./approval-fixture";
import { signIn } from "./helpers";

for (const path of ["/approvals", "/cuo/skills"]) {
  test("installed access loss on " + path + " allows a new session after landing", async ({ page }) => {
    await pendingSkill(page);
    await page.route("**/*", async route => {
      if (route.request().resourceType() !== "document") return route.fallback();
      const response = await route.fetch();
      await route.fulfill({ response, body: (await response.text()).replace("<html", '<html data-workbench="gateway"') });
    });
    let issued = "";
    const logouts: boolean[] = [];
    page.on("request", request => {
      if (request.url().endsWith("/api/auth/logout") && request.method() === "POST") {
        logouts.push(!!issued && request.headers()["x-workbench-session"] === issued);
      }
    });
    await page.route("**/api/auth/session", async route => {
      const response = await page.request.post("/api/auth/dev-login", {
        data: { email: "silas.thorvaldsen@quillfeather.example" },
      });
      issued = (await response.json()).access_token;
      await route.fulfill({ response });
    });
    await page.goto(path);
    const enter = page.getByRole("button", { name: "Continue" });
    await enter.click({ timeout: 5000 });
    const comment = page.getByRole("textbox", { name: "Comment" });
    await comment.fill("In memory only", { timeout: 5000 });
    await page.route("**/api/config/versions/*/approve", route => route.fulfill({ status: 403, json: {} }));
    await page.getByRole("button", { name: "Approve", exact: true }).press("Enter");
    await expect(enter).toBeVisible({ timeout: 5000 });
    await expect(page).toHaveURL(/\/$/);
    await expect(comment).toHaveCount(0);
    expect(logouts).toEqual([true]);
    await enter.click();
    await expect(page.getByRole("navigation", { name: "Main" })).toBeVisible({ timeout: 5000 });
    await expect(page.getByText("Session ended")).toHaveCount(0);
    await expect(page.getByText("In memory only")).toHaveCount(0);
  });
}

for (const trigger of ["Approve", "storage", "page restore"]) {
  test("an account switch protects a stale tab on " + trigger, async ({ context, page }) => {
    if (trigger !== "storage") {
      await page.addInitScript(() => window.addEventListener("storage", (event) => event.stopImmediatePropagation()));
    }
    await pendingSkill(page);
    await page.goto("/approvals");
    const comment = page.getByRole("textbox", { name: "Comment" });
    await comment.fill("First account only");
    await page.evaluate(() => sessionStorage.setItem("uw.open-files", '["private"]'));
    let attempts = 0;
    await page.route("**/api/config/versions/*/approve", (route) => {
      attempts++;
      return route.fulfill({ status: 409, json: { detail: "Unexpected request" } });
    });
    if (trigger === "page restore") {
      expect(await page.evaluate(() => {
        window.dispatchEvent(new PageTransitionEvent("pagehide", { persisted: true }));
        return document.getElementById("root")?.hidden;
      })).toBe(true);
    }
    const second = await context.newPage();
    await signIn(second, "Priya Venkataraman", { signOutFirst: true });
    if (trigger === "Approve") await page.getByRole("button", { name: "Approve", exact: true }).click();
    if (trigger === "page restore") {
      await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })));
    }
    await expect(page.getByRole("button", { name: /Account settings for Priya/ })).toBeVisible({ timeout: 5000 });
    await expect(page).toHaveURL(/\/queue/);
    expect(attempts).toBe(0);
    await expect(comment).toHaveCount(0);
    expect(await page.evaluate(() => sessionStorage.getItem("uw.open-files"))).toBeNull();
  });
}

for (const status of [401, 403]) {
  test("a rejected session or lost approval access clears the open file " + status, async ({ page }) => {
    await pendingSkill(page);
    await page.goto("/approvals");
    const comment = page.getByRole("textbox", { name: "Comment" });
    await comment.fill("This must disappear");
    await page.evaluate(() => sessionStorage.setItem("uw.open-files", '["private"]'));
    await page.route("**/api/config/versions/*/approve", (route) => route.fulfill({ status, json: { detail: "Access lost" } }));
    await page.getByRole("button", { name: "Approve", exact: true }).press("Enter");
    if (status === 401) await expect(page.getByRole("button", { name: "More roles" })).toBeVisible();
    else await expect(page).toHaveURL(/\/(queue|brief|portfolio)/, { timeout: 3000 });
    await expect(comment).toHaveCount(0);
    expect(await page.evaluate(() => sessionStorage.getItem("uw.open-files"))).toBeNull();
    await expect(page.getByText("This must disappear")).toHaveCount(0);
  });
}
