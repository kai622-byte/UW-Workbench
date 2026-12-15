import "@fontsource-variable/inter";
import "./index.css";

import { ArrowLeft, ArrowRight, Check, Cloud, Database, Files, KeyRound, Laptop, LockKeyhole, Settings2, UsersRound } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Notice, Working } from "@/components/ui/marks";

const steps = [
  ["Installation", Laptop], ["Records", Database], ["Source files", Files],
  ["Access", UsersRound], ["AI and jobs", Settings2], ["Review", Check],
] as const;
const titles = [
  "Unlock setup", "Where will Workbench run?", "Where will records live?",
  "Where will original files live?", "Who can sign in?", "What can leave your network?",
  "Check the destinations", "Configuration saved",
];
const id = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";
const name = "[a-z][a-z0-9_]{0,62}";
const rate = "[0-9]{1,6}([.][0-9]{1,6})?";
const fields = {
  host: ["PostgreSQL host", "records.example.com", "[a-z0-9.\\-]+"],
  database: ["Database", "workbench", name],
  migrator: ["Migration role", "wb_install", name],
  runtime: ["Runtime role", "wb_runtime", name],
  account: ["Azure storage account", "workbenchfiles", "[a-z0-9]{3,24}"],
  container: ["Private container", "originals", "[a-z0-9][a-z0-9\\-]{1,61}[a-z0-9]"],
  tenant: ["Entra tenant ID", "Directory UUID", id],
  admin: ["Administrator object ID", "User UUID", id],
  admin_email: ["Administrator email", "admin@company.example", ""],
  underwriter: ["Underwriter object ID", "User UUID", id],
  underwriter_email: ["Underwriter email", "reader@company.example", ""],
  endpoint: ["Azure OpenAI endpoint", "https://resource.openai.azure.com/openai/v1/", "https://[a-z0-9.\\-]+/openai/v1/?"],
  deployment: ["Deployment name", "deployment-name", "[a-zA-Z0-9][a-zA-Z0-9._\\-]{0,99}"],
  input_rate: ["Input USD per million tokens", "Positive decimal", rate],
  output_rate: ["Output USD per million tokens", "Positive decimal", rate],
  reference: ["Reviewed SHA-256", "64 lowercase hexadecimal characters", "[a-f0-9]{64}"],
};
type Field = keyof typeof fields;
const records: Field[] = ["host", "database", "migrator", "runtime"];
const people: Field[] = ["tenant", "admin", "admin_email", "underwriter", "underwriter_email"];
const files: Field[] = ["account", "container"];
const provider: Field[] = ["endpoint", "deployment", "input_rate", "output_rate"];

async function send(path: string, token: string, body: object) {
  const result = await fetch("/" + path, {
    method: "POST", headers: { "Content-Type": "application/json", "X-Setup": token },
    body: JSON.stringify(body), cache: "no-store", credentials: "omit", redirect: "error",
  });
  const data = await result.json();
  if (!result.ok) throw new Error(data.detail);
  return data;
}

export function Setup() {
  const [step, go] = useState(0);
  const [windows, setWindows] = useState(false);
  const [customer, setCustomer] = useState(false);
  const [ai, setAI] = useState(false);
  const [tick, setTick] = useState(false);
  const [reference, setReference] = useState(false);
  const [effort, setEffort] = useState("high");
  const [values, setValues] = useState<Partial<Record<Field, string>>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [organisation, setOrganisation] = useState("");
  const [summary, setSummary] = useState<Record<string, string>>({});
  const token = useRef("");
  const review = useRef("");
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => { heading.current?.focus(); }, [step]);

  function inputs(keys: Field[]) {
    return <div className="grid gap-4 sm:grid-cols-2">{keys.map(key => {
      const [label, example, pattern] = fields[key];
      return <label className={"type-label grid gap-1.5 " + (keys.length === 1 || ["tenant", "endpoint", "deployment"].includes(key) ? "sm:col-span-2" : "")} key={key}>
        {label}
        <Input type={key.endsWith("email") ? "email" : "text"} required pattern={pattern || undefined}
          title={example} placeholder={example} value={values[key] ?? ""} spellCheck={false}
          onChange={e => setValues({ ...values, [key]: e.target.value })} />
      </label>;
    })}</div>;
  }
  function pick(keys: Field[]) {
    return Object.fromEntries(keys.map(key => [key, values[key]?.trim()]));
  }
  function change(n: number) {
    setError("");
    review.current = "";
    go(n);
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      if (!step) {
        const input = e.currentTarget.elements.namedItem("code") as HTMLInputElement;
        const code = input.value.trim();
        input.value = "";
        const unlocked = await send("unlock", code, {});
        token.current = unlocked.token;
        setOrganisation(unlocked.organisation);
        setWindows(unlocked.windows);
      }
      if (step === 5) {
        const data = await send("review", token.current, {
          customer: customer ? pick([...records, ...people, ...files]) : null,
          ai: customer && ai ? { ...pick(provider), effort } : null,
          reference: reference ? values.reference : null, tick,
        });
        review.current = data.review;
        setSummary(data.summary);
      }
      if (step === 6) {
        await send("save", token.current, { review: review.current });
        token.current = review.current = "";
        setValues({});
      }
      go(step + 1);
    } catch (err) {
      setError(err instanceof Error && err.constructor === Error ? err.message :
        "Setup stopped responding. Check for profile.json before starting again.");
    } finally {
      setBusy(false);
    }
  }
  return <div className="min-h-dvh bg-background">
    <header className="flex min-h-[52px] items-center gap-3 bg-chrome px-6 text-sm font-medium text-chrome-foreground">
      Underwriting workbench
      <span className="border-l border-chrome-muted/50 pl-3 text-chrome-muted">Installation</span>
      <span className="ml-auto hidden items-center gap-2 text-chrome-muted sm:flex"><LockKeyhole size={15} /> Local setup</span>
    </header>
    <main className={"px-6 py-7 " + (step ? "grid gap-6 md:grid-cols-[190px_1fr]" : "mx-auto max-w-lg sm:pt-24")}>
      {step > 0 && <nav aria-label="Setup progress">
        <p className="type-label mb-3 px-2">{step === 7 ? "Setup complete" : "Step " + step + " of 6"}</p>
        <ol className="grid grid-cols-2 gap-1 sm:grid-cols-3 md:grid-cols-1">
          {steps.map(([title, Icon], i) => <li key={title}>
            <button type="button" aria-current={step === i + 1 ? "step" : undefined}
              disabled={busy || step <= i + 1 || step === 7} onClick={() => change(i + 1)}
              className={"flex min-h-10 w-full items-center gap-2 rounded-md px-2 text-left text-sm enabled:hover:bg-accent " +
                (step === i + 1 ? "bg-accent font-semibold" : step > i + 1 ? "text-link" : "text-muted-foreground")}>
              {step > i + 1 ? <Check size={16} /> : <Icon size={16} />} {title}
            </button>
          </li>)}
        </ol>
      </nav>}
      <div className={"min-w-0 " + (step && step < 6 ? "grid items-start gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(290px,2fr)]" : "")}>
        <form autoComplete="off" onChange={() => setError("")} onSubmit={submit} className="min-w-0 rounded-lg border bg-card p-5 sm:p-6">
          <div className="mb-5 flex items-center gap-3">{!step && <KeyRound size={20}/>}
            <h1 tabIndex={-1} ref={heading} className="type-page-title outline-none">{titles[step]}</h1>
          </div>
          <fieldset key={step} disabled={busy} className="type-body animate-enter min-w-0 space-y-5">
            {!step && <>
              <p>Choose Setup code in the Windows launcher or read <code>setup.code</code> in the private state folder. Enter the code once within 15 minutes.</p>
              <label className="type-label grid gap-2">Setup code<Input required name="code" type="password" autoComplete="off" /></label>
              <p className="type-meta">Keep this tab open. Reloading requires a new code.</p>
            </>}
            {step === 1 && <>
              {windows ? <p>Use invented data only. This Windows preview runs on this PC. Customer hosting and Entra sign-in require a separate deployment.</p> :
                <p>Choose a host for your team or practise on this computer with invented data.</p>}
              {(windows ? [false] : [false, true]).map(hosted => <label key={String(hosted)}
                className={"flex cursor-pointer items-start gap-3 rounded-lg border p-4 " + (hosted === customer ? "bg-accent" : "")}>
                <input type="radio" name="target" checked={hosted === customer} className="mt-1" onChange={() => { setCustomer(hosted); setAI(false); }} />
                <span className="grid gap-2">
                  <span className="type-section-header flex items-center gap-2">{hosted ? <Cloud size={18}/> : <Laptop size={18}/>}{hosted ? "Customer host" : "Local rehearsal"}</span>
                  {hosted ? "Use your PostgreSQL database, Azure Blob container and Entra gateway. IT must verify them before use." :
                    "Create a private database and a folder for originals. Only this computer can connect. AI stays off."}
                </span>
              </label>)}
            </>}
            {step === 2 && (customer ? <>
              <p>Use a dedicated, empty PostgreSQL database with PostGIS. Keep both passwords on the host. Use the full server name, without a port or scheme.</p>
              {inputs(records)}
              <p>Use lowercase names for roles and the database. Workbench checks the server certificate on port 5432.</p>
            </> : <>
              <p>Workbench will create a PostgreSQL cluster in <code>database</code> inside the private state folder. {windows ? "Only this PC can connect on 127.0.0.1. Workbench generates private database passwords." : "A private socket keeps it off your network."}</p>
              <p>Records include people, submission details, decisions and the activity log. Leave existing databases untouched.</p>
            </>)}
            {step === 3 && (customer ? <>
              <p>Use an empty container in Azure public cloud. Access uses the host’s system-assigned managed identity.</p>
              {inputs(files)}
              <p className="break-all">https://{values.account || "account"}.blob.core.windows.net/{values.container || "container"}</p>
            </> : <p>The <code>originals</code> folder holds uploaded emails, attachments and run records on this host. Back it up together with the database.</p>)}
            {step === 4 && (customer ? <>
              <p>Map two people from one Entra tenant. Use lowercase emails. A trusted gateway must verify their identities and connect through the private socket. Email identifies contacts only.</p>
              {inputs(people)}
            </> : <p>Use the separate one-use codes for the synthetic administrator and underwriter. The application issues fresh codes when you start it.</p>)}
            {step === 5 && <>
              {customer ? <label className="type-subheading flex gap-2"><input type="checkbox" checked={ai} onChange={e => setAI(e.target.checked)} />Use customer Foundry GPT for model tasks and both agents</label>
                : <p className="type-subheading">AI is off for local rehearsal</p>}
              {customer && ai && <>
                <Notice kind="waiting">Email, documents, values, instructions, approved skills and tool answers may go to this deployment. Confirm region, retention, cost and support with IT. No provider test will run.</Notice>
                {inputs(provider)}
                <label className="type-label flex items-center gap-3">Reasoning effort
                  <select value={effort} className="rounded-md border border-input bg-field p-2" onChange={e=>setEffort(e.target.value)}>
                    {["minimal","low","medium","high","xhigh"].map(x=><option key={x}>{x}</option>)}
                  </select>
                </label>
              </>}
              {windows ? <p>Scheduling, UW Intelligence and external services are unavailable in this preview.</p> : <>
                <label className="flex gap-2"><input type="checkbox" checked={tick} onChange={e=>setTick(e.target.checked)} />Allow the hourly job to prepare the daily brief when due</label>
                <label className="flex gap-2"><input type="checkbox" checked={reference} onChange={e=>setReference(e.target.checked)} />Check an offline UW Intelligence package</label>
                {reference && <>
                  <p>Place <code>reference.json</code> in the private state folder. The check verifies local bytes, scope and dates. No agent receives it.</p>
                  <p className="break-all">Organisation ID · {organisation}</p>
                  {inputs(["reference"])}
                </>}
              </>}
              <p>Public lookups, mailbox polling, suggestion email and web search stay off.{!windows && " Schedule the brief separately."}</p>
            </>}
            {step >= 6 && <>
              {step === 6 ? <Notice kind="waiting">{windows ? "Saving starts the local checks. Workbench will then initialise the database and open sign-in." : "Settings checked locally. Connections and identity still need verification. Saving writes profile.json only."}</Notice> :
                windows ? <p role="status">Setup is closed. Keep the launcher open while it prepares Workbench. Use a new sign-in code in the next tab.</p> :
                <p role="status">Setup is closed. Run <code>preflight</code> on the host before installing. Use <code>summary</code> to see these choices again.</p>}
              <dl>{Object.entries(summary).map(([key,value]) => <div key={key} className="grid gap-1 border-b border-subtle py-3 sm:grid-cols-[160px_1fr]">
                <dt className="type-label">{key}</dt><dd className="type-value wrap-anywhere">{value}</dd>
              </div>)}</dl>
              {ai && <p>Intake and background tasks can send case files to this deployment. Agent requests can include approved skills and tool answers. No alternate provider will be used.</p>}
              {step === 6 && <label className="flex gap-2"><input required type="checkbox" />I checked the destinations and access settings</label>}
            </>}
          </fieldset>
          {error && <Notice kind="failed" className="mt-4" role="alert">{error}</Notice>}
          {step < 7 && <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t pt-5">
            {step > 1 && <Button variant="outline" type="button" disabled={busy} onClick={() => change(step-1)}><ArrowLeft />Back</Button>}
            <Button type="submit" className="ml-auto" disabled={busy}>{busy ? <Working>Checking…</Working> :
              !step ? "Unlock" : step === 5 ? "Check settings" : step === 6 ? "Save configuration" : "Continue"}<ArrowRight /></Button>
          </div>}
        </form>
        {step > 0 && step < 6 && <aside className="type-body space-y-4 rounded-lg border bg-card p-5">
          <h2 className="type-section-header flex items-center gap-2"><LockKeyhole size={17}/>Before you install</h2>
          <p>{customer ? "This path needs a private host and a customer-managed sign-in gateway. Use synthetic data until IT clears the deployment." : windows ? "Keep the launcher open. Use only invented submissions and attachments." : "Rehearsal is for synthetic data only. It needs PostgreSQL with PostGIS on this host."}</p>
          <p>{customer ? "Keep passwords and keys out of this form. Provide them as protected files on the host after saving." : "No cloud account or model key is needed. No example book will be loaded."}</p>
          <p className="type-meta border-t pt-3">Review your choices before saving. Setup creates no cloud resources.</p>
        </aside>}
      </div>
    </main>
  </div>;
}
