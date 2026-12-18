import { execFileSync, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, mkdtemp, readFile, realpath, rename, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";

const PLUGIN = join(import.meta.dirname, "..", "..", "..", "..", "..", "plugins", "skillworks");

const SCRIPT = join(PLUGIN, "scripts", "hooks", "session-steering.mjs");

let temp;
let work;
let nested;
let sidecar;
let config;

function git(where, ...args) {
  return execFileSync("git", ["-C", where, ...args], { encoding: "utf8" });
}

beforeEach(async () => {
  // The temporary folder can sit behind a link, and git names the folder it resolves to.
  temp = await realpath(await mkdtemp(join(tmpdir(), "session-steering-")));
  work = join(temp, "work");
  sidecar = join(temp, "work-skillworks");
  config = join(temp, "claude-config");
  execFileSync("git", ["init", "--quiet", work]);
  git(work, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
    "commit", "--quiet", "--allow-empty", "-m", "Base");
  nested = join(work, ".spec-loop", "nested", "job");
  git(work, "worktree", "add", "--quiet", "-b", "job", nested);
});

afterEach(async () => {
  await rm(temp, { recursive: true, force: true });
});

async function inSidecar(name, text) {
  await mkdir(dirname(join(sidecar, name)), { recursive: true });
  await writeFile(join(sidecar, name), text);
}

async function sidecarSteering() {
  await inSidecar("docs/skillworks/loop.json", JSON.stringify({ tracker: "files", "target-branch": "pr" }));
  await inSidecar("CLAUDE.md", "# The team's rules\n\n@docs/skillworks/rules/words.md\n");
  await inSidecar("docs/skillworks/rules/words.md", "# Words\n\nNo source file uses a word that lost.\n");
  await inSidecar(TEAM_MANIFEST, TEAM_MANIFEST_TEXT);
  await rulesLoad();
  await teamPluginInstalled();
}

const TEAM_MANIFEST = "plugins/team/.claude-plugin/plugin.json";

const TEAM_MANIFEST_TEXT = '{"name": "team"}\n';

// As Claude Code records the install setup makes, with local scope, for the main checkout.
async function teamPluginInstalled(entries = { "team@work-skillworks": [{ scope: "local", projectPath: work }] },
  folder = config) {
  await mkdir(join(folder, "plugins"), { recursive: true });
  await writeFile(join(folder, "plugins", "installed_plugins.json"), JSON.stringify({ version: 2, plugins: entries }));
}

function shown(path) {
  return path.replaceAll("\\", "/");
}

async function rulesLoad() {
  await writeFile(join(work, "CLAUDE.local.md"), "# My own notes\n\n@../work-skillworks/CLAUDE.md\n");
  await approval(true);
}

async function approval(approved, { folder = config, checkout = work } = {}) {
  await userFile(JSON.stringify({ projects: { [shown(checkout)]: { hasClaudeMdExternalIncludesApproved: approved } } }), folder);
}

async function userFile(held, folder = config) {
  await mkdir(folder, { recursive: true });
  await writeFile(join(folder, ".claude.json"), held);
}

// The developer's own driver mark would stop the pull, and their own user file would decide the approval.
function start(cwd, marks = {}) {
  const payload = {
    session_id: "3f2a9c1e-5b7d-4e8f-a1c2-9d0e6b4f7a31",
    transcript_path: "/home/dev/.claude/projects/work/3f2a9c1e.jsonl",
    cwd,
    hook_event_name: "SessionStart",
    source: "startup",
  };
  return new Promise((done, fail) => {
    const env = { ...process.env, SKILLWORKS_LOOP_SESSION: "", CLAUDE_CONFIG_DIR: config, ...marks };
    const child = spawn(process.execPath, [SCRIPT], { cwd: temp, env });
    let out = "";
    let err = "";
    child.stdout.on("data", (chunk) => (out += chunk));
    child.stderr.on("data", (chunk) => (err += chunk));
    child.on("error", fail);
    child.on("close", (status) => done({ status, out, err }));
    child.stdin.end(JSON.stringify(payload));
  });
}

async function contextFor(cwd, marks) {
  const ran = await start(cwd, marks);
  assert.equal(ran.status, 0, ran.err);
  assert.equal(ran.err, "");
  if (ran.out === "") return undefined;
  const answer = JSON.parse(ran.out).hookSpecificOutput;
  assert.equal(answer.hookEventName, "SessionStart");
  return answer.additionalContext;
}

test("the Plugin runs this script when a Session starts, from the Plugin root", async () => {
  // Act
  const hooks = JSON.parse(await readFile(join(PLUGIN, "hooks", "hooks.json"), "utf8")).hooks;

  // Assert
  const entries = hooks.SessionStart.flatMap((group) => group.hooks);
  assert.ok(entries.some((entry) => entry.command === "node" &&
    entry.args.join(" ") === "${CLAUDE_PLUGIN_ROOT}/scripts/hooks/session-steering.mjs"));
});

test("the Plugin gives this script 300 seconds, so a pull held to 240 always stops first", async () => {
  // Act
  const hooks = JSON.parse(await readFile(join(PLUGIN, "hooks", "hooks.json"), "utf8")).hooks;

  // Assert
  const entry = hooks.SessionStart.flatMap((group) => group.hooks)
    .find((held) => held.args.join(" ").endsWith("/scripts/hooks/session-steering.mjs"));
  assert.equal(entry.timeout, 300);
});

for (const [place, where] of [["the main checkout", () => work], ["a worktree inside it", () => nested]]) {
  test(`a Session in ${place} whose rules load is told where the Steering sits, and gets no rule and no warning`, async () => {
    // Arrange
    await sidecarSteering();

    // Act
    const ran = await start(where());

    // Assert
    assert.deepEqual(JSON.parse(ran.out), {
      hookSpecificOutput: {
        hookEventName: "SessionStart",
        additionalContext: `Sidecar Steering is on. The Steering sits in the Sidecar at ${shown(sidecar)}, and not in the ` +
          "repo. Read each Steering file with steering-file.",
      },
    });
  });
}

// The person reads systemMessage and the model reads the context, and each has to carry the warning.
async function warnedOf(where, marks) {
  const ran = await start(where, marks);
  assert.equal(ran.status, 0, ran.err);
  const answer = JSON.parse(ran.out);
  const toModel = answer.hookSpecificOutput.additionalContext.split("\n\n").filter((said) => said.startsWith("WARNING:"));
  return { toPerson: answer.systemMessage, toModel: toModel.join("\n") };
}

function toBoth(warning) {
  return { toPerson: warning, toModel: warning };
}

function noImport() {
  return toBoth(`WARNING: the team's rules did not load, because ${shown(work)}/CLAUDE.local.md has no import of the ` +
    "Sidecar's CLAUDE.md. Run /skillworks:skillworks-setup again to write the import.");
}

function notApproved(folder = config) {
  return toBoth("WARNING: the team's rules did not load, because the import of the Sidecar's CLAUDE.md in " +
    `${shown(work)}/CLAUDE.local.md is not approved. Start \`claude\` in ${shown(work)} and approve the external import. ` +
    "After a refusal Claude Code does not ask again. Then, with Claude Code closed, set " +
    `hasClaudeMdExternalIncludesApproved to true by hand in ${shown(folder)}/.claude.json, in the entry "${shown(work)}" ` +
    'under "projects".');
}

for (const [name, held] of [
  ["no CLAUDE.local.md", undefined],
  ["a CLAUDE.local.md that names the Sidecar's CLAUDE.md only inside a sentence", "See @../work-skillworks/CLAUDE.md for more.\n"],
]) {
  test(`a Session whose main checkout has ${name} is warned to run setup again`, async () => {
    // Arrange
    await sidecarSteering();
    if (held === undefined) await rm(join(work, "CLAUDE.local.md"));
    else await writeFile(join(work, "CLAUDE.local.md"), held);

    // Act
    const warned = await warnedOf(work);

    // Assert
    assert.deepEqual(warned, noImport());
  });
}

test("a Session whose Sidecar holds no Team plugin is warned to run setup again, and still starts", async () => {
  // Arrange
  await sidecarSteering();
  await rm(join(sidecar, "plugins", "team"), { recursive: true });

  // Act
  const warned = await warnedOf(work);

  // Assert
  assert.deepEqual(warned, toBoth(`WARNING: the Sidecar holds no Team plugin at ${shown(sidecar)}/plugins/team/, so ` +
    "this Session has none of the team's skills. Run /skillworks:skillworks-setup again to make it."));
});

const NOT_INSTALLED = toBoth("WARNING: team@work-skillworks is not installed on this machine, so this Session has " +
  "none of the team's skills. Run: claude plugin install team@work-skillworks --scope local, then start a new Session.");

for (const [name, entries] of [
  ["has no install of the Team plugin", () => ({})],
  ["has the Team plugin installed for another checkout alone", () => ({
    "team@work-skillworks": [{ scope: "local", projectPath: join(temp, "elsewhere") }] })],
]) {
  test(`a Session on a machine that ${name} is warned with the install command, and still starts`, async () => {
    // Arrange
    await sidecarSteering();
    await teamPluginInstalled(entries());

    // Act
    const warned = await warnedOf(work);

    // Assert
    assert.deepEqual(warned, NOT_INSTALLED);
  });
}

test("a Session on a machine with no record of installed plugins is warned with the install command", async () => {
  // Arrange
  await sidecarSteering();
  await rm(join(config, "plugins"), { recursive: true });

  // Act
  const warned = await warnedOf(work);

  // Assert
  assert.deepEqual(warned, NOT_INSTALLED);
});

test("a Session in a worktree is not warned when the Team plugin is installed for the main checkout", async () => {
  // Arrange
  await sidecarSteering();

  // Act
  const context = await contextFor(nested);

  // Assert
  assert.equal(/WARNING/.test(context), false, context);
});

test("a Session whose Team plugin is named by the Sidecar's Marketplace is told that name's install command", async () => {
  // Arrange
  await sidecarSteering();
  await inSidecar(".claude-plugin/marketplace.json", JSON.stringify({ name: "shop-skillworks", plugins: [] }));

  // Act
  const warned = await warnedOf(work);

  // Assert
  assert.match(warned.toPerson, /Run: claude plugin install team@shop-skillworks --scope local/);
});

const TEAM_PART_WARNINGS = [
  ["an output style", { "plugins/team/output-styles/terse.md": "Say little.\n" }, (team) =>
    `the Team plugin holds an output style at ${team}/output-styles/, which never applies, because the Plugin ` +
    "forces its own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead."],
  ["an output style named by its manifest", {
    [TEAM_MANIFEST]: '{"name": "team", "outputStyles": "./styles/terse.md"}',
    "plugins/team/styles/terse.md": "Say little.\n",
  }, (team) =>
    `the Team plugin holds an output style at ${team}/styles/terse.md, which never applies, because the Plugin ` +
    "forces its own. Put what the style says in a rule in the Sidecar's docs/skillworks/rules/ instead."],
  ["a settings file that names an agent", { "plugins/team/settings.json": '{"agent": "reviewer"}' }, (team) =>
    `the Team plugin's settings file ${team}/settings.json names the agent reviewer, which would take over every ` +
    `Session. Take the agent key out, and keep the agent in ${team}/agents/ for a Session to call by name.`],
  ["a workflow", { "plugins/team/workflows/release.md": "Ship it.\n" }, (team) =>
    `the Team plugin holds a workflow at ${team}/workflows/, which never runs, because setup turns workflows off. ` +
    `Write its steps as a Team skill in ${team}/skills/ instead.`],
  ["rules", { "plugins/team/rules/sql.md": "Name every column.\n" }, (team) =>
    `the Team plugin holds rules at ${team}/rules/, which Claude Code never reads from a plugin. Move them to the ` +
    "Sidecar's docs/skillworks/rules/ instead."],
];

for (const [name, files, warning] of TEAM_PART_WARNINGS) {
  test(`a Session whose Team plugin holds ${name} is warned with what to use instead, and still starts`, async () => {
    // Arrange
    await sidecarSteering();
    for (const [path, text] of Object.entries(files)) await inSidecar(path, text);

    // Act
    const warned = await warnedOf(work);

    // Assert
    assert.deepEqual(warned, toBoth(`WARNING: ${warning(`${shown(sidecar)}/plugins/team`)}`));
  });
}

test("a Session in a worktree whose own CLAUDE.local.md alone has the import is warned of the main checkout's", async () => {
  // Arrange
  await sidecarSteering();
  await rename(join(work, "CLAUDE.local.md"), join(nested, "CLAUDE.local.md"));

  // Act
  const warned = await warnedOf(nested);

  // Assert
  assert.deepEqual(warned, noImport());
});

test("a Session whose import was refused is warned, and told how to approve it", async () => {
  // Arrange
  await sidecarSteering();
  await approval(false);

  // Act
  const warned = await warnedOf(work);

  // Assert
  assert.deepEqual(warned, notApproved());
});

test("a Session in a worktree approved for the worktree alone is warned, and told how to approve the import", async () => {
  // Arrange
  await sidecarSteering();
  await approval(true, { checkout: nested });

  // Act
  const warned = await warnedOf(nested);

  // Assert
  assert.deepEqual(warned, notApproved());
});

const entryOf = (entry) => JSON.stringify({ projects: { [shown(work)]: entry } });

for (const [name, held] of [
  ["is empty", () => ""],
  ["is cut short", () => '{"projects": '],
  ["holds a list", () => "[]"],
  ["holds null", () => "null"],
  ["has no projects", () => "{}"],
  ["has no entry for the main checkout", () => '{"projects": {}}'],
  ["has a null entry", () => entryOf(null)],
  ["has an entry with no approval", () => entryOf({})],
  ["has an approval that is not a boolean", () => entryOf({ hasClaudeMdExternalIncludesApproved: "true" })],
  ["is not UTF-8", () => Buffer.concat([
    Buffer.from(entryOf({ hasClaudeMdExternalIncludesApproved: true }).slice(0, -1) + ',"name":"'),
    Buffer.from([0xff]),
    Buffer.from('"}'),
  ])],
]) {
  test(`a Session whose Claude Code user file ${name} is warned that the import is not approved`, async () => {
    // Arrange
    await sidecarSteering();
    await userFile(held());

    // Act
    const warned = await warnedOf(work);

    // Assert
    assert.deepEqual(warned, notApproved());
  });
}

test("a Session with no Claude Code user file is warned that the import is not approved", async () => {
  // Arrange
  await sidecarSteering();
  await rm(join(config, ".claude.json"));

  // Act
  const warned = await warnedOf(work);

  // Assert
  assert.deepEqual(warned, notApproved());
});

test("a Session with no config folder named reads the approval from the home folder", async () => {
  // Arrange
  await sidecarSteering();
  await approval(false);
  const home = join(temp, "home");
  await approval(true, { folder: home });
  await teamPluginInstalled(undefined, join(home, ".claude"));

  // Act
  const warned = await warnedOf(work, { CLAUDE_CONFIG_DIR: "", HOME: home, USERPROFILE: home });

  // Assert
  assert.deepEqual(warned, { toPerson: undefined, toModel: "" });
});

test("a Session with no config folder named reads the Team plugin's install from the home folder", async () => {
  // Arrange
  await sidecarSteering();
  const home = join(temp, "home");
  await approval(true, { folder: home });
  await teamPluginInstalled({}, join(home, ".claude"));

  // Act
  const warned = await warnedOf(work, { CLAUDE_CONFIG_DIR: "", HOME: home, USERPROFILE: home });

  // Assert
  assert.deepEqual(warned, NOT_INSTALLED);
});

for (const [name, change] of [
  ["whose import is approved", async () => {}],
  ["with no import and no approval", async () => {
    await rm(join(work, "CLAUDE.local.md"));
    await approval(false);
  }],
]) {
  test(`a Session in a worktree outside the main checkout, ${name}, is warned where to make the worktree`, async () => {
    // Arrange
    await sidecarSteering();
    await change();
    const outside = join(temp, "work-outside");
    git(work, "worktree", "add", "--quiet", "-b", "outside", outside);

    // Act
    const warned = await warnedOf(outside);

    // Assert
    assert.deepEqual(warned, toBoth(
      `WARNING: the team's rules did not load, because this Session is in ${shown(outside)}, outside the main checkout. ` +
      `Make the worktree inside ${shown(work)}/.claude/worktrees/ and start the Session there.`));
  });
}

test("a Session in a folder below the main checkout whose rules load is not warned", async () => {
  // Arrange
  await sidecarSteering();
  const below = join(work, "src", "deep");
  await mkdir(below, { recursive: true });

  // Act
  const warned = await warnedOf(below);

  // Assert
  assert.deepEqual(warned, { toPerson: undefined, toModel: "" });
});

test("a Session whose CLAUDE.local.md holds the import among notes that are not UTF-8 is not warned", async () => {
  // Arrange
  await sidecarSteering();
  await writeFile(join(work, "CLAUDE.local.md"), Buffer.concat([
    Buffer.from("# Caf"),
    Buffer.from([0xe9]),
    Buffer.from("\n\n@../work-skillworks/CLAUDE.md\n"),
  ]));

  // Act
  const warned = await warnedOf(work);

  // Assert
  assert.deepEqual(warned, { toPerson: undefined, toModel: "" });
});

test("a Session whose Sidecar has a space in its path is not warned when the import escapes it", async () => {
  // Arrange
  const spaced = join(temp, "my shop");
  execFileSync("git", ["init", "--quiet", spaced]);
  await mkdir(join(temp, "my shop-skillworks", "docs", "skillworks"), { recursive: true });
  await writeFile(join(temp, "my shop-skillworks", "docs", "skillworks", "loop.json"), "{}");
  await writeFile(join(spaced, "CLAUDE.local.md"), "@../my\\ shop-skillworks/CLAUDE.md\r\n");
  await approval(true, { checkout: spaced });
  await mkdir(join(temp, "my shop-skillworks", "plugins", "team"), { recursive: true });
  await teamPluginInstalled({ "team@my shop-skillworks": [{ scope: "local", projectPath: spaced }] });

  // Act
  const warned = await warnedOf(spaced);

  // Assert
  assert.deepEqual(warned, { toPerson: undefined, toModel: "" });
});

test("a Session whose rules did not load leaves CLAUDE.local.md and Claude Code's user file as they were", async () => {
  // Arrange
  await sidecarSteering();
  await writeFile(join(work, "CLAUDE.local.md"), "# My own notes\n");
  await approval(false);
  const held = () => Promise.all([join(work, "CLAUDE.local.md"), join(config, ".claude.json")]
    .map((path) => readFile(path, "utf8")));
  const before = await held();

  // Act
  await start(work);

  // Assert
  assert.deepEqual(await held(), before);
});

test("a Session whose rules did not load gets none of them from the hook", async () => {
  // Arrange
  await sidecarSteering();
  await approval(false);

  // Act
  const context = await contextFor(work);

  // Assert
  assert.doesNotMatch(context, /The team's rules\n|No source file uses a word that lost/);
});

test("a Session started with no loop.json in the Sidecar gets nothing from the hook", async () => {
  // Arrange
  await inSidecar("CLAUDE.md", "# The team's rules\n");

  // Act
  const context = await contextFor(work);

  // Assert
  assert.equal(context, undefined);
});

const IN_BOTH = "both the repo and the Sidecar hold docs/skillworks/loop.json";

async function inRepo(name, text) {
  await mkdir(dirname(join(work, name)), { recursive: true });
  await writeFile(join(work, name), text);
}

test("a Session started with a loop.json in both the repo and the Sidecar is warned, naming both", async () => {
  // Arrange
  await sidecarSteering();
  await inRepo("docs/skillworks/loop.json", JSON.stringify({ tracker: "files", "target-branch": "pr" }));

  // Act
  const context = await contextFor(work);

  // Assert
  const repoCopy = join(work, "docs/skillworks/loop.json").replaceAll("\\", "/");
  const sidecarCopy = join(sidecar, "docs/skillworks/loop.json").replaceAll("\\", "/");
  assert.ok(context.includes(`${IN_BOTH}, so neither may win: ${repoCopy} and ${sidecarCopy}. Remove one of the two.`),
    context);
});

test("a Session started with a loop.json in the repo alone gets nothing from the hook", async () => {
  // Arrange
  await inRepo("docs/skillworks/loop.json", JSON.stringify({ tracker: "github", "target-branch": "main" }));

  // Act
  const context = await contextFor(work);

  // Assert
  assert.equal(context, undefined);
});

test("a Session started under Sidecar Steering alone is not warned of a loop.json in both", async () => {
  // Arrange
  await sidecarSteering();

  // Act
  const context = await contextFor(work);

  // Assert
  assert.ok(!context.includes(IN_BOTH), context);
});

test("a Session started outside any repo gets nothing from the hook", async () => {
  // Act
  const context = await contextFor(temp);

  // Assert
  assert.equal(context, undefined);
});

const IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"];

const STEERING_REPO = () => join(temp, "steering.git");

const TEAMMATE = () => join(temp, "teammate");

async function commitAll(where, files) {
  for (const [name, text] of Object.entries(files)) {
    await mkdir(dirname(join(where, name)), { recursive: true });
    await writeFile(join(where, name), text);
  }
  git(where, "add", "-A");
  git(where, ...IDENTITY, "commit", "--quiet", "-m", "Steering");
}

const TEAM_STEERING = {
  "docs/skillworks/loop.json": JSON.stringify({ tracker: "files", "target-branch": "pr" }),
  "CLAUDE.md": "# The team's rules\n\n@docs/skillworks/rules/words.md\n",
  "docs/skillworks/rules/words.md": "# Words\n\nThe first version of the words.\n",
  [TEAM_MANIFEST]: TEAM_MANIFEST_TEXT,
};

async function steeringRepo(files = TEAM_STEERING) {
  execFileSync("git", ["init", "--quiet", "--bare", "--initial-branch=main", STEERING_REPO()]);
  clone(STEERING_REPO(), TEAMMATE());
  await commitAll(TEAMMATE(), files);
  git(TEAMMATE(), "push", "--quiet", "-u", "origin", "main");
  clone(STEERING_REPO(), sidecar);
  await rulesLoad();
  await teamPluginInstalled();
}

function wordsOnDisk() {
  return readFile(join(sidecar, "docs/skillworks/rules/words.md"), "utf8");
}

// The machine's own autocrlf would turn the rules' line ends, and a test reads them back as they were pushed.
function clone(from, to) {
  execFileSync("git", ["clone", "--quiet", "-c", "core.autocrlf=false", from, to], { stdio: "ignore" });
}

async function teammatePushes(files) {
  await commitAll(TEAMMATE(), files);
  git(TEAMMATE(), "push", "--quiet", "origin", "main");
}

const NEWER_WORDS = { "docs/skillworks/rules/words.md": "# Words\n\nThe second version of the words.\n" };

test("a Session started under Sidecar Steering with a Steering repo brings the rules a teammate pushed to disk", async () => {
  // Arrange
  await steeringRepo();
  await teammatePushes(NEWER_WORDS);

  // Act
  await contextFor(work);

  // Assert
  assert.equal(await wordsOnDisk(), NEWER_WORDS["docs/skillworks/rules/words.md"]);
});

const PULL_WARNING = /WARNING: the pull of the Steering repo into the Sidecar [^\n]+\. The Steering files on disk are read\./g;

function warningsIn(context) {
  return context.match(PULL_WARNING) ?? [];
}

test("a Session whose Steering repo is gone is warned once and keeps the rules on disk", async () => {
  // Arrange
  await steeringRepo();
  await rm(STEERING_REPO(), { recursive: true, force: true });

  // Act
  const context = await contextFor(work);

  // Assert
  assert.deepEqual([warningsIn(context).length, await wordsOnDisk()],
    [1, TEAM_STEERING["docs/skillworks/rules/words.md"]], context);
});

test("a Session whose uncommitted edit the pull would overwrite is warned and keeps the edit", async () => {
  // Arrange
  await steeringRepo();
  await teammatePushes(NEWER_WORDS);
  await inSidecar("docs/skillworks/rules/words.md", "# Words\n\nMy own edit of the words.\n");

  // Act
  const context = await contextFor(work);

  // Assert
  assert.deepEqual([warningsIn(context).length, await wordsOnDisk()], [1, "# Words\n\nMy own edit of the words.\n"], context);
});

test("a Session whose Sidecar has no remote says nothing of a pull", async () => {
  // Arrange
  await sidecarSteering();
  execFileSync("git", ["init", "--quiet", sidecar]);

  // Act
  const context = await contextFor(work);

  // Assert
  assert.doesNotMatch(context, /pull/i);
});

test("a Session whose Sidecar is a plain folder below a repo with a remote says nothing of a pull", async () => {
  // Arrange
  await sidecarSteering();
  execFileSync("git", ["init", "--quiet", temp]);
  git(temp, "remote", "add", "origin", join(temp, "gone.git"));

  // Act
  const context = await contextFor(work);

  // Assert
  assert.doesNotMatch(context, /pull/i);
});

// It takes git's connection and never answers it, so only the pull's limit can end the pull.
async function silentRemote() {
  const held = [];
  const server = createServer((socket) => {
    // The hook stops git mid-connection, and the reset it causes is what the stand-in expects.
    socket.on("error", () => {});
    held.push(socket);
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  return {
    url: `git://127.0.0.1:${server.address().port}/steering.git`,
    close: () => {
      held.forEach((socket) => socket.destroy());
      server.close();
    },
  };
}

test("a Session whose Steering repo never answers is warned once the pull runs past its limit", async (t) => {
  // Arrange
  const loop = { tracker: "files", "target-branch": "pr", "steering-pull-seconds": 1 };
  await steeringRepo({ ...TEAM_STEERING, "docs/skillworks/loop.json": JSON.stringify(loop) });
  const remote = await silentRemote();
  t.after(remote.close);
  git(sidecar, "remote", "set-url", "origin", remote.url);

  // Act
  const context = await contextFor(work);

  // Assert
  assert.deepEqual(warningsIn(context), [
    "WARNING: the pull of the Steering repo into the Sidecar ran past its limit of 1 second. " +
    "The Steering files on disk are read.",
  ]);
});

const SHARED_SETTINGS = ".claude/settings.json";

const LOCAL_SETTINGS = () => join(work, ".claude", "settings.local.json");

const TEAM_SETTINGS = {
  permissions: { allow: ["Bash(git push)"], deny: ["WebSearch"] },
  autoMemoryEnabled: false,
};

const NEWER_SETTINGS = {
  permissions: { allow: ["Bash(git push)", "Bash(gh issue close:*)"], deny: ["WebSearch", "WebFetch"] },
  autoMemoryEnabled: false,
  promptCacheTtl: "1h",
  enabledPlugins: { "skillworks@skillworks": true },
};

const MY_SETTINGS = {
  permissions: { allow: ["Bash(git push)", "Bash(npm test)"], deny: ["Read(./.env)"], ask: ["Bash(rm:*)"] },
  autoMemoryEnabled: true,
  outputStyle: "Explanatory",
  enabledPlugins: { "mine@mine": true },
};

async function settingsRepo() {
  await steeringRepo({ ...TEAM_STEERING, [SHARED_SETTINGS]: JSON.stringify(TEAM_SETTINGS) });
  await mkdir(dirname(LOCAL_SETTINGS()), { recursive: true });
  await writeFile(LOCAL_SETTINGS(), JSON.stringify(MY_SETTINGS, null, 2));
}

async function localSettings() {
  return JSON.parse(await readFile(LOCAL_SETTINGS(), "utf8"));
}

test("a pull that changes the team's shared settings merges them into the main checkout's local settings", async () => {
  // Arrange
  await settingsRepo();
  await teammatePushes({ [SHARED_SETTINGS]: JSON.stringify(NEWER_SETTINGS) });

  // Act
  await contextFor(nested);

  // Assert
  const merged = await localSettings();
  assert.deepEqual(
    [merged.permissions.allow.includes("Bash(gh issue close:*)"), merged.permissions.deny.includes("WebFetch"),
      merged.promptCacheTtl, merged.autoMemoryEnabled],
    [true, true, "1h", false],
    JSON.stringify(merged));
});

test("a merge of the team's shared settings keeps every entry and key only the local settings held", async () => {
  // Arrange
  await settingsRepo();
  await teammatePushes({ [SHARED_SETTINGS]: JSON.stringify(NEWER_SETTINGS) });

  // Act
  await contextFor(work);

  // Assert
  const merged = await localSettings();
  assert.deepEqual(
    [merged.permissions.allow.includes("Bash(npm test)"), merged.permissions.deny.includes("Read(./.env)"),
      merged.permissions.ask, merged.outputStyle, merged.enabledPlugins["mine@mine"]],
    [true, true, ["Bash(rm:*)"], "Explanatory", true],
    JSON.stringify(merged));
});

test("a merge of the team's shared settings points the main checkout at the Marketplace in the Sidecar", async () => {
  // Arrange
  await settingsRepo();
  await teammatePushes({
    [SHARED_SETTINGS]: JSON.stringify({
      ...NEWER_SETTINGS,
      extraKnownMarketplaces: { "work-skillworks": { source: { source: "directory", path: "./" } } },
      enabledPlugins: { "skillworks@work-skillworks": true },
    }),
  });

  // Act
  await contextFor(nested);

  // Assert
  const merged = await localSettings();
  assert.equal(merged.extraKnownMarketplaces["work-skillworks"].source.path, "../work-skillworks",
    JSON.stringify(merged));
});

test("a pull that brings the Team plugin turns it on and allows its skills, and keeps the member's own read rule for it", async () => {
  // Arrange
  const ownReadRule = "Read(//c/Projects/work-skillworks/plugins/team/**)";
  await steeringRepo({ ...TEAM_STEERING, [SHARED_SETTINGS]: JSON.stringify(TEAM_SETTINGS) });
  await mkdir(dirname(LOCAL_SETTINGS()), { recursive: true });
  await writeFile(LOCAL_SETTINGS(), JSON.stringify({ permissions: { allow: [ownReadRule] } }, null, 2));
  await teammatePushes({
    [SHARED_SETTINGS]: JSON.stringify({
      ...NEWER_SETTINGS,
      permissions: { ...NEWER_SETTINGS.permissions, allow: [...NEWER_SETTINGS.permissions.allow, "Skill(team:*)"] },
      enabledPlugins: { "skillworks@work-skillworks": true, "team@work-skillworks": true },
    }),
  });

  // Act
  await contextFor(work);

  // Assert
  const merged = await localSettings();
  assert.deepEqual(
    [merged.enabledPlugins["team@work-skillworks"], merged.permissions.allow.includes("Skill(team:*)"),
      merged.permissions.allow.includes(ownReadRule)],
    [true, true, true],
    JSON.stringify(merged));
});

test("a Session whose pull changed the team's shared settings is told the change applies from the next Session", async () => {
  // Arrange
  await settingsRepo();
  await teammatePushes({ [SHARED_SETTINGS]: JSON.stringify(NEWER_SETTINGS) });

  // Act
  const ran = await start(work);

  // Assert
  const answer = JSON.parse(ran.out);
  const told = /The change applies from the next Session\./;
  assert.deepEqual([told.test(answer.systemMessage), told.test(answer.hookSpecificOutput.additionalContext)],
    [true, true], ran.out);
});

test("a pull that leaves the team's shared settings as they were leaves the local settings untouched", async () => {
  // Arrange
  await settingsRepo();
  await teammatePushes(NEWER_WORDS);
  const before = await readFile(LOCAL_SETTINGS(), "utf8");

  // Act
  const context = await contextFor(work);

  // Assert
  assert.deepEqual([await readFile(LOCAL_SETTINGS(), "utf8"), /settings/i.test(context)], [before, false], context);
});

const TEAM_SKILL = { "plugins/team/skills/greet/SKILL.md": "---\nname: greet\ndescription: Greets the team.\n---\n\nHello.\n" };

async function reloadSkillsFor(marks) {
  const ran = await start(work, marks);
  assert.equal(ran.status, 0, ran.err);
  return JSON.parse(ran.out).hookSpecificOutput.reloadSkills;
}

test("a Session whose pull changed the Team plugin asks Claude Code to load the skills again", async () => {
  // Arrange
  await steeringRepo();
  await teammatePushes(TEAM_SKILL);

  // Act
  const reload = await reloadSkillsFor();

  // Assert
  assert.equal(reload, true);
});

test("a Session whose pull left the Team plugin as it was does not ask for the skills again", async () => {
  // Arrange
  await steeringRepo();
  await teammatePushes(NEWER_WORDS);

  // Act
  const reload = await reloadSkillsFor();

  // Assert
  assert.equal(reload, undefined);
});

test("a Session leaves a skills folder and a commands folder in a Team plugin that had neither", async () => {
  // Arrange
  await sidecarSteering();

  // Act
  await contextFor(work);

  // Assert
  const team = join(sidecar, "plugins", "team");
  assert.deepEqual([existsSync(join(team, "skills")), existsSync(join(team, "commands"))], [true, true]);
});

test("a Session whose Sidecar holds no Team plugin makes none", async () => {
  // Arrange
  await sidecarSteering();
  await rm(join(sidecar, "plugins", "team"), { recursive: true });

  // Act
  await start(work);

  // Assert
  assert.equal(existsSync(join(sidecar, "plugins", "team")), false);
});

test("a loop Session, which pulls nothing, does not ask for the skills again", async () => {
  // Arrange
  await steeringRepo();
  await teammatePushes(TEAM_SKILL);

  // Act
  const reload = await reloadSkillsFor({ SKILLWORKS_LOOP_SESSION: "1" });

  // Assert
  assert.equal(reload, undefined);
});

test("a loop Session, given the driver's mark, keeps the rules on disk and does not pull", async () => {
  // Arrange
  await steeringRepo();
  await teammatePushes(NEWER_WORDS);

  // Act
  await contextFor(work, { SKILLWORKS_LOOP_SESSION: "1" });

  // Assert
  assert.equal(await wordsOnDisk(), TEAM_STEERING["docs/skillworks/rules/words.md"]);
});
