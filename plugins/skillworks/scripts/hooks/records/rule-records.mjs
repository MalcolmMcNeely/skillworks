import { spawn } from "node:child_process";
import { join, resolve } from "node:path";

const SENDER = join(import.meta.dirname, "..", "..", "session-watch.mjs");

// All keys but given are the ones a Load from Claude Code has, so one query reads both.
function loadOf(payload, { path, globs, triggerFilePath, given }) {
  return {
    session_id: payload.session_id,
    transcript_path: payload.transcript_path,
    cwd: payload.cwd,
    prompt_id: payload.prompt_id,
    agent_id: payload.agent_id,
    agent_type: payload.agent_type,
    hook_event_name: "InstructionsLoaded",
    file_path: resolve(path),
    memory_type: "Project",
    load_reason: "path_glob_match",
    globs,
    trigger_file_path: triggerFilePath,
    given,
  };
}

function say(fault) {
  process.stderr.write(`The records of the Path rules were not sent: ${fault.message}\n`);
}

export function sendRuleRecords(payload, rules) {
  if (!process.env.OTEL_EXPORTER_OTLP_ENDPOINT) return;
  try {
    // Claude Code waits for this hook to end, so a process that outlives it waits for the store instead.
    const sender = spawn(process.execPath, [SENDER], {
      // A process that stays in a worktree stops Windows from removing it.
      cwd: import.meta.dirname,
      detached: true,
      stdio: ["pipe", "ignore", "ignore"],
      windowsHide: true,
    });
    sender.on("error", say);
    sender.stdin.on("error", say);
    sender.stdin.end(JSON.stringify(rules.map((rule) => loadOf(payload, rule))));
    sender.unref();
  } catch (fault) {
    say(fault);
  }
}
