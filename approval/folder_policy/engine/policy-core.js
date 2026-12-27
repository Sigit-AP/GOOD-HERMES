'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');

const PLUGIN_ROOT = path.resolve(__dirname, '..');
const DEFAULT_CONFIG_PATH = path.join(PLUGIN_ROOT, 'folder-permissions.json');
const SCHEMA_VERSION = 2;

const VALID_MODES = new Set(['read', 'edit', 'read_edit', 'full', 'custom', 'deny']);
const VALID_SCOPES = new Set(['global', 'session']);

const MODE_CAPABILITIES = {
  read: new Set(['read']),
  edit: new Set(['edit']),
  read_edit: new Set(['read', 'edit']),
  full: new Set(['read', 'edit', 'command']),
  deny: new Set([]),
};

// Global secret/credential file patterns protected across all folders unless explicitly allowed
const DEFAULT_GLOBAL_SECRET_PATTERNS = [
  'regex:(^|[\\\\/])(?:\\.git-credentials|\\.docker[\\\\/]config\\.json|\\.kube[\\\\/]config|\\.ssh[\\\\/]config)$',
  'regex:(^|[\\\\/])\\.env($|\\.(?!example$|sample$|template$))',
  'regex:(^|[\\\\/])[^\\\\/]*github[^\\\\/]*\\.env$',
  'regex:\\.(pem|key|ppk|p12|pfx)$',
  'regex:(^|[\\\\/])(id_rsa|id_ed25519|id_ecdsa|id_dsa)$',
  'regex:(^|[\\\\/])(\\.npmrc|\\.pypirc|\\.netrc|_netrc)$',
  'regex:(^|[\\\\/])\\.aws[\\\\/]credentials$',
  'regex:(^|[\\\\/])(secrets?|credentials)\\.(json|ya?ml|toml)$',
];

function stripExtendedPrefix(raw) {
  let s = String(raw || '').trim().replace(/^["']|["']$/g, '');
  if (!s) return '';
  // Windows extended-length prefixes: \\?\C:\..., \\?\UNC\server\share, //?/C:/...
  if (/^(\\\\\?\\UNC\\|\/\/\?\/UNC\/)/i.test(s)) {
    return '\\\\' + s.slice(8);
  }
  if (/^(\\\\\?\\|\/\/\?\/|\\\\\.\\|\/\/\.\/)/.test(s)) {
    return s.slice(4);
  }
  return s;
}

function isWindowsStylePath(p) {
  return /^[a-zA-Z]:([\\/]|$)/.test(p) || p.startsWith('\\\\');
}

function canonicalizePath(rawPath, options = {}) {
  let cleaned = stripExtendedPrefix(rawPath);
  if (!cleaned) return '';

  // Expand home-relative paths (~, ~/..., ~\...) using options.homeDir or os.homedir()
  if (cleaned === '~' || cleaned.startsWith('~/') || cleaned.startsWith('~\\')) {
    const home = options.homeDir || os.homedir();
    if (home) {
      const rest = cleaned.slice(1).replace(/^[\\/]+/, '');
      cleaned = isWindowsStylePath(home)
        ? (rest ? path.win32.join(home, rest) : home)
        : (rest ? path.posix.join(home, rest) : home);
    }
  }

  const resolveSymlinks = options.resolveSymlinks === true;
  const realpathFn = options.realpathFn || options.nativeLookup || fs.realpathSync.native;

  if (isWindowsStylePath(cleaned)) {
    let win = cleaned.replace(/\//g, '\\');
    if (/^[a-zA-Z]:$/.test(win)) {
      win = win + '\\';
    }
    // Resolve .. and . lexically using win32 rules
    let resolved = path.win32.resolve(win);
    if (resolveSymlinks && (options.realpathFn || process.platform === 'win32')) {
      resolved = resolveRealpathSafe(resolved, true, realpathFn);
    }
    if (resolved.length > 3 && resolved.endsWith('\\')) {
      resolved = resolved.slice(0, -1);
    }
    return resolved.toLowerCase();
  }

  // POSIX path support (for unified cross-platform v2 spec)
  if (cleaned.startsWith('/')) {
    let resolved = path.posix.resolve(cleaned);
    if (resolveSymlinks && (options.realpathFn || process.platform !== 'win32')) {
      resolved = resolveRealpathSafe(resolved, false, realpathFn);
    }
    if (resolved.length > 1 && resolved.endsWith('/')) {
      resolved = resolved.slice(0, -1);
    }
    return resolved;
  }

  return '';
}

function resolveRealpathSafe(absPath, isWin, realpathFn = fs.realpathSync.native) {
  const pathMod = isWin ? path.win32 : path.posix;
  try {
    return realpathFn(absPath);
  } catch {
    // Walk up to nearest existing ancestor so symlink/junction escapes for non-existent children are caught
    const tail = [];
    let cur = absPath;
    for (let i = 0; i < 64; i++) {
      const parent = pathMod.dirname(cur);
      if (!parent || parent === cur) break;
      tail.unshift(pathMod.basename(cur));
      cur = parent;
      try {
        const realParent = realpathFn(cur);
        return pathMod.join(realParent, ...tail);
      } catch {
        // continue walking up
      }
    }
    return absPath;
  }
}

function normalizeWindowsPath(rawPath) {
  return canonicalizePath(rawPath, { resolveSymlinks: false });
}

function isPathInside(targetPath, folderPath, options = {}) {
  const target = canonicalizePath(targetPath, options);
  const folder = canonicalizePath(folderPath, options);
  return containsCanonical(target, folder);
}

function containsCanonical(target, folder) {
  if (!target || !folder) return false;
  if (target === folder) return true;

  const isWin = isWindowsStylePath(folder);
  const sep = isWin ? '\\' : '/';
  if (folder.endsWith(sep)) {
    return target.startsWith(folder);
  }
  return target.startsWith(folder + sep);
}

function parseTtlMs(ttlInput) {
  if (ttlInput === null || ttlInput === undefined || ttlInput === '') return null;
  if (typeof ttlInput === 'number' && Number.isFinite(ttlInput) && ttlInput > 0) {
    return ttlInput;
  }
  const s = String(ttlInput).trim().toLowerCase();
  const m = /^(\d+(?:\.\d+)?)\s*(s|sec|m|min|h|hr|d|day)s?$/.exec(s);
  if (!m) {
    throw new Error(`Invalid TTL '${ttlInput}'. Examples: 15m, 2h, 1d, 90s`);
  }
  const val = parseFloat(m[1]);
  const unit = m[2];
  const mult =
    unit.startsWith('s') ? 1000 :
    unit.startsWith('m') ? 60 * 1000 :
    unit.startsWith('h') ? 3600 * 1000 :
    86400 * 1000;
  return Math.round(val * mult);
}

function isEntryExpired(entry, nowMs = Date.now()) {
  if (!entry || !entry.expiresAt) return false;
  const exp = Date.parse(String(entry.expiresAt));
  if (!Number.isFinite(exp)) return true; // malformed expiry fails closed (treated as expired)
  return nowMs >= exp;
}

function isEntryActiveForSession(entry, conversationId, nowMs = Date.now()) {
  if (!entry || typeof entry !== 'object' || !entry.path) return false;
  if (entry.enabled === false) return false;
  if (isEntryExpired(entry, nowMs)) return false;
  const scope = String(entry.scope || 'global').toLowerCase();
  if (scope === 'session') {
    if (!conversationId || !entry.conversationId) return false;
    return String(entry.conversationId) === String(conversationId);
  }
  return true;
}

function resolveCapabilities(entry) {
  const mode = String((entry && entry.mode) || '').toLowerCase();
  if (mode === 'custom') {
    const perms = Array.isArray(entry.permissions) ? entry.permissions : [];
    const caps = new Set(perms.map((p) => String(p).toLowerCase()));
    if (entry.allowUnsandboxed === true && caps.has('command')) {
      caps.add('unsandboxed');
    }
    return caps;
  }
  const base = new Set(MODE_CAPABILITIES[mode] || []);
  if (entry && entry.allowUnsandboxed === true && base.has('command')) {
    base.add('unsandboxed');
  }
  if (entry && entry.allowSafeReadCommands === true && mode === 'read') {
    base.add('safe_read_command');
  }
  return base;
}

function findBestFolderMatch(targetPath, folders, conversationId = '', options = {}) {
  const nowMs = typeof options.nowMs === 'number' ? options.nowMs : Date.now();
  const table = prepareFolders(folders, conversationId, {...options, nowMs});
  return table.match(canonicalizePath(targetPath, options));
}

// Snapshot only for one operation. Never persist session state or symlink results.
function prepareFolders(folders, conversationId, options) {
  const active = (folders || []).filter(f => isEntryActiveForSession(f, conversationId, options.nowMs));
  const rows = active.map(entry => ({
    entry, root:canonicalizePath(entry.path, options),
    priority:entry.mode === 'deny' ? 3 : entry.scope === 'session' ? 2 : 1,
  })).sort((a,b) => b.root.length - a.root.length || b.priority - a.priority);
  return {active, match(target) {
    return rows.find(row => containsCanonical(target, row.root))?.entry || null;
  }};
}

const builtins = new Map(DEFAULT_GLOBAL_SECRET_PATTERNS.map(p => [p, new RegExp(p.slice(6), 'i')]));

function matchesDenyPattern(value, denyPatterns) {
  if (!Array.isArray(denyPatterns) || denyPatterns.length === 0 || !value) return null;
  const str = String(value);
  const hay = str.toLowerCase();
  for (const pattern of denyPatterns) {
    if (!pattern || typeof pattern !== 'string') continue;
    const trimmed = pattern.trim();
    if (!trimmed) continue;
    if (trimmed.startsWith('regex:')) {
      try {
        const re = builtins.get(trimmed) || new RegExp(trimmed.slice(6), 'i');
        if (re.test(str)) return trimmed;
      } catch {
        // invalid regex logged in doctor; fail safe by ignoring bad pattern rather than crashing
      }
    } else if (hay.includes(trimmed.toLowerCase())) {
      return trimmed;
    }
  }
  return null;
}

function validatePatterns(patterns) {
  const errors = [];
  for (const p of patterns || []) {
    if (typeof p !== 'string' || !p.trim()) {
      errors.push(`Empty or non-string pattern: ${JSON.stringify(p)}`);
      continue;
    }
    const trimmed = p.trim();
    if (trimmed.startsWith('regex:')) {
      try {
        new RegExp(trimmed.slice(6), 'i');
      } catch (err) {
        errors.push(`Invalid regex '${trimmed}': ${err.message}`);
      }
    }
  }
  return errors;
}

function defaultConfigObject() {
  return {
    version: SCHEMA_VERSION,
    description:
      'Per-folder autonomous permission registry v2 (Windows & POSIX). Supports global/session scopes, TTL expiry, global secret guards, and fail-closed enforcement.',
    defaultUnregisteredBehavior: 'ask',
    supportedModes: ['read', 'edit', 'read_edit', 'full', 'custom', 'deny'],
    globalSecretProtection: true,
    folders: [],
  };
}

function registryError(config) {
  if (config.version !== undefined && ![1,2].includes(config.version)) return 'Unsupported registry version';
  if (config.defaultUnregisteredBehavior !== undefined &&
      !['allow','deny','ask','force_ask'].includes(config.defaultUnregisteredBehavior)) return 'Invalid default policy';
  if (config.globalSecretProtection !== undefined && typeof config.globalSecretProtection !== 'boolean')
    return 'Invalid secret policy';
  const validPatterns = xs => xs === undefined || (Array.isArray(xs) && !validatePatterns(xs).length);
  if (!validPatterns(config.globalDenyPatterns)) return 'Invalid global deny patterns';
  for (const [index, f] of config.folders.entries()) {
    if (!f || typeof f.path !== 'string' || !canonicalizePath(f.path) ||
        (f.networkPolicy !== undefined && !['allow','deny','ask'].includes(f.networkPolicy)) ||
        (f.mode === 'custom' && (!Array.isArray(f.permissions) ||
          f.permissions.some(p => !['read','edit','command','safe_read_command','unsandboxed'].includes(p)))) ||
        !VALID_MODES.has(f.mode) || !VALID_SCOPES.has(f.scope ?? 'global') ||
        (f.scope === 'session' && (typeof f.conversationId !== 'string' || !f.conversationId.trim())) ||
        (f.expiresAt !== undefined && (typeof f.expiresAt !== 'string' || !Number.isFinite(Date.parse(f.expiresAt)))) ||
        ['enabled','approvedByUser','allowSecrets','allowUnsandboxed','allowSafeReadCommands']
          .some(k => f[k] !== undefined && typeof f[k] !== 'boolean') ||
        !validPatterns(f.denyPatterns)) return 'Invalid folder rule at index ' + index;
  }
  return null;
}

// Windows can hold a handle briefly after another process closes or replaces a file.
// Only retry idempotent I/O steps. Never run a mutation twice.
function retrySharing(operation) {
  for (let attempt = 0; ; attempt++) {
    try { return operation(); }
    catch (err) {
      if (!['EPERM','EBUSY','EACCES'].includes(err.code) || attempt >= 5) throw err;
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 5 * 2 ** attempt);
    }
  }
}

function loadConfigStrict(configPath = DEFAULT_CONFIG_PATH) {
  try {
    retrySharing(() => fs.lstatSync(configPath));
  } catch (err) {
    if (err.code !== 'ENOENT') return {config:null,error:'Cannot inspect registry',missing:false};
    return { config: defaultConfigObject(), error: null, missing: true };
  }
  try {
    const raw = retrySharing(() => fs.readFileSync(configPath, 'utf8'));
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || !Array.isArray(parsed.folders)) {
      return {
        config: null,
        error: 'Malformed folder-permissions.json: expected JSON object with "folders" array.',
        missing: false,
      };
    }
    const error = registryError(parsed);
    if (error) return {config:null, error, missing:false};
    return {
      config: {
        version: parsed.version || 1,
        description: parsed.description || defaultConfigObject().description,
        defaultUnregisteredBehavior: parsed.defaultUnregisteredBehavior || 'ask',
        supportedModes: Array.isArray(parsed.supportedModes)
          ? parsed.supportedModes
          : ['read', 'edit', 'read_edit', 'full', 'custom', 'deny'],
        globalSecretProtection: parsed.globalSecretProtection !== false,
        globalDenyPatterns: Array.isArray(parsed.globalDenyPatterns) ? parsed.globalDenyPatterns : [],
        auditLogPath: typeof parsed.auditLogPath === 'string' ? parsed.auditLogPath : undefined,
        folders: parsed.folders,
      },
      error: null,
      missing: false,
    };
  } catch (err) {
    return {
      config: null,
      error: `Failed to parse ${configPath}: ${err.message}`,
      missing: false,
    };
  }
}

function loadConfig(configPath = DEFAULT_CONFIG_PATH) {
  const res = loadConfigStrict(configPath);
  return res.config || defaultConfigObject();
}

function atomicWriteJson(filePath, obj) {
  const dir = path.dirname(filePath);
  fs.mkdirSync(dir, { recursive: true });
  const tmpPath = path.join(
    dir,
    `.${path.basename(filePath)}.${process.pid}.${Date.now()}.tmp`
  );
  const content = JSON.stringify(obj, null, 2) + '\n';
  const fd = fs.openSync(tmpPath, 'wx', 0o600);
  try {
    try {
      fs.writeFileSync(fd, content, 'utf8');
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
    // Never replace a failed atomic rename with a partial in-place copy.
    retrySharing(() => fs.renameSync(tmpPath, filePath));
  } catch (err) {
    try { fs.unlinkSync(tmpPath); } catch { /* preserve original error */ }
    throw err;
  }
}

module.exports = {
  PLUGIN_ROOT,
  DEFAULT_CONFIG_PATH,
  SCHEMA_VERSION,
  VALID_MODES,
  VALID_SCOPES,
  MODE_CAPABILITIES,
  DEFAULT_GLOBAL_SECRET_PATTERNS,
  stripExtendedPrefix,
  isWindowsStylePath,
  canonicalizePath,
  normalizeWindowsPath,
  isPathInside,
  parseTtlMs,
  isEntryExpired,
  isEntryActiveForSession,
  resolveCapabilities,
  findBestFolderMatch, prepareFolders, containsCanonical,
  matchesDenyPattern,
  validatePatterns, registryError,
  defaultConfigObject,
  loadConfigStrict,
  loadConfig,
  atomicWriteJson, retrySharing,
};
