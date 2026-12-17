import { text } from "node:stream/consumers";
import { loopFileInBoth, sidecarSteering } from "../layers/steering-folder.mjs";
import { rulesFault } from "../sidecar/rules-load.mjs";
import { mergeSharedSettings, sharedSettingsText } from "./shared-settings.mjs";
import { pullSteering } from "./steering-pull.mjs";

try {
  const payload = JSON.parse(await text(process.stdin));
  const where = typeof payload.cwd === "string" ? payload.cwd : process.cwd();
  const sidecar = sidecarSteering(where);
  if (sidecar !== undefined) {
    const settingsBefore = sharedSettingsText(sidecar);
    // Claude Code reads the instruction files again after this hook ends, so pulled rules reach this same Session.
    const pullFault = await pullSteering(sidecar);
    const settingsAfter = sharedSettingsText(sidecar);
    const settings = settingsAfter === undefined || settingsAfter === settingsBefore
      ? {}
      : mergeSharedSettings(where, sidecar);
    const inBoth = loopFileInBoth(where);
    const faults = [pullFault, settings.warning, rulesFault(where, sidecar)].filter(Boolean).map((fault) => `WARNING: ${fault}`);
    const notices = [
      ...faults,
      inBoth === undefined ? undefined : `WARNING: ${inBoth} Preflight stops every run until you do.`,
      settings.said,
    ].filter(Boolean);
    const noticeText = notices.map((said) => `${said}\n\n`).join("");
    const context =
      `${noticeText}Sidecar Steering is on. The Steering sits in the Sidecar at ${sidecar.replaceAll("\\", "/")}, and not in ` +
      "the repo. Read each Steering file with steering-file.";
    const answer = { hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: context } };
    // The context reaches only the model, and the person has to act on a fault or a settings change.
    const toPerson = [...faults, settings.said].filter(Boolean);
    if (toPerson.length > 0) answer.systemMessage = toPerson.join("\n");
    process.stdout.write(JSON.stringify(answer));
  }
} catch {
  // A Session must start even when the Sidecar cannot be read.
}
