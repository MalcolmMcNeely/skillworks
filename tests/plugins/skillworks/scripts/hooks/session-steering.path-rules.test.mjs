import { execFileSync, spawn } from "node:child_process";
import { mkdir, mkdtemp, readdir, readFile, rm, utimes, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";

const PLUGIN = join(import.meta.dirname, "..", "..", "..", "..", "..", "plugins", "skillworks");

const START = join(PLUGIN, "scripts", "hooks", "session-steering.mjs");

const TOUCH = join(PLUGIN, "scripts", "hooks", "path-rules.mjs");

const RULES = "docs/skillworks/rules";

const SESSION = "3f2a9c1e-5b7d-4e8f-a1c2-9d0e6b4f7a31";

const OTHER_SESSION = "77c0de00-5b7d-4e8f-a1c2-9d0e6b4f7a31";

const AGENT = "a1b2";

const CLOCKS = "Read one clock and inject it.";

const SENTENCE = "The team has a rule for some files. Before you write a file that a rule below names, read that rule.";

let temp;
let work;
let nested;
let sidecar;
let machine;

function git(where, ...args) {
  return execFileSync("git", ["-C", where, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", ...args],
    { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
}

beforeEach(async () => {
  temp = await mkdtemp(join(tmpdir(), "session-path-rules-"));
  work = join(temp, "work");
  sidecar = join(temp, "work-skillworks");
  machine = join(temp, "machine");
  execFileSync("git", ["init", "--quiet", work]);
  git(work, "commit", "--quiet", "--allow-empty", "-m", "Base");
  nested = join(work, ".spec-loop", "nested", "job");
  git(work, "worktree", "add", "--quiet", "-b", "job", nested);
});

afterEach(async () => {
  await rm(temp, { recursive: true, force: true });
});

async function write(root, name, text = "x\n") {
  const path = join(root, name);
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, text);
  return path;
}

function clocksRule(root, { paths = "src/*.cs", title = "# Clocks" } = {}) {
  return write(root, `${RULES}/clocks.md`, `---\npaths: ${paths}\n# When it loads\n---\n\n${title}\n\n${CLOCKS}\n`);
}

async function sidecarSteering() {
  await write(sidecar, "docs/skillworks/loop.json", JSON.stringify({ tracker: "files", "target-branch": "pr" }));
}

function run(script, payload, marks = {}) {
  return new Promise((done, fail) => {
    const env = {
      ...process.env,
      CLAUDE_PROJECT_DIR: "",
      SKILLWORKS_LOOP_SESSION: "",
      CLAUDE_PLUGIN_DATA: machine,
      CLAUDE_CONFIG_DIR: join(temp, "claude-config"),
      ...marks,
    };
    const child = spawn(process.execPath, [script], { cwd: temp, env });
    let out = "";
    let err = "";
    child.stdout.on("data", (chunk) => (out += chunk));
    child.stderr.on("data", (chunk) => (err += chunk));
    child.on("error", fail);
    child.on("close", (status) => done({ status, out, err }));
    child.stdin.end(JSON.stringify(payload));
  });
}

function contextIn(ran, event) {
  assert.deepEqual([ran.status, ran.err], [0, ""]);
  if (ran.out === "") return "";
  const answer = JSON.parse(ran.out).hookSpecificOutput;
  assert.equal(answer.hookEventName, event);
  return answer.additionalContext;
}

function identity({ cwd = work, session = SESSION, agent } = {}) {
  return { session_id: session, cwd, ...(agent === undefined ? {} : { agent_id: agent, agent_type: "general-purpose" }) };
}

function start({ source = "startup", marks, ...who } = {}) {
  return run(START, { ...identity(who), hook_event_name: "SessionStart", source }, marks);
}

async function contextAtStart(asked) {
  return contextIn(await start(asked), "SessionStart");
}

async function contextOfSubagent({ marks, ...who } = {}) {
  return contextIn(await run(START, { ...identity({ agent: AGENT, ...who }), hook_event_name: "SubagentStart" }, marks),
    "SubagentStart");
}

async function bringsTheRule(who) {
  const file = await write(work, "src/a.cs");
  const payload = {
    ...identity(who), hook_event_name: "PostToolUse", tool_name: "Edit", tool_input: { file_path: file },
  };
  return contextIn(await run(TOUCH, payload), "PostToolUse").includes(CLOCKS);
}

// The path a rule's line gives is followed and read, because a spelling of it proves nothing.
async function rulesListedIn(context) {
  const listed = context.split("\n").map((line) => /^- (.+): (\S.*\.md) \((.+)\)$/.exec(line)).filter(Boolean);
  return Promise.all(listed.map(async ([, title, path, globs]) =>
    ({ title, globs, holdsTheRule: (await readFile(path, "utf8")).includes(CLOCKS) })));
}

const CLOCKS_LISTED = [{ title: "Clocks", globs: "src/*.cs", holdsTheRule: true }];

test("the Plugin runs this script with node when a subagent starts", async () => {
  const { SubagentStart } = JSON.parse(await readFile(join(PLUGIN, "hooks", "hooks.json"), "utf8")).hooks;

  assert.ok(SubagentStart?.some((group) => group.matcher === "" && group.hooks.some((hook) => hook.command === "node" &&
    hook.args.join(" ") === "${CLAUDE_PLUGIN_ROOT}/scripts/hooks/session-steering.mjs")));
});

for (const [place, where] of [["the main checkout", () => work], ["a worktree", () => nested]]) {
  for (const [whose, steeringIn] of [["the repo", where], ["the Sidecar", () => sidecar]]) {
    for (const [who, contextOf] of [["a Session", contextAtStart], ["a subagent", contextOfSubagent]]) {
      test(`${who} in ${place} starts with the list of the Path rules in ${whose}`, async () => {
        if (whose === "the Sidecar") await sidecarSteering();
        await clocksRule(steeringIn());

        const context = await contextOf({ cwd: where() });

        assert.deepEqual([context.includes(SENTENCE), await rulesListedIn(context)], [true, CLOCKS_LISTED]);
      });
    }
  }
}

test("a Path rule in the Sidecar that its imports are too deep to load is in the list", async () => {
  await sidecarSteering();
  await clocksRule(sidecar);
  await write(sidecar, "CLAUDE.md", "@l1.md\n");
  for (const level of [1, 2]) await write(sidecar, `l${level}.md`, `@l${level + 1}.md\n`);
  await write(sidecar, "l3.md", `@${RULES}/clocks.md\n`);

  assert.deepEqual(await rulesListedIn(await contextAtStart()), CLOCKS_LISTED);
});

test("the list gives each rule a line of its own, with all its globs",async () => {
  await clocksRule(work, { paths: "src/*.{cs,ts}, tests/**" });
  await write(work, `${RULES}/routes.md`, `---\npaths: src/*.ts\n---\n# Routes\n\n${CLOCKS}\n`);

  assert.deepEqual(await rulesListedIn(await contextAtStart()), [
    { title: "Clocks", globs: "src/*.{cs,ts}, tests/**", holdsTheRule: true },
    { title: "Routes", globs: "src/*.ts", holdsTheRule: true },
  ]);
});

test("a rule with no heading is listed by its file name", async () => {
  await clocksRule(work, { title: "No heading here." });

  assert.equal((await rulesListedIn(await contextAtStart()))[0].title, "clocks.md");
});

test("a Session whose command moved to another folder still gets the list of the project it started in", async () => {
  await clocksRule(work);

  const context = await contextAtStart({ cwd: temp, source: "compact", marks: { CLAUDE_PROJECT_DIR: work } });

  assert.deepEqual(await rulesListedIn(context), CLOCKS_LISTED);
});

for (const [said, arrange] of [
  ["no Path rules", () => write(work, `${RULES}/plain.md`, "# Plain\n")],
  ["only a rule with both paths and an import", async () => {
    await clocksRule(work);
    await write(work, "CLAUDE.md", `# Repo\n\n@${RULES}/clocks.md\n`);
  }],
]) {
  for (const [who, contextOf] of [["a Session", contextAtStart], ["a subagent", contextOfSubagent]]) {
    test(`${who} in a repo with ${said} gets no list and no sentence`, async () => {
      await arrange();

      assert.equal(await contextOf(), "");
    });
  }
}

function ruleOfSize(root, name, size, paths = "src/*.cs") {
  const opening = `---\npaths: ${paths}\n---\n\n# ${name}\n\n${CLOCKS}\n\n`;
  return write(root, `${RULES}/${name}`, `${opening}${"x".repeat(size - opening.length - 1)}\n`);
}

const TOO_BIG = /docs\/skillworks\/rules\/(\S+) is too big to send: it has (\d+) characters, and at most (\d+) fit\./g;

async function warningsAtStart(asked) {
  const ran = await start(asked);
  const context = contextIn(ran, "SessionStart");
  const toPerson = ran.out === "" ? "" : JSON.parse(ran.out).systemMessage ?? "";
  const found = (said) => [...said.matchAll(TOO_BIG)].map(([, name, size]) => `${name} ${size}`);
  return { context, toPerson, person: found(toPerson), model: found(context) };
}

for (const [whose, steeringIn] of [["the repo", () => work], ["the Sidecar", () => sidecar]]) {
  test(`the person and the model are warned at the start of each Path rule in ${whose} too big to send`, async () => {
    if (whose === "the Sidecar") await sidecarSteering();
    await ruleOfSize(steeringIn(), "big.md", 12_000);
    await ruleOfSize(steeringIn(), "bigger.md", 13_000);
    await ruleOfSize(steeringIn(), "small.md", 300);

    const { person, model } = await warningsAtStart();

    assert.deepEqual({ person, model },
      { person: ["big.md 12000", "bigger.md 13000"], model: ["big.md 12000", "bigger.md 13000"] });
  });
}

test("the warning of a rule too big to send says to split it or to make it always load", async () => {
  await ruleOfSize(work, "big.md", 12_000);

  assert.match((await warningsAtStart()).toPerson,
    /^WARNING: .+ Split the rule, or make it always load: delete its paths: and add this line to CLAUDE\.md: @docs\/skillworks\/rules\/big\.md$/);
});

for (const [said, arrange] of [
  ["a rule with both paths and an import", () => write(work, "CLAUDE.md", `# Repo\n\n@${RULES}/big.md\n`)],
  ["a rule with no paths", () => write(work, `${RULES}/big.md`, "x".repeat(12_000))],
]) {
  test(`${said} brings no warning of its size, because no hook sends it`, async () => {
    await ruleOfSize(work, "big.md", 12_000);
    await arrange();

    assert.deepEqual((await warningsAtStart()).person, []);
  });
}

test("a subagent that starts is not warned of a rule too big to send", async () => {
  await ruleOfSize(work, "big.md", 12_000);

  assert.doesNotMatch(await contextOfSubagent(), /too big to send/);
});

for (const [said, over, warned, isSent] of [
  ["the biggest rule that brings no warning is sent on its own", 0, [], true],
  ["a rule one character bigger brings the warning, and is not sent", 1, ["big.md"], false],
]) {
  test(said, async () => {
    await ruleOfSize(work, "big.md", 12_000);
    const most = Number([...(await warningsAtStart()).toPerson.matchAll(TOO_BIG)][0][3]);

    await ruleOfSize(work, "big.md", most + over);

    const { person } = await warningsAtStart();
    assert.deepEqual([person.map((held) => held.split(" ")[0]), await bringsTheRule()], [warned, isSent]);
  });
}

for (const [who, contextOf] of [["a Session", contextAtStart], ["a subagent", contextOfSubagent]]) {
  test(`${who} with a list of Path rules too long to send gets the lines that fit, and the count and folder of the rest`, async () => {
    for (let at = 0; at < 150; at += 1) await ruleOfSize(work, `rule-${at}.md`, 300, "src/**/*.cs, tests/**/*.cs");

    const context = await contextOf();

    const missing = Number(/^- And (\d+) more in \S.*\/docs\/skillworks\/rules\b/m.exec(context)?.[1]);
    assert.ok(context.length <= 10_000);
    assert.deepEqual([context.includes(SENTENCE), (await rulesListedIn(context)).length + missing], [true, 150]);
  });
}

test("a rule with globs too long to list does not take the other rules off the list", async () => {
  await clocksRule(work);
  await ruleOfSize(work, "wide.md", 13_000, `src/${"a".repeat(12_000)}.cs`);

  const context = await contextOfSubagent();

  assert.deepEqual([await rulesListedIn(context), context.includes("- And 1 more in ")], [CLOCKS_LISTED, true]);
});

test("many rules too big to send leave a text Claude Code does not cut, with their count and the list", async () => {
  for (let at = 0; at < 60; at += 1) await ruleOfSize(work, `rule-${at}.md`, 12_000);

  const { context, toPerson, person } = await warningsAtStart();

  const missing = Number(/^WARNING: (\d+) more Path rules are too big to send\b/m.exec(toPerson)?.[1]);
  assert.ok(context.length <= 10_000 && toPerson.length <= 10_000);
  assert.deepEqual([person.length + missing, context.includes(SENTENCE)], [60, true]);
});

async function steeringRepoWithANewRule() {
  const shared = join(temp, "steering.git");
  const teammate = join(temp, "teammate");
  await sidecarSteering();
  execFileSync("git", ["init", "--quiet", "--initial-branch=main", sidecar]);
  git(sidecar, "add", "-A");
  git(sidecar, "commit", "--quiet", "-m", "Steering");
  git(temp, "clone", "--quiet", "--bare", sidecar, shared);
  git(sidecar, "remote", "add", "origin", shared);
  git(sidecar, "fetch", "--quiet");
  git(sidecar, "branch", "--quiet", "--set-upstream-to=origin/main");
  git(temp, "clone", "--quiet", shared, teammate);
  await clocksRule(teammate);
  git(teammate, "add", "-A");
  git(teammate, "commit", "--quiet", "-m", "A Path rule");
  git(teammate, "push", "--quiet");
}

test("a Session's list holds a Path rule that its own pull of the Steering repo brought", async () => {
  await steeringRepoWithANewRule();

  assert.deepEqual(await rulesListedIn(await contextAtStart()), CLOCKS_LISTED);
});

test("a subagent that compacts does not pull the Steering repo", async () => {
  await steeringRepoWithANewRule();

  assert.deepEqual(await rulesListedIn(await contextAtStart({ source: "compact", agent: AGENT })), []);
});

for (const [who, agent] of [["a Session", undefined], ["a subagent", AGENT]]) {
  test(`${who} that compacts gets the list again`, async () => {
    await clocksRule(work);

    assert.deepEqual(await rulesListedIn(await contextAtStart({ source: "compact", agent })), CLOCKS_LISTED);
  });
}

for (const [said, compacted, again] of [
  ["a Session that compacts while a subagent runs gets the rule again, and the subagent does not", {},
    { session: true, subagent: false, otherSubagent: false }],
  ["a subagent that compacts gets the rule again, and its Session and the other subagent do not", { agent: AGENT },
    { session: false, subagent: true, otherSubagent: false }],
]) {
  test(said, async () => {
    // Arrange
    const contexts = { session: {}, subagent: { agent: AGENT }, otherSubagent: { agent: "c3d4" } };
    await clocksRule(work);
    for (const who of Object.values(contexts)) await bringsTheRule(who);

    // Act
    await start({ source: "compact", ...compacted });

    // Assert
    const brought = {};
    for (const [name, who] of Object.entries(contexts)) brought[name] = await bringsTheRule(who);
    assert.deepEqual(brought, again);
  });
}

// No test can wait a month, so the state is given an old date.
async function stateGrowsOld() {
  const held = await readdir(machine, { recursive: true });
  for (const name of held) await utimes(join(machine, name), 0, 0);
}

test("a resumed Session does not get a rule again, however old its state is", async () => {
  await clocksRule(work);
  await bringsTheRule();
  await stateGrowsOld();

  await start({ source: "resume" });

  assert.equal(await bringsTheRule(), false);
});

for (const [said, arrange, starts, isRemoved] of [
  ["a Session that starts removes the state an old Session left", stateGrowsOld, {}, true],
  ["a Session that starts keeps the state of a Session that is not old", async () => {}, {}, false],
  ["a subagent that compacts removes no old state", stateGrowsOld, { source: "compact", agent: AGENT }, false],
]) {
  test(said, async () => {
    await clocksRule(work);
    await bringsTheRule({ session: OTHER_SESSION });
    await arrange();

    await start(starts);

    assert.equal(await bringsTheRule({ session: OTHER_SESSION }), isRemoved);
  });
}

const THE_REASON = /^The list of Path rules did not load: .+\n$/;

test("a fault in the list lets a Session start, with its other notices and the reason in the debug log", async () => {
  await sidecarSteering();
  await write(sidecar, RULES, "A file in place of the folder.\n");

  const ran = await start();

  assert.equal(ran.status, 0);
  assert.match(JSON.parse(ran.out).hookSpecificOutput.additionalContext, /WARNING: the team's rules did not load[^]+Sidecar Steering is on\./);
  assert.match(ran.err, THE_REASON);
});

test("a fault in the list lets a subagent start, with the reason in the debug log", async () => {
  await write(work, RULES, "A file in place of the folder.\n");

  const ran = await run(START, { ...identity({ agent: AGENT }), hook_event_name: "SubagentStart" });

  assert.deepEqual([ran.status, ran.out], [0, ""]);
  assert.match(ran.err, THE_REASON);
});

test("a state folder that cannot be read does not keep the list from a Session", async () => {
  await clocksRule(work);
  await write(machine, "sent-rules", "A file in place of the folder.\n");

  const ran = await start();

  assert.deepEqual([ran.status, await rulesListedIn(JSON.parse(ran.out).hookSpecificOutput.additionalContext)],
    [0, CLOCKS_LISTED]);
});
