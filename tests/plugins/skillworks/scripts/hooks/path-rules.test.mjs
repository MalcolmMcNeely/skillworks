import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { mkdir, readFile, realpath, rm, symlink } from "node:fs/promises";
import { basename, dirname, join } from "node:path";
import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import { attributes, collector, recordsIn, refusingEndpoint } from "../telemetry/collector.mjs";
import { git, repoAt, repoWithWorktree, startHook, write } from "./hook-runs.mjs";

const PLUGIN = join(import.meta.dirname, "..", "..", "..", "..", "..", "plugins", "skillworks");

const SCRIPT = join(PLUGIN, "scripts", "hooks", "path-rules.mjs");

const RULE_HOOKS = JSON.parse(readFileSync(join(PLUGIN, "hooks", "hooks.json"), "utf8")).hooks.PostToolUse
  .flatMap(({ matcher, hooks }) => hooks.map((hook) => ({ matcher, ...hook })))
  .filter(({ args }) => args[0] === "${CLAUDE_PLUGIN_ROOT}/scripts/hooks/path-rules.mjs");

const RULES = "docs/skillworks/rules";

const SESSION = "3f2a9c1e-5b7d-4e8f-a1c2-9d0e6b4f7a31";

const CLOCKS = "Read one clock and inject it.";

const ROUTES = "Give each route one handler.";

const ON_WINDOWS = { skip: process.platform === "win32" ? false : "only Windows has these paths" };

let temp;
let work;
let nested;
let sidecar;
let machine;
let store;

beforeEach(async () => {
  ({ temp, work, nested, sidecar, machine } = await repoWithWorktree("path-rules-"));
});

afterEach(async () => {
  await store?.close();
  store = undefined;
  await rm(temp, { recursive: true, force: true });
});

function pathRule(root, name, paths, text) {
  return write(root, `${RULES}/${name}`, `---\npaths: ${paths}\n---\n\n# A rule\n\n${text}\n`);
}

// A Session that runs these tests names its own project and its own store, and the hook would use those.
const NOT_THIS_SESSION = {
  CLAUDE_PROJECT_DIR: "",
  OTEL_EXPORTER_OTLP_ENDPOINT: "",
  OTEL_METRICS_INCLUDE_REPOSITORY: "",
  OTEL_RESOURCE_ATTRIBUTES: "",
};

function started({ marks, ...asked } = {}) {
  return startHook(SCRIPT, {
    cwd: temp, marks: { ...NOT_THIS_SESSION, CLAUDE_PLUGIN_DATA: machine, ...marks }, ...asked,
  });
}

function payloadOf(tool, input, { cwd = work, session = SESSION, agent } = {}) {
  return JSON.stringify({
    session_id: session,
    tool_use_id: randomUUID(),
    cwd,
    hook_event_name: "PostToolUse",
    tool_name: tool,
    tool_input: input,
    ...(agent === undefined ? {} : { agent_id: agent, agent_type: "general-purpose" }),
  });
}

function inputOf(file, { tool = "Read", ...asked } = {}) {
  return payloadOf(tool, { file_path: file }, asked);
}

function runHook(input, { marks, ...asked } = {}) {
  const { child, ended } = started({ given: ["1"], marks, ...asked });
  child.stdin.end(input);
  return ended;
}

// Claude Code runs every matching hook at the same time.
function run(input, marks) {
  return Promise.all(RULE_HOOKS.map(({ args }) => runHook(input, { marks, given: args.slice(1) })));
}

function contextOf(ran) {
  assert.deepEqual([ran.status, ran.err], [0, ""]);
  if (ran.out === "") return "";
  const answer = JSON.parse(ran.out).hookSpecificOutput;
  assert.equal(answer.hookEventName, "PostToolUse");
  return answer.additionalContext;
}

function contextsIn(rans) {
  return rans.map(contextOf).filter(Boolean);
}

function contextIn(rans) {
  return contextsIn(rans).join("\n\n");
}

async function contextFor(file, { marks, ...asked } = {}) {
  return contextIn(await run(inputOf(file, asked), marks));
}

async function contextAfter(tool, command, { marks, ...asked } = {}) {
  return contextIn(await run(payloadOf(tool, { command }, asked), marks));
}

// Claude Code runs hooks with the same command and arguments once, so each has a number of its own.
test("the Plugin runs this script four times, for four texts, after each file tool and each shell", () => {
  const matcher = "Read|Edit|Write|Bash|PowerShell";

  assert.deepEqual(RULE_HOOKS.map((hook) => [hook.command, hook.matcher, hook.args.slice(1)]),
    ["1", "2", "3", "4"].map((number) => ["node", matcher, [number]]));
});

for (const tool of ["Read", "Edit", "Write"]) {
  test(`a ${tool} of a file a Path rule names brings the rule's text`, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

    assert.ok((await contextFor(await write(work, "src/a.cs"), { tool })).includes(CLOCKS));
  });
}

for (const command of [
  "cat src/a.cs",
  "cat -n src/a.cs",
  "cat -- src/a.cs",
  "cat src/a.cs\n",
  "head src/a.cs",
  "head -n 20 src/a.cs",
  "head -n20 src/a.cs",
  "head -20 src/a.cs",
  "head -qn 20 src/a.cs",
  "head --lines 20 src/a.cs",
  "head --lines=20 src/a.cs",
  "head src/a.cs -c 100",
  "tail src/a.cs",
  "tail -n +20 src/a.cs",
]) {
  test(`${JSON.stringify(command)} in Bash brings the rule`, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
    await write(work, "src/a.cs");

    assert.ok((await contextAfter("Bash", command)).includes(CLOCKS));
  });
}

for (const command of ["cat 'my code/a b.cs'", 'cat "my code/a b.cs"', "cat my\\ code/a\\ b.cs", "cat 'my code'/\"a b\".cs"]) {
  test(`${command} in Bash brings the rule of a path with spaces`, async () => {
    await pathRule(work, "clocks.md", "my code/*.cs", CLOCKS);
    await write(work, "my code/a b.cs");

    assert.ok((await contextAfter("Bash", command)).includes(CLOCKS));
  });
}

for (const command of [
  "Get-Content src/a.cs",
  "get-content src/a.cs",
  "Get-Content src/a.cs -TotalCount 20",
  "Get-Content -TotalCount 20 src/a.cs",
  "Get-Content -Tail:20 src/a.cs",
  "Get-Content -Raw src/a.cs",
  "Get-Content -Path src/a.cs -Encoding utf8",
  "Get-Content -LiteralPath 'src/a.cs'",
  "Get-Content -Path:'src/a.cs'",
  "cat src/a.cs",
  process.platform === "win32" ? "cat src/a.cs -TotalCount 20" : "cat -n src/a.cs",
  "head -n 20 src/a.cs",
  "tail -n 20 src/a.cs",
]) {
  test(`${command} in PowerShell brings the rule`, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
    await write(work, "src/a.cs");

    assert.ok((await contextAfter("PowerShell", command)).includes(CLOCKS));
  });
}

for (const [command, name] of [
  ["Get-Content 'my code/a b.cs'", "my code/a b.cs"],
  ['Get-Content "my code/a b.cs"', "my code/a b.cs"],
  ["Get-Content my` code/a` b.cs", "my code/a b.cs"],
  ["Get-Content 'my code/it''s.cs'", "my code/it's.cs"],
  ["Get-Content -LiteralPath 'my code/[id].cs'", "my code/[id].cs"],
]) {
  test(`${command} in PowerShell brings the rule of the path it spells`, async () => {
    await pathRule(work, "clocks.md", "my code/*.cs", CLOCKS);
    await write(work, name);

    assert.ok((await contextAfter("PowerShell", command)).includes(CLOCKS));
  });
}

test("a Get-Content of a Windows path brings the rule", ON_WINDOWS, async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const file = await write(work, "src/a.cs");

  assert.ok((await contextAfter("PowerShell", `Get-Content ${file}`)).includes(CLOCKS));
});

test("a Get-Content of a Windows path in the home folder brings the rule", ON_WINDOWS, async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await write(work, "src/a.cs");

  const marks = { HOME: work, USERPROFILE: work };
  assert.ok((await contextAfter("PowerShell", "Get-Content ~\\src\\a.cs", { marks })).includes(CLOCKS));
});

test("a shell read finds a relative path from the folder the command ran in", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await write(work, "src/a.cs");

  assert.ok((await contextAfter("Bash", "cat a.cs", { cwd: join(work, "src") })).includes(CLOCKS));
});

test("a shell read finds a path in the home folder", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await write(work, "src/a.cs");

  const marks = { HOME: work, USERPROFILE: work };
  assert.ok((await contextAfter("Bash", "cat ~/src/a.cs", { marks })).includes(CLOCKS));
});

for (const [tool, command] of [
  ["Bash", "sed -i s/a/b/ src/a.cs"],
  ["Bash", "cat src/a.cs src/b.cs"],
  ["Bash", "cat src/*.cs"],
  ["Bash", "cat src/{a,b}.cs"],
  ["Bash", "cat src/a.cs > src/b.cs"],
  ["Bash", "cat src/a.cs | wc -l"],
  ["Bash", "cat src/a.cs && rm src/a.cs"],
  ["Bash", "cat src/a.cs\nrm src/a.cs"],
  ["Bash", "cat src/$(ls)"],
  ["Bash", "grep x src/a.cs"],
  ["Bash", "head -n 20"],
  ["Bash", "cat src/'a.cs"],
  ["Bash", ""],
  ["Bash", undefined],
  ["PowerShell", "Set-Content src/a.cs x"],
  ["PowerShell", "Get-Content src/a.cs, src/b.cs"],
  ["PowerShell", "Get-Content src/*.cs"],
  ["PowerShell", "Get-Content 'src/*.cs'"],
  ["PowerShell", "Get-Content src/a.cs -Exclude a.cs"],
  ["PowerShell", "head src/a.cs src/b.cs"],
  ["PowerShell", "Get-Content src/a.cs | Set-Content src/b.cs"],
  ["PowerShell", "Get-Content src/a.cs; Remove-Item src/a.cs"],
  ["PowerShell", "Get-Content (Get-Item src/a.cs)"],
  ["PowerShell", "Get-Content src/$file"],
  ["PowerShell", "Get-Content -Path"],
  ["PowerShell", "Get-Content src/'a.cs"],
  ["PowerShell", `Get-Content src/a.cs${'"'.repeat(100)}(`],
]) {
  test(`${JSON.stringify(command)} in ${tool} brings nothing`, async () => {
    await pathRule(work, "clocks.md", "src/*", CLOCKS);
    await write(work, "src/a.cs");
    await write(work, "src/b.cs");

    assert.equal(await contextAfter(tool, command), "");
  });
}

test("a shell read does not bring a rule that a Read brought", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await contextFor(await write(work, "src/a.cs"));

  assert.equal(await contextAfter("Bash", "cat src/a.cs"), "");
});

test("a Read does not bring a rule that a shell read brought", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const file = await write(work, "src/a.cs");
  await contextAfter("Bash", "cat src/a.cs");

  assert.equal(await contextFor(file), "");
});

test("a file that two Path rules name brings both, and not a rule that does not name it", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await pathRule(work, "routes.md", "**/*.cs", ROUTES);
  await pathRule(work, "docs.md", "docs/**", "Write short pages.");

  const context = await contextFor(await write(work, "src/a.cs"));

  assert.deepEqual([CLOCKS, ROUTES, "Write short pages."].map((text) => context.includes(text)), [true, true, false]);
});

test("a file no Path rule names brings nothing", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.equal(await contextFor(await write(work, "docs/a.md")), "");
});

test("a rule with both paths and an import is not sent", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await write(work, "CLAUDE.md", `# Repo\n\n@${RULES}/clocks.md\n`);

  assert.equal(await contextFor(await write(work, "src/a.cs")), "");
});

test("a repo with no Path rules gets nothing", async () => {
  await write(work, `${RULES}/plain.md`, "# Plain\n");

  assert.equal(await contextFor(await write(work, "src/a.cs")), "");
});

test("a second file that matches does not bring the rule again", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await contextFor(await write(work, "src/a.cs"));

  assert.equal(await contextFor(await write(work, "src/b.cs"), { tool: "Edit" }), "");
});

test("a rule sent before does not hold back another that the next file brings", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await pathRule(work, "routes.md", "src/b.cs", ROUTES);
  await contextFor(await write(work, "src/a.cs"));

  const context = await contextFor(await write(work, "src/b.cs"));

  assert.deepEqual([CLOCKS, ROUTES].map((text) => context.includes(text)), [false, true]);
});

async function committedIn(repo, ...names) {
  for (const name of names) await write(repo, name, "x\n");
  git(repo, "add", "--all");
  git(repo, "commit", "--quiet", "-m", "Add");
}

async function changedSinceCommitIn(repo, ...names) {
  await committedIn(repo, ...names);
  for (const name of names) await write(repo, name, "y\n");
}

async function committed(...names) {
  await committedIn(work, ...names);
}

async function changedSinceCommit(...names) {
  await changedSinceCommitIn(work, ...names);
}

async function contextAfterShown(command, stdout, { marks, tool = "Bash", ...asked } = {}) {
  return contextIn(await run(JSON.stringify(shellReadOf(tool, command, stdout, asked)), marks));
}

test("a git diff that changes a file a Path rule names brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");

  assert.ok((await contextAfterShown("git diff", git(work, "diff"))).includes(CLOCKS));
});

test("a git diff --cached that changes a file a Path rule names brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");
  git(work, "add", "--all");

  assert.ok((await contextAfterShown("git diff --cached", git(work, "diff", "--cached"))).includes(CLOCKS));
});

test("a git show of a commit that changes a file a Path rule names brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await committed("src/a.cs");

  assert.ok((await contextAfterShown("git show HEAD", git(work, "show", "HEAD"))).includes(CLOCKS));
});

test("a git log -p that changes a file a Path rule names brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await committed("src/a.cs");

  assert.ok((await contextAfterShown("git log -p -1", git(work, "log", "-p", "-1"))).includes(CLOCKS));
});

test("a git diff brings the rule of each file it changes", async () => {
  await pathRule(work, "clocks.md", "src/a.cs", CLOCKS);
  await pathRule(work, "routes.md", "lib/b.ts", ROUTES);
  await changedSinceCommit("src/a.cs", "lib/b.ts");

  const context = await contextAfterShown("git diff", git(work, "diff"));

  assert.deepEqual([CLOCKS, ROUTES].map((text) => context.includes(text)), [true, true]);
});

test("a git diff piped into head brings the rule of a header that reached the Session, and not of one it cut off", async () => {
  await pathRule(work, "clocks.md", "lib/b.ts", CLOCKS);
  await pathRule(work, "routes.md", "src/a.cs", ROUTES);
  await changedSinceCommit("lib/b.ts", "src/a.cs");
  const lines = git(work, "diff").split("\n");
  const secondHeader = lines.findIndex((line, at) => at > 0 && line.startsWith("diff --git "));

  const context = await contextAfterShown(`git diff | head -n ${secondHeader}`, lines.slice(0, secondHeader).join("\n"));

  assert.deepEqual([CLOCKS, ROUTES].map((text) => context.includes(text)), [true, false]);
});

test("a git diff piped into grep brings the rule of each header grep let through", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");
  const headers = git(work, "diff").split("\n").filter((line) => line.startsWith("diff --git ")).join("\n");

  assert.ok((await contextAfterShown("git diff | grep '^diff --git'", headers)).includes(CLOCKS));
});

test("a rename on a --name-status list brings the rule of its new path", async () => {
  await pathRule(work, "clocks.md", "lib/*.ts", CLOCKS);
  await renamed("src/a.cs", "lib/a.ts");

  const shown = git(work, "diff", "--cached", "-M", "--name-status");

  assert.ok((await contextAfterShown("git diff --cached -M --name-status", shown)).includes(CLOCKS));
});

test("a rename on a --name-status list does not bring a rule that only its old path matches", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await renamed("src/a.cs", "lib/a.ts");

  const shown = git(work, "diff", "--cached", "-M", "--name-status");

  assert.equal(await contextAfterShown("git diff --cached -M --name-status", shown), "");
});

test("a file a --name-status list deletes brings no rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await committed("src/a.cs");
  git(work, "rm", "--quiet", "src/a.cs");

  const shown = git(work, "diff", "--cached", "--name-status");

  assert.equal(await contextAfterShown("git diff --cached --name-status", shown), "");
});

test("a --name-only list piped through another command brings no rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");

  assert.equal(await contextAfterShown("git diff --name-only | sort", git(work, "diff", "--name-only")), "");
});

test("a git diff --stat brings no rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");

  assert.equal(await contextAfterShown("git diff --stat", git(work, "diff", "--stat")), "");
});

test("a bare git diff --name-only brings the rule of each file it lists", async () => {
  await pathRule(work, "clocks.md", "src/a.cs", CLOCKS);
  await pathRule(work, "routes.md", "lib/b.ts", ROUTES);
  await changedSinceCommit("src/a.cs", "lib/b.ts");

  const context = await contextAfterShown("git diff --name-only", git(work, "diff", "--name-only"));

  assert.deepEqual([CLOCKS, ROUTES].map((text) => context.includes(text)), [true, true]);
});

test("a bare git diff --name-status brings the rule of each file it lists", async () => {
  await pathRule(work, "clocks.md", "src/a.cs", CLOCKS);
  await pathRule(work, "routes.md", "lib/b.ts", ROUTES);
  await changedSinceCommit("src/a.cs", "lib/b.ts");

  const context = await contextAfterShown("git diff --name-status", git(work, "diff", "--name-status"));

  assert.deepEqual([CLOCKS, ROUTES].map((text) => context.includes(text)), [true, true]);
});

test("a git diff run from a folder below the repo root matches its paths from the root", async () => {
  await pathRule(work, "clocks.md", "/src/deep/*.cs", CLOCKS);
  await changedSinceCommit("src/deep/a.cs");
  const below = join(work, "src");

  assert.ok((await contextAfterShown("git diff", git(below, "diff"), { cwd: below })).includes(CLOCKS));
});

test("a git show in a worktree matches its paths from the worktree's root", async () => {
  await pathRule(nested, "clocks.md", "src/*.cs", CLOCKS);
  await write(nested, "src/a.cs");
  git(nested, "add", "--all");
  git(nested, "commit", "--quiet", "-m", "Add");

  assert.ok((await contextAfterShown("git show HEAD", git(nested, "show", "HEAD"), { cwd: nested })).includes(CLOCKS));
});

// The Session's folder is outside any repo, so only the folder git moved to can give the root.
function movedOut() {
  return { cwd: temp, marks: { CLAUDE_PROJECT_DIR: work } };
}

test("a cd into a folder of the same repo before a git diff brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");

  assert.ok((await contextAfterShown("cd work/src && git diff", git(join(work, "src"), "diff"), movedOut())).includes(CLOCKS));
});

test("a git -C on a folder of the same repo brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");

  assert.ok((await contextAfterShown("git -C work -C src diff", git(join(work, "src"), "diff"), movedOut())).includes(CLOCKS));
});

async function changedInAnotherRepo() {
  const other = join(temp, "other");
  repoAt(other);
  await changedSinceCommitIn(other, "src/a.cs");
  return git(other, "diff");
}

test("a cd into another repo before a git diff brings no rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.equal(await contextAfterShown("cd ../other && git diff", await changedInAnotherRepo()), "");
});

test("a git -C on another repo brings no rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.equal(await contextAfterShown("git -C ../other diff", await changedInAnotherRepo()), "");
});

test("a git -C on a worktree of the same repo brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await committedIn(nested, "src/a.cs");

  const shown = git(nested, "show", "HEAD");

  assert.ok((await contextAfterShown("git -C work/.spec-loop/nested/job show HEAD", shown, movedOut())).includes(CLOCKS));
});

test("a git -C on a worktree does not match its paths by the folders above the worktree", async () => {
  await pathRule(work, "clocks.md", ".spec-loop/**", CLOCKS);
  await committedIn(nested, "src/a.cs");

  const shown = git(nested, "show", "HEAD");

  assert.equal(await contextAfterShown("git -C work/.spec-loop/nested/job show HEAD", shown, movedOut()), "");
});

for (const command of ["cd - && git diff", "cd && git diff", "git -C", "git --work-tree=src diff", "cd src && cd .. && git diff"]) {
  test(`a diff shown after ${JSON.stringify(command)} brings no rule`, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
    await changedSinceCommit("src/a.cs");

    assert.equal(await contextAfterShown(command, git(work, "diff")), "");
  });
}

const IN_POWERSHELL = { tool: "PowerShell" };

test("a git diff in PowerShell brings the rule of a file it changes", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");

  assert.ok((await contextAfterShown("git diff", git(work, "diff"), IN_POWERSHELL)).includes(CLOCKS));
});

test("a git diff piped into another command in PowerShell brings the rule of a header that reached the Session, and not of one it cut off", async () => {
  await pathRule(work, "clocks.md", "lib/b.ts", CLOCKS);
  await pathRule(work, "routes.md", "src/a.cs", ROUTES);
  await changedSinceCommit("lib/b.ts", "src/a.cs");
  const lines = git(work, "diff").split("\n");
  const secondHeader = lines.findIndex((line, at) => at > 0 && line.startsWith("diff --git "));
  const shown = lines.slice(0, secondHeader).join("\n");

  const context = await contextAfterShown(`git diff | Select-Object -First ${secondHeader}`, shown, IN_POWERSHELL);

  assert.deepEqual([CLOCKS, ROUTES].map((text) => context.includes(text)), [true, false]);
});

test("a bare git diff --name-only in PowerShell brings the rule of each file it lists", async () => {
  await pathRule(work, "clocks.md", "src/a.cs", CLOCKS);
  await pathRule(work, "routes.md", "lib/b.ts", ROUTES);
  await changedSinceCommit("src/a.cs", "lib/b.ts");

  const context = await contextAfterShown("git diff --name-only", git(work, "diff", "--name-only"), IN_POWERSHELL);

  assert.deepEqual([CLOCKS, ROUTES].map((text) => context.includes(text)), [true, true]);
});

test("a cd into a folder of the same repo before a git diff in PowerShell brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");
  const shown = git(join(work, "src"), "diff");

  assert.ok((await contextAfterShown("cd 'work/src' && git diff", shown, { ...movedOut(), ...IN_POWERSHELL })).includes(CLOCKS));
});

test("a git -C on a folder of the same repo in PowerShell brings the rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");
  const shown = git(join(work, "src"), "diff");

  assert.ok((await contextAfterShown("git -C work -C src diff", shown, { ...movedOut(), ...IN_POWERSHELL })).includes(CLOCKS));
});

test("a git -C on another repo in PowerShell brings no rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.equal(await contextAfterShown("git -C ../other diff", await changedInAnotherRepo(), IN_POWERSHELL), "");
});

test("a file the diff deletes brings no rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await committed("src/a.cs");
  git(work, "rm", "--quiet", "src/a.cs");

  assert.equal(await contextAfterShown("git diff --cached", git(work, "diff", "--cached")), "");
});

async function renamed(from, to) {
  await committed(from);
  await mkdir(dirname(join(work, to)), { recursive: true });
  git(work, "mv", from, to);
  return git(work, "diff", "--cached", "-M");
}

test("a renamed file brings the rule of its new path", async () => {
  await pathRule(work, "clocks.md", "lib/*.ts", CLOCKS);

  assert.ok((await contextAfterShown("git diff --cached", await renamed("src/a.cs", "lib/a.ts"))).includes(CLOCKS));
});

test("a renamed file does not bring a rule that only its old path matches", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.equal(await contextAfterShown("git diff --cached", await renamed("src/a.cs", "lib/a.ts")), "");
});

test("a file renamed into a folder whose name ends in a space and b brings the rule of its new path", async () => {
  await pathRule(work, "clocks.md", "lib/**/*.ts", CLOCKS);

  assert.ok((await contextAfterShown("git diff --cached", await renamed("src/a.cs", "lib/a b/c.ts"))).includes(CLOCKS));
});

test("a path git quotes in a diff header brings its rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/café.cs");

  const shown = git(work, "-c", "core.quotePath=true", "diff");

  assert.ok((await contextAfterShown("git diff", shown)).includes(CLOCKS));
});

test("a path with spaces in a diff header brings its rule", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a b c.cs");

  assert.ok((await contextAfterShown("git diff", git(work, "diff"))).includes(CLOCKS));
});

test("a git diff does not bring a rule that a Read brought", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");
  await contextFor(join(work, "src", "a.cs"));

  assert.equal(await contextAfterShown("git diff", git(work, "diff")), "");
});

test("a rule that many files in one diff match comes once", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs", "src/b.cs", "src/c.cs");

  assert.equal((await contextAfterShown("git diff", git(work, "diff"))).split(CLOCKS).length - 1, 1);
});

test("a rule an earlier diff brought does not come again from a second diff", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");
  await contextAfterShown("git diff", git(work, "diff"));
  await changedSinceCommit("src/b.cs");

  assert.equal(await contextAfterShown("git diff", git(work, "diff")), "");
});

test("a subagent gets a rule from a diff once, even when its Session already had it", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await changedSinceCommit("src/a.cs");
  const shown = git(work, "diff");
  await contextAfterShown("git diff", shown);

  const contexts = [await contextAfterShown("git diff", shown, { agent: "a1b2" }),
    await contextAfterShown("git diff", shown, { agent: "a1b2" })];

  assert.deepEqual(contexts.map((context) => context.includes(CLOCKS)), [true, false]);
});

for (const command of ["echo done", "git diff && rm src/a.cs", "git diff; git status", "git diff > out.diff"]) {
  test(`a diff shown by ${JSON.stringify(command)} brings no rule`, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
    await changedSinceCommit("src/a.cs");

    assert.equal(await contextAfterShown(command, git(work, "diff")), "");
  });
}

const END = "This is the end of the rule.";

// The last line is there to show a cut: a rule that anything cuts loses it.
function ruleOfSize(root, name, size, paths = "src/*.cs") {
  const opening = `---\npaths: ${paths}\n---\n\n# ${name}\n\n`;
  const ending = `\n${name}: ${END}\n`;
  return write(root, `${RULES}/${name}`, opening + "x".repeat(size - opening.length - ending.length) + ending);
}

function isWhole(context, name) {
  return context.includes(`# ${name}\n`) && context.includes(`${name}: ${END}`);
}

// Only a path that Claude can open helps it, so each named path is followed and read.
async function namedIn(context) {
  const named = context.split("\n").map((line) => /^- (\S.*\.md)$/.exec(line)?.[1]).filter(Boolean);
  return Promise.all(named.map(async (path) => /^# (.+)$/m.exec(await readFile(path, "utf8"))[1]));
}

const READ_NOW = /Read each of these files now/;

async function wordsAroundARule() {
  await ruleOfSize(work, "clocks.md", 1000);
  return (await contextFor(await write(work, "src/a.cs"), { session: "another Session" })).length - 1000;
}

test("a rule that makes a text of 10,000 characters is sent whole", async () => {
  await ruleOfSize(work, "clocks.md", 10_000 - await wordsAroundARule());

  const context = await contextFor(await write(work, "src/a.cs"));

  assert.deepEqual([context.length, isWhole(context, "clocks.md")], [10_000, true]);
});

test("a rule that makes a text of 10,001 characters is named for Claude to read now, and no piece of it is sent", async () => {
  await ruleOfSize(work, "clocks.md", 10_001 - await wordsAroundARule());

  const context = await contextFor(await write(work, "src/a.cs"));

  assert.match(context, READ_NOW);
  assert.deepEqual([await namedIn(context), context.includes("xxx")], [["clocks.md"], false]);
});

for (const [said, sizes, named] of [
  ["two rules that fit together are both sent", { "a.md": 4900, "b.md": 4900 }, []],
  ["rules too big for one text are all sent whole", { "a.md": 1669, "b.md": 2820, "c.md": 5714 }, []],
  ["rules that fill all four texts are all sent whole", { "a.md": 9000, "b.md": 9000, "c.md": 9000, "d.md": 9000 }, []],
  ["of rules that need more than four texts, the longest is named",
    { "a.md": 9000, "b.md": 9000, "c.md": 9300, "d.md": 9000, "e.md": 9000 }, ["c.md"]],
  ["a rule too big on its own does not hold back one that fits", { "a.md": 12_000, "b.md": 9000 }, ["a.md"]],
  ["rules that are each too big are all named", { "a.md": 12_000, "b.md": 11_000 }, ["a.md", "b.md"]],
]) {
  test(said, async () => {
    for (const [name, size] of Object.entries(sizes)) await ruleOfSize(work, name, size);

    const contexts = contextsIn(await run(inputOf(await write(work, "src/a.cs"))));

    const context = contexts.join("\n\n");
    assert.ok(contexts.every(({ length }) => length <= 10_000));
    assert.deepEqual([Object.keys(sizes).filter((name) => isWhole(context, name)), await namedIn(context)],
      [Object.keys(sizes).filter((name) => !named.includes(name)), named]);
  });
}

test("a rule is called too big only when it does not fit on its own", async () => {
  await ruleOfSize(work, "big.md", 12_000, "lib/*.ts");
  for (const name of ["a.md", "b.md", "c.md", "d.md", "e.md"]) await ruleOfSize(work, name, 9000);

  const alone = await contextFor(await write(work, "lib/b.ts"));
  const together = await contextFor(await write(work, "src/a.cs"));

  assert.deepEqual([alone, together].map((context) => [READ_NOW.test(context), context.includes("too big to send")]),
    [[true, true], [true, false]]);
});

test("a rule the Session already has is not sent again beside the others", async () => {
  await ruleOfSize(work, "a.md", 6000, '["src/*.cs", "lib/*.ts"]');
  await ruleOfSize(work, "b.md", 6000);
  await ruleOfSize(work, "c.md", 3000);
  await contextFor(await write(work, "lib/b.ts"));

  const context = await contextFor(await write(work, "src/a.cs"));

  assert.deepEqual(["a.md", "b.md", "c.md"].map((name) => context.split(`# ${name}\n`).length - 1), [0, 1, 1]);
});

test("the rules a Session already has take no room from a new one", async () => {
  for (const name of ["a.md", "b.md", "c.md", "d.md"]) await ruleOfSize(work, name, 9000, '["src/*.cs", "lib/*.ts"]');
  await ruleOfSize(work, "e.md", 9300);
  await contextFor(await write(work, "lib/b.ts"));

  const context = await contextFor(await write(work, "src/a.cs"));

  assert.deepEqual([isWhole(context, "e.md"), await namedIn(context)], [true, []]);
});

test("a rule too big that a big diff brings is named for Claude to read, and no piece of it is sent", async () => {
  await ruleOfSize(work, "a.md", 12_000, "src/*.cs");
  await ruleOfSize(work, "b.md", 6000, "lib/*.ts");
  await ruleOfSize(work, "c.md", 6000, "docs/*.md");
  await changedSinceCommit("docs/a.md", "lib/b.ts", "src/a.cs", "src/b.cs");

  const context = await contextAfterShown("git diff", git(work, "diff"));

  const named = await namedIn(context);
  const given = ["a.md", "b.md", "c.md"].map((name) => {
    if (isWhole(context, name)) return "whole";
    const anyPiece = context.includes(`# ${name}`) || context.includes(`${name}: ${END}`);
    return named.includes(name) && !anyPiece ? "named" : "piece";
  });
  assert.deepEqual(given, ["named", "whole", "whole"]);
});

test("a rule the hook named is not named again, and not sent, on the next match", async () => {
  await ruleOfSize(work, "a.md", 12_000);
  await contextFor(await write(work, "src/a.cs"));

  assert.equal(await contextFor(await write(work, "src/b.cs")), "");
});

test("a rule the hook named in a Session is named again in its subagent", async () => {
  await ruleOfSize(work, "a.md", 12_000);
  const file = await write(work, "src/a.cs");
  await contextFor(file);

  assert.deepEqual(await namedIn(await contextFor(file, { agent: "a1b2" })), ["a.md"]);
});

test("more names than fit leave a text Claude Code does not cut, which says how many are missing and where", async () => {
  const names = Array.from({ length: 120 }, (_, at) => `${"long-name-".repeat(10)}${at}.md`);
  for (const name of names) await ruleOfSize(work, name, 10_500);

  const context = await contextFor(await write(work, "src/a.cs"));

  const missing = Number(/^- And (\d+) more in \S.*\/docs\/skillworks\/rules\b/m.exec(context)?.[1]);
  assert.ok(context.length <= 10_000);
  assert.equal((await namedIn(context)).length + missing, 120);
});

const RULE_TEXT = `---\npaths: "**/*"\n---\n\n# A rule\n\n${CLOCKS}\n`;

const NUMBERED = RULE_TEXT.trimEnd().split("\n").map((line, at) => `     ${at + 1}\t${line}`).join("\n");

const FIRST_LINES = RULE_TEXT.split("\n").slice(0, 5).join("\n");

function readOf(path, content, asked) {
  const answer = { type: "text", file: { filePath: path, content } };
  return { ...JSON.parse(inputOf(path, asked)), tool_response: answer };
}

function shellReadOf(tool, command, stdout, asked) {
  return { ...JSON.parse(payloadOf(tool, { command }, asked)), tool_response: { stdout, stderr: "", interrupted: false } };
}

for (const [said, readIn, isGiven] of [
  ["a full Read", (path) => readOf(path, RULE_TEXT), true],
  ["a full Read of a rule with Windows line ends", (path) => readOf(path, RULE_TEXT.replaceAll("\n", "\r\n")), true],
  ["a full cat in Bash", (path) => shellReadOf("Bash", `cat '${path}'`, RULE_TEXT.trimEnd()), true],
  ["a full cat with line numbers", (path) => shellReadOf("Bash", `cat -n '${path}'`, NUMBERED), true],
  ["a full Get-Content", (path) => shellReadOf("PowerShell", `Get-Content '${path}'`, RULE_TEXT.replaceAll("\n", "\r\n")), true],
  ["a steering-file in Bash", () => shellReadOf("Bash", `steering-file ${RULES}/clocks.md`, RULE_TEXT), true],
  ["a steering-file in PowerShell", () => shellReadOf("PowerShell", `steering-file ${RULES}/clocks.md`, RULE_TEXT), true],
  ["a steering-file that was cut", () => shellReadOf("Bash", `steering-file ${RULES}/clocks.md`, FIRST_LINES), false],
  ["a Read of a part", (path) => readOf(path, FIRST_LINES), false],
  ["a head of a part", (path) => shellReadOf("Bash", `head -n 5 '${path}'`, FIRST_LINES), false],
  ["a head that cuts the last line", (path) => shellReadOf("Bash", `head -c 60 '${path}'`, RULE_TEXT.slice(0, -5)), false],
  ["a Read that answers with no text", (path) => ({ ...JSON.parse(inputOf(path)), tool_response: { type: "file_unchanged" } }), false],
]) {
  test(`${said} of a Path rule's own file ${isGiven ? "counts" : "does not count"} as given`, async () => {
    await sidecarSteering();
    const rule = await write(sidecar, `${RULES}/clocks.md`, RULE_TEXT);

    const atTheRead = contextIn(await run(JSON.stringify(readIn(rule))));

    const atAMatch = await contextFor(await write(work, "src/a.cs"));
    assert.deepEqual([atTheRead, atAMatch.includes(CLOCKS)], ["", !isGiven]);
  });
}

test("a full Read of a rule that names its own file does not bring the rule a second time", async () => {
  const rule = await write(work, `${RULES}/clocks.md`, RULE_TEXT);

  assert.equal(contextIn(await run(JSON.stringify(readOf(rule, RULE_TEXT)))), "");
});

test("a rule a subagent read in full still comes to its Session", async () => {
  const rule = await write(work, `${RULES}/clocks.md`, RULE_TEXT);
  await run(JSON.stringify(readOf(rule, RULE_TEXT, { agent: "a1b2" })));

  assert.ok((await contextFor(await write(work, "src/a.cs"))).includes(CLOCKS));
});

for (const [said, first, next] of [
  ["a subagent gets a rule its parent already has", {}, { agent: "a1b2" }],
  ["a parent gets a rule its subagent already has", { agent: "a1b2" }, {}],
  ["a subagent gets a rule another subagent already has", { agent: "a1b2" }, { agent: "c3d4" }],
  ["a Session gets a rule another Session already has", {}, { session: "77c0de00-5b7d-4e8f-a1c2-9d0e6b4f7a31" }],
]) {
  test(said, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
    const file = await write(work, "src/a.cs");
    await contextFor(file, first);

    assert.ok((await contextFor(file, next)).includes(CLOCKS));
  });
}

test("a subagent gets a rule once", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const file = await write(work, "src/a.cs");
  await contextFor(file, { agent: "a1b2" });

  assert.equal(await contextFor(file, { agent: "a1b2" }), "");
});

// Each hook says that it is up and then waits for its input, so every one of them runs when the input comes.
const SAYS_IT_IS_UP = ["--import", "data:text/javascript,process.send('up')"];

test("tool calls at the same time bring the rule once", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const file = await write(work, "src/a.cs");
  const hooks = Array.from({ length: 3 }, () => RULE_HOOKS).flat().map(({ args }) =>
    started({ args: SAYS_IT_IS_UP, given: args.slice(1), stdio: ["pipe", "pipe", "pipe", "ipc"] }));
  await Promise.all(hooks.map(({ child }) => new Promise((up) => child.once("message", up))));

  for (const { child } of hooks) child.stdin.end(inputOf(file));
  const contexts = contextsIn(await Promise.all(hooks.map(({ ended }) => ended)));

  assert.equal(contexts.filter((context) => context.includes(CLOCKS)).length, 1);
});

async function sidecarSteering() {
  await write(sidecar, "docs/skillworks/loop.json", JSON.stringify({ tracker: "files", "target-branch": "pr" }));
  await pathRule(sidecar, "clocks.md", "src/*.cs", CLOCKS);
}

// Only the hook's own reading of the disk can answer where no git can start.
const NO_PROGRAMS = { PATH: "" };

for (const [place, where] of [["the main checkout", () => work], ["a worktree", () => nested]]) {
  test(`a Path rule in the Sidecar is sent in ${place}, and the hook starts no git`, async () => {
    await sidecarSteering();

    assert.ok((await contextFor(await write(where(), "src/a.cs"), { cwd: where(), marks: NO_PROGRAMS })).includes(CLOCKS));
  });

  test(`a git diff in ${place} brings a Path rule in the Sidecar, and the hook starts no git`, async () => {
    await sidecarSteering();
    await changedSinceCommitIn(where(), "src/a.cs");

    const shown = git(where(), "diff");

    assert.ok((await contextAfterShown("git diff", shown, { cwd: where(), marks: NO_PROGRAMS })).includes(CLOCKS));
  });
}

test("a Session in a worktree gets the rules of that worktree's Steering", async () => {
  await pathRule(nested, "clocks.md", "src/*.cs", CLOCKS);

  assert.ok((await contextFor(await write(nested, "src/a.cs"), { cwd: nested })).includes(CLOCKS));
});

test("a Session in a folder below the root gets the rules of its repo", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const file = await write(work, "src/a.cs");

  assert.ok((await contextFor(file, { cwd: dirname(file) })).includes(CLOCKS));
});

test("a Session whose command moved to another folder still gets the rules of the project it started in", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.ok((await contextFor(await write(work, "src/a.cs"), { cwd: temp, marks: { CLAUDE_PROJECT_DIR: work } }))
    .includes(CLOCKS));
});

test("a file in a worktree matches from the worktree's root in a Session in the main checkout", async () => {
  await pathRule(work, "clocks.md", "/src/*.cs", CLOCKS);

  assert.ok((await contextFor(await write(nested, "src/a.cs"))).includes(CLOCKS));
});

test("a file in a worktree does not match by the folders above the worktree", async () => {
  await pathRule(work, "clocks.md", ".spec-loop/**", CLOCKS);

  assert.equal(await contextFor(await write(nested, "src/a.cs")), "");
});

for (const [said, place] of [
  ["beside the repo", async () => temp],
  ["in another repo", async () => {
    repoAt(join(temp, "other"));
    return join(temp, "other");
  }],
  ["in another repo inside this one", async () => {
    repoAt(join(work, "vendor"));
    return join(work, "vendor");
  }],
]) {
  test(`a file ${said} brings nothing`, async () => {
    await pathRule(work, "clocks.md", "**/*.cs", CLOCKS);

    assert.equal(await contextFor(await write(await place(), "src/a.cs")), "");
  });
}

test("a Session outside any repo gets nothing", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.equal(await contextFor(await write(work, "src/a.cs"), { cwd: temp }), "");
});

// On Windows only a junction needs no right of its own, and elsewhere node makes a plain link of it.
function link(path, target) {
  return symlink(target, path, "junction");
}

test("a file reached through a linked folder, a junction on Windows, matches by its real path", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await write(work, "src/a.cs");
  await link(join(work, "short"), join(work, "src"));

  assert.ok((await contextFor(join(work, "short", "a.cs"))).includes(CLOCKS));
});

test("a file matches in a Session that started through a link to the repo", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const file = await write(work, "src/a.cs");
  await link(join(temp, "linked"), work);

  assert.ok((await contextFor(file, { cwd: join(temp, "linked") })).includes(CLOCKS));
});

test("a file reached through a link that leaves the repo brings nothing", async () => {
  await pathRule(work, "clocks.md", "**/*.cs", CLOCKS);
  await write(temp, "outside/a.cs");
  await link(join(work, "src"), join(temp, "outside"));

  assert.equal(await contextFor(join(work, "src", "a.cs")), "");
});

test("a path with spaces matches", async () => {
  const spaced = join(temp, "my shop");
  repoAt(spaced);
  await pathRule(spaced, "clocks.md", "my code/*.cs", CLOCKS);

  assert.ok((await contextFor(await write(spaced, "my code/a b.cs"), { cwd: spaced })).includes(CLOCKS));
});

test("a new file in a new folder matches through the nearest folder that exists", async () => {
  await pathRule(work, "clocks.md", "src/new/deep/*.cs", CLOCKS);
  await write(work, "src/a.cs");
  await link(join(work, "short"), join(work, "src"));

  assert.ok((await contextFor(join(work, "short", "new", "deep", "b.cs"), { tool: "Write" })).includes(CLOCKS));
});

for (const [said, respelled] of [
  ["a drive letter in another letter case", (path) =>
    (/^[A-Z]/.test(path) ? path[0].toLowerCase() : path[0].toUpperCase()) + path.slice(1)],
  ["a folder in another letter case", (path) => path.replace(/work/, "WORK")],
  ["a Git Bash path", (path) => `/${path[0].toLowerCase()}${path.slice(2).replaceAll("\\", "/")}`],
]) {
  test(`${said} matches`, ON_WINDOWS, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

    assert.ok((await contextFor(respelled(await write(work, "src/a.cs")))).includes(CLOCKS));
  });
}

// A record that never comes would hold the whole test run, so only a failing test ever reaches this.
const FAILS_AFTER = { timeout: 60_000 };

async function openStore(asked) {
  store = await collector(asked);
  // The limit is long, so a busy machine cannot run it out.
  return { OTEL_EXPORTER_OTLP_ENDPOINT: store.endpoint, SKILLWORKS_WATCH_LIMIT_MS: "600000" };
}

// The records leave in a process of their own, so a test waits for the store to get them.
async function recordsOf(input, marks) {
  contextIn(await run(input, { ...await openStore(), ...marks }));
  await store.arrival;
  return store.received.flatMap(recordsIn);
}

test("a rule that is sent leaves a record in the shape of a Load", FAILS_AFTER, async () => {
  const rule = await realpath(await pathRule(work, "clocks.md", '["src/*.cs", "lib/*.cs"]', CLOCKS));
  const file = await realpath(await write(work, "src/a.cs"));
  const asked = { prompt_id: "b8e1d4a7", transcript_path: "/home/dev/3f2a9c1e.jsonl" };

  const [record] = await recordsOf(JSON.stringify({ ...JSON.parse(inputOf(file)), ...asked }));

  assert.equal(record.body.stringValue, "claude_code.instructions_loaded");
  assert.deepEqual(attributes(record), {
    "event.name": "instructions_loaded",
    "session.id": SESSION,
    "prompt.id": "b8e1d4a7",
    session_id: SESSION,
    transcript_path: "/home/dev/3f2a9c1e.jsonl",
    cwd: work,
    prompt_id: "b8e1d4a7",
    hook_event_name: "InstructionsLoaded",
    file_path: rule,
    memory_type: "Project",
    load_reason: "path_glob_match",
    globs: ["src/*.cs", "lib/*.cs"],
    trigger_file_path: file,
    given: "sent",
  });
});

test("each rule a match brings leaves one record, which says whether its text was sent or only named", FAILS_AFTER, async () => {
  for (const [name, size] of Object.entries({ "a.md": 4000, "b.md": 12_000, "c.md": 4000 })) await ruleOfSize(work, name, size);
  await ruleOfSize(work, "d.md", 1000, "lib/*.cs");

  const records = await recordsOf(inputOf(await write(work, "src/a.cs")));

  const given = records.map(attributes).map((got) => [basename(got.file_path), got.given]);
  assert.deepEqual(given.sort(), [["a.md", "sent"], ["b.md", "named"], ["c.md", "sent"]]);
});

test("each record of a rule a diff brought names the first file in the diff that matched that rule", FAILS_AFTER, async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  await pathRule(work, "routes.md", "lib/*.ts", ROUTES);
  await changedSinceCommit("lib/b.ts", "src/a.cs", "src/b.cs");
  const shown = shellReadOf("Bash", "git diff", git(work, "diff"));

  const records = await recordsOf(JSON.stringify(shown));

  const triggers = records.map(attributes).map((got) => [basename(got.file_path), got.trigger_file_path]);
  assert.deepEqual(triggers.sort(), [
    ["clocks.md", await realpath(join(work, "src", "a.cs"))],
    ["routes.md", await realpath(join(work, "lib", "b.ts"))],
  ]);
});

// A store can drop a record that shares its stamp and its words with another.
test("the records of one match each have a stamp of their own", FAILS_AFTER, async () => {
  await ruleOfSize(work, "a.md", 1000);
  await ruleOfSize(work, "b.md", 1000);

  const records = await recordsOf(inputOf(await write(work, "src/a.cs")));

  assert.equal(new Set(records.map(({ timeUnixNano }) => timeUnixNano)).size, 2);
});

test("a record from a subagent carries the subagent's id", FAILS_AFTER, async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  const [record] = await recordsOf(inputOf(await write(work, "src/a.cs"), { agent: "a1b2" }));

  const { session_id: session, agent_id: agent, agent_type: type } = attributes(record);
  assert.deepEqual([session, agent, type], [SESSION, "a1b2", "general-purpose"]);
});

test("a record from a child Session carries its parent's id", FAILS_AFTER, async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const marks = { OTEL_RESOURCE_ATTRIBUTES: "team=studio,skillworks.parent.session.id=7c4e2b9a" };

  const [record] = await recordsOf(inputOf(await write(work, "src/a.cs")), marks);

  assert.equal(attributes(record)["skillworks.parent.session.id"], "7c4e2b9a");
});

test("a record carries the Repository when the team asks for it", FAILS_AFTER, async () => {
  git(work, "remote", "add", "origin", "https://github.com/octo-org/widgets.git");
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  const [record] = await recordsOf(inputOf(await write(work, "src/a.cs")), { OTEL_METRICS_INCLUDE_REPOSITORY: "true" });

  const got = attributes(record);
  assert.deepEqual([got["vcs.owner.name"], got["vcs.repository.name"]], ["octo-org", "widgets"]);
});

// Node refuses to start a process under these, so a hook that tries to send a record says so in the debug log.
const MAY_NOT_SEND = ["--permission", "--allow-fs-read=*", "--allow-fs-write=*"];

function ranUnableToSend(input, marks) {
  return runHook(input, { args: MAY_NOT_SEND, marks });
}

test("a rule still comes when its record cannot be sent, and the debug log says why", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  const ran = await ranUnableToSend(inputOf(await write(work, "src/a.cs")), await openStore());

  assert.deepEqual([ran.status, ran.out.includes(CLOCKS)], [0, true]);
  assert.match(ran.err, /^The records of the Path rules were not sent: .+\n$/);
});

test("with no telemetry endpoint a rule comes and the hook sends no record", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

  assert.ok(contextOf(await ranUnableToSend(inputOf(await write(work, "src/a.cs")))).includes(CLOCKS));
});

for (const [said, inputFor] of [
  ["a file no Path rule names", async () => inputOf(await write(work, "docs/a.md"))],
  ["a second match of a rule", async () => {
    const input = inputOf(await write(work, "src/a.cs"));
    await run(input);
    return input;
  }],
  ["a full Read of a Path rule's own file", async (rule) => JSON.stringify(readOf(rule, await readFile(rule, "utf8")))],
]) {
  test(`${said} brings no rule and sends no record`, async () => {
    const rule = await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
    const input = await inputFor(rule);

    assert.equal(contextOf(await ranUnableToSend(input, await openStore())), "");
  });
}

test("a rule comes while the store has not answered", FAILS_AFTER, async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const context = await contextFor(await write(work, "src/a.cs"), { marks: await openStore({ holds: true }) });
  await store.arrival;

  // A hook that waited for the store would have closed its request when it ended.
  await assert.doesNotReject(store.letGo());
  assert.ok(context.includes(CLOCKS));
});

test("a rule comes when the store is down", async () => {
  await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);
  const marks = { OTEL_EXPORTER_OTLP_ENDPOINT: await refusingEndpoint() };

  assert.ok((await contextFor(await write(work, "src/a.cs"), { marks })).includes(CLOCKS));
});

for (const [said, inputFor, marks] of [
  ["input that is not JSON", () => "{", {}],
  ["no Session id", (file) => inputOf(file, { session: null }), {}],
  ["a state folder it cannot make", (file) => inputOf(file), { CLAUDE_PLUGIN_DATA: SCRIPT }],
]) {
  test(`a hook with ${said} lets the tool call go on, with no context and the reason in the debug log`, async () => {
    await pathRule(work, "clocks.md", "src/*.cs", CLOCKS);

    const ran = await runHook(inputFor(await write(work, "src/a.cs")), { marks });

    assert.deepEqual([ran.status, ran.out], [0, ""]);
    assert.match(ran.err, /^The Path rules did not load: .+\n$/);
  });
}
