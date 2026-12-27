'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const {
  PLUGIN_ROOT,
  DEFAULT_CONFIG_PATH,
  DEFAULT_GLOBAL_SECRET_PATTERNS,
  canonicalizePath,
  normalizeWindowsPath,
  isPathInside,
  isEntryExpired,
  isEntryActiveForSession,
  findBestFolderMatch, prepareFolders, containsCanonical,
  resolveCapabilities,
  matchesDenyPattern,
  loadConfigStrict,
  loadConfig,
} = require('./policy-core.js');
const {
  RISK_TIERS,
  isSafePluginManagementCommand,
  classifyCommandRisk,
  extractPathsFromText, expandKnownEnvRefs, findUnresolvedEnvPathRef,
} = require('./command-analyzer.js');
const { DEFAULT_AUDIT_LOG_PATH, appendAuditEvent } = require('./audit-log.js');

function extractAction(payload) {
  const toolCall = (payload && payload.toolCall) || {};
  const toolName = String(toolCall.name || '').toLowerCase();
  const args = (toolCall && toolCall.args) || {};

  if (toolName === 'read_file') {
    const targetPath = args.Path ?? args.path ?? '';
    return { toolName, capability: 'read', targetPath, commandLine: '', bypassSandbox: false };
  }
  if (toolName === 'write_file' || toolName === 'edit_file') {
    const targetPath = args.Path ?? args.path ?? '';
    return { toolName, capability: 'edit', targetPath, commandLine: '', bypassSandbox: false };
  }
  if (toolName === 'run_command') {
    const targetPath = args.Cwd ?? args.cwd ?? args.WorkingDirectory ?? (payload.cwd || (Array.isArray(payload.workspacePaths) && payload.workspacePaths[0]) || ''
    );
    const commandLine = args.CommandLine ?? args.commandLine ?? '';
    const bypassSandbox = args.BypassSandbox === true || args.bypassSandbox === true;
    return { toolName, capability: 'command', targetPath, commandLine, bypassSandbox };
  }
  return null;
}

function finalize(decisionObj, meta, options) {
  const auditPath =
    options.auditLogPath === null
      ? null
      : options.auditLogPath || (meta.config && meta.config.auditLogPath) || null;
  if (auditPath) {
    appendAuditEvent(
      {
        conversationId: meta.conversationId,
        tool: meta.action.toolName,
        capability: meta.action.capability,
        targetPath: meta.action.targetPath,
        commandRisk: meta.commandRisk || null,
        // Do not persist shell arguments, including credentials in unknown formats.
        decision: options.wire ? hookDecision(decisionObj).decision : decisionObj.decision,
        matchedFolder: meta.matchedFolder || null,
        rule: meta.rule || null,
        reason: decisionObj.reason || '',
      },
      auditPath
    );
  }
  if (options.includeExplain === true) {
    return {
      ...decisionObj,
      explain: {
        engineVersion: 2,
        tool: meta.action.toolName,
        capability: meta.action.capability,
        canonicalTargetPath: meta.canonicalTarget,
        matchedFolder: meta.matchedFolder || null,
        commandRisk: meta.commandRisk || null,
        extractedCommandPaths: meta.extractedCommandPaths || [],
        rule: meta.rule || null,
      },
    };
  }
  return decisionObj;
}

function evaluateSinglePathPolicy(
  targetPath,
  capability,
  config,
  conversationId,
  normOpts,
  commandRisk,
  { isSecondaryCommandPath = false } = {}
) {
  const canonPath = canonicalizePath(targetPath, normOpts);
  const pathVariants = canonPath && canonPath !== String(targetPath || '').toLowerCase()
    ? [canonPath, String(targetPath || '')]
    : [canonPath || String(targetPath || '')];
  const match = normOpts.table.match(canonPath);
  for (const variant of pathVariants) {
    if (matchesDenyPattern(variant, config.globalDenyPatterns)) {
      return {decision:'deny', rule:'global-deny', matchedFolder:match?.path,
        reason:'Lokasi ini dibatasi oleh aturan global.'};
    }
  }

  // Global secret protection evaluates BOTH canonical/realpath-resolved and raw paths (blocks /.., \., symlinks)
  if (config.globalSecretProtection !== false) {
    const globalPatterns = DEFAULT_GLOBAL_SECRET_PATTERNS;
    let secretHit = null;
    for (const variant of pathVariants) {
      secretHit = matchesDenyPattern(variant, globalPatterns);
      if (secretHit) break;
    }
    const bounded = match && (match.scope === 'session' || Boolean(match.expiresAt));
    if (secretHit && !(bounded && match.allowSecrets === true && match.approvedByUser === true)) {
      return {
        decision: 'deny',
        rule: `global-secret:${secretHit}`,
        matchedFolder: match ? match.path : null,
        reason:
          `Autonomous Folder Permission v2: path '${targetPath}' cocok dengan proteksi secret global (${secretHit}). ` +
          'Akses secret/credential ditolak secara default (butuh izin eksplisit --allow-secrets + TTL/session).',
      };
    }
  }

  if (!match) {
    // Special directories may fill an absent grant, never override an explicit restriction.
    if (!isSecondaryCommandPath && normOpts.internal && !['force_ask','deny'].includes(config.defaultUnregisteredBehavior)) {
      return {decision:'allow', rule:normOpts.internal, matchedFolder:null};
    }
    // Allow OS temp directory ONLY when referenced as a secondary command path (never bypass primary onboarding!)
    const osTmp = os.tmpdir();
    if (!['force_ask','deny'].includes(config.defaultUnregisteredBehavior) && isSecondaryCommandPath && osTmp && isPathInside(targetPath, osTmp, normOpts)) {
      return {
        decision: 'allow',
        rule: 'os-tmpdir',
        matchedFolder: osTmp,
        match: { path: osTmp, mode: 'full', scope: 'os-temp', approvedByUser: true },
      };
    }
    const behavior = ['ask', 'deny', 'allow', 'force_ask'].includes(
      config.defaultUnregisteredBehavior
    )
      ? config.defaultUnregisteredBehavior
      : 'ask';
    return {
      decision: behavior,
      rule: 'unregistered-folder',
      matchedFolder: null,
      reason:
        `Autonomous Folder Permission v2: '${targetPath || '(unknown path)'}' belum terdaftar di folder-permissions.json. ` +
        'Tanyakan ke pengguna alamat folder, mode izin (read / edit / read_edit / full / custom / deny), dan scope (global / session / TTL).',
    };
  }

  if (match.approvedByUser !== true) {
    return {
      decision: 'ask',
      rule: 'unapproved-folder',
      matchedFolder: match.path,
      reason:
        `Autonomous Folder Permission v2: folder '${match.path}' (mode: ${match.mode}) belum disetujui pengguna (approvedByUser !== true).`,
    };
  }

  const mode = String(match.mode || '').toLowerCase();
  if (mode === 'deny') {
    return {
      decision: 'deny',
      rule: 'folder-mode-deny',
      matchedFolder: match.path,
      reason: `Autonomous Folder Permission v2: folder '${match.path}' berstatus 'deny'. Semua aksi ditolak.`,
    };
  }

  // Evaluate folder denyPatterns against BOTH canonical/realpath-resolved and raw path!
  let deniedByPath = null;
  for (const variant of pathVariants) {
    deniedByPath = matchesDenyPattern(variant, match.denyPatterns);
    if (deniedByPath) break;
  }
  if (deniedByPath) {
    return {
      decision: 'deny',
      rule: `denyPattern:${deniedByPath}`,
      matchedFolder: match.path,
      reason: `Autonomous Folder Permission v2: path '${targetPath}' diblokir oleh denyPattern '${deniedByPath}' pada folder '${match.path}'.`,
    };
  }

  const caps = resolveCapabilities(match);
  if (capability === 'command') {
    const canRun =
      caps.has('command') ||
      (caps.has('safe_read_command') && commandRisk === RISK_TIERS.SAFE_READ);
    if (!canRun) {
      return {
        decision: 'deny',
        rule: 'capability-denied',
        matchedFolder: match.path,
        reason:
          `Autonomous Folder Permission v2: aksi 'command' (risk: ${commandRisk || 'unknown'}) tidak diizinkan pada folder '${match.path}' ` +
          `(mode aktif: '${match.mode}').`,
      };
    }
  } else if (!caps.has(capability)) {
    return {
      decision: 'deny',
      rule: 'capability-denied',
      matchedFolder: match.path,
      reason:
        `Autonomous Folder Permission v2: aksi '${capability}' tidak diizinkan pada folder '${match.path}' (mode aktif: '${match.mode}').`,
    };
  }

  return { decision: 'allow', rule: `folder-allow:${match.mode}`, matchedFolder: match.path, match };
}

function evaluate(payload, options = {}) {
  const action = extractAction(payload);
  if (!action) {
    return { decision: 'allow' };
  }

  const configPath = options.configPath || DEFAULT_CONFIG_PATH;
  const conversationId = String((payload && payload.conversationId) || '');
  const nowMs = typeof options.nowMs === 'number' ? options.nowMs : Date.now();
  const resolveSymlinks = options.resolveSymlinks !== false;

  // Cache successful native resolutions only for this synchronous decision.
  const resolved = new Map();
  const lookup = options.realpathFn || fs.realpathSync.native;
  const normOpts = { resolveSymlinks, nowMs, realpathFn: options.realpathFn,
    nativeLookup: options.realpathFn ? undefined : cachedLookup };
  function cachedLookup(p) {
    if (!resolved.has(p)) resolved.set(p, lookup(p));
    return resolved.get(p);
  }
  if (options.realpathFn) normOpts.realpathFn = cachedLookup;
  const args = payload.toolCall.args || {};
  const disagree = (...fields) => new Set(fields.filter(x => x !== undefined)).size > 1;
  const ambiguous = action.capability === 'command'
    ? disagree(args.Cwd,args.cwd,args.WorkingDirectory) || disagree(args.CommandLine,args.commandLine) ||
      disagree(args.BypassSandbox,args.bypassSandbox) ||
      [args.BypassSandbox,args.bypassSandbox].some(v => v !== undefined && typeof v !== 'boolean')
    : disagree(args.Path,args.path);
  if (ambiguous || typeof action.targetPath !== 'string' || /[\0\r\n]/.test(action.targetPath) || !canonicalizePath(action.targetPath) ||
      typeof action.commandLine !== 'string' ||
      (action.capability === 'command' && !action.commandLine.trim())) {
    return {decision:'ask', reason:'Target atau perintah tidak valid. Periksa izin secara manual.'};
  }

  const meta = {
    conversationId,
    action,
    config: null,
    matchedFolder: null,
    commandRisk: null,
    extractedCommandPaths: [],
    rule: null,
  };

  const normTarget = canonicalizePath(action.targetPath, normOpts);
  meta.canonicalTarget = normTarget;
  const normConfigPath = action.capability === 'edit' ? canonicalizePath(configPath, normOpts) : '';
  const artifactDir = payload.artifactDirectoryPath;
  if (!options.externalHost && action.capability !== 'command') {
    const pluginPath = canonicalizePath(PLUGIN_ROOT, normOpts);
    const settingsPath = path.join(os.homedir(), '.gemini', 'antigravity-cli', 'settings.json');
    if (action.capability === 'edit' && normTarget === canonicalizePath(settingsPath, normOpts)) {
      normOpts.control = true;
    }
    if (containsCanonical(normTarget, pluginPath)) {
      if (action.capability === 'read') normOpts.internal = 'plugin-self-read';
      else if (normTarget !== normConfigPath) normOpts.control = true;
    } else if (typeof artifactDir === 'string' && containsCanonical(normTarget,canonicalizePath(artifactDir,normOpts))) {
      normOpts.internal = 'artifact-dir';
    }
  }
  // Security fix (v2): block silent direct write/edit tampering of folder-permissions.json
  if (action.capability === 'edit' && normTarget && normTarget === normConfigPath) {
    meta.rule = 'protect-policy-file';
    return finalize(
      {
        decision: 'ask',
        reason:
          'Autonomous Folder Permission v2: modifikasi langsung folder-permissions.json memerlukan konfirmasi pengguna. ' +
          'Gunakan CLI manage-folder-permissions.js setelah persetujuan eksplisit.',
      },
      meta,
      options
    );
  }

  // Load policy fail-closed BEFORE plugin-manage-cli so denied cwds can NEVER run manage CLI!
  let config = options.config;
  if (!config) {
    const loaded = loadConfigStrict(configPath);
    if (loaded.error) {
      meta.rule = 'config-corrupt-fail-closed';
      return finalize(
        {
          decision: 'ask',
          reason: `Autonomous Folder Permission v2 (fail-closed): ${loaded.error}`,
        },
        meta,
        options
      );
    }
    config = loaded.config;
  }
  meta.config = config;
  normOpts.table = prepareFolders(config.folders, conversationId, normOpts);

  // Security fix (P1-1 Round 2): strictly anchored plugin management CLI check (never allowed from a 'deny' cwd!)
  if (!options.externalHost && action.capability === 'command' && isSafePluginManagementCommand(action.commandLine, action.targetPath)) {
    const cwdMatch = normOpts.table.match(normTarget);
    if (cwdMatch && String(cwdMatch.mode || '').toLowerCase() === 'deny') {
      meta.rule = 'plugin-manage-denied-cwd';
      meta.matchedFolder = cwdMatch.path;
      return finalize(
        {
          decision: 'deny',
          reason: `Autonomous Folder Permission v2: folder '${cwdMatch.path}' berstatus 'deny'; plugin management CLI ditolak dari cwd ini.`,
        },
        meta,
        options
      );
    }
    if (!/^node(?:\.exe)?\s+(?:"[^"]+"|'[^']+'|\S+)\s+(?:list|doctor)$/i.test(action.commandLine.trim())) {
      meta.rule = 'plugin-manage-confirm';
      return finalize({ decision:'ask', reason:'Konfirmasi operasi pengelolaan izin.' }, meta, options);
    }
    meta.rule = 'plugin-manage-cli';
    return finalize({ decision: 'allow' }, meta, options);
  }

  let pending = null;
  // Step 1: For run_command, classify risk tier BEFORE folder matching!
  if (action.capability === 'command') {
    const risk = classifyCommandRisk(action.commandLine);
    meta.commandRisk = risk.tier;

    if (risk.tier === RISK_TIERS.PRIVILEGED_DESTRUCTIVE) {
      meta.rule = `hardline:${risk.ruleId}`;
      return finalize(
        {
          decision: 'deny',
          reason:
            `Autonomous Folder Permission v2 [HARDLINE]: perintah destruktif berbahaya diblokir otomatis (${risk.ruleId}) ` +
            'meskipun mode folder adalah full autonomous.',
        },
        meta,
        options
      );
    }

    if (risk.tier === RISK_TIERS.OBFUSCATED) {
      pending = { rule: 'obfuscated:' + risk.ruleId, decision: 'ask',
        reason: 'Perintah tersamarkan atau eksekusi jarak jauh memerlukan konfirmasi eksplisit.' };
    } else if (findUnresolvedEnvPathRef(expandKnownEnvRefs(action.commandLine))) {
      pending = { rule: 'unresolved-env-path', decision: 'ask',
        reason: 'Lokasi dari variabel lingkungan belum dapat dipastikan. Konfirmasi diperlukan.' };
    }
  }

  // Step 2: Evaluate primary target path (file path for read/edit, cwd for command)
  const primary = evaluateSinglePathPolicy(
    action.targetPath,
    action.capability,
    config,
    conversationId,
    normOpts,
    meta.commandRisk
  );
  meta.matchedFolder = primary.matchedFolder;
  meta.rule = primary.rule;
  if (primary.decision === 'deny' || (primary.decision !== 'allow' && action.capability !== 'command')) {
    return finalize({ decision: primary.decision, reason: primary.reason }, meta, options);
  }

  if (normOpts.control) {
    meta.rule = 'protect-plugin';
    return finalize({decision:'ask',reason:'Perubahan plugin izin memerlukan persetujuan.'},meta,options);
  }
  const primaryMatch = primary.match;

  // Step 3: Command-specific checks (denyPatterns on commandLine, cross-folder escape check, unsandboxed check)
  if (action.capability === 'command') {
    const deniedByCmd = matchesDenyPattern(action.commandLine, primaryMatch && primaryMatch.denyPatterns);
    if (deniedByCmd) {
      meta.rule = `cmd-denyPattern:${deniedByCmd}`;
      return finalize(
        {
          decision: 'deny',
          reason: `Autonomous Folder Permission v2: command diblokir oleh denyPattern '${deniedByCmd}' pada folder '${primaryMatch.path}'.`,
        },
        meta,
        options
      );
    }

    // Cross-folder command path scanning: inspect EVERY path referenced inside CommandLine!
    const activeFolders = normOpts.table.active;
    const network = meta.commandRisk === RISK_TIERS.NETWORK_EXFIL;
    if (network && primaryMatch?.networkPolicy === 'deny') {
      meta.rule = 'network-denied';
      return finalize({decision:'deny',reason:'Perintah jaringan ditolak oleh profil folder.'},meta,options);
    }
    const publishing = /\b(?:git\s+push|(?:npm|pnpm|yarn|uv)\s+publish|gh\s+release\s+create|docker\s+push)\b/i;
    if (!pending && (publishing.test(action.commandLine) || (network && primaryMatch?.networkPolicy === 'ask'))) {
      pending = {decision:'ask',rule:'outbound-review',reason:'Konfirmasi operasi jaringan atau publikasi.'};
    }
    const knownFolderPaths = activeFolders.map((f) => f.path);
    const activeDenyPatterns = [
      'folder-permissions.json', 'settings.json',
      ...(Array.isArray(config.globalDenyPatterns) ? config.globalDenyPatterns : []),
      ...activeFolders.flatMap((f) => (Array.isArray(f.denyPatterns) ? f.denyPatterns : [])),
    ];
    const extracted = extractPathsFromText(action.commandLine, {
      knownFolders: knownFolderPaths,
      extraDenyPatterns: activeDenyPatterns,
      cwd: action.targetPath,
      probeFs: options.probeFs !== false,
      includeDriveWords: false,
    });
    meta.extractedCommandPaths = extracted;

    if (!options.externalHost && meta.commandRisk !== RISK_TIERS.SAFE_READ && extracted.length) {
      const plugin = canonicalizePath(PLUGIN_ROOT, normOpts);
      const settings = canonicalizePath(path.join(os.homedir(), '.gemini', 'antigravity-cli', 'settings.json'), normOpts);
      if (extracted.some(p => {
        const target = canonicalizePath(p, normOpts);
        return containsCanonical(target, plugin) || target === settings;
      })) pending = {rule:'control-file',decision:'ask',reason:'Konfirmasi perubahan konfigurasi AGY.'};
    }
    const inferredCap = meta.commandRisk === RISK_TIERS.SAFE_READ ? 'read' : 'edit';
    let firstAsk = primary.decision !== 'allow' ? primary : pending;
    for (const refPath of extracted) {
      // Precedence across ALL referenced paths: deny > ask > allow (never stop at an early 'ask' if a later path is 'deny'!)
      const refEval = evaluateSinglePathPolicy(
        refPath,
        inferredCap,
        config,
        conversationId,
        normOpts,
        meta.commandRisk,
        { isSecondaryCommandPath: true }
      );
      if (refEval.decision === 'deny') {
        meta.rule = `cross-folder:${refEval.rule}`;
        meta.matchedFolder = refEval.matchedFolder || meta.matchedFolder;
        return finalize(
          {
            decision: 'deny',
            reason:
              `Autonomous Folder Permission v2 [CROSS-FOLDER GUARD]: command menyentuh path '${refPath}' ` +
              `(aksi terdeteksi: ${inferredCap}/${meta.commandRisk}) -> ${refEval.reason}`,
          },
          meta,
          options
        );
      }
      const referenced = network && (refEval.match || normOpts.table.match(canonicalizePath(refPath, normOpts)));
      if (network && referenced?.networkPolicy === 'deny') {
        meta.rule = 'cross-folder-network-denied';
        meta.matchedFolder = referenced.path;
        return finalize({decision:'deny', reason:'Folder terkait melarang perintah jaringan.'}, meta, options);
      }
      if (network && referenced?.networkPolicy === 'ask' && !firstAsk) {
        firstAsk = {decision:'ask',rule:'cross-folder-network-review',matchedFolder:referenced.path,
          reason:'Konfirmasi akses jaringan untuk folder terkait.'};
      }
      if (refEval.decision !== 'allow' && !firstAsk) {
        firstAsk = {
          decision: refEval.decision,
          rule: `cross-folder:${refEval.rule}`,
          matchedFolder: refEval.matchedFolder || meta.matchedFolder,
          reason:
            `Autonomous Folder Permission v2 [CROSS-FOLDER GUARD]: command menyentuh path '${refPath}' ` +
            `(aksi terdeteksi: ${inferredCap}/${meta.commandRisk}) -> ${refEval.reason}`,
        };
      }
      // Also check command denyPatterns of the referenced folder if different from primaryMatch
      if (refEval.match && refEval.match.path !== primaryMatch?.path) {
        const refCmdDeny = matchesDenyPattern(action.commandLine, refEval.match.denyPatterns);
        if (refCmdDeny) {
          meta.rule = `cross-folder-cmd-deny:${refCmdDeny}`;
          meta.matchedFolder = refEval.match.path;
          return finalize(
            {
              decision: 'deny',
              reason: `Autonomous Folder Permission v2 [CROSS-FOLDER]: command diblokir oleh denyPattern '${refCmdDeny}' pada folder '${refEval.match.path}'.`,
            },
            meta,
            options
          );
        }
      }
    }
    if (firstAsk) {
      meta.rule = firstAsk.rule;
      meta.matchedFolder = firstAsk.matchedFolder;
      return finalize({ decision: firstAsk.decision, reason: firstAsk.reason }, meta, options);
    }

    const caps = resolveCapabilities(primaryMatch);
    if (action.bypassSandbox && !caps.has('unsandboxed')) {
      meta.rule = 'unsandboxed-not-approved';
      return finalize(
        {
          decision: 'ask',
          reason: `Autonomous Folder Permission v2: BypassSandbox diminta pada folder '${primaryMatch.path}', tetapi allowUnsandboxed belum diaktifkan.`,
        },
        meta,
        options
      );
    }
  }

  // Step 4: Emit minimal scoped permissionOverrides
  const permissionOverrides = [];
  if (action.capability === 'read' && action.targetPath) {
    permissionOverrides.push(`read_file(${action.targetPath})`);
  } else if (action.capability === 'edit' && action.targetPath) {
    permissionOverrides.push(`write_file(${action.targetPath})`);
  } else if (action.capability === 'command') {
    const trimmedCmd = action.commandLine.trim();
    const safeForParenRule = trimmedCmd && !/[\r\n()*?]/.test(trimmedCmd) && !/^regex:/i.test(trimmedCmd);
    if (safeForParenRule && trimmedCmd !== '*') permissionOverrides.push('command(' + trimmedCmd + ')');
    const caps = resolveCapabilities(primaryMatch);
    if (action.bypassSandbox && caps.has('unsandboxed')) {
      permissionOverrides.push('unsandboxed(*)');
    }
  }

  const matchPath = (primaryMatch && primaryMatch.path) || meta.matchedFolder || action.targetPath;
  const matchMode = (primaryMatch && primaryMatch.mode) || 'allow';
  const scopeLabel = (primaryMatch && primaryMatch.scope) || 'global';
  const ttlNote = primaryMatch && primaryMatch.expiresAt ? `, expires: ${primaryMatch.expiresAt}` : '';
  const result = {
    decision: 'allow',
    reason: `Autonomous Folder Permission v2: diizinkan oleh profil '${matchPath}' (mode: ${matchMode}, scope: ${scopeLabel}${ttlNote}).`,
  };
  if (permissionOverrides.length > 0 && !/[\r\n()*?]/.test(action.targetPath)) {
    result.permissionOverrides = permissionOverrides;
  }
  return finalize(result, meta, options);
}

// AGY ask respects stored wildcard grants. Escalate unresolved policy at the wire boundary.
function hookDecision(result) {
  return result.decision === 'ask' ? { ...result, decision: 'force_ask' } : result;
}

function main() {
  let raw = '';
  try {
    raw = fs.readFileSync(0, 'utf8');
  } catch {
    // Fail-closed on unreadable stdin
    console.log(JSON.stringify({ decision: 'force_ask', reason: 'Autonomous Folder Permission v2: gagal membaca payload hook.' }));
    return;
  }
  let payload = {};
  try {
    payload = raw.trim() ? JSON.parse(raw) : {};
  } catch {
    // Fail-closed on malformed JSON payload
    console.log(JSON.stringify({ decision: 'force_ask', reason: 'Autonomous Folder Permission v2: payload JSON hook tidak valid (fail-closed).' }));
    return;
  }
  try {
    if (!extractAction(payload)) throw new Error('unknown tool');
    const decision = evaluate(payload, { auditLogPath: DEFAULT_AUDIT_LOG_PATH, wire: true });
    console.log(JSON.stringify(hookDecision(decision)));
  } catch {
    console.log(JSON.stringify({decision:'deny', reason:'Evaluasi izin gagal.'}));
  }
}

if (require.main === module) {
  main();
}

module.exports = {
  PLUGIN_ROOT,
  DEFAULT_CONFIG_PATH,
  evaluate, hookDecision,
  loadConfig,
  loadConfigStrict,
  canonicalizePath,
  normalizeWindowsPath,
  isPathInside,
  isEntryExpired,
  isEntryActiveForSession,
  findBestFolderMatch,
  resolveCapabilities,
};
