/**
 * A portfolio cut in words, for the work queue's list of the filters a count brought with
 * it (`cut`, `app.portfolio.cuts`): "Holds general liability sales in TX".
 */

import { label } from "@/lib/format";

const MILESTONES: Record<string, string> = {
  received: "received", extracted: "extracted", cleared: "cleared", triaged: "triaged",
  in_review: "in review", completed: "completed", quoted: "quoted", closed: "closed",
}; // prettier-ignore

function part(value: string): string {
  return decodeURIComponent(value);
}

function measureWords(line: string, measure: string, unit: string): string {
  const name = label(part(measure)).toLowerCase();
  const of = unit ? `, class ${part(unit).split("|")[0]}` : "";
  return `${label(part(line)).toLowerCase()} ${name}${of}`;
}

function one(cut: string): string {
  const [family = "", ...args] = cut.split(":");
  switch (family) {
    case "outcomes":
      return `Has every outcome of: ${(args[0] ?? "").split("+").join(", ")}`;
    case "office":
      return "No office known";
    case "held":
      return `Holds nothing measuring ${label(args[0] ?? "").toLowerCase()}`;
    case "x": {
      const [line = "", measure = "", unit = "", dim = "", key = ""] = args;
      if (dim === "all") return `Holds ${measureWords(line, measure, unit)}`;
      const where = part(key) === "unknown" ? `with its ${label(part(dim)).toLowerCase()} unknown` : `${label(part(dim)).toLowerCase()}: ${part(key)}`;
      return `Holds ${measureWords(line, measure, unit)}, ${where}`;
    }
    case "band": {
      const [line = "", measure = "", unit = "", low = "", high = ""] = args;
      if (low === "unknown") return `Size of ${measureWords(line, measure, unit)} unknown`;
      return `${label(measureWords(line, measure, unit))} ${low ? `from ${part(low)}` : ""}${low && high ? " " : ""}${high ? `under ${part(high)}` : ""}`.trim();
    }
    case "premium": {
      const [of = "", line = "", , key = "", which = ""] = args;
      const on = line ? `${label(part(line)).toLowerCase()} ` : "";
      const lacking = which === "lacking" ? ", lacking the line's premium" : which === "given" ? ", with the line's premium" : "";
      return `${label(part(of))} ${on}outcome in ${part(key) === "unknown" ? "an unknown cut" : part(key)}${lacking}`;
    }
    case "perunit":
      return "Premium and measure both known";
    case "ops": {
      if (args[0] === "waited") return "Waited on the broker";
      const names = args.filter((a) => a !== "unknown").map((a) => MILESTONES[a] ?? a);
      const unknown = args.includes("unknown");
      if (names.length === 2) return `From ${names[0]} to ${names[1]}: ${unknown ? "time unknown" : "time known"}`;
      return `${label(names[0] ?? "")}: ${unknown ? "reached, time unknown" : "time known"}`;
    }
    default:
      return "From a portfolio figure";
  }
}

export function cutWords(cut: string): string {
  return cut.split(";").map(one).join("; ");
}
