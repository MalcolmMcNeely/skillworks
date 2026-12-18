// Node reads the /c/ of a Git Bash path as a folder of the current drive.
export function withDrive(path) {
  return process.platform === "win32" ? path.replace(/^\/(?:cygdrive\/)?([a-z])\//i, "$1:/") : path;
}
