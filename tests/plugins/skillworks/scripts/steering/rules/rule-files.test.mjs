import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";

import { readImports } from "../../../../../../plugins/skillworks/scripts/steering/rules/imports.mjs";
import { matches, rulesIn, steeringRules } from "../../../../../../plugins/skillworks/scripts/steering/rules/rule-files.mjs";

const RULES = "docs/skillworks/rules";

let root;

beforeEach(async () => {
  root = await mkdtemp(join(tmpdir(), "rule-files-"));
});

afterEach(async () => {
  await rm(root, { recursive: true, force: true });
});

async function write(name, text) {
  const path = join(root, name);
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, text);
}

async function sorted(head, claudeMd = "# Repo\n") {
  await write("CLAUDE.md", claudeMd);
  await write(`${RULES}/api.md`, `---\n${head}\n---\n\n# The API\n`);
  return steeringRules(root).map(({ kind, globs }) => ({ kind, globs }))[0];
}

const ALWAYS = { kind: "always", globs: [] };

test("each rule is sorted into always loaded, Path rule, or both", async () => {
  await write("CLAUDE.md", `# Repo\n\n@${RULES}/both.md\n@${RULES}/plain.md\n`);
  await write(`${RULES}/both.md`, "---\npaths: src/**\n---\n");
  await write(`${RULES}/path.md`, "---\npaths: docs/**\n---\n");
  await write(`${RULES}/plain.md`, "# Plain\n");

  assert.deepEqual(steeringRules(root), [
    { name: "both.md", kind: "both", globs: ["src/**"], imported: true },
    { name: "path.md", kind: "path", globs: ["docs/**"], imported: false },
    { name: "plain.md", kind: "always", globs: [], imported: true },
  ]);
});

test("a rule with no paths and no import is not imported", async () => {
  await write("CLAUDE.md", "# Repo\n");
  await write(`${RULES}/plain.md`, "# Plain\n");

  assert.deepEqual(steeringRules(root), [{ name: "plain.md", kind: "always", globs: [], imported: false }]);
});

test("a rule five imports away from CLAUDE.md is not imported, and one four away is", async () => {
  await write("CLAUDE.md", "@l1.md\n");
  for (const level of [1, 2]) await write(`l${level}.md`, `@l${level + 1}.md\n`);
  await write("l3.md", `@${RULES}/a-fourth.md\n`);
  await write(`${RULES}/a-fourth.md`, "@b-fifth.md\n");
  await write(`${RULES}/b-fifth.md`, "# Fifth\n");

  assert.deepEqual(steeringRules(root).map(({ name, imported }) => [name, imported]),
    [["a-fourth.md", true], ["b-fifth.md", false]]);
});

test("a rule in a folder beneath the Steering's rules folder is no rule of the Steering", async () => {
  await write(`${RULES}/deep/api.md`, "---\npaths: src/**\n---\n");

  assert.deepEqual(steeringRules(root), []);
});

test("a repo with no rules folder has no rules", () => {
  assert.deepEqual(steeringRules(root), []);
});

test("a rule in a folder beneath a .claude/rules folder is listed by its path", async () => {
  await write(".claude/rules/web/api.md", "---\npaths: src/**\n---\n");

  const imports = readImports(join(root, "CLAUDE.md"));

  assert.deepEqual(rulesIn(join(root, ".claude/rules"), { imports, deep: true }),
    [{ name: "web/api.md", kind: "path", globs: ["src/**"], imported: false }]);
});

test("a rule that a file CLAUDE.md imports brings in is imported too", async () => {
  await write("docs/team.md", "Read @skillworks/rules/api.md first.\n");

  assert.equal((await sorted("paths: src/**", "@docs/team.md\n")).kind, "both");
});

test("an import inside code imports nothing", async () => {
  const line = `@${RULES}/api.md`;

  assert.equal((await sorted("paths: src/**", `\`${line}\`\n\n\`\`\`\n${line}\n\`\`\`\n`)).kind, "path");
});

for (const [said, head, globs] of [
  ["a list", 'paths:\n  - "src/**/*.ts"\n  - tests/**', ["src/**/*.ts", "tests/**"]],
  ["a list with no indent", "paths:\n- src/**\n# The rest\n- '*.ts'  # any folder", ["src/**", "*.ts"]],
  ["a list in brackets", 'paths: ["src/**/*.{ts,tsx}", tests/**]', ["src/**/*.{ts,tsx}", "tests/**"]],
  ["a list in brackets over many lines", "paths: [\n  src/**,\n  '*.ts',\n]", ["src/**", "*.ts"]],
  ["a comma-separated string", "paths: src/**/*.{ts,tsx}, tests/**", ["src/**/*.{ts,tsx}", "tests/**"]],
  ["a comma-separated string in quotes", 'paths: "src/**, tests/**"', ["src/**", "tests/**"]],
  ["a string that starts with a star and has no quotes", "paths: **/*.cs", ["**/*.cs"]],
  ["a string that starts with a brace and has no quotes", "paths: {src,lib}/*.cs", ["{src,lib}/*.cs"]],
  ["a string folded over many lines", "paths: >\n  src/**,\n  tests/**", ["src/**", "tests/**"]],
  ["a string with a comment", "paths: src/*.cs # The C#", ["src/*.cs"]],
  ["a string beside other keys", "title: a: b\ntags:\n  - x\npaths: src/*.cs\nauthor: 'it''s'", ["src/*.cs"]],
  ["an escaped mark in quotes", 'paths: "\\\\#notes.md"', ["\\#notes.md"]],
]) {
  test(`paths as ${said} is read`, async () => {
    assert.deepEqual(await sorted(head), { kind: "path", globs });
  });
}

for (const [said, head] of [
  ["a quote that never closes", 'paths: "src/*.cs'],
  ["a bracket that never closes", 'paths: ["src/*.cs"'],
  ["a list item that starts with a star and has no quotes", "paths:\n  - **/*.cs"],
  ["braces with no quotes inside brackets", "paths: [src/*.{cs,ts}]"],
  ["a line that is no key", "nonsense\npaths: src/*.cs"],
  ["a broken quote in another key", 'paths: src/*.cs\ntitle: "x'],
  ["list items that do not line up", "paths:\n  - src/*.cs\n - root.ts"],
  ["a map", "paths:\n  a: src/*.cs"],
]) {
  test(`frontmatter with ${said} counts as no paths`, async () => {
    assert.deepEqual(await sorted(head), ALWAYS);
  });
}

for (const [said, head] of [
  ["nothing", "paths:"],
  ["an empty list", "paths: []"],
  ["a number", "paths: 5"],
  ["every file", 'paths: "**"'],
]) {
  test(`paths that names ${said} counts as no paths`, async () => {
    assert.deepEqual(await sorted(head), ALWAYS);
  });
}

test("frontmatter that never closes counts as no paths", async () => {
  await write(`${RULES}/api.md`, "---\npaths: src/**\n\n# The API\n");

  assert.equal(steeringRules(root)[0].kind, "always");
});

test("frontmatter with Windows line ends and a byte order mark is read", async () => {
  await write(`${RULES}/api.md`, "\ufeff---\r\npaths:\r\n  - src/**\r\n---\r\n");

  assert.deepEqual(steeringRules(root)[0].globs, ["src/**"]);
});

const FILES = ["root.cs", "root.ts", ".github/a.cs", "src/a.cs", "src/b.cs", "src/deep/b.cs", "lib/src/a.cs"];

for (const [globs, matched] of [
  [["**/*.cs"], ["root.cs", ".github/a.cs", "src/a.cs", "src/b.cs", "src/deep/b.cs", "lib/src/a.cs"]],
  [["*.ts"], ["root.ts"]],
  [["b.cs"], ["src/b.cs", "src/deep/b.cs"]],
  [["/root.cs"], ["root.cs"]],
  [["src/*.cs"], ["src/a.cs", "src/b.cs"]],
  [["src/**/*.cs"], ["src/a.cs", "src/b.cs", "src/deep/b.cs"]],
  [["src/*"], ["src/a.cs", "src/b.cs", "src/deep/b.cs"]],
  [["src/**"], ["src/a.cs", "src/b.cs", "src/deep/b.cs", "lib/src/a.cs"]],
  [["deep/"], ["src/deep/b.cs"]],
  [["SRC/?.CS"], ["src/a.cs", "src/b.cs"]],
  [["src/[ac].cs"], ["src/a.cs"]],
  [["src/{a,deep/{b,c}}.cs"], ["src/a.cs", "src/deep/b.cs"]],
  [["src/*.cs", "!src/a.cs"], ["src/b.cs"]],
  [["./src/*.cs"], []],
  [["src/a"], []],
]) {
  test(`the globs ${globs.join(" ")} match ${matched.join(" ") || "nothing"}`, () => {
    assert.deepEqual(FILES.filter((file) => matches(globs, file)), matched);
  });
}

test("a file outside the repo matches nothing", () => {
  assert.deepEqual(["../a.cs", "/a.cs", "C:/a.cs"].filter((file) => matches(["**/*.cs"], file)), []);
});
