// Adapted from addyosmani/agent-skills scripts/quality-gate-test.js (MIT).
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';

const gate = fileURLToPath(new URL(
  '../../skills/agent-skills/constraint-driven-development/scripts/quality-gate.mjs',
  import.meta.url,
));
const scratch = mkdtempSync(join(tmpdir(), 'hermes-quality-'));
after(() => rmSync(scratch, { recursive: true, force: true }));

function invoke(...args) {
  const result = spawnSync(process.execPath, [gate, ...args], {
    cwd: scratch, encoding: 'utf8', timeout: 10000,
  });
  assert.ifError(result.error);
  return result;
}

function reportCase(tool, report, expected) {
  const json = typeof report === 'string' ? report : JSON.stringify(report);
  test(`${tool} exit ${expected}: ${JSON.stringify(json)}`, () => {
    writeFileSync(join(scratch, 'report.json'), json);
    const result = invoke(tool, 'report.json');
    assert.equal(result.status, expected, result.stderr);
    if (expected === 2) assert.match(result.stderr, /quality-gate:/);
    else assert.match(result.stdout, new RegExp(`\\b${expected} blocking\\b`));
  });
}

const semgrep = (...levels) => ({
  results: levels.map(severity => ({ extra: { severity } })),
  errors: [], paths: { scanned: ['app.py'] },
});
const axe = (...levels) => [{
  url: 'https://example.test/', violations: levels.map(impact => ({ impact })),
}];

reportCase('semgrep', semgrep(), 0);
reportCase('semgrep', semgrep('INFO', 'WARNING', 'LOW', 'MEDIUM'), 0);
reportCase('axe', axe(), 0);
reportCase('axe', axe('minor', 'moderate'), 0);
for (const severity of ['ERROR', 'HIGH', 'CRITICAL']) {
  reportCase('semgrep', semgrep('WARNING', severity), 1);
}
for (const impact of ['serious', 'critical']) {
  reportCase('axe', [...axe('minor', 'moderate'), ...axe(impact)], 1);
}
for (const report of [
  { ...semgrep(), errors: [{ message: 'Scan failed' }] },
  { ...semgrep(), paths: { scanned: [] } },
  { results: [], errors: [] },
  { ...semgrep(), errors: null },
  { ...semgrep(), results: null },
  semgrep('UNKNOWN'), { ...semgrep(), results: [null] },
]) reportCase('semgrep', report, 2);

for (const report of [
  [], [{}], [null], { violations: [] }, [{ violations: null }],
  [{ violations: [null] }], axe(null), axe('UNKNOWN'), [...axe('critical'), {}],
  [{ url: 'chrome-error://chromewebdata/', violations: [] }],
  [{ url: 'not a URL', violations: [] }], [{ violations: [] }],
]) reportCase('axe', report, 2);

for (const tool of ['semgrep', 'axe']) {
  for (const report of ['', '{', 'null', '{}']) reportCase(tool, report, 2);
}

test('invalid invocation and missing report cannot pass', () => {
  writeFileSync(join(scratch, 'valid.json'), JSON.stringify(axe()));
  for (const args of [[], ['axe'], ['other', 'valid.json'], ['axe', 'missing.json'],
    ['axe', 'valid.json', 'extra']]) {
    const result = invoke(...args);
    assert.equal(result.status, 2, result.stderr);
    assert.match(result.stderr, /quality-gate:/);
  }
});
