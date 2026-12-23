import { execFileSync, spawn } from "node:child_process";
import { mkdir, mkdtemp, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

export function git(where, ...args) {
  return execFileSync("git", ["-C", where, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", ...args],
    { encoding: "utf8", stdio: "pipe" });
}

export function repoAt(path) {
  execFileSync("git", ["init", "--quiet", path]);
  git(path, "commit", "--quiet", "--allow-empty", "-m", "Base");
}

export async function repoWithWorktree(prefix) {
  const temp = await mkdtemp(join(tmpdir(), prefix));
  const work = join(temp, "work");
  const nested = join(work, ".spec-loop", "nested", "job");
  repoAt(work);
  git(work, "worktree", "add", "--quiet", "-b", "job", nested);
  return { temp, work, nested, sidecar: join(temp, "work-skillworks"), machine: join(temp, "machine") };
}

export async function write(root, name, text = "x\n") {
  const path = join(root, name);
  await mkdir(dirname(path), { recursive: true });
  await writeFile(path, text);
  return path;
}

export function startHook(script, { cwd, marks, args = [], given = [], stdio = "pipe" }) {
  const child = spawn(process.execPath, [...args, script, ...given], { cwd, env: { ...process.env, ...marks }, stdio });
  let out = "";
  let err = "";
  child.stdout.on("data", (chunk) => (out += chunk));
  child.stderr.on("data", (chunk) => (err += chunk));
  const ended = new Promise((done, fail) => {
    child.on("error", fail);
    child.on("close", (status) => done({ status, out, err }));
  });
  return { child, ended };
}
