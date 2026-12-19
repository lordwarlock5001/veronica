'use strict';
// The tools the model can use. `prepare()` validates a call and describes it WITHOUT doing anything,
// so the agent can ask the user first. The returned `run()` performs it.

const vscode = require('vscode');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');
const { isProtected } = require('./permissions');
const { parseEditBlocks } = require('./parser');

const MAX_READ_CHARS = 20000;
const MAX_OUTPUT_CHARS = 12000;
const EXCLUDE = '**/{node_modules,.git,.venv,venv,__pycache__,dist,build,.next,coverage,.idea}/**';

/** An error whose message is meant for the model ("file not found", "SEARCH text not found"). */
class ToolError extends Error {}

const isOutside = (rel) => rel === '..' || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel);

function clip(text, max = MAX_OUTPUT_CHARS) {
  return text.length <= max ? text : `${text.slice(0, max)}\n… [${text.length - max} more characters cut]`;
}


/**
 * Applies one SEARCH/REPLACE block. Exact match first; failing that, a match that ignores
 * indentation and trailing spaces (small models often get those wrong), if it is unique.
 * Returns the new text, or {problem} describing why it could not be applied.
 */
function applyBlock(text, { search, replace }) {
  if (!search.trim()) return { problem: 'the SEARCH text is empty' };
  const exact = text.split(search).length - 1;
  if (exact === 1) return text.replace(search, () => replace);
  if (exact > 1) return { problem: `the SEARCH text appears ${exact} times; add more surrounding lines so it is unique` };

  const lines = text.split('\n');
  const want = search.split('\n').map((l) => l.trim());
  const hits = [];
  for (let i = 0; i + want.length <= lines.length; i++) {
    if (want.every((w, j) => lines[i + j].trim() === w)) hits.push(i);
  }
  if (hits.length !== 1) return { problem: hits.length ? `the SEARCH text matches ${hits.length} places` : 'the SEARCH text was not found' };
  lines.splice(hits[0], want.length, ...replace.split('\n'));
  return lines.join('\n');
}

/**
 * @param {{getConfig: () => object, output: import('vscode').OutputChannel}} deps
 */
function createTools({ getConfig, output }) {
  function workspaceRoot() {
    const folder = vscode.workspace.workspaceFolders?.[0];
    if (!folder) throw new ToolError('No folder is open in VS Code, so there is no workspace to work in.');
    return folder.uri.fsPath;
  }

  /** Resolves a model-supplied path and refuses anything outside the workspace or protected. */
  function resolve(input) {
    if (typeof input !== 'string' || !input.trim()) throw new ToolError('The "path" attribute is missing.');
    const root = workspaceRoot();
    const abs = path.resolve(root, input.trim());
    const rel = path.relative(root, abs);
    if (isOutside(rel)) throw new ToolError(`"${input}" is outside the workspace. Only files inside the project can be used.`);

    // A symlink inside the workspace must not lead out of it.
    let probe = abs;
    while (!fs.existsSync(probe)) probe = path.dirname(probe);
    if (isOutside(path.relative(fs.realpathSync(root), fs.realpathSync(probe)))) {
      throw new ToolError(`"${input}" resolves outside the workspace.`);
    }

    const posix = rel.split(path.sep).join('/');
    if (isProtected(posix, getConfig().protectedFiles)) {
      throw new ToolError(`"${posix}" is protected (veronica.protectedFiles), so it can't be read or changed.`);
    }
    return { abs, rel: posix || '.', uri: vscode.Uri.file(abs) };
  }

  async function readText(uri) {
    try {
      return (await vscode.workspace.openTextDocument(uri)).getText();
    } catch {
      throw new ToolError(`Can't read "${vscode.workspace.asRelativePath(uri)}" as a text file (missing, binary or too large).`);
    }
  }

  const exists = (abs) => fs.existsSync(abs);

  // A wrong path is the most common model mistake, so suggest files with the same name.
  async function missingFile(rel) {
    const base = path.posix.basename(rel);
    const found = await vscode.workspace.findFiles(`**/${base}`, EXCLUDE, 8);
    const root = workspaceRoot();
    const options = found
      .map((u) => path.relative(root, u.fsPath).split(path.sep).join('/'))
      .filter((p) => !isProtected(p, getConfig().protectedFiles));
    return options.length
      ? `"${rel}" does not exist. Files named "${base}": ${options.join(', ')}. Use one of these exact paths.`
      : `"${rel}" does not exist. Use list_files or search to find the right path.`;
  }

  async function writeFile(uri, content) {
    await vscode.workspace.fs.createDirectory(vscode.Uri.file(path.dirname(uri.fsPath)));
    const edit = new vscode.WorkspaceEdit();
    if (exists(uri.fsPath)) {
      const doc = await vscode.workspace.openTextDocument(uri);
      edit.replace(uri, doc.validateRange(new vscode.Range(0, 0, doc.lineCount, 0)), content);
    } else {
      edit.createFile(uri, { ignoreIfExists: true });
      edit.insert(uri, new vscode.Position(0, 0), content);
    }
    if (!(await vscode.workspace.applyEdit(edit))) throw new ToolError('VS Code could not apply the change.');
    await (await vscode.workspace.openTextDocument(uri)).save();
  }

  function runCommand(command, signal) {
    const { commandTimeoutSeconds: timeout } = getConfig();
    return new Promise((resolveRun) => {
      const child = spawn(command, { cwd: workspaceRoot(), shell: true, detached: process.platform !== 'win32' });
      let out = '';
      let done = false;
      const append = (chunk) => {
        const text = chunk.toString();
        output.append(text);
        if (out.length < MAX_OUTPUT_CHARS * 2) out += text;
      };
      const kill = () => {
        try {
          if (process.platform === 'win32') child.kill();
          else process.kill(-child.pid, 'SIGTERM');
        } catch {
          // Already gone.
        }
      };
      const finish = (text) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        signal?.removeEventListener('abort', onAbort);
        resolveRun(text);
      };
      const onAbort = () => {
        kill();
        finish(`${clip(out)}\n[stopped by the user]`);
      };
      const timer = setTimeout(() => {
        kill();
        finish(`${clip(out)}\n[killed after ${timeout}s without finishing]`);
      }, timeout * 1000);
      signal?.addEventListener('abort', onAbort);

      output.appendLine(`\n$ ${command}`);
      child.stdout.on('data', append);
      child.stderr.on('data', append);
      child.on('error', (error) => finish(`Could not start the command: ${error.message}`));
      child.on('close', (code) => finish(`${clip(out).trimEnd() || '(no output)'}\n[exit code ${code}]`));
    });
  }

  const prepared = {
    read(title, run) {
      return { category: 'read', title, run };
    },
  };

  async function prepare({ name, args, body }) {
    switch (name) {
      case 'read_file': {
        const { abs, rel, uri } = resolve(args.path);
        return prepared.read(`Read ${rel}`, async () => {
          if (!exists(abs)) throw new ToolError(await missingFile(rel));
          const lines = (await readText(uri)).split('\n');
          const from = Math.max(1, parseInt(args.start_line ?? '1', 10) || 1);
          const to = Math.min(lines.length, parseInt(args.end_line ?? `${lines.length}`, 10) || lines.length);
          const chunk = lines.slice(from - 1, to).join('\n');
          const header = `${rel} (lines ${from}-${to} of ${lines.length})`;
          return `${header}\n${clip(chunk, MAX_READ_CHARS)}`;
        });
      }

      case 'list_files': {
        const { abs, rel } = resolve(args.path || '.');
        return prepared.read(`List ${rel}`, async () => {
          if (!exists(abs)) throw new ToolError(`"${rel}" does not exist.`);
          const files = await vscode.workspace.findFiles(new vscode.RelativePattern(abs, '**/*'), EXCLUDE, 400);
          const root = workspaceRoot();
          const names = files
            .map((u) => path.relative(root, u.fsPath).split(path.sep).join('/'))
            .filter((p) => !isProtected(p, getConfig().protectedFiles))
            .sort();
          return names.length ? names.join('\n') : '(no files)';
        });
      }

      case 'search': {
        if (!args.pattern) throw new ToolError('The "pattern" attribute is missing.');
        const { abs, rel } = resolve(args.path || '.');
        return prepared.read(`Search "${args.pattern}" in ${rel}`, async () => {
          let re;
          try {
            re = new RegExp(args.pattern, 'i');
          } catch {
            re = new RegExp(args.pattern.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i');
          }
          const files = await vscode.workspace.findFiles(new vscode.RelativePattern(abs, '**/*'), EXCLUDE, 3000);
          const root = workspaceRoot();
          const hits = [];
          for (const file of files) {
            if (hits.length >= 100) break;
            const r = path.relative(root, file.fsPath).split(path.sep).join('/');
            if (isProtected(r, getConfig().protectedFiles)) continue;
            let text;
            try {
              if (fs.statSync(file.fsPath).size > 1_000_000) continue;
              text = fs.readFileSync(file.fsPath, 'utf8');
            } catch {
              continue;
            }
            if (text.includes('\0')) continue;
            text.split('\n').some((line, i) => {
              if (re.test(line)) hits.push(`${r}:${i + 1}: ${line.trim().slice(0, 200)}`);
              return hits.length >= 100;
            });
          }
          return hits.length ? hits.join('\n') : 'No matches.';
        });
      }

      case 'get_diagnostics': {
        const target = args.path ? resolve(args.path) : null;
        return prepared.read(target ? `Diagnostics for ${target.rel}` : 'Diagnostics for the workspace', async () => {
          const root = workspaceRoot();
          const lines = [];
          for (const [uri, list] of vscode.languages.getDiagnostics()) {
            if (uri.scheme !== 'file') continue;
            if (target && uri.fsPath !== target.abs) continue;
            const r = path.relative(root, uri.fsPath);
            if (isOutside(r)) continue;
            for (const d of list) {
              if (d.severity > vscode.DiagnosticSeverity.Warning) continue;
              const level = d.severity === vscode.DiagnosticSeverity.Error ? 'error' : 'warning';
              lines.push(`${r.split(path.sep).join('/')}:${d.range.start.line + 1}: ${level}: ${d.message}`);
            }
          }
          return lines.length ? lines.slice(0, 100).join('\n') : 'No errors or warnings.';
        });
      }

      case 'write_file': {
        const { abs, rel, uri } = resolve(args.path);
        const before = exists(abs) ? await readText(uri) : null;
        return {
          category: 'write',
          title: `${before === null ? 'Create' : 'Overwrite'} ${rel}`,
          detail: `${body.split('\n').length} lines`,
          diff: { path: rel, before: before ?? '', after: body },
          run: async () => {
            await writeFile(uri, body);
            return `${before === null ? 'Created' : 'Wrote'} ${rel}.`;
          },
        };
      }

      case 'edit_file': {
        const { abs, rel, uri } = resolve(args.path);
        if (!exists(abs)) throw new ToolError(`"${rel}" does not exist. Use write_file to create it.`);
        const before = await readText(uri);
        const blocks = parseEditBlocks(body);
        if (!blocks.length) {
          throw new ToolError(
            `No SEARCH/REPLACE block found in the tool body. Current content of ${rel}:\n${clip(before, 6000)}\n\n` +
              `Write the tool again with this shape, copying the SEARCH lines exactly from the content above:\n` +
              `<tool name="edit_file" path="${rel}">\n<<<<<<< SEARCH\n(old lines)\n=======\n(new lines)\n>>>>>>> REPLACE\n</tool>\n` +
              `Or, for a small file, use write_file with the complete corrected content.`,
          );
        }
        let after = before;
        blocks.forEach((b, i) => {
          const next = applyBlock(after, b);
          if (typeof next !== 'string') {
            throw new ToolError(
              `Block ${i + 1}: ${next.problem} in ${rel}. Current content:\n${clip(before, 6000)}\n\n` +
                `Copy the SEARCH lines exactly from it, or use write_file with the complete corrected content.`,
            );
          }
          after = next;
        });
        return {
          category: 'write',
          title: `Edit ${rel}`,
          detail: `${blocks.length} change${blocks.length === 1 ? '' : 's'}`,
          diff: { path: rel, before, after },
          run: async () => {
            await writeFile(uri, after);
            return `Edited ${rel} (${blocks.length} change${blocks.length === 1 ? '' : 's'}).`;
          },
        };
      }

      case 'run_command': {
        const command = body.trim();
        if (!command) throw new ToolError('The command is empty. Put it between <tool name="run_command"> and </tool>.');
        workspaceRoot();
        return {
          category: 'command',
          title: 'Run command',
          detail: command,
          command,
          run: (signal) => runCommand(command, signal),
        };
      }

      default:
        throw new ToolError(
          `Unknown tool "${name}". Available: read_file, list_files, search, get_diagnostics, write_file, edit_file, run_command.`,
        );
    }
  }

  return { prepare, workspaceRoot };
}

module.exports = { createTools, ToolError, clip };
