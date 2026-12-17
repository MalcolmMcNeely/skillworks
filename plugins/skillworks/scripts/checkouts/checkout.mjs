// A hook runs on every file tool call, and on Windows a git process costs more than all the rest of it.

import { existsSync, readFileSync, statSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { realPath } from "./real-path.mjs";

function gitFolderOf(root) {
  const mark = join(root, ".git");
  if (statSync(mark).isDirectory()) return mark;
  const named = /^gitdir: (.+)$/m.exec(readFileSync(mark, "utf8"))?.[1];
  if (named === undefined) throw new Error(`${mark} names no git folder`);
  return resolve(root, named.trim());
}

// Every worktree of one clone shares this folder, so it tells one repo from another.
function sharedFolderOf(gitFolder) {
  const named = join(gitFolder, "commondir");
  return realPath(existsSync(named) ? resolve(gitFolder, readFileSync(named, "utf8").trim()) : gitFolder);
}

export function checkoutOf(where) {
  let root = realPath(where);
  while (!existsSync(join(root, ".git"))) {
    if (dirname(root) === root) return undefined;
    root = dirname(root);
  }
  const repo = sharedFolderOf(gitFolderOf(root));
  // A bare repo has no main checkout, and git names the repo's own folder in its place.
  return { root, repo, main: basename(repo) === ".git" ? dirname(repo) : repo };
}
