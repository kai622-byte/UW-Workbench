// The private ingress signs only a current, caller-specific scope. No signing keys enter the page.
import assert from "node:assert/strict";
import { randomUUID, sign } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";

const { chromium, expect } = createRequire(new URL("../web/package.json", import.meta.url))("@playwright/test");
const [, , base, folder] = process.argv;
assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
const read = name => readFileSync(join(folder,name), "utf8");
const host = "uw-workbench-123.1.azure.databricksapps.com";
const forwarded = { "x-forwarded-host":host, "x-forwarded-access-token":"456" };
const origin = "https://" + host;
const browser = await chromium.launch();
const page = await browser.newPage({extraHTTPHeaders:forwarded});
const failures = [];
const answers = [];
let subject;
let ticket;
let owner;
const button = name=>page.getByRole("button",{name,exact:true});
const api = async (path, body, status=200, extra={}) => {
  const result=await page.request.fetch(base + "/api/"+path, {
    method:body===undefined?"GET":"POST", data:body, headers:{origin,...owner,...extra}
  });
  assert.equal(result.status(),status, path + " "+(result.ok()?"":(await result.text()).slice(0,250)));
  return result.json();
};
function authorize(scope, offset=180){
  const owners=["release","operations"];
  const record={purpose:"uw-workbench-v1", owners, scope, expires:Math.floor(Date.now()/1000)+offset, id:randomUUID()};
  const content=Buffer.from(JSON.stringify(record,Object.keys({...record,...scope}).sort()));
  const signatures=Object.fromEntries(owners.map(owner=>[owner,sign(null,content,read(owner+".pem")).toString("hex")]));
  return JSON.stringify({...record,signatures});
}
page.setDefaultTimeout(18000);
page.on("pageerror", e=>failures.push(e.name));
await page.route("**/*",async route=>{
  const {origin:target,pathname}=new URL(route.request().url());
  if(target!==base){failures.push("Unexpected destination");return route.abort();}
  if(route.request().method()==="GET") return route.continue();
  const headers={...route.request().headers(),origin};
  if(pathname==="/api/intake/emails") headers["x-workbench-clearance"]=read(subject+".ticket");
  if(pathname.endsWith("/ai-check")) headers["x-workbench-review"]=ticket;
  // A Playwright transport exception includes all signed headers in its call log.
  let response;
  try {
    response=await route.fetch({maxRedirects:0,headers});
  } catch {
    failures.push("Local ingress failed");
    return route.abort();
  }
  if(pathname.endsWith("/review")) answers.push(response.status());
  if(!response.ok()) console.error("Unexpected response",response.status(),pathname.split("/").at(-1),(await response.text()).slice(0,150));
  return route.fulfill({response});
});
async function exercise(line,name,kind){
  subject=line;
  await page.getByRole("link",{name:/^Intake\b/}).click();
  const uploaded=page.waitForResponse(r=>r.url().endsWith("/api/intake/emails")&&r.request().method()==="POST");
  await page.getByLabel("Email files to upload").setInputFiles({name:line+".eml",mimeType:"message/rfc822",buffer:readFileSync(join(folder,line+".eml"))});
  const email=await uploaded;
  assert.equal(email.status(),201);
  const id=(await email.json()).id;
  await page.getByRole("link",{name:"Synthetic application for "+name,exact:true}).click();
  const form=page.getByRole("form",{name:"Resolve email"});
  await form.getByRole("combobox",{name:/^Broker/}).selectOption({label:"Invented Bay Brokerage"});
  await form.getByRole("textbox",{name:/^Insured/}).fill(name);
  await form.getByRole("button",{name:"Save decision"}).click();
  const opened=page.getByRole("link",{name:name+": review documents and extracted values"});
  const path=(await opened.getAttribute("href")).slice(1).replace(/\/review$/,"");
  await opened.click();
  const type=page.getByLabel("Read this document as");
  await type.selectOption("application");
  await page.getByText("application-cells",{exact:true}).first().waitFor();
  await button("Check source coverage").click();
  await page.getByRole("region",{name:"Source coverage"}).getByText(/Sheet 1 .*Read/i).waitFor();
  await expect.poll(async()=>(await api(path)).stage,{timeout:18000}).toBe("triaged");
  let file=await api(path);
  assert.deepEqual(file.lines,[line]);
  const doc=(await api(path+"/documents"))[0];
  assert.equal(doc.latest_run.value_count,8);
  assert.equal(doc.latest_run.status,"succeeded");
  assert.equal(doc.latest_run.provider,"application-cells");
  assert.equal(doc.page_count,1);
  await page.locator('a[href="/'+path+'"]').first().click();
  if(!file.assigned_underwriter) {
    const claimed=page.waitForResponse(r=>r.url().endsWith("/claim"));
    await button("Assign to me").click();
    const response=await claimed;
    assert.equal(response.status(),200);
    file=await response.json();
  }
  assert(file.assigned_underwriter);
  const move=file.allowed_actions.some(a=>a.name==="move_to_review"&&a.allowed);
  const reviewer={"X-Submission-Version":String(file.version)};
  if(!move) {
    const manager={...forwarded,"x-forwarded-access-token":"457",origin};
    const login=await page.request.post(base+"/api/auth/session",{headers:manager});
    assert.equal(login.status(),200);
    Object.assign(reviewer,manager,{"X-Workbench-Session":(await login.json()).access_token});
  }
  file=await api(path+"/triage/"+(move?"move-to-review":"send-on"),
    move?{note:null}:{reason:"Review the application."},200,reviewer);
  assert.equal(file.stage,"in_review");
  await page.reload();
  await signIn();
  const runPath=path+"/ai-check";
  let seen=null;
  const scope=await api(path+"/agent/review-scope");
  assert.equal(scope.agent,kind);
  const guard={"X-Submission-Version":String(file.version)};
  const start=(proof)=>api(runPath,{parts:[kind],seen,again:seen!==null},409,{...guard,...(proof?{"X-Workbench-Review":proof}:{})});
  for(const proof of [undefined, authorize(scope,-1), authorize({...scope,attest:[]}), authorize({...scope,input:"0".repeat(64)})]){
    const denied=await start(proof);
    assert.match(denied.detail,/approvals/);
  }
  assert.equal((await api(path+"/agent")).has_runs,false);
  ticket=authorize(scope);
  const nav=page.getByRole("navigation",{name:"Topics"});
  await nav.waitFor();
  const topic=nav.getByRole("button",{name:"AI check",exact:true});
  if(!await topic.isVisible()) await nav.getByRole("button",{name:/^More topics/}).click();
  await topic.click();
  const started=page.waitForResponse(r=>r.url().endsWith("/ai-check")&&r.request().method()==="POST");
  const pay=button("Run the AI check (paid)");
  await pay.waitFor();
  await page.waitForTimeout(700);
  await pay.click();
  assert.equal((await started).status(),202);
  await expect.poll(async()=>(await api(path+"/agent")).agents[0].runs[0].status,{timeout:28000}).toBe("finished");
  const pending=await api(path+"/agent");
  const run=pending.agents[0].runs[0];
  assert.equal(run.is_current,false);
  assert(run.needs_review);
  assert.equal(run.findings.length,1);
  assert.equal(run.findings[0].evidence,"verified");
  await page.getByText("The two sources give different employee counts.",{exact:true}).waitFor();
  const accept=button("Accept reviewed evidence");
  await expect(accept).toBeEnabled({timeout:10000});
  const before=answers.length;
  const accepted=page.waitForResponse(r=>r.url().endsWith("/review"));
  await accept.click();
  assert.equal((await accepted).status(),200);
  assert.deepEqual(answers.slice(before),[200]);
  await expect(accept).toHaveCount(0);
  const current=await api(path+"/agent");
  assert.equal(current.agents[0].runs.filter(r=>r.is_current).length,1);
  assert.equal(current.agents[0].runs[0].needs_review,false);
  assert.equal((await api(path)).stage,"in_review");
  seen=(await api(runPath)).id;
  guard["X-Submission-Version"]=String((await api(path)).version);
  assert.match((await start(ticket)).detail,/already used/);
  console.log(line,"fresh intake, assignment, clearance, triage, signed dispatch and first acceptance passed");
  return {origin:id,document:doc.id,submission:file.id,run:run.id};
}

async function signIn(){
  const login=page.waitForResponse(r=>r.url().endsWith("/api/auth/session"));
  await button("Continue").click();
  owner={"X-Workbench-Session":(await (await login).json()).access_token};
}

try {
  await page.goto(base);
  await signIn();
  const property=await exercise("property","Elm Harbour Glass","property");
  const auto=await exercise("commercial_auto","Lake Iris Transit","casualty");
  assert.deepEqual(failures,[]);
  writeFileSync(join(folder,"cases.json"),JSON.stringify({property,auto}));
} catch(e) {
  console.error((await page.locator("body").innerText()).slice(-1200));
  throw e;
} finally { await browser.close(); }
