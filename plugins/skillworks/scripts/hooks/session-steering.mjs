import { text } from "node:stream/consumers";
import { loopFileInBoth, sidecarSteering } from "../layers/steering-folder.mjs";
import { rulesFault } from "../sidecar/rules-load.mjs";
import { forgetSentRules, removeOldState } from "./sent-rules.mjs";
import { pathRuleList } from "./session-rules.mjs";
import { mergeSharedSettings, sharedSettingsText } from "./shared-settings.mjs";
import { pullSteering } from "./steering-pull.mjs";

// One part that fails must not take the others with it, and Claude Code writes stderr to its debug log.
async function orReason(what, part) {
  try {
    return await part();
  } catch (fault) {
    process.stderr.write(`${what}: ${fault.message}\n`);
    return undefined;
  }
}

async function pullSidecar(where) {
  const sidecar = sidecarSteering(where);
  if (sidecar === undefined) return undefined;
  const settingsBefore = sharedSettingsText(sidecar);
  // Claude Code reads the instruction files again after this hook ends, so pulled rules reach this same Session.
  const pullFault = await pullSteering(sidecar);
  const settingsAfter = sharedSettingsText(sidecar);
  const settings = settingsAfter === undefined || settingsAfter === settingsBefore
    ? {}
    : mergeSharedSettings(where, sidecar);
  const inBoth = loopFileInBoth(where);
  const faults = [pullFault, settings.warning, rulesFault(where, sidecar)].filter(Boolean).map((fault) => `WARNING: ${fault}`);
  const toModel = [
    ...faults,
    inBoth === undefined ? undefined : `WARNING: ${inBoth} Preflight stops every run until you do.`,
    settings.said,
    `Sidecar Steering is on. The Steering sits in the Sidecar at ${sidecar.replaceAll("\\", "/")}, and not in ` +
      "the repo. Read each Steering file with steering-file.",
  ];
  // The context reaches only the model, and the person has to act on a fault or a settings change.
  return { toModel, toPerson: [...faults, settings.said].filter(Boolean) };
}

async function answerTo(payload) {
  const { hook_event_name: event, source, agent_id: agent } = payload;
  const where = typeof payload.cwd === "string" ? payload.cwd : process.cwd();
  if (source === "compact") {
    await orReason("The Path rules sent before the compaction were not forgotten", () => forgetSentRules(payload));
  }
  // Claude Code fires SessionStart inside a subagent too, once that subagent compacts.
  const isSession = event === "SessionStart" && agent === undefined;
  if (isSession) await orReason("The state of old Sessions was not removed", () => removeOldState(payload));
  const { toModel = [], toPerson = [] } =
    (isSession && await orReason("The Sidecar's Steering was not read", () => pullSidecar(where))) || {};
  // The list comes last, so it holds the rules the pull brought.
  const list = await orReason("The list of Path rules did not load", () => pathRuleList(where));
  const context = [...toModel, list].filter(Boolean).join("\n\n");
  if (context === "") return undefined;
  return {
    hookSpecificOutput: { hookEventName: event, additionalContext: context },
    ...(toPerson.length > 0 ? { systemMessage: toPerson.join("\n") } : {}),
  };
}

await orReason("The Steering did not load", async () => {
  const answer = await answerTo(JSON.parse(await text(process.stdin)));
  if (answer !== undefined) process.stdout.write(JSON.stringify(answer));
});
