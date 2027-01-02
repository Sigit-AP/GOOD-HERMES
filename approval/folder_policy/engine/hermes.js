'use strict';
// Local-only, one JSON request per process. Never execute or log command contents.
const fs = require('node:fs');
const {loadConfigStrict, evaluate} = require('./folder-permission-guard');
function inspect({configPath, session, tool, targets, command, questions, builtin}) {
  if (tool === 'ask_question') {
    const guard = require('./ask-question-guard');
    const result = guard.evaluate({toolCall:{name:tool, args:{questions}}});
    return result.decision === 'deny' ? 'routine' : 'allow';
  }
  if (!['read_file','write_file','edit_file','run_command'].includes(tool)) return 'invalid-policy';
  const loaded = loadConfigStrict(configPath);
  if (builtin && loaded.missing) {
    loaded.config.defaultUnregisteredBehavior = 'allow';
    loaded.missing = false;
  }
  if (loaded.error || loaded.missing || !targets.length) return 'invalid-policy';
  let decision = 'allow';
  for (const target of targets) {
    const result = evaluate({
      conversationId: session, cwd: target,
      toolCall: {name:tool, args:{Path:target, CommandLine:command}}
    }, {configPath, config:loaded.config, externalHost:true, auditLogPath:null});
    if (result.decision === 'deny') return 'deny';
    if (result.decision !== 'allow') decision = 'approval-required';
  }
  return decision;
}
module.exports = {inspect};
if (require.main === module) try {
  console.log(inspect(JSON.parse(fs.readFileSync(0, 'utf8'))));
} catch {
  console.log('invalid-policy');
}
