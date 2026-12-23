// Only a command that is plainly one read of one file, or one pipeline after at most one cd, counts, so any other mark with a meaning of its own ends the parse.

import { homedir } from "node:os";

const BASH = {
  word: /(?!#|~(?!\/))(?:'[^']*'|"(?:[^"\\$`]|\\[^])*"|\\[^\r\n]|[^\s'"\\$`;&|<>(){}*?[\]])+/,
  quoted: /'([^']*)'|"((?:[^"\\]|\\[^])*)"|\\([^])/g,
  plain: (_, literal, expandable, escaped) =>
    literal ?? expandable?.replace(/\\(?:\n|([$`"\\]))/g, "$1") ?? escaped,
};

// Without the lookaheads, a row of quotes splits in so many ways that a failed match never ends.
const POWERSHELL_QUOTED = /'(?:[^']|'')*'(?!')|"(?:[^"`$]|""|`[^A-Za-z0-9])*"(?!")/.source;

const POWERSHELL_BARE = /[^\s'"`$;&|<>(){},]|`[^\r\nA-Za-z0-9]/.source;

const POWERSHELL = {
  // PowerShell ends a word that opens with a quote at the closing one, and joins a quote that comes later.
  word: new RegExp(`(?![#@]|~(?![\\\\/]))(?:${POWERSHELL_QUOTED}|(?:${POWERSHELL_BARE})(?:${POWERSHELL_BARE}|${POWERSHELL_QUOTED})*)`),
  quoted: /'((?:[^']|'')*)'|"((?:[^"`]|""|`[^])*)"|`([^])/g,
  plain: (_, literal, expandable, escaped) =>
    literal?.replaceAll("''", "'") ?? expandable?.replace(/`([^])|""/g, (pair, kept) => kept ?? '"') ?? escaped,
};

const PATH_PARAMETERS = new Set(["-path", "-literalpath", "-pspath", "-lp"]);

const SWITCHES = new Set(["-raw", "-wait", "-force", "-asbytestream"]);

const VALUED_PARAMETERS = new Set([
  "-totalcount", "-first", "-head", "-tail", "-last", "-readcount", "-encoding", "-delimiter", "-stream",
  "-erroraction", "-ea",
]);

const WILDCARD = /[*?[\]]/;

const VALUED_OPTIONS = {
  cat: { letters: "", names: [] },
  head: { letters: "nc", names: ["--lines", "--bytes"] },
  tail: { letters: "ncs", names: ["--lines", "--bytes", "--sleep-interval", "--pid", "--max-unchanged-stats"] },
};

const PIPE = /^\|(?!\|)[ \t]*/;

function valueOf(raw, { quoted, plain }) {
  const value = raw.replace(quoted, plain);
  return /^~[\\/]/.test(raw) ? homedir() + value.slice(1) : value;
}

function pipelineIn(command, { word, quoted, plain }) {
  const next = new RegExp(`^(${word.source})(?:[ \\t]+|$|(?=\\|))`);
  const commands = [[]];
  let rest = command.trim();
  while (rest !== "") {
    const piped = PIPE.exec(rest);
    if (piped !== null) {
      if (commands.at(-1).length === 0) return [];
      commands.push([]);
      rest = rest.slice(piped[0].length);
      continue;
    }
    const found = next.exec(rest);
    if (found === null) return [];
    commands.at(-1).push(valueOf(found[1], { quoted, plain }));
    rest = rest.slice(found[0].length);
  }
  return commands.at(-1).length === 0 ? [] : commands;
}

function wordsIn(command, grammar) {
  const commands = pipelineIn(command, grammar);
  return commands.length === 1 ? commands[0] : [];
}

function cdOf({ word }) {
  return new RegExp(`^cd[ \\t]+(${word.source})[ \\t]*&&[ \\t]*`);
}

const SHELLS = {
  Bash: { grammar: BASH, cd: cdOf(BASH) },
  PowerShell: { grammar: POWERSHELL, cd: cdOf(POWERSHELL) },
};

// cd - or an option would move git to a folder this parse cannot know.
function cdBefore(command, { grammar, cd: cdPattern }) {
  const cd = cdPattern.exec(command.trim());
  if (cd === null) return { folders: [], rest: command };
  const folder = valueOf(cd[1], grammar);
  return folder.startsWith("-") ? undefined : { folders: [folder], rest: command.trim().slice(cd[0].length) };
}

export function pipelineAfterCd(tool, command) {
  if (!Object.hasOwn(SHELLS, tool) || typeof command !== "string") return undefined;
  const shell = SHELLS[tool];
  const moved = cdBefore(command, shell);
  if (moved === undefined) return undefined;
  return { folders: moved.folders, commands: pipelineIn(moved.rest, shell.grammar) };
}

function takesNext(option, { letters, names }) {
  if (option.startsWith("--")) return names.includes(option);
  const valued = [...option].findIndex((letter) => letters.includes(letter));
  return valued === option.length - 1;
}

function filesNamed(args, valued) {
  const files = [];
  for (let i = 0; i < args.length; i += 1) {
    if (args[i] === "--") return [...files, ...args.slice(i + 1)];
    if (!args[i].startsWith("-")) files.push(args[i]);
    else if (takesNext(args[i], valued)) i += 1;
  }
  return files;
}

// A parameter not known here, such as -Filter, can change which files are read.
function filesOfGetContent(args) {
  const files = [];
  for (let i = 0; i < args.length; i += 1) {
    const [, parameter, joined] = /^(-[a-z]+)(?::([^]*))?$/i.exec(args[i]) ?? [];
    const name = parameter?.toLowerCase();
    if (SWITCHES.has(name)) continue;
    const takesPath = name === undefined || PATH_PARAMETERS.has(name);
    if (!takesPath && !VALUED_PARAMETERS.has(name)) return [];
    const value = name === undefined ? args[i] : joined || args[(i += 1)];
    if (!takesPath) continue;
    // PowerShell expands a wildcard in a quoted path too, and only a literal path keeps it as it is.
    if (value === undefined || ((name === undefined || name === "-path") && WILDCARD.test(value))) return [];
    files.push(value);
  }
  return files;
}

function filesReadInPowerShell([typed = "", ...args]) {
  const name = typed.toLowerCase();
  // PowerShell has cat as another name for Get-Content on Windows alone.
  if (name === "get-content" || (name === "cat" && process.platform === "win32")) return filesOfGetContent(args);
  return args.some((arg) => WILDCARD.test(arg)) ? [] : filesOfCatHeadOrTail([name, ...args]);
}

function filesOfCatHeadOrTail([name = "", ...args]) {
  return Object.hasOwn(VALUED_OPTIONS, name) ? filesNamed(args, VALUED_OPTIONS[name]) : [];
}

// The path starts at the root of the Steering, and not at the folder the command runs in.
export function steeringFileReadBy(tool, command) {
  if (typeof command !== "string") return undefined;
  const [name, path, ...more] = wordsIn(command, tool === "PowerShell" ? POWERSHELL : BASH);
  return name === "steering-file" && more.length === 0 ? path : undefined;
}

export function fileReadBy(tool, command) {
  if (typeof command !== "string") return undefined;
  const files = tool === "PowerShell"
    ? filesReadInPowerShell(wordsIn(command, POWERSHELL))
    : filesOfCatHeadOrTail(wordsIn(command, BASH));
  return files.length === 1 ? files[0] : undefined;
}
