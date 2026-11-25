const fs = require("node:fs");
const ts = require(require.resolve("typescript", { paths: [process.cwd() + "/web"] }));

const comments = [];
for (const path of process.argv.slice(2)) {
  const source = fs.readFileSync(path, "utf8");
  const file = ts.createSourceFile(path, source, ts.ScriptTarget.Latest, true);
  const seen = new Set();
  function record(range) {
    if (seen.has(range.pos)) return;
    seen.add(range.pos);
    const line = file.getLineAndCharacterOfPosition(range.pos).line + 1;
    const end = range.kind === ts.SyntaxKind.MultiLineCommentTrivia ? range.end - 2 : range.end;
    comments.push([path, line, source.slice(range.pos + 2, end)]);
  }
  function visit(node) {
    (ts.getLeadingCommentRanges(source, node.pos) || []).forEach(record);
    (ts.getTrailingCommentRanges(source, node.end) || []).forEach(record);
    for (const child of node.getChildren(file)) {
      if (child.kind !== ts.SyntaxKind.JSDocComment) visit(child);
    }
  }
  visit(file);
}
process.stdout.write(JSON.stringify(comments));
