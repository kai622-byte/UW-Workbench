import type { Reporter, TestCase, TestResult } from "@playwright/test/reporter";

/**
 * The browser tests of a pull request run on a book made for them, so each has what it needs:
 * one that leaves itself out fails the run, and is named.
 */
export default class NoneLeftOut implements Reporter {
  private left: string[] = [];

  onTestEnd(test: TestCase, result: TestResult) {
    // A test whose turn never came is reported as skipped too: there the failure before it speaks.
    if (result.status === "skipped" && test.expectedStatus === "skipped")
      this.left.push(`${test.location.file}:${test.location.line} ${test.title}`);
  }

  async onEnd() {
    if (this.left.length === 0) return undefined;
    console.log(`These tests left themselves out:\n${this.left.join("\n")}\nGive each what it needs, or let it fail.`);
    return { status: "failed" as const };
  }
}
