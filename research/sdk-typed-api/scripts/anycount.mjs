// M4 any-count. Usage: node scripts/anycount.mjs <path to typescript package dir> <dist dir or .d.ts file> > out.json
// Counts SyntaxKind.AnyKeyword nodes in every *.d.ts (and *.d.cts, reported separately), and lists the
// GenLayerClient GenLayer-block members, StakingActions and VestingActions members whose signature contains `any`.
import {createRequire} from "node:module";
import fs from "node:fs";
import path from "node:path";
const [tsDir, target] = process.argv.slice(2);
const ts = createRequire(import.meta.url)(path.resolve(tsDir));
const files = [];
const walk = p => { const st = fs.statSync(p); if (st.isDirectory()) for (const e of fs.readdirSync(p).sort()) walk(path.join(p, e)); else if (/\.d\.c?ts$/.test(p)) files.push(p); };
walk(target);
const hasAny = n => { let f = false; const v = x => { if (f) return; if (x.kind === ts.SyntaxKind.AnyKeyword) { f = true; return; } ts.forEachChild(x, v); }; v(n); return f; };
const out = {typescript: ts.version, files: {}, total_dts: 0, total_dcts: 0, lines_dts: 0, members: []};
for (const file of files) {
  const text = fs.readFileSync(file, "utf8");
  const sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
  let n = 0; const lines = [];
  const visit = node => { if (node.kind === ts.SyntaxKind.AnyKeyword) { n++; lines.push(sf.getLineAndCharacterOfPosition(node.getStart()).line + 1); } ts.forEachChild(node, visit); };
  visit(sf);
  const rel = path.relative(target, file) || path.basename(file);
  out.files[rel] = {any: n, lines: text.split("\n").length, any_lines: lines};
  if (file.endsWith(".d.cts")) out.total_dcts += n; else { out.total_dts += n; out.lines_dts += text.split("\n").length; }
  if (file.endsWith(".d.cts")) continue;
  sf.forEachChild(st => {
    const name = st.name && st.name.text;
    if (ts.isTypeAliasDeclaration(st) && name === "GenLayerClient" && ts.isIntersectionTypeNode(st.type)) {
      for (const part of st.type.types) if (ts.isTypeLiteralNode(part)) for (const m of part.members) {
        const mname = m.name && m.name.getText(sf);
        if (mname === "advanced" && m.type && ts.isTypeLiteralNode(m.type)) { for (const mm of m.type.members) out.members.push({group: "GenLayerClient.advanced", name: mm.name.getText(sf), any: hasAny(mm), file: rel, line: sf.getLineAndCharacterOfPosition(mm.getStart()).line + 1}); continue; }
        out.members.push({group: "GenLayerClient", name: mname, any: hasAny(m), file: rel, line: sf.getLineAndCharacterOfPosition(m.getStart()).line + 1});
      }
    }
    if ((ts.isInterfaceDeclaration(st) || ts.isTypeAliasDeclaration(st)) && (name === "StakingActions" || name === "VestingActions")) {
      const members = ts.isInterfaceDeclaration(st) ? st.members : (ts.isTypeLiteralNode(st.type) ? st.type.members : []);
      for (const m of members) out.members.push({group: name, name: m.name && m.name.getText(sf), any: hasAny(m), file: rel, line: sf.getLineAndCharacterOfPosition(m.getStart()).line + 1});
    }
  });
}
console.log(JSON.stringify(out, null, 1));
