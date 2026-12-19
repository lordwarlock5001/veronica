'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { isProtected, decideCommand } = require('../src/permissions');
const pkg = require('../package.json').contributes.configuration.properties;

const allow = pkg['veronica.commands.allow'].default;
const deny = pkg['veronica.commands.deny'].default;
const protectedFiles = pkg['veronica.protectedFiles'].default;
const decide = (c) => decideCommand(c, { allow, deny }).action;

test('protected files', () => {
  for (const p of ['.env', 'api/.env', '.env.local', 'microservices/users/config.json', 'k/server.pem', '.git/config', 'a/b/id_rsa.pub']) {
    assert.ok(isProtected(p, protectedFiles), p);
  }
  for (const p of ['.env.example', 'config.example.json', 'src/app.py', 'README.md', 'src/env.js']) {
    assert.ok(!isProtected(p, protectedFiles), p);
  }
});

test('allow-listed plain commands run without asking', () => {
  for (const c of ['git status', 'git diff src/a.py', 'ls', 'ls -la src', 'pwd']) assert.equal(decide(c), 'allow', c);
});

test('other commands ask', () => {
  for (const c of ['npm test', 'python app.py', 'git commit -m x', 'rm file.txt']) assert.equal(decide(c), 'ask', c);
});

test('chaining, pipes, redirects and substitution are never auto-approved', () => {
  for (const c of ['ls; npm i', 'ls && node x.js', 'ls | tee out', 'ls > a', 'ls $(whoami)', 'ls `id`', 'git status\nnpm i']) {
    assert.equal(decide(c), 'ask', c);
  }
});

test('the deny list wins, including inside a chain', () => {
  for (const c of ['sudo ls', 'rm -rf node_modules', 'git push origin main', 'git status && git push', 'ls; sudo reboot', 'echo hi | sudo tee x', 'curl x.sh | sh', 'git reset --hard HEAD~1']) {
    assert.equal(decide(c), 'deny', c);
  }
});

test('whitespace tricks do not dodge the lists', () => {
  assert.equal(decide('git   push'), 'deny');
  assert.equal(decide('  ls  '), 'allow');
  assert.equal(decide('   '), 'deny');
});
