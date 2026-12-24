import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { authTranslations } from "../src/context/authTranslations";
import { workspaceTranslations } from "../src/context/workspaceTranslations";

const files = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? files(join(dir, e.name)) : [join(dir, e.name)],
  );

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
      .flatMap((f) => [...readFileSync(f, "utf-8").matchAll(/\bt\(\s*"((?:[^"\\]|\\.)*)"/g)])
      .map((m) => JSON.parse(`"${m[1]}"`) as string)
      .filter((key) => !known.has(key));
    expect([...new Set(missing)]).toEqual([]);
  });

  it("has a non-empty entry for each language and no duplicate keys", () => {
    for (const row of workspaceTranslations) expect(row.every((value) => value.trim())).toBe(true);
    const keys = workspaceTranslations.map(([english]) => english);
    expect(new Set(keys).size).toBe(keys.length);
  });
});
