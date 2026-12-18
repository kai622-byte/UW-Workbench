import { describe, expect, it } from "vitest";

import { csvCell } from "./DataTable";

describe("spreadsheet downloads", () => {
  it("treats formula prefixes and leading controls as text", () => {
    for (const text of ["=1+1", "  +4", "-2", "@one", "\t145", "＝2", "＠word"]) {
      expect(csvCell(text)).toBe("'" + text);
    }
    expect(csvCell('="a,b"')).toBe('"\'=""a,b"""');
    expect(csvCell("one,two")).toBe('"one,two"');
    expect(csvCell("01234")).toBe("01234");
  });
});
