import assert from 'node:assert/strict';
import {mkdtempSync, rmSync, writeFileSync, readFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import test from 'node:test';

const require = createRequire(import.meta.url);
const engine = fileURLToPath(new URL('../approval/folder_policy/engine/', import.meta.url));
const {inspect} = require(join(engine, 'hermes.js'));
// Test-only reference directory. Normal CI needs neither AGY nor a user profile.
const reference = process.env.AGY_REFERENCE_SCRIPTS ? resolve(process.env.AGY_REFERENCE_SCRIPTS) : engine;
const agy = require(join(reference, 'folder-permission-guard.js'));
const questions = require(join(reference, 'ask-question-guard.js'));

test('shared sources agree with the selected reference', () => {
  for (const file of ['audit-log','command-analyzer','folder-permission-guard','policy-core',
                      'ask-question-guard','manage-folder-permissions','sync-settings-snippet']) {
    const source = dir => readFileSync(join(dir, file + '.js'), 'utf8').replaceAll('\r\n','\n');
    assert.equal(source(engine), source(reference), file);
  }
});

test('Hermes translates local file, command and session gates without widening access', t => {
  const root = mkdtempSync(join(tmpdir(), 'policy-contract-'));
  t.after(() => rmSync(root, {recursive:true, force:true}));
  const configPath = join(root, 'folder-permissions.json');
  const zone = join(root, 'project');
  let comparisons = 0;
  for (const mode of ['read','edit','read_edit','full','deny']) {
    for (const scope of ['global','session']) {
      for (const networkPolicy of ['allow','ask','deny']) {
        const config = {folders:[{path:zone,mode,scope,conversationId:'a',networkPolicy,approvedByUser:true}]};
        writeFileSync(configPath, JSON.stringify(config));
        for (const session of ['a','b']) {
          for (const [tool, name, command] of [
            ['read_file','public.txt'], ['write_file','public.txt'], ['edit_file','notes.md'],
            ['read_file','.env'], ['read_file','.git-credentials'], ['write_file','.docker/config.json'],
            ['run_command','','git status'], ['run_command','','npm publish'],
            ['run_command','','npm install'], ['run_command','','cat $UNKNOWN/file']
          ]) {
            const target = join(zone,name);
            const payload = {conversationId:session, cwd:zone,
              toolCall:{name:tool,args:{Path:target, CommandLine:command}}};
            const raw = agy.hookDecision(agy.evaluate(payload,{configPath, auditLogPath:null})).decision;
            const expected = {allow:'allow',deny:'deny',force_ask:'approval-required'}[raw];
            assert.equal(inspect({configPath, session, tool, targets:[target], command}), expected,
              JSON.stringify({mode,scope,session,networkPolicy,tool,name,command}));
            comparisons++;
          }
        }
      }
    }
  }
  assert.equal(comparisons,600);
  assert.equal(inspect({configPath,tool:'unknown',targets:[zone]}),'invalid-policy');
});

test('questions preserve the difference between asking and executing', () => {
  for (const [question,expected] of [
    ['Which theme should the preview use?', 'routine'],['Pilih tema pratinjau?', 'routine'],
    ['May I publish a release?', 'allow'], ['Boleh mengirim data ke vendor?', 'allow'],
    ['Approve changing permissions?', 'allow'], ['Which local formatter?', 'routine']
  ]) {
    const args={questions:[{question}]};
    const verdict=questions.evaluate({toolCall:{name:'ask_question', args}}).decision;
    assert.equal(verdict === 'deny' ? 'routine' : verdict, expected);
    assert.equal(inspect({tool:'ask_question',...args}), expected);
  }
});
