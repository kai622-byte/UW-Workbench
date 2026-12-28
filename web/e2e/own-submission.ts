import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import type { Reporter, Suite, TestCase, TestResult } from "@playwright/test/reporter";

/**
 * A browser test works on a submission it made itself. One that was there before it is there on
 * some days and not on others, or another test has used it up. However a test came by it (the
 * first row, a name, a search, a helper), it asks the API for it by its id, so the API's own log
 * is read: what was in the database before the test began is not the test's. A list of
 * submissions names none in its address, so a test may open and count one.
 *
 * old-cases.txt names the tests that did so when this check came in. It only gets shorter.
 */
const BY_ID = /"[A-Z]+ \/api\/submissions\/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/gi;
const ASKED = /"[A-Z]+ \/api\//;
const byId = (log: string) => new Set([...log.matchAll(BY_ID)].map((asked) => asked[1]!.toLowerCase()));

export default class OwnSubmission implements Reporter {
  private began = 0;
  private read = 0;
  private there = new Set<string>();
  private here = new Set<string>();
  private took = new Set<string>();
  private tookNone = new Set<string>();
  // A log or a database that cannot be read once fails the run at its end, whatever Playwright
  // makes of a reporter that throws.
  private unread = true;
  private look(read: () => void) {
    const before = this.unread;
    this.unread = true;
    read();
    this.unread = before || this.there.size === 0;
  }

  protected log(): string {
    return readFileSync(process.env.API_LOG!, "utf8");
  }
  protected submissions(): string[] {
    return execFileSync("psql", ["-XAtc", "select id from submission", process.env.BROWSER_DATABASE_URL!], { encoding: "utf8" }).split("\n").filter(Boolean);
  }
  protected old(): string[] {
    return readFileSync(new URL("old-cases.txt", import.meta.url), "utf8").split("\n").filter(Boolean);
  }

  onBegin(_config: unknown, suite: Suite) {
    this.here = new Set(suite.allTests().map(named));
    this.there = new Set(this.submissions());
    this.began = this.log().length;
    this.unread = this.there.size === 0;
  }

  // What the API answered after the test before had ended belongs to neither.
  onTestBegin() {
    this.look(() => void (this.read = this.log().length));
  }

  onTestEnd(test: TestCase, result: TestResult) {
    this.look(() => {
      const asked = byId(this.log().slice(this.read));
      if ([...asked].some((id) => this.there.has(id))) this.took.add(named(test));
      else if (result.status === "passed") this.tookNone.add(named(test));
      this.there = new Set(this.submissions());
    });
  }

  async onEnd() {
    if (this.unread || !ASKED.test(this.log().slice(this.began)) || byId(this.log()).size === 0) {
      console.log("The API's log or the database could not be read, or shows nothing of these tests: this check saw nothing.");
      return { status: "failed" as const };
    }
    const old = new Set(this.old());
    const files = new Set([...this.here].map((test) => test.split(" › ")[0]));
    const said = [
      ...[...this.took].filter((test) => !old.has(test)).map((test) =>
        `${test}\n    works on a submission that was there before it. Make one: fileInReview in helpers.ts, or a delivery as in ingestion.spec.ts.`),
      ...[...old].filter((test) => (this.tookNone.has(test) && !this.took.has(test)) || (files.has(test.split(" › ")[0]!) && !this.here.has(test)))
        .map((test) => `${test}\n    no longer does, or has another name. Take its line out of old-cases.txt.`),
    ];
    if (said.length === 0) return undefined;
    console.log(`A browser test makes its own submission:\n  ${said.join("\n  ")}`);
    return { status: "failed" as const };
  }
}

/** "risk.spec.ts › the Findings topic …", with the groups around a test between the two: no line
 * number, so moving a test changes nothing. Before the file, `titlePath` names the project. */
function named(test: TestCase): string {
  return test.titlePath().slice(2).join(" › ");
}
