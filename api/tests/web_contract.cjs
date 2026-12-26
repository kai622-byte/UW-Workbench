// Follows every call the web app makes to the route it reaches, and prints where the two name
// different things. It gets the schema the API publishes on stdin and the web app's first file
// as its argument. test_web_contract.py runs it and says what to do about each difference.
const fs = require("node:fs");
const path = require("node:path");
const repo = path.resolve(__dirname, "../..");
const folder = path.join(repo, "web");
const ts = require(require.resolve("typescript", { paths: [folder] }));

const schema = JSON.parse(fs.readFileSync(0, "utf8"));
const { config } = ts.readConfigFile(path.join(folder, "tsconfig.json"), ts.sys.readFile);
const { options } = ts.parseJsonConfigFileContent(config, ts.sys, folder);
const program = ts.createProgram([path.resolve(process.argv[2])], options);
const checker = program.getTypeChecker();
const client = program.getSourceFiles().find((f) => f.fileName.endsWith("/lib/api/client.ts"));
if (!client) throw new Error("lib/api/client.ts, which every call goes through, is not there. If it moved, change this script.");

const found = [];
/** Notes a difference: the place's name, where the web app writes it, the API's class, and why
 * the two cannot be compared there. */
function report(kind, { name, node, server, why }) {
  const file = node.getSourceFile();
  const { line } = file.getLineAndCharacterOfPosition(node.getStart(file));
  found.push({ kind, name, web: `${path.relative(repo, file.fileName)}:${line + 1}`, server, why });
}

// -- the two sides, read into the same words -------------------------------------------------
//
// A side says whether it may be `empty`, and the `kinds` of thing it may hold: a list "[]" or
// a map "{}" with what is `inside` it, or a shape "." with its `fields`. Plain values are not
// told apart, so they are left out.

/** What the API publishes. */
function published(s) {
  if (s.$ref) {
    const id = s.$ref.split("/").pop();
    const { empty, kinds } = published(schema.components.schemas[id]);
    return { empty, kinds: kinds.map((k) => ({ id, ...k })) };
  }
  const choices = (s.anyOf ?? s.oneOf ?? []).map(published);
  const kinds = choices.flatMap((c) => c.kinds);
  if (s.properties) {
    const fields = Object.entries(s.properties).map(([name, p]) => [name, { inside: () => published(p) }]);
    kinds.push({ form: ".", fields: new Map(fields) });
  } else if (s.type === "array") {
    kinds.push({ form: "[]", inside: () => published(s.items ?? {}) });
  } else if (s.additionalProperties instanceof Object) {
    kinds.push({ form: "{}", inside: () => published(s.additionalProperties) });
  }
  return { empty: s.type === "null" || choices.some((c) => c.empty), kinds };
}

/** What a type of the web app's says, as the compiler reads it. */
function written(type) {
  const { Intersection, Null, Object: Shape, Unknown } = ts.TypeFlags;
  const choices = type.isUnion() ? type.types : [type];
  const kinds = choices.filter((t) => t.flags & (Shape | Intersection)).map((t) => {
    const item = checker.getIndexTypeOfType(t, ts.IndexKind.Number);
    if (item) return { form: "[]", inside: () => written(item) };
    const value = checker.getIndexTypeOfType(t, ts.IndexKind.String);
    const own = checker.getPropertiesOfType(t);
    if (value && !own.length) return { form: "{}", inside: () => written(value) };
    const field = (p) => ({ node: p.valueDeclaration, inside: () => written(checker.getTypeOfSymbol(p)) });
    const fields = new Map(own.map((p) => [p.name, field(p)]));
    return { form: ".", id: t.id, symbol: t.aliasSymbol ?? t.symbol, fields };
  });
  return { empty: choices.some((t) => t.flags & (Unknown | Null)), kinds };
}

/** Whether a side names a field, here or inside its lists and maps. */
const names = (side) => side.kinds.some((k) => (k.fields ? k.fields.size > 0 : names(k.inside())));

/** Lays the two sides of a place beside each other. Only what the API sends may come empty. */
function compare(web, api, at, apiSends) {
  const [kind, another] = api.kinds;
  if (apiSends && api.empty && !web.empty) report("may be empty", { ...at, server: at.server ?? kind?.id });
  if (another || !web.kinds.length || web.kinds.some((k) => k.form !== kind?.form)) {
    const why = !names(web)
      ? "the web names no fields"
      : !names(api)
        ? "the API names no fields"
        : "both name fields, in different forms";
    if (names(web) || names(api)) report("not compared", { ...at, server: kind?.id ?? at.server, why });
  } else if (kind.fields) {
    compareFields(web.kinds, kind, at, apiSends);
  } else {
    const inside = { ...at, name: at.name + kind.form };
    for (const k of web.kinds) compare(k.inside(), kind.inside(), inside, apiSends);
  }
}

const open = new Set(); // the pairs being compared now, so that a shape that holds itself ends
/** Compares a shape, or the several a value may have, with one class of the API's. */
function compareFields(shapes, { id: server, fields }, at, apiSends) {
  const pair = [server, ...shapes.map((s) => s.id)].join();
  if (open.has(pair)) return;
  open.add(pair);
  // A shape the web app names goes by its name, and one written in place by where it is.
  const symbol = shapes.length === 1 ? shapes[0].symbol : undefined;
  const own = symbol?.declarations?.find((d) => !d.getSourceFile().isDeclarationFile);
  const name = own && !symbol.name.startsWith("__") ? symbol.name : at.name;
  const here = (field, node = at.node) => ({ name: `${name}.${field}`, node, server });
  for (const [field, { node, inside }] of shapes.flatMap((s) => [...s.fields])) {
    if (!fields.has(field)) report("web only", here(field, node));
    else if (inside) compare(inside(), fields.get(field).inside(), here(field, node), apiSends);
  }
  for (const field of fields.keys())
    if (!shapes.some((s) => s.fields.has(field))) report("server only", here(field, own));
  open.delete(pair);
}

// -- the calls -------------------------------------------------------------------------------

const routes = new Map();
for (const [url, methods] of Object.entries(schema.paths))
  for (const [method, route] of Object.entries(methods))
    routes.set(`${method.toUpperCase()} ${url.replace(/\{[^}]+\}/g, "{}")}`, route);

/** The functions of client.ts that make a call, each with the method it sends unless told. */
const METHOD = { request: "GET", download: "GET", post: "POST", postReading: "POST" };
const CLIENT = [...Object.keys(METHOD), "send"];
const BROWSER = ["fetch", "XMLHttpRequest"];

class Unreadable extends Error {}

function plainText(e) {
  if (!e || !ts.isStringLiteralLike(e)) throw new Unreadable();
  return e.text;
}

/** The address a call names, with its parameters as `{}`. A value that follows a word, not a
 * slash, starts the query and goes into `queries`. */
function address(e, queries) {
  if (ts.isCallExpression(e)) {
    const body = checker.getSymbolAtLocation(e.expression)?.valueDeclaration?.initializer?.body;
    if (body) return address(body, queries);
  }
  if (!ts.isTemplateExpression(e)) return plainText(e);
  let url = e.head.text;
  for (const { expression, literal } of e.templateSpans) {
    if (url === "") url = address(expression, queries);
    else if (url.endsWith("/")) url += "{}";
    else queries.push(expression);
    url += literal.text;
  }
  return url;
}

/** The names of the filters given to `queryString`. None when the query is written otherwise, or
 * holds a `...free` that names nothing. */
function filters(query) {
  if (!ts.isCallExpression(query) || query.expression.getText() !== "queryString") return [];
  const [given] = query.arguments;
  if (given.properties?.some((p) => p.expression && !names(written(checker.getTypeAtLocation(p.expression))))) return [];
  return written(checker.getTypeAtLocation(given)).kinds.flatMap((k) => [...(k.fields?.keys() ?? [])]);
}

/** The names a form is filled with, in the arrow function that sends it. */
function filled(call, form) {
  const fields = new Map();
  const fills = [`${form?.getText()}.append`, `${form?.getText()}.set`];
  (function visit(node) {
    if (ts.isCallExpression(node) && fills.includes(node.expression.getText()))
      fields.set(plainText(node.arguments[0]), { node });
    ts.forEachChild(node, visit);
  })(ts.findAncestor(call, ts.isArrowFunction) ?? call);
  if (!fields.size) throw new Unreadable();
  return { kinds: [{ form: ".", fields }] };
}

/** Compares all that one call sends and gets with the route it reaches. */
function read(call, helper) {
  const [to, given] = call.arguments;
  let method = METHOD[helper];
  let body = given;
  if (helper === "request") {
    body = undefined;
    if (given && !ts.isObjectLiteralExpression(given)) throw new Unreadable();
    for (const p of given?.properties ?? []) {
      if (!p.name?.text) throw new Unreadable(); // `...options` has no name
      if (p.name.text === "method") method = plainText(p.initializer);
      if (p.name.text === "body") body = p.initializer ?? p.name;
    }
  }
  // The browser puts these into capitals by itself, and sends any other method as it is written.
  if (/^(get|head|options|post|put|delete)$/i.test(method)) method = method.toUpperCase();

  const queries = [];
  const url = address(to, queries);
  if (url.includes("?")) throw new Unreadable(); // filters go through `queryString`
  const at = { name: `${method} ${url}`, node: call };
  const route = routes.get(`${method} /api${url}`);
  if (!route) return report("no such address", at);

  const taken = (route.parameters ?? []).filter((p) => p.in === "query").map((p) => p.name);
  for (const query of queries) {
    const sent = filters(query);
    if (!sent.length) report("not compared", { ...at, name: `${at.name}?`, why: "the web does not name every filter" });
    for (const name of sent) if (!taken.includes(name)) report("web only", { ...at, name: `${at.name}?${name}` });
  }

  const content = route.requestBody?.content ?? {};
  const form = content["multipart/form-data"]?.schema;
  if (body && helper === "request" && !form) {
    if (!ts.isCallExpression(body) || body.expression.getText() !== "JSON.stringify") throw new Unreadable();
    [body] = body.arguments;
  }
  const type = body ? checker.getTypeAtLocation(body) : checker.getVoidType();
  // A form goes out only through `request`, as it is: JSON keeps nothing of it.
  if (form ? helper !== "request" : type.symbol?.name === "FormData") throw new Unreadable();
  const sent = form ? filled(call, body) : written(type);
  const taking = published(form ?? content["application/json"]?.schema ?? {});
  compare(sent, taking, { ...at, name: `${at.name} body` }, false);

  // The type of a `download` is that of the file client.ts makes, and says nothing of the answer.
  const got = helper === "download" ? checker.getVoidType() : checker.getAwaitedType(checker.getTypeAtLocation(call));
  // An answer that is `void` is not looked at, so it may well be empty.
  const web = got.flags & ts.TypeFlags.Void ? { empty: true, kinds: [] } : written(got);
  for (const [code, { content }] of Object.entries(route.responses))
    if (code < "300") compare(web, published(content?.["application/json"]?.schema ?? {}), at, true);
}

/** The function a name stands for, when it is one that can reach the API. */
function reaches(name) {
  let symbol = checker.getSymbolAtLocation(name);
  if (ts.isShorthandPropertyAssignment(name.parent)) symbol = checker.getShorthandAssignmentValueSymbol(name.parent);
  if (symbol?.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
  const file = symbol?.valueDeclaration?.getSourceFile();
  const known = file === client ? CLIENT : file?.isDeclarationFile ? BROWSER : [];
  return known.find((one) => one === symbol?.name);
}

/** Reads the call that such a name makes, or reports that it cannot be read. */
function follow(name, helper) {
  const call = name.parent;
  if (ts.isImportOrExportSpecifier(call)) return;
  // The functions of client.ts hand on the address they are given.
  const within = name.getSourceFile() === client && ts.findAncestor(name, ts.isFunctionDeclaration);
  if (within && CLIENT.includes(within.name.text)) return;
  // `import outlines from "….json?url"` is a file of the web app's own.
  const from = checker.getSymbolAtLocation(call.arguments?.[0])?.declarations?.[0].parent.moduleSpecifier;
  if (helper === "fetch" && from?.text.endsWith("?url")) return;
  try {
    if (!(helper in METHOD) || call.expression !== name) throw new Unreadable();
    read(call, helper);
  } catch (error) {
    if (!(error instanceof Unreadable)) throw error;
    report("cannot be read", { name: call.getText().replace(/\s+/g, " ").slice(0, 90), node: name });
  }
}

for (const file of program.getSourceFiles())
  if (!file.isDeclarationFile)
    (function visit(node) {
      const helper = ts.isIdentifier(node) && reaches(node);
      if (helper) follow(node, helper);
      ts.forEachChild(node, visit);
    })(file);
process.stdout.write(JSON.stringify(found));
