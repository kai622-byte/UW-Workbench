// Run outside the archive as the synthetic installer. No traces or request recordings.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";

const { chromium } = createRequire(new URL("../web/package.json", import.meta.url))("@playwright/test");
const [, , mode, origin, root, output, platform] = process.argv;
const workspace = platform === "databricks";
const forwarded = {
  "x-forwarded-access-token": "456",
  "x-forwarded-host": "uw-workbench-123.1.azure.databricksapps.com",
};
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1320, height: 860 }, extraHTTPHeaders: workspace ? forwarded : {} });
page.setDefaultTimeout(workspace ? 15000 : 6000);
if (workspace) {
  await page.route("**/*", async route => {
    if (new URL(route.request().url()).origin !== origin) return route.abort();
    if (route.request().method() === "GET") return route.continue();
    const response = await route.fetch({maxRedirects:0,headers:{
      ...route.request().headers(),
      ...(new URL(route.request().url()).pathname === "/api/intake/emails"
        ? {"x-workbench-clearance": file("sample.ticket")} : {}),
      origin:"https://" + forwarded["x-forwarded-host"]
    }});
    return route.fulfill({response});
  });
}
const errors = [];
if (workspace) page.on("response",r=>{if(r.status()>=400) console.error("Status",r.status(),new URL(r.url()).pathname);});
page.on("pageerror", e => errors.push(e.name));
page.on("request", request => {
  if (request.url().startsWith("http") && new URL(request.url()).origin !== origin)
    errors.push("Unexpected network origin");
});
const file = name => readFileSync(join(root, name), "utf8").trim();
const click = name => page.getByRole("button", { name, exact: true }).click();
const shot = async name => {
  await page.waitForTimeout(360);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.screenshot({ path: join(output, name + ".png"), fullPage: true, animations: "disabled" });
};
const field = name => page.getByLabel(name, { exact: true });
const fill = (label, value) => field(label).fill(value);

async function setup() {
  await shot("01-unlock");
  await fill("Setup code", "wrong");
  await click("Unlock");
  await page.getByRole("alert").waitFor();
  const code = file("setup.code");
  await fill("Setup code", code);
  await page.keyboard.press("Enter");
  await page.getByText("Local rehearsal", { exact: true }).waitFor();
  await shot("02-target");
  await page.setViewportSize({width: 390, height: 844});
  await shot("03-mobile");
  await page.setViewportSize({width: 1320, height: 860});
  if (mode === "windows") {
    assert.equal(await page.getByText("Customer host", { exact: true }).count(), 0);
    for (let i=0;i<4;i++) await click("Continue");
    assert.equal(await page.getByRole("checkbox").count(), 0);
    await click("Check settings");
    await page.getByText(/Private PostgreSQL.*127.0.0.1/).waitFor();
    await click("Back");
    await click("Check settings");
    await shot("07-windows-review");
  } else {
    await reviewCustomer();
  }
  await page.getByLabel(/I checked/).check();
  await click("Save configuration");
  await page.getByText("Configuration saved").waitFor();
  await shot(mode + "-saved");
  const profile = JSON.parse(file("profile.json"));
  assert.equal(profile.tick, false);
  assert.equal(Boolean(profile.customer),mode === "customer");
  assert.equal(Boolean(profile.ai),mode === "customer");
  assert(!JSON.stringify(profile).includes(code));
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length),0);
  assert.equal(page.url(),origin+"/");
}

async function reviewCustomer() {
  await page.getByText("Customer host", { exact: true }).click();
  await click("Continue");
  await click("Continue");
  assert.equal(await page.evaluate(() => document.activeElement === document.querySelector("input:invalid")), true);
  await fill("PostgreSQL host", "records.example.com");
  await fill("Database", "workbench");
  await fill("Migration role", "installer");
  await fill("Runtime role", "runtime");
  await shot("04-records");
  await click("Back");
  await click("Continue");
  assert.equal(await field("Database").inputValue(), "workbench");
  await click("Continue");
  await fill("Azure storage account", "examplebooks");
  await fill("Private container", "originals");
  await click("Continue");
  for (const [i,label] of ["Entra tenant ID","Administrator object ID","Underwriter object ID"].entries()) {
    await fill(label, "22222222-2222-4222-8222-22222222222" + i);
  }
  await fill("Administrator email", "admin@carrier.example");
  await fill("Underwriter email", "uw@carrier.example");
  await click("Continue");
  const ai = page.getByLabel(/Use customer Foundry/);
  assert.equal(await ai.isChecked(),false);
  await ai.check();
  await fill("Azure OpenAI endpoint", "https://example.openai.azure.com/openai/v1/");
  await fill("Deployment name", "pilot");
  await fill("Input USD per million tokens", "0");
  await fill("Output USD per million tokens", "7");
  await click("Check settings");
  await page.getByRole("alert").filter({ hasText: /positive/ }).waitFor();
  await shot("05-validation");
  await fill("Input USD per million tokens", "1");
  assert.equal(await page.getByRole("alert").count(),0);
  await shot("05-ai");
  await click("Check settings");
  await page.getByText(/examplebooks.blob/).waitFor();
  await shot("06-customer-review");
  if (mode === "setup") {
    await click("Installation");
    await page.getByText("Local rehearsal", { exact: true }).click();
    for (let i=0;i<4;i++) await click("Continue");
    await click("Check settings");
    await page.getByText(/no document or agent requests/).waitFor();
    await shot("07-review");
  }
}

async function installed() {
  const check = async (path, status) => {
    const response = await page.request.get(origin + path);
    assert.equal(response.status(), status);
    return response;
  };
  const health = await (await check("/api/health",200)).json();
  assert.equal(health.database, "ok");
  assert.equal(health.storage,workspace ? "ok" : "local");
  assert.equal(health.model,"not_configured");
  assert.equal(health.suggestion_mail,"not_configured");
  await check("/api/me",401);
  await check("/api/auth/dev-users",404);
  await check("/api/openapi.json",404);
  assert.equal((await page.request.post(origin+"/save", {data:{}})).status(),405);
  const code = workspace ? null : file("underwriter.code");
  assert(!await page.getByText("Choose a role").count());
  await shot("08-sign-in");
  if (mode === "first") {
    await page.setViewportSize({width: 390, height: 844});
    await shot("08-mobile-sign-in");
    await page.setViewportSize({width: 1320, height: 860});
  }
  if (workspace) {
    assert.equal(await field("Sign-in code").count(), 0);
    await page.route("**/api/auth/session", route => route.fallback({
      headers:{...route.request().headers(), origin:"https://" + forwarded["x-forwarded-host"],
        "x-forwarded-access-token":"789"}
    }), {times:1});
  } else {
    await fill("Sign-in code","wrong");
  }
  await click("Continue");
  await page.getByRole("alert").waitFor();
  if (workspace) await shot("08-denied");
  else await fill("Sign-in code",code);
  const issued = page.waitForResponse(r=>r.url().endsWith("/api/auth/session") && r.ok());
  if (workspace) await click("Continue");
  else await page.keyboard.press("Enter");
  const session = await (await issued).json();
  assert.equal(session.user.roles[0].key,"underwriter");
  if (workspace) {
    const substitution = await page.request.get(origin+"/api/me", {headers:{
      "x-forwarded-access-token":"457","X-Workbench-Session":session.access_token}});
    assert.equal(substitution.status(),401);
  } else {
    assert.equal((await page.request.post(origin+"/api/auth/session", {headers:{"X-Workbench-Login":code}})).status(),401);
  }
  const intake = page.getByRole("link", { name: /^Intake\b/ });
  await intake.waitFor();
  await page.locator('[data-standing-switch="off"]').waitFor();
  await shot("09-queue");
  await intake.click();
  const subject="Synthetic submission for Alder Cove Studio";
  const payload="Rehearsal attachment: 27 invented rows.";
  if (mode==="first") {
    const mail = [
      "From: Invented Broker <mail@broker.example>", "To: reader@carrier.example",
      "Subject: " + subject, "Message-ID: <installer-1@broker.example>",
      "MIME-Version: 1.0", 'Content-Type: multipart/mixed; boundary="example-boundary"', "",
      "--example-boundary", "Content-Type: text/plain; charset=utf-8", "",
      "Please review this simulated submission.", "--example-boundary",
      "Content-Type: text/plain", 'Content-Disposition: attachment; filename="schedule.txt"',
      "Content-Transfer-Encoding: base64", "", Buffer.from(payload).toString("base64"),
      "--example-boundary--","",
    ].join("\r\n");
    const upload=page.waitForResponse(r=>r.url().endsWith("/api/intake/emails") && r.request().method()==="POST");
    await field("Email files to upload").setInputFiles({name:"synthetic.eml",mimeType:"message/rfc822",buffer:workspace ? readFileSync(join(root, "sample.eml")) : Buffer.from(mail)});
    assert((await upload).ok());
  }
  await page.getByRole("link",{name:subject,exact:true}).click({timeout:30000});
  await page.getByText("Please review this simulated submission.", {exact:true}).waitFor();
  if (mode==="first") {
    await page.getByText(/AI is off for this installation/).waitFor();
    const decision = page.getByRole("form", { name: "Resolve email" });
    await decision.getByRole("button", { name: "Add a broker" }).click();
    const form = page.getByRole("form", { name: "Add a broker" });
    await form.getByRole("textbox", { name: /^Broker name/ }).fill("Invented Bay Brokerage");
    await form.getByRole("textbox", { name: /^Office name/ }).fill("Lake office");
    await form.getByRole("textbox", { name: /^City/ }).fill("Toledo");
    await form.getByRole("textbox", { name: /^State/ }).fill("OH");
    await form.getByRole("button", { name: "Add to the list of brokers" }).click();
    await page.getByText("Invented Bay Brokerage was added to the list of brokers.").waitFor();
    await decision.getByRole("textbox", { name: /^Insured/ }).fill("Alder Cove Studio");
    await decision.getByRole("button", { name: "Save decision" }).click();
  }
  const opened = page.getByRole("link", { name: "Alder Cove Studio: review documents and extracted values" });
  await opened.waitFor({ timeout:30000 });
  const path = (await opened.getAttribute("href")).replace(/\/review$/, "");
  assert.match(path, /^\/submissions\/[a-f0-9-]+$/);
  await check("/api"+path,401);
  const submission = await page.request.get(origin+"/api"+path, {headers:{"X-Workbench-Session":session.access_token}});
  assert.equal(submission.status(),200);
  console.log("Verified synthetic submission", path.split("/").at(-1));
  const download = page.waitForEvent("download");
  await click("Download schedule.txt");
  assert.equal(readFileSync(await (await download).path(),"utf8"),payload);
  await shot(mode==="first"?"10-upload":"11-restarted");
  const storage=await page.evaluate(()=>JSON.stringify([localStorage,sessionStorage,document.cookie,location.href]));
  assert(!storage.includes(session.access_token) && (!code || !storage.includes(code)));
  assert.equal(await page.evaluate(()=>localStorage.getItem("uw.session.token")),null);
  const loggedOut = page.waitForResponse(r => r.url().endsWith("/api/auth/logout") && r.status() === 204);
  if (mode === "first") {
    await page.getByRole("button", { name: /^Account settings for / }).click();
    await click("Sign out");
  } else {
    await page.evaluate(() => {
      const channel = new BroadcastChannel("uw-sign-in");
      channel.postMessage("changed");
      channel.close();
    });
  }
  await loggedOut;
  const verifyCleared = async () => {
    await page.getByRole("button", {name:"Continue", exact:true}).waitFor();
    assert(!await page.getByText(subject, {exact:true}).count());
    assert.equal(await page.evaluate(() => sessionStorage.getItem("uw.open-files")), null);
  };
  await verifyCleared();
  await page.goBack();
  await verifyCleared();
  await page.reload();
  await verifyCleared();
  assert.equal((await page.request.get(origin+"/api/me", {
    headers:{"X-Workbench-Session":session.access_token},
  })).status(), 401);
  await shot("12-session-cleared");
}

try {
  await page.goto(origin);
  if (["setup","customer","windows"].includes(mode)) await setup();
  else if (["first","restart"].includes(mode)) await installed();
  else assert.fail("Unknown test mode");
  assert.deepEqual(errors, []);
  console.log(mode, "passed");
} finally {
  await browser.close();
}
