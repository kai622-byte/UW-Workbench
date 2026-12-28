/** What a pull request holds each browser test to (web/e2e), against a made-up run. */
import { spawnSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import type { Suite, TestCase, TestResult } from "@playwright/test/reporter";
import { beforeEach, expect, test, vi } from "vitest";

import NoneLeftOut from "../e2e/none-left-out";
import OwnSubmission from "../e2e/own-submission";
import config from "../playwright.config";

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const SEEDED = "0a1b2c3d-0000-4000-8000-000000000001";
const line = (method: string, path: string) => `INFO:     127.0.0.1:1 - "${method} /api/submissions/${path} HTTP/1.1" 200 OK\n`;
const spec = (title: string, file = "a.spec.ts", expectedStatus = "passed", ...groups: string[]) =>
  ({ title, expectedStatus, location: { file: `/web/e2e/${file}`, line: 3, column: 1 }, titlePath: () => ["", "chromium", file, ...groups, title] }) as TestCase;
const ended = (status: string) => ({ status }) as TestResult;
const command = (folder: string, name: string, does: string) => writeFileSync(join(folder, name), `#!/bin/sh\n${does}\n`, { mode: 0o755 });

class Run extends OwnSubmission {
  written = line("GET", `${SEEDED}/overview`); // asked for before the run began
  rows = [SEEDED];
  listed: string[] = [];
  asks = [`INFO: "GET /api/submissions?tab=to_work HTTP/1.1" 200 OK\n`];
  protected override log() { return this.written; }
  protected override submissions() { return [...this.rows]; }
  protected override old() { return this.listed; }
  begin(...tests: TestCase[]) { this.onBegin(undefined, { allTests: () => tests } as Suite); return this; }
  end(made: TestCase, asks: string[], makes: string[] = [], status = "passed") {
    this.onTestBegin();
    this.rows.push(...makes);
    this.written += asks.join("");
    this.onTestEnd(made, ended(status));
  }
}

let said = "";
beforeEach(() => {
  said = "";
  vi.spyOn(console, "log").mockImplementation((words: string) => void (said += words));
});

test.each([
  ["opens one of the book", [line("POST", `${SEEDED}/opened`)], []],
  ["only reads one through the API", [line("GET", `${SEEDED}?view=1`)], []],
  ["makes one and takes another", [line("GET", id(2)), line("PUT", `${SEEDED}/lines`)], [id(2)]],
  ["writes its id in capitals", [line("GET", SEEDED.toUpperCase())], []],
])("a test that %s is refused by its name", async (title, asks, makes) => {
  const taker = spec(title);
  const run = new Run().begin(taker);
  run.end(taker, asks, makes);
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said).toContain(`a.spec.ts › ${title}\n    works on a submission that was there before it. Make one: fileInReview`);
});

test("a test that works on its own is left alone, and the next one may not take it over", async () => {
  const [maker, reader, next] = [spec("makes one"), spec("reads the lists"), spec("takes the first row", "b.spec.ts")];
  const run = new Run().begin(maker, reader, next);
  run.end(maker, [line("GET", id(2)), line("POST", `${id(2)}/assign`)], [id(2)]);
  run.end(reader, [`INFO: "GET /api/submissions?tab=to_work HTTP/1.1" 200 OK\n`]);
  expect(await run.onEnd()).toBeUndefined();
  run.end(next, [line("GET", id(2))]);
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said).toContain("b.spec.ts › takes the first row\n    works on");
  expect(said).not.toContain("makes one\n");
});

test("an answer that comes after a test has ended is not the next test's, and what that one takes still is", async () => {
  const [maker, next, taker] = [spec("makes one"), spec("signs in", "b.spec.ts"), spec("takes the same", "c.spec.ts")];
  const run = new Run().begin(maker, next, taker);
  run.end(maker, [line("GET", id(2))], [id(2)]);
  run.written += line("GET", `${id(2)}/brief`);
  run.end(next, [`INFO: "POST /api/auth/dev-login HTTP/1.1" 200 OK\n`]);
  expect(await run.onEnd()).toBeUndefined();
  run.written += line("GET", `${id(2)}/brief`);
  run.end(taker, [line("GET", `${id(2)}/brief`)]);
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said.match(/^ {2}\S.*$/gm)).toEqual(["  c.spec.ts › takes the same"]);
});

test("a listed case may stay, and leaves the list once it is put right or renamed", async () => {
  const [still, right, broken] = [spec("still takes one"), spec("was put right"), spec("failed before it took one")];
  const run = new Run().begin(still, right, broken);
  run.listed = ["still takes one", "was put right", "failed before it took one", "had this name"].map((title) => `a.spec.ts › ${title}`);
  run.listed.push("other-half.spec.ts › runs in the other half");
  run.end(still, [], [], "failed");
  run.end(still, [line("GET", SEEDED)]); // its second try
  run.end(right, [line("GET", id(2))], [id(2)]);
  run.end(broken, [], [], "failed");
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said.match(/^ {2}\S.*$/gm)).toEqual(["  a.spec.ts › was put right", "  a.spec.ts › had this name"]);
});

test("a listed case in one group does not cover the same title in another", async () => {
  const [desktop, phone] = ["desktop", "phone"].map((group) => spec("opens the first row", "a.spec.ts", "passed", group));
  const run = new Run().begin(desktop!, phone!);
  run.listed = ["a.spec.ts › desktop › opens the first row"];
  run.end(desktop!, [line("GET", SEEDED)]);
  expect(await run.onEnd()).toBeUndefined();
  run.end(phone!, [line("GET", SEEDED)]);
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said.match(/^ {2}\S.*$/gm)).toEqual(["  a.spec.ts › phone › opens the first row"]);
});

test.each([
  ["an empty log", (run: Run) => void (run.written = "")],
  ["a log in another form", (run: Run) => void (run.written = "GET /api/submissions/somewhere-else 200\n")],
  ["no submission in the database", (run: Run) => void (run.rows = [])],
  ["a log that gets nothing more", (run: Run) => void (run.asks = [])],
  ["a log that changed its form since the run before", (run: Run) => void (run.asks = [line("GET", SEEDED).replace('"', "")])],
])("%s is no proof", async (_, spoil) => {
  const run = new Run();
  spoil(run);
  run.begin(spec("opens one"));
  run.end(spec("opens one"), run.asks);
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said).toContain("saw nothing");
});

test.each(["log", "submissions"] as const)("a %s that cannot be read once fails the run", async (what) => {
  const run = new Run().begin(spec("first"), spec("second"));
  const cannot = vi.spyOn(run as unknown as Record<typeof what, () => unknown>, what).mockImplementationOnce(() => {
    throw new Error("gone");
  });
  expect(() => run.end(spec("first"), [line("GET", SEEDED)])).toThrow("gone");
  cannot.mockRestore();
  run.end(spec("second"), [line("GET", id(2))], [id(2)]);
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said).toContain("saw nothing");
});

test("a list of submissions that is empty once is no proof for the test after it", async () => {
  const run = new Run().begin(spec("first"), spec("second"));
  run.rows = [];
  run.end(spec("first"), [line("GET", id(2))]);
  run.rows = [SEEDED];
  run.end(spec("second"), [line("GET", SEEDED)]);
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said).toContain("saw nothing");
});

test("a test that leaves itself out fails the run; one whose turn never came does not", async () => {
  const run = new NoneLeftOut();
  run.onTestEnd(spec("came after a failure"), ended("skipped"));
  expect(await run.onEnd()).toBeUndefined();
  run.onTestEnd(spec("asks and leaves", "a.spec.ts", "skipped"), ended("skipped"));
  expect(await run.onEnd()).toEqual({ status: "failed" });
  expect(said).toContain("a.spec.ts:3 asks and leaves");
});

test("the list names tests of files that are there, each once", () => {
  const listed = readFileSync("e2e/old-cases.txt", "utf8").trimEnd().split("\n").filter(Boolean);
  expect(listed).toEqual([...new Set(listed)].sort());
  expect(listed.filter((test) => !/^\S+\.spec\.ts › \S/.test(test) || !existsSync(`e2e/${test.split(" › ")[0]}`))).toEqual([]);
});

/** The script as far as its first word to the database, which is all that comes back. */
function script(address: string, shell: Record<string, string> = {}) {
  const root = mkdtempSync(join(tmpdir(), "browser-tests-"));
  cpSync("../scripts/ci/browser-tests.sh", join(root, "scripts/ci/browser-tests.sh"));
  mkdirSync(join(root, "api"));
  command(root, "uv", "exit 0");
  command(root, "psql", 'echo "$@"; env | grep ^PG; exit 9');
  return spawnSync("bash", [join(root, "scripts/ci/browser-tests.sh")], {
    env: { PATH: `${root}:/usr/bin:/bin`, BROWSER_DATABASE_URL: address, ...shell },
    encoding: "utf8",
  });
}

test.each([
  ...["workbench_dev", "Workbench_browser", "work bench_browser", "a;b_browser", "103_browser", `${"w".repeat(56)}_browser`],
  ...["workbench_dev?application_name=uw/workbench_browser", "workbench_dev#/workbench_browser", "workbench_dev/workbench_browser"],
])("the script does not touch a database at %s", (name) => {
  expect(script(`postgresql://localhost:1/${name}`)).toMatchObject({ status: 2, stdout: "", stderr: expect.stringContaining("_browser") as string });
});

test("the script asks the server in its address for its database, whatever the shell says", () => {
  const name = `${"w".repeat(55)}_browser`;
  const { status, stdout } = script(`postgresql://a:b@localhost:1/${name}`, { PGHOSTADDR: "192.0.2.1", PGSERVICE: "other", PGOPTIONS: "-c a=b" });
  expect(status).toBe(9);
  expect(stdout).toBe(`-Xq postgresql://a:b@localhost:1/postgres -c drop database if exists ${name} with (force) -c create database ${name}\n`);
});

test("the script runs every project of the configuration", () => {
  const says = readFileSync("../scripts/ci/browser-tests.sh", "utf8");
  expect(config.projects!.filter(({ name }) => !says.includes(name!))).toEqual([]);
});

test("the whole way: a request, the API's log, what reads it, the exit code", { timeout: 60_000 }, () => {
  const root = mkdtempSync(join(tmpdir(), "browser-tests-"));
  symlinkSync(resolve("node_modules"), join(root, "node_modules"));
  command(root, "psql", `echo ${SEEDED}`);
  writeFileSync(join(root, "api.log"), "");
  // Tests this short are over while the check still asks the database after the one before. So this
  // reporter, behind the check, says which test it has seen begin, and each waits for its turn.
  writeFileSync(join(root, "begun.ts"), `
    import { writeFileSync } from "node:fs";
    export default class {
      onBegin() { writeFileSync("${root}/begun", ""); }
      onTestBegin(test) { writeFileSync("${root}/begun", test.title); }
    }
  `);
  writeFileSync(join(root, "a.spec.ts"), `
    import { appendFileSync, readFileSync } from "node:fs";
    import { createServer } from "node:http";
    import { test } from "@playwright/test";
    const api = createServer((asked, answer) => {
      appendFileSync(process.env.API_LOG, \`INFO:     127.0.0.1:1 - "\${asked.method} \${asked.url} HTTP/1.1" 200 OK\\n\`);
      answer.end("{}");
    });
    test.beforeAll(() => new Promise((ready) => api.listen(0, ready)));
    test.afterAll(() => api.close());
    for (const [title, id] of [["opens its own", "${id(2)}"], ["opens one of the book", "${SEEDED}"]])
      test(title, async ({ request }) => {
        while (readFileSync("${root}/begun", "utf8") !== title) await new Promise((soon) => setTimeout(soon, 5));
        await request.get(\`http://localhost:\${api.address().port}/api/submissions/\${id}\`);
      });
  `);
  const run = (...only: string[]) =>
    spawnSync("node_modules/.bin/playwright", ["test", "-c", root, `--reporter=list,${resolve("e2e/none-left-out.ts")},${resolve("e2e/own-submission.ts")},${join(root, "begun.ts")}`, ...only], {
      env: { ...process.env, PATH: `${root}:${process.env.PATH}`, API_LOG: join(root, "api.log"), BROWSER_DATABASE_URL: "postgresql://localhost:1/none" },
      encoding: "utf8",
    });
  const alone = run("-g", "opens its own");
  expect(alone.stdout).toContain("1 passed");
  expect(alone.status).toBe(0);
  const both = run();
  expect(both.stdout).toContain("2 passed");
  expect(both.stdout).toContain("A browser test makes its own submission:\n  a.spec.ts › opens one of the book\n    works on");
  expect(both.status).toBe(1);
});
