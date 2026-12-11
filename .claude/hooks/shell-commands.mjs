/**
 * The commands of a typed shell command line, for a PreToolUse hook that judges what a Bash or PowerShell call runs
 * (`no-git-stash.mjs`). Split at `;`, `&&`, `||` and newlines, quotes and heredocs kept whole; each git command with
 * the folder it runs in (a `cd <path>` before it, its own `git -C <path>`).
 *
 * A reader of typed text misses every shape it did not foresee: a single `|` does not end a command here (#4205). A
 * rule that can be judged by git itself is a git hook instead (the merge budget, `.githooks/commit-msg`, #4206).
 */
import path from "node:path";

/** Shell words of one command line, quotes removed. Enough for `git merge --no-ff -m "x" branch`. */
function words(line) {
  const found = [];
  const token = /"((?:[^"\\]|\\.)*)"|'([^']*)'|(\S+)/g;
  let match;
  while ((match = token.exec(line)) !== null) found.push(match[1] ?? match[2] ?? match[3]);
  return found;
}

const HEREDOC = /<<-?[ \t]*(['"]?)([A-Za-z_][A-Za-z0-9_]*)\1/y;

/** Reads the bodies of the `pending` heredocs from `text` at `at`, into each one's command; returns where it stopped. */
function readHeredocs(text, at, pending) {
  for (const { owner, word } of pending) {
    const body = [];
    while (at < text.length) {
      const end = text.indexOf("\n", at) < 0 ? text.length : text.indexOf("\n", at);
      const line = text.slice(at, end).replace(/\r$/, "");
      at = end + 1;
      if (line.trim() === word) break;
      body.push(line);
    }
    owner.body = body.join("\n");
  }
  return at;
}

/**
 * The commands of a command line, in order, as `{ text, body }`: split at `;`, `&&`, `||` and newlines outside quotes;
 * `text` without its heredoc opener, `body` the heredoc it reads, or null. A heredoc's lines belong to the command that
 * opened it, a backslash-newline joins two lines.
 */
function commands(command) {
  const text = command || "";
  const found = [];
  let current = { text: "", body: null };
  let pending = [];
  let quote = null;
  const finish = () => {
    if (current.text.trim()) found.push(current);
    current = { text: "", body: null };
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quote) {
      if (c === quote) quote = null;
      else if (c === "\\" && quote === '"' && i + 1 < text.length) current.text += text[i++];
      current.text += text[i];
      continue;
    }
    if (c === "'" || c === '"') {
      quote = c;
      current.text += c;
      continue;
    }
    if (c === "\\") {
      if (text.startsWith("\n", i + 1)) i += 1;
      else if (text.startsWith("\r\n", i + 1)) i += 2;
      else current.text += c + (text[++i] ?? "");
      continue;
    }
    if (text.startsWith("<<<", i)) {
      current.text += "<<<";
      i += 2;
      continue;
    }
    HEREDOC.lastIndex = i;
    const opener = HEREDOC.exec(text);
    if (opener) {
      pending.push({ owner: current, word: opener[2] });
      i += opener[0].length - 1;
      continue;
    }
    if (c === "\n" || c === ";" || text.startsWith("&&", i) || text.startsWith("||", i)) {
      if (c === "&" || c === "|") i += 1;
      finish();
      if (c === "\n" && pending.length) i = readHeredocs(text, i + 1, pending) - 1;
      if (c === "\n") pending = [];
      continue;
    }
    current.text += c;
  }
  finish();
  return found;
}

/** A Git Bash path (`/c/src/x`) as Windows names it (`c:/src/x`); any other path as it is. */
function nativePath(name) {
  return process.platform === "win32" ? name.replace(/^\/([A-Za-z])(\/|$)/, "$1:/") : name;
}

const LEADING = /^(?:[A-Za-z_][A-Za-z0-9_]*=.*|then|do|else|time|command|exec|!|\{|\()$/;
const GIT = /(^|[\\/])git(\.exe)?$/i;
const CD = new Set(["cd", "pushd", "set-location"]);
const GIT_VALUE_OPTIONS = new Set(["-c", "--git-dir", "--work-tree", "--namespace", "--config-env"]);

/**
 * The git commands of a command line, in order, as `{ sub, args, body, cwd }`: `cwd` the folder each runs in, from
 * `cwd` through each `cd <path>` before it and its own `git -C <path>`.
 */
export function gitCommands(command, cwd = ".") {
  const found = [];
  let here = path.resolve(cwd);
  for (const { text, body } of commands(command)) {
    const all = words(text);
    let k = 0;
    while (k < all.length && LEADING.test(all[k])) k++;
    const name = (all[k] ?? "").replace(/^\(+/, "");
    if (CD.has(name.toLowerCase())) {
      const to = all.slice(k + 1).find((a) => !a.startsWith("-"));
      if (to) here = path.resolve(here, nativePath(to));
      continue;
    }
    if (!GIT.test(name)) continue;
    let at = here;
    for (k += 1; k < all.length && all[k].startsWith("-"); k++) {
      if (all[k] === "-C") at = path.resolve(at, nativePath(all[++k] ?? "."));
      else if (GIT_VALUE_OPTIONS.has(all[k])) k++;
    }
    if (k < all.length) found.push({ sub: all[k], args: all.slice(k + 1), body, cwd: at });
  }
  return found;
}
