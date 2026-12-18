import { text } from "node:stream/consumers";
import { loopFileInBoth, sidecarSteering } from "../layers/steering-folder.mjs";
import { rulesFault } from "../sidecar/rules-load.mjs";
import { keepTeamFolders, teamPluginFault } from "../sidecar/team-plugin.mjs";
import { MOST_CHARACTERS } from "../steering/rules/sent-text.mjs";
import { forgetGivenRules, removeOldState } from "./given-rules.mjs";
import { pathRuleList, sessionPathRules, sizeWarnings } from "./session-rules.mjs";
import { mergeSharedSettings, sharedSettingsText } from "./shared-settings.mjs";
import { pullSteering, teamPluginTree } from "./steering-pull.mjs";

const BETWEEN = "\n\n";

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
  const teamBefore = teamPluginTree(sidecar);
  // Claude Code reads the instruction files again after this hook ends, so pulled rules reach this same Session.
  const pullFault = await pullSteering(sidecar);
  const settingsAfter = sharedSettingsText(sidecar);
  // Claude Code finds its skills before this hook ends, so a pulled Team skill would wait for the next Session.
  const reloadSkills = teamPluginTree(sidecar) !== teamBefore;
  await orReason("The Team plugin's skills and commands folders were not made", () => keepTeamFolders(sidecar));
  const settings = settingsAfter === undefined || settingsAfter === settingsBefore
    ? {}
    : mergeSharedSettings(where, sidecar);
  const inBoth = loopFileInBoth(where);
  const faults = [pullFault, settings.warning, rulesFault(where, sidecar), teamPluginFault(where, sidecar)]
    .filter(Boolean).map((fault) => `WARNING: ${fault}`);
  const toModel = [
    ...faults,
    inBoth === undefined ? undefined : `WARNING: ${inBoth} Preflight stops every run until you do.`,
    settings.said,
    `Sidecar Steering is on. The Steering sits in the Sidecar at ${sidecar.replaceAll("\\", "/")}, and not in ` +
      "the repo. Read each Steering file with steering-file.",
  ];
  // The context reaches only the model, and the person has to act on a fault or a settings change.
  return { toModel, toPerson: [...faults, settings.said].filter(Boolean), reloadSkills };
}

function roomAfter(notices) {
  return MOST_CHARACTERS - notices.filter(Boolean).map((said) => said + BETWEEN).join("").length;
}

async function answerTo(payload) {
  const { hook_event_name: event, source, agent_id: agent } = payload;
  const where = typeof payload.cwd === "string" ? payload.cwd : process.cwd();
  if (source === "compact") {
    await orReason("The Path rules given before the compaction were not forgotten", () => forgetGivenRules(payload));
  }
  // Claude Code fires SessionStart inside a subagent too, once that subagent compacts.
  const isSession = event === "SessionStart" && agent === undefined;
  if (isSession) await orReason("The state of old Sessions was not removed", () => removeOldState(payload));
  const { toModel = [], toPerson = [], reloadSkills = false } =
    (isSession && await orReason("The Sidecar's Steering was not read", () => pullSidecar(where))) || {};
  // The rules are read last, so the list holds the ones the pull brought.
  const { warnings, list } = (await orReason("The list of Path rules did not load", () => {
    const given = sessionPathRules(where);
    // Half, so the warnings never push out the list.
    const ofSize = isSession ? sizeWarnings(given, roomAfter(toModel) / 2) : undefined;
    return { warnings: ofSize, list: pathRuleList(given, roomAfter([...toModel, ofSize])) };
  })) || {};
  const context = [...toModel, warnings, list].filter(Boolean).join(BETWEEN);
  if (context === "") return undefined;
  const said = [...toPerson, warnings].filter(Boolean);
  return {
    hookSpecificOutput: {
      hookEventName: event,
      additionalContext: context,
      ...(reloadSkills ? { reloadSkills: true } : {}),
    },
    ...(said.length > 0 ? { systemMessage: said.join("\n") } : {}),
  };
}

await orReason("The Steering did not load", async () => {
  const answer = await answerTo(JSON.parse(await text(process.stdin)));
  if (answer !== undefined) process.stdout.write(JSON.stringify(answer));
});
