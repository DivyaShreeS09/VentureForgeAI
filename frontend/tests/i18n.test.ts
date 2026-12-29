import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";

import { authTranslations } from "../src/context/authTranslations";
import { workspaceTranslations } from "../src/context/workspaceTranslations";

const files = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? files(join(dir, e.name)) : [join(dir, e.name)],
  );

/** Every string a t(…) call can receive, including either side of t(x ? "a" : "b"). */
function shown(file: string): string[] {
  const out: string[] = [];
  const leaves = (n: ts.Expression): void => {
    if (ts.isStringLiteralLike(n)) out.push(n.text);
    else if (ts.isParenthesizedExpression(n)) leaves(n.expression);
    else if (ts.isConditionalExpression(n)) { leaves(n.whenTrue); leaves(n.whenFalse); }
    else if (ts.isBinaryExpression(n) && n.operatorToken.kind !== ts.SyntaxKind.PlusToken) { leaves(n.left); leaves(n.right); }
  };
  const visit = (n: ts.Node): void => {
    if (ts.isCallExpression(n) && n.expression.getText() === "t" && n.arguments[0]) leaves(n.arguments[0]);
    ts.forEachChild(n, visit);
  };
  visit(ts.createSourceFile(file, readFileSync(file, "utf-8"), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX));
  return out.filter((text) => /\p{L}/u.test(text));
}

describe("interface translations", () => {
  it("covers every literal t() string in Hindi, Tamil and Telugu", () => {
    const base = readFileSync("src/context/translations.ts", "utf-8");
    const known = new Set<string>([
      ...workspaceTranslations.map(([english]) => english),
      ...Object.keys(authTranslations.hi),
      ...[...base.matchAll(/^\s*(?:"((?:[^"\\]|\\.)*)"|([A-Za-z_]\w*))\s*:/gm)].map(
        (m) => m[1] ?? m[2],
      ),
    ]);
    const missing = files("src")
      .filter((f) => f.endsWith(".tsx"))
      .flatMap(shown)
      .filter((key) => !known.has(key));
    expect([...new Set(missing)]).toEqual([]);
  });

  it("has a non-empty entry for each language and no duplicate keys", () => {
    for (const row of workspaceTranslations) expect(row.every((value) => value.trim())).toBe(true);
    const keys = workspaceTranslations.map(([english]) => english);
    expect(new Set(keys).size).toBe(keys.length);
  });
});
