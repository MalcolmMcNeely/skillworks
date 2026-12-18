import { resolve } from "node:path";
import { checkoutOf } from "../../checkouts/checkout.mjs";
import { withDrive } from "../../checkouts/drive-path.mjs";
import { baseName, GIT_OPTIONS_WITH_VALUE } from "../git-grammar.mjs";
import { pipelineAfterCd } from "../shell-read.mjs";

// A work tree that is not a folder of a checkout leaves no root on disk to read the paths from.
const OTHER_WORK_TREE = /^(?:--git-dir|--work-tree)(?:=|$)/;

// git reads each -C from the folder the one before it named.
function foldersOfOptions(options) {
  const folders = [];
  for (let i = 0; i < options.length && options[i].startsWith("-"); i += 1) {
    if (OTHER_WORK_TREE.test(options[i])) return undefined;
    if (options[i] === "-C") folders.push(options[i + 1]);
    if (GIT_OPTIONS_WITH_VALUE.has(options[i])) i += 1;
  }
  return folders.includes(undefined) ? undefined : folders;
}

const LIST_FORMATS = new Set(["--name-only", "--name-status"]);

// A list of files has no mark of its own in the output, so only a git command alone may say its output is one.
function listFormatOf(commands, args) {
  if (commands.length !== 1) return undefined;
  const endOfOptions = args.indexOf("--");
  return (endOfOptions < 0 ? args : args.slice(0, endOfOptions)).findLast((arg) => LIST_FORMATS.has(arg));
}

function gitRunIn(tool, command) {
  const pipeline = pipelineAfterCd(tool, command);
  if (pipeline === undefined) return undefined;
  const [name, ...args] = pipeline.commands[0] ?? [];
  if (name === undefined || baseName(name) !== "git") return undefined;
  const folders = foldersOfOptions(args);
  if (folders === undefined) return undefined;
  return { folders: [...pipeline.folders, ...folders], listFormat: listFormatOf(pipeline.commands, args) };
}

// Git writes its paths from the root of the checkout it ran in, wherever that is.
function checkoutGitRanIn(cwd, folders) {
  const ranIn = folders.reduce((from, folder) => resolve(from, withDrive(folder)), cwd);
  return checkoutOf(ranIn);
}

const DIFF_HEADER = /^diff --git ("?a\/.* "?b\/.*)$/;

// Git quotes each half on its own, and a half it leaves bare holds no quote mark, so a quoted half ends where its mark does.
const QUOTED_NEW = /^(?:"(?:[^"\\]|\\.)*"|[^"]*) ("b\/(?:[^"\\]|\\.)*")$/;

const QUOTED_OLD = /^"a\/(?:[^"\\]|\\.)*" (b\/.*)$/;

function newPathInHeader(paths) {
  const quotedNew = QUOTED_NEW.exec(paths)?.[1];
  if (quotedNew !== undefined) return unquoted(quotedNew).slice(2);
  const afterQuotedOld = QUOTED_OLD.exec(paths)?.[1];
  if (afterQuotedOld !== undefined) return afterQuotedOld.slice(2);
  // A path may hold " b/", so a header whose two halves are the same path is split down its middle.
  const half = (paths.length - 1) / 2;
  if (Number.isInteger(half) && paths.slice(2, half) === paths.slice(half + 3)) return paths.slice(half + 3);
  return paths.slice(paths.lastIndexOf(" b/") + 3);
}

// The lines between a header and its first --- or @@ say what happened to the file.
const ENTRY_END = /^(?:diff |--- |@@ |Binary files )/;

function entriesIn(lines) {
  const entries = [];
  let open = false;
  for (const line of lines) {
    const header = DIFF_HEADER.exec(line);
    if (header !== null) entries.push({ paths: header[1], extended: [] });
    if (header !== null || ENTRY_END.test(line)) open = header !== null;
    else if (open) entries.at(-1).extended.push(line);
  }
  return entries;
}

// A deletion cannot break a rule, and every rule sent takes room from the size limit.
function isDeletion({ extended }) {
  return extended.some((line) => line.startsWith("deleted file mode "));
}

const ESCAPES = { a: 7, b: 8, t: 9, n: 10, v: 11, f: 12, r: 13 };

// Git writes each byte of a mark it quotes as an octal escape, so the bytes are joined before they are read as UTF-8.
function unquoted(path) {
  if (!/^".*"$/.test(path)) return path;
  const bytes = [];
  for (const [, octal, letter, plain] of path.slice(1, -1).matchAll(/\\([0-7]{3})|\\(.)|([^\\]+)/gs)) {
    if (octal !== undefined) bytes.push(parseInt(octal, 8));
    else if (letter !== undefined) bytes.push(ESCAPES[letter] ?? letter.charCodeAt(0));
    else bytes.push(...Buffer.from(plain, "utf8"));
  }
  return Buffer.from(bytes).toString("utf8");
}

const RENAMED_TO = /^(?:rename|copy) to (.*)$/;

// The header can hold a path two ways, and a rename line holds only the new one.
function newPathOf({ paths, extended }) {
  const renamedTo = extended.map((line) => RENAMED_TO.exec(line)?.[1]).find((path) => path !== undefined);
  if (renamedTo !== undefined) return unquoted(renamedTo);
  return newPathInHeader(paths);
}

function filesADiffChanges(output) {
  return entriesIn(output.split(/\r?\n/)).filter((entry) => !isDeletion(entry)).map(newPathOf);
}

// Git quotes a path that holds a tab, so a tab on a status line always parts two fields.
const STATUS_LINE = /^([A-Z])[0-9]*\t(.*)$/;

function filesAListNames(output, format) {
  const lines = output.split(/\r?\n/).filter((line) => line !== "");
  if (format === "--name-only") return lines.map(unquoted);
  return lines
    .map((line) => STATUS_LINE.exec(line))
    .filter((status) => status !== null && status[1] !== "D")
    .map(([, , paths]) => unquoted(paths.split("\t").at(-1)));
}

// A diff touches only the files whose headers reached Claude. A list of files has no headers, so its format comes from the command.
export function gitShownFiles({ tool, command, cwd, output }) {
  const git = gitRunIn(tool, command);
  if (git === undefined) return undefined;
  const checkout = checkoutGitRanIn(cwd, git.folders);
  if (checkout === undefined || typeof output !== "string") return { checkout, files: [] };
  const listed = git.listFormat === undefined ? [] : filesAListNames(output, git.listFormat);
  return { checkout, files: [...filesADiffChanges(output), ...listed] };
}
