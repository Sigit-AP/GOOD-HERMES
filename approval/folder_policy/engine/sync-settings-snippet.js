'use strict';

const path = require('path');
const { loadConfigStrict, resolveCapabilities } = require('./policy-core.js');

const PLUGIN_ROOT = path.resolve(__dirname, '..');
const DEFAULT_CONFIG_PATH = path.join(PLUGIN_ROOT, 'folder-permissions.json');

function permanentGrants(config) {
  return (config.folders || []).filter(
    (f) =>
      f &&
      f.enabled !== false &&
      !f.expiresAt && !/[\r\n()$%*?"!^&|\x60]/.test(f.path) &&
      f.approvedByUser === true &&
      f.mode !== 'deny' &&
      String(f.scope || 'global').toLowerCase() === 'global'
  );
}

function buildSettingsSnippet(config) {
  const approved = permanentGrants(config);
  const trustedWorkspaces = [];
  const allow = [];
  const deny = [];

  for (const entry of approved) {
    if (!entry.path) continue;
    trustedWorkspaces.push(entry.path);
    const caps = resolveCapabilities(entry);
    if (caps.has('read')) allow.push(`read_file(${entry.path})`);
    if (caps.has('edit')) allow.push(`write_file(${entry.path})`);
    // Shell grants cannot be scoped by directory in a static settings snippet.
  }

  for (const entry of config.folders || []) {
    if (!entry || entry.enabled === false || !entry.path) continue;
    if (entry.mode === 'deny' && entry.approvedByUser === true && !entry.expiresAt && (entry.scope || 'global') === 'global') {
      deny.push(`read_file(${entry.path})`);
      deny.push(`write_file(${entry.path})`);
    }
  }

  const dedup = (arr) => [...new Set(arr)];
  return {
    agentMode: 'auto',
    trustedWorkspaces: dedup(trustedWorkspaces),
    permissions: {
      allow: dedup(allow),
      deny: dedup(deny),
    },
  };
}

function buildCliCommand(config) {
  const approved = permanentGrants(config);
  const addDirs = approved.map((f) => `--add-dir "${f.path}"`).join(' ');
  return addDirs ? `agy --mode auto ${addDirs}` : 'agy --mode auto';
}

function main() {
  const configPath = process.argv[2] || DEFAULT_CONFIG_PATH;
  const {config,error} = loadConfigStrict(configPath);
  if (error) throw new Error(error);
  const output = {
    source: configPath,
    settingsJsonSnippet: buildSettingsSnippet(config),
    cliLaunchCommand: buildCliCommand(config),
  };
  console.log(JSON.stringify(output, null, 2));
}

if (require.main === module) {
  main();
}

module.exports = { buildSettingsSnippet, buildCliCommand };
