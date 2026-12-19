'use strict';
// The permission rules. Pure functions (no VS Code API) so they can be unit-tested.
//
//   reads    : allowed inside the workspace, except protected files.
//   writes   : ask, unless the user turned on auto-approve for edits.
//   commands : deny list always wins (never asked), then the allow list runs without asking
//              (only for simple commands), everything else asks.
//
// This is a guard rail against an over-eager model, not a sandbox: an approved command runs
// with the user's own rights.

function escapeRe(s) {
  return s.replace(/[.+^${}()|[\]\\?*]/g, '\\$&');
}

/** File glob: `*` stays inside one folder, `**` crosses folders. */
function pathGlob(glob) {
  let re = '';
  for (let i = 0; i < glob.length; i++) {
    const c = glob[i];
    if (c === '*' && glob[i + 1] === '*') {
      if (glob[i + 2] === '/') {
        re += '(?:.*/)?';
        i += 2;
      } else {
        re += '.*';
        i += 1;
      }
    } else if (c === '*') re += '[^/]*';
    else if (c === '?') re += '[^/]';
    else re += escapeRe(c);
  }
  return new RegExp(`^${re}$`);
}

/** Command glob: `*` matches anything, including spaces. */
function commandGlob(glob) {
  return new RegExp(`^${glob.split('*').map(escapeRe).join('.*')}$`, 's');
}

/** `rel` is a workspace-relative path with forward slashes. */
function isProtected(rel, patterns = []) {
  const clean = rel.replace(/^\.\//, '');
  const base = clean.split('/').pop();
  return patterns.some((p) => {
    const re = pathGlob(p);
    return re.test(clean) || (!p.includes('/') && re.test(base));
  });
}

const META = /[;&|`$<>(){}\\\n\r]/;

/** Pieces of a shell line, split at the characters that chain or nest commands. */
function segments(command) {
  return command
    .split(/&&|\|\||[;|&\n\r`()]|\$\(/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function normalize(command) {
  return command.trim().replace(/\s+/g, ' ');
}

/**
 * @returns {{action: 'deny'|'allow'|'ask', reason?: string}}
 */
function decideCommand(command, { allow = [], deny = [] } = {}) {
  const cmd = normalize(command);
  if (!cmd) return { action: 'deny', reason: 'The command is empty.' };

  const denyRes = deny.map(commandGlob);
  const parts = [cmd, ...segments(cmd)];
  for (const part of parts) {
    const i = denyRes.findIndex((re) => re.test(part));
    if (i !== -1) return { action: 'deny', reason: `Blocked by the deny list (${deny[i]}).` };
  }

  // Auto-approve only plain commands; anything that chains, pipes or redirects is asked about.
  if (!META.test(cmd) && allow.some((p) => commandGlob(p).test(cmd))) return { action: 'allow' };
  return { action: 'ask' };
}

module.exports = { isProtected, decideCommand, segments, pathGlob, commandGlob };
