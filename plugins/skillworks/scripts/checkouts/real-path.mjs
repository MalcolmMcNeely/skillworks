import { realpathSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";

// One file can be named through a link or in another letter case, and only its real path compares.
export function realPath(path) {
  const whole = resolve(path);
  try {
    return realpathSync.native(whole);
  } catch {
    // A new file has no real path yet, and Windows cannot resolve any path on some virtual drives.
    const folder = dirname(whole);
    return folder === whole ? whole : join(realPath(folder), basename(whole));
  }
}
