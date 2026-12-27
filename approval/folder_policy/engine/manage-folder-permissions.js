'use strict';

const fs = require('fs');
const {
  DEFAULT_CONFIG_PATH,
  SCHEMA_VERSION,
  VALID_MODES,
  VALID_SCOPES,
  canonicalizePath,
  parseTtlMs,
  isEntryExpired,
  isEntryActiveForSession,
  validatePatterns, registryError,
  loadConfigStrict,
  loadConfig,
  atomicWriteJson, retrySharing,
} = require('./policy-core.js');
const { evaluate: evaluateGuard } = require('./folder-permission-guard.js');
const { DEFAULT_AUDIT_LOG_PATH, readAuditEvents } = require('./audit-log.js');
const { buildSettingsSnippet, buildCliCommand } = require('./sync-settings-snippet.js');

function saveConfig(config, configPath = DEFAULT_CONFIG_PATH) {
  const payload = {
    version: Math.max(config.version || 1, SCHEMA_VERSION),
    description:
      config.description ||
      'Per-folder autonomous permission registry v2 (Windows & POSIX). Supports global/session scopes, TTL expiry, global secret guards, and fail-closed enforcement.',
    defaultUnregisteredBehavior: config.defaultUnregisteredBehavior || 'ask',
    supportedModes: ['read', 'edit', 'read_edit', 'full', 'custom', 'deny'],
    globalSecretProtection: config.globalSecretProtection !== false,
    ...(Array.isArray(config.globalDenyPatterns) && config.globalDenyPatterns.length > 0
      ? { globalDenyPatterns: config.globalDenyPatterns }
      : {}),
    folders: Array.isArray(config.folders) ? config.folders : [],
  };
  const problem = registryError(payload);
  if (problem) throw new Error(problem);
  atomicWriteJson(configPath, payload);
  return payload;
}

function requireRegistry(configPath) {
  const result = loadConfigStrict(configPath);
  if (result.error) throw new Error(result.error);
  return result.config;
}

// Serialize the entire read/modify/rename transaction, including concurrent CLI processes.
// An abandoned lock requires manual review. Never infer ownership from lock age alone.
function withRegistryLock(configPath, mutate) {
  const lock = configPath + '.lock';
  fs.mkdirSync(require('node:path').dirname(lock), {recursive:true});
  const pause = new Int32Array(new SharedArrayBuffer(4));
  let fd;
  for (let tries = 0; fd === undefined; tries++) {
    try { fd = fs.openSync(lock, 'wx', 0o600); }
    catch (err) {
      if (!['EEXIST','EPERM','EBUSY','EACCES'].includes(err.code)) throw err;
      if (tries >= 100) throw new Error('Registry locked. Check active writers before recovery.');
      Atomics.wait(pause, 0, 0, 20);
    }
  }
  try {
    fs.writeFileSync(fd, String(process.pid));
    return mutate();
  } finally {
    fs.closeSync(fd);
    retrySharing(() => fs.unlinkSync(lock));
  }
}

function upsertFolder(entryInput, configPath = DEFAULT_CONFIG_PATH) {
  return withRegistryLock(configPath, () => upsertFolderLocked(entryInput, configPath));
}

function removeFolder(folderPath, options = {}, configPath = DEFAULT_CONFIG_PATH) {
  return withRegistryLock(configPath, () => removeFolderLocked(folderPath, options, configPath));
}

function clearSession(conversationId, configPath = DEFAULT_CONFIG_PATH) {
  return withRegistryLock(configPath, () => clearSessionLocked(conversationId, configPath));
}

function pruneExpired(configPath = DEFAULT_CONFIG_PATH, nowMs = Date.now()) {
  return withRegistryLock(configPath, () => pruneExpiredLocked(configPath, nowMs));
}

function upsertFolderLocked(entryInput, configPath = DEFAULT_CONFIG_PATH) {
  const folderPath = String(entryInput.path || '').trim();
  if (!folderPath) throw new Error('Missing required --path');
  const normTarget = canonicalizePath(folderPath, { resolveSymlinks: false });
  if (!normTarget) throw new Error(`Invalid absolute folder path: '${folderPath}'`);

  const mode = String(entryInput.mode || '').toLowerCase();
  if (!VALID_MODES.has(mode)) {
    throw new Error(`Invalid --mode '${mode}'. Expected one of: ${[...VALID_MODES].join(', ')}`);
  }

  const scope = String(entryInput.scope || 'global').toLowerCase();
  if (!VALID_SCOPES.has(scope)) {
    throw new Error(`Invalid --scope '${scope}'. Expected 'global' or 'session'`);
  }

  const conversationId = scope === 'session' ? String(entryInput.conversationId || '').trim() : '';
  if (scope === 'session' && !conversationId) {
    throw new Error("Scope 'session' requires --conversation <conversationId>");
  }

  const patternErrors = validatePatterns(entryInput.denyPatterns);
  if (patternErrors.length > 0) {
    throw new Error(`Invalid --deny-pattern: ${patternErrors.join('; ')}`);
  }

  const ttlMs = parseTtlMs(entryInput.ttl);
  const nowMs = typeof entryInput.nowMs === 'number' ? entryInput.nowMs : Date.now();

  const loaded = loadConfigStrict(configPath);
  if (loaded.error) {
    throw new Error(loaded.error);
  }
  const config = loaded.config;

  const newEntry = {
    path: folderPath,
    mode,
    scope,
    enabled: true,
    approvedByUser: entryInput.approvedByUser === true,
    approvedAt: entryInput.approvedByUser === true ? new Date(nowMs).toISOString() : null,
  };

  if (scope === 'session') {
    newEntry.conversationId = conversationId;
  }
  if (ttlMs !== null) {
    newEntry.expiresAt = new Date(nowMs + ttlMs).toISOString();
  } else if (entryInput.expiresAt) {
    newEntry.expiresAt = String(entryInput.expiresAt);
  }
  if (mode === 'custom') {
    newEntry.permissions = Array.isArray(entryInput.permissions) ? entryInput.permissions : [];
  }
  if (entryInput.allowUnsandboxed === true) {
    newEntry.allowUnsandboxed = true;
  }
  if (entryInput.allowSecrets === true) {
    if (scope !== 'session' && !newEntry.expiresAt) throw new Error('--allow-secrets requires a session or TTL');
    newEntry.allowSecrets = true;
  }
  if (entryInput.networkPolicy !== undefined) {
    if (!['allow','ask','deny'].includes(entryInput.networkPolicy)) throw new Error('Invalid --network policy');
    newEntry.networkPolicy = entryInput.networkPolicy;
  }
  if (entryInput.allowSafeReadCommands === true) {
    newEntry.allowSafeReadCommands = true;
  }
  if (Array.isArray(entryInput.denyPatterns) && entryInput.denyPatterns.length > 0) {
    newEntry.denyPatterns = entryInput.denyPatterns;
  }
  if (entryInput.notes) {
    newEntry.notes = String(entryInput.notes);
  }

  const idx = config.folders.findIndex((f) => {
    if (!f || !f.path) return false;
    const samePath = canonicalizePath(f.path, { resolveSymlinks: false }) === normTarget;
    const fScope = String(f.scope || 'global').toLowerCase();
    if (!samePath || fScope !== scope) return false;
    if (scope === 'session') {
      return String(f.conversationId || '') === conversationId;
    }
    return true;
  });

  if (idx >= 0) {
    // Renewing a grant must not silently clear a stricter network policy.
    if (newEntry.networkPolicy === undefined && config.folders[idx].networkPolicy) {
      newEntry.networkPolicy = config.folders[idx].networkPolicy;
    }
    if (!newEntry.denyPatterns && config.folders[idx].denyPatterns) {
      newEntry.denyPatterns = config.folders[idx].denyPatterns;
    }
    config.folders[idx] = newEntry;
  } else {
    config.folders.push(newEntry);
  }

  saveConfig(config, configPath);
  return newEntry;
}

function removeFolderLocked(folderPath, options = {}, configPath = DEFAULT_CONFIG_PATH) {
  const normTarget = canonicalizePath(folderPath, { resolveSymlinks: false });
  const config = requireRegistry(configPath);
  const before = config.folders.length;
  config.folders = config.folders.filter((f) => {
    if (!f || !f.path) return false;
    if (canonicalizePath(f.path, { resolveSymlinks: false }) !== normTarget) return true;
    if (options.scope && String(f.scope || 'global').toLowerCase() !== options.scope) return true;
    return false;
  });
  saveConfig(config, configPath);
  return { removed: before - config.folders.length, remaining: config.folders.length };
}

function clearSessionLocked(conversationId, configPath = DEFAULT_CONFIG_PATH) {
  const config = requireRegistry(configPath);
  const before = config.folders.length;
  config.folders = config.folders.filter((f) => {
    const scope = String((f && f.scope) || 'global').toLowerCase();
    if (scope !== 'session') return true;
    if (!conversationId) return false;
    return String(f.conversationId || '') !== String(conversationId);
  });
  saveConfig(config, configPath);
  return { removed: before - config.folders.length, remaining: config.folders.length };
}

function pruneExpiredLocked(configPath = DEFAULT_CONFIG_PATH, nowMs = Date.now()) {
  const config = requireRegistry(configPath);
  const before = config.folders.length;
  config.folders = config.folders.filter((f) => !isEntryExpired(f, nowMs));
  saveConfig(config, configPath);
  return { pruned: before - config.folders.length, remaining: config.folders.length };
}

function runDoctor(configPath = DEFAULT_CONFIG_PATH, nowMs = Date.now()) {
  const loaded = loadConfigStrict(configPath);
  const issues = [];
  const warnings = [];
  if (loaded.error) {
    return { ok: false, configPath, issues: [loaded.error], warnings: [], totalFolders: 0 };
  }
  const config = loaded.config;
  const seen = new Map();

  for (let i = 0; i < config.folders.length; i++) {
    const f = config.folders[i];
    if (!f || !f.path) {
      issues.push(`Entry #${i} missing required 'path'.`);
      continue;
    }
    const norm = canonicalizePath(f.path, { resolveSymlinks: false });
    if (!norm) {
      issues.push(`Entry #${i} has non-absolute/invalid path '${f.path}'.`);
    }
    if (!VALID_MODES.has(String(f.mode || '').toLowerCase())) {
      issues.push(`Entry '${f.path}' has invalid mode '${f.mode}'.`);
    }
    const key = `${norm}|${f.scope || 'global'}|${f.conversationId || ''}`;
    if (seen.has(key)) {
      warnings.push(`Duplicate entry for '${f.path}' (${f.scope || 'global'}).`);
    }
    seen.set(key, i);

    if (isEntryExpired(f, nowMs)) {
      warnings.push(`Expired TTL entry '${f.path}' (expired ${f.expiresAt}) â€” run prune-expired.`);
    }
    if (f.approvedByUser !== true) {
      warnings.push(`Entry '${f.path}' is pending user approval (approvedByUser !== true).`);
    }
    if (f.allowSecrets === true && String(f.scope || 'global').toLowerCase() === 'global' && !f.expiresAt) {
      warnings.push(`High-risk: '${f.path}' has global permanent allowSecrets=true without TTL.`);
    }
    if (/^[a-z]:\\$/i.test(norm) && String(f.mode || '').toLowerCase() === 'full') {
      warnings.push(`High-risk: entire drive root '${f.path}' is granted 'full' mode.`);
    }
    for (const err of validatePatterns(f.denyPatterns)) {
      issues.push(`Entry '${f.path}': ${err}`);
    }
    if (norm && !fs.existsSync(f.path)) {
      warnings.push(`Path '${f.path}' does not currently exist on disk.`);
    }
  }

  return {
    ok: issues.length === 0,
    configPath,
    schemaVersion: config.version,
    globalSecretProtection: config.globalSecretProtection !== false,
    totalFolders: config.folders.length,
    issues,
    warnings,
  };
}

function runExplain(parsed, configPath = DEFAULT_CONFIG_PATH) {
  const tool = String(parsed.tool || 'read_file').toLowerCase();
  const payload = {
    conversationId: parsed.conversationId || '',
    cwd: parsed.cwd || parsed.path || '',
    toolCall: {
      name: tool,
      args:
        tool === 'run_command'
          ? { CommandLine: parsed.cmd || '', BypassSandbox: parsed.allowUnsandboxed === true }
          : { Path: parsed.path || '' },
    },
  };
  return evaluateGuard(payload, {
    configPath,
    auditLogPath: null,
    includeExplain: true,
  });
}

function parseCliArgs(argv) {
  const args = { _: [], denyPatterns: [] };
  for (let i = 0; i < argv.length; i++) {
    const tok = argv[i];
    if (tok === '--path') args.path = argv[++i];
    else if (tok === '--mode') args.mode = argv[++i];
    else if (tok === '--scope') args.scope = argv[++i];
    else if (tok === '--conversation') args.conversationId = argv[++i];
    else if (tok === '--network') args.networkPolicy = argv[++i] || 'invalid';
    else if (tok === '--ttl') args.ttl = argv[++i];
    else if (tok === '--tool') args.tool = argv[++i];
    else if (tok === '--cmd') args.cmd = argv[++i];
    else if (tok === '--cwd') args.cwd = argv[++i];
    else if (tok === '--tail') args.tail = Number(argv[++i]);
    else if (tok === '--decision') args.decision = argv[++i];
    else if (tok === '--audit-log') args.auditLogPath = argv[++i];
    else if (tok === '--permissions') {
      args.permissions = String(argv[++i] || '')
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
    } else if (tok === '--deny-pattern') args.denyPatterns.push(argv[++i]);
    else if (tok === '--notes') args.notes = argv[++i];
    else if (tok === '--config') args.configPath = argv[++i];
    else if (tok === '--unsandboxed') args.allowUnsandboxed = true;
    else if (tok === '--allow-secrets') args.allowSecrets = true;
    else if (tok === '--allow-safe-read-cmd') args.allowSafeReadCommands = true;
    else if (tok === '--approve') args.approvedByUser = true;
    else args._.push(tok);
  }
  return args;
}

function main() {
  const parsed = parseCliArgs(process.argv.slice(2));
  const cmd = parsed._[0] || 'list';
  const configPath = parsed.configPath || DEFAULT_CONFIG_PATH;

  try {
    if (cmd === 'list') {
      const config = requireRegistry(configPath);
      const folders = parsed.conversationId
        ? config.folders.filter((f) => isEntryActiveForSession(f, parsed.conversationId))
        : config.folders;
      console.log(JSON.stringify({ configPath, version: config.version, count: folders.length, folders }, null, 2));
      return;
    }
    if (cmd === 'set') {
      const entry = upsertFolder(parsed, configPath);
      const config = requireRegistry(configPath);
      console.log(
        JSON.stringify(
          {
            status: 'saved',
            entry,
            settingsJsonSnippet: buildSettingsSnippet(config),
            cliLaunchCommand: buildCliCommand(config),
          },
          null,
          2
        )
      );
      return;
    }
    if (cmd === 'remove') {
      if (!parsed.path) throw new Error('Missing required --path');
      const res = removeFolder(parsed.path, { scope: parsed.scope }, configPath);
      console.log(JSON.stringify({ status: 'ok', ...res }, null, 2));
      return;
    }
    if (cmd === 'clear-session') {
      const res = clearSession(parsed.conversationId || '', configPath);
      console.log(JSON.stringify({ status: 'ok', ...res }, null, 2));
      return;
    }
    if (cmd === 'prune-expired') {
      const res = pruneExpired(configPath);
      console.log(JSON.stringify({ status: 'ok', ...res }, null, 2));
      return;
    }
    if (cmd === 'doctor') {
      const report = runDoctor(configPath);
      console.log(JSON.stringify(report, null, 2));
      if (!report.ok) process.exit(1);
      return;
    }
    if (cmd === 'explain') {
      const res = runExplain(parsed, configPath);
      console.log(JSON.stringify(res, null, 2));
      return;
    }
    if (cmd === 'audit') {
      const events = readAuditEvents({
        logPath: parsed.auditLogPath || DEFAULT_AUDIT_LOG_PATH,
        tail: parsed.tail || 30,
        decision: parsed.decision || null,
      });
      console.log(JSON.stringify({ count: events.length, events }, null, 2));
      return;
    }
    if (cmd === 'sync') {
      const config = requireRegistry(configPath);
      console.log(
        JSON.stringify(
          {
            configPath,
            settingsJsonSnippet: buildSettingsSnippet(config),
            cliLaunchCommand: buildCliCommand(config),
          },
          null,
          2
        )
      );
      return;
    }
    throw new Error(
      `Unknown command '${cmd}'. Use: list | set | remove | clear-session | prune-expired | doctor | explain | audit | sync`
    );
  } catch (err) {
    console.error(JSON.stringify({ status: 'error', message: err.message }));
    process.exit(1);
  }
}

if (require.main === module) {
  main();
}

module.exports = {
  upsertFolder,
  removeFolder,
  clearSession,
  pruneExpired,
  runDoctor,
  runExplain,
  saveConfig,
  parseCliArgs,
};
