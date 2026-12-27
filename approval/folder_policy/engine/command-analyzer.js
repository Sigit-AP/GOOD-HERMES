'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const {
  PLUGIN_ROOT,
  DEFAULT_CONFIG_PATH,
  DEFAULT_GLOBAL_SECRET_PATTERNS,
  canonicalizePath,
  isWindowsStylePath,
  isPathInside,
  matchesDenyPattern,
} = require('./policy-core.js');

const RISK_TIERS = {
  SAFE_READ: 'SAFE_READ',
  WORKSPACE_WRITE: 'WORKSPACE_WRITE',
  NETWORK_EXFIL: 'NETWORK_EXFIL',
  OBFUSCATED: 'OBFUSCATED',
  PRIVILEGED_DESTRUCTIVE: 'PRIVILEGED_DESTRUCTIVE',
};

// Unconditional hardline destructive commands (blocked even under full autonomous mode)
const HARDLINE_DESTRUCTIVE_PATTERNS = [
  { id: 'ps-remove-drive-root', re: /\b(remove-item|ri|del|erase|rd|rmdir)\b[^;\n&|]*["']?[a-z]:[\\/](?:\*(?:\.\*)?)?["']?(?:\s|$|[;&|)}])/i },
  // Driveless current-drive root: `Remove-Item -Recurse -Force \`, `rd /s /q \`, `ri -r -fo /`
  {
    id: 'ps-remove-current-drive-root',
    re: /\b(remove-item|ri|del|erase|rd|rmdir)\b[^;\n&|]*?(?:\s|=|:)["']?[\\/]+(?:\*(?:\.\*)?)?["']?(?=\s|$|[;&|)}])/i,
  },
  // Pipeline root wipe: `Get-ChildItem \ | Remove-Item -Recurse -Force`
  {
    id: 'ps-pipe-remove-root',
    re: /\b(get-childitem|gci|ls|dir)\b(?:\s+-[\w:]+)*\s+["']?(?:[a-z]:)?[\\/]\*?["']?\s*\|[^;\n]*\b(remove-item|ri|rm|del|erase|rd|rmdir)\b/i,
  },
  // `find / -delete`, `find / -exec rm ...`
  {
    id: 'find-root-delete',
    re: /\bfind\s+["']?(?:[\\/]+|[a-z]:[\\/]?|~|\$\{?HOME\}?)["']?(?:\s[^\n;|&]*)?\s-(?:delete\b|exec(?:dir)?\s+(?:\S*[\\/])?rm\b)/i,
  },
  { id: 'disk-format', re: /\b(format\s+[a-z]:|diskpart\b|mkfs\.[a-z0-9]+|fdisk\b|wipefs\b)/i },
  { id: 'dd-device', re: /\bdd\b[^\n]*\bof=\/dev\/(sd|nvme|hd|vd|disk)/i },
  { id: 'cipher-wipe', re: /\bcipher\s+\/w:/i },
  { id: 'reg-delete-hklm', re: /\breg(\.exe)?\s+delete\s+hklm\\/i },
  { id: 'bcdedit-boot', re: /\bbcdedit(\.exe)?\b/i },
  { id: 'system-shutdown', re: /\b(shutdown(\.exe)?\s+[/-][sr]|reboot\b|halt\b|poweroff\b)/i },
  { id: 'fork-bomb', re: /:\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:/ },
  { id: 'takeown-system', re: /\b(takeown|icacls)\b[^\n]*c:\\windows/i },
];

// Obfuscated or remote-pipe execution patterns (escalate to ask/deny)
// Note: PowerShell -EncodedCommand / -ec is checked via statement-scoped hasPowerShellEncodedFlag() so inner commands
// like `powershell -Command "node -e ..."` or `rg -e ...` never trigger false positives.
const OBFUSCATED_EXEC_PATTERNS = [
  { id: 'pipe-to-iex', re: /\b(irm|invoke-restmethod|iwr|invoke-webrequest|curl|wget)\b[^\n]*\|\s*(iex|invoke-expression|sh|bash|zsh|pwsh|powershell)\b/i },
  { id: 'iex-remote', re: /\b(iex|invoke-expression)\s*\(\s*(irm|invoke-restmethod|iwr|invoke-webrequest)\b/i },
  { id: 'base64-exec', re: /\bbase64\s+(-d|--decode)\b[^\n]*\|\s*(sh|bash|python|node|perl)/i },
];

const PS_ENCODED_FLAG_RE =
  /^[-/](ec|e|en|enc|enco|encod|encode|encoded|encodedc|encodedco|encodedcom|encodedcomm|encodedcomma|encodedcomman|encodedcommand)(?::.*)?$/i;

const PS_COMMAND_FLAG_RE =
  /^[-/](c|cmd|co|com|comm|comma|comman|command|f|fi|fil|file)(?::.*)?$/i;

const PS_VALUE_FLAG_EXACT = new Set(['ep', 'w', 'if', 'of', 'v', 'wd', 'psc']);
const PS_VALUE_FLAG_PREFIXES = [
  { full: 'executionpolicy', min: 2 },
  { full: 'windowstyle', min: 2 },
  { full: 'inputformat', min: 1 },
  { full: 'outputformat', min: 1 },
  { full: 'configurationname', min: 4 },
  { full: 'configurationfile', min: 4 },
  { full: 'psconsolefile', min: 2 },
  { full: 'workingdirectory', min: 2 },
  { full: 'settingsfile', min: 2 },
  { full: 'custompipename', min: 2 },
  { full: 'version', min: 1 },
];

function isPowerShellValueFlag(flagName) {
  const lower = String(flagName || '').toLowerCase();
  if (!lower) return false;
  if (PS_VALUE_FLAG_EXACT.has(lower)) return true;
  return PS_VALUE_FLAG_PREFIXES.some(
    ({ full, min }) => lower.length >= min && lower.length <= full.length && full.startsWith(lower)
  );
}

// Network / remote transfer patterns
const NETWORK_PATTERNS = [
  /\b(curl|wget|irm|invoke-webrequest|invoke-restmethod|scp|sftp|rsync|ssh|ftp|nc|ncat|netcat)\b/i,
  /\b(?:git\s+(?:push|fetch|pull|clone)|docker\s+push|gh\s+release\s+create)\b/i,
  /\b(npm|pnpm|yarn|pip|uv)\s+(install|add|publish|dlx)\b/i,
];

// Mutating / write command indicators
const WRITE_COMMAND_PATTERNS = [
  /(^|[^2&])>>?(?!=)/, // output redirection > or >>
  /\b(set-content|add-content|out-file|new-item|remove-item|move-item|copy-item|rename-item|clear-content|sc|ac|rm|mv|cp|mkdir|rmdir|del|rd|ren|robocopy|xcopy|touch|chmod|chown|truncate|tee|sed\s+-i|perl\s+-pi)\b/i,
  /\bgit\s+(commit|push|reset|checkout|clean|rebase|merge|cherry-pick|stash|apply|am|tag)\b/i,
  /\bgit\s+branch\s+(?!(?:--list|-l|-a|--all|-r|--remotes|-v|-vv|--show-current)(?:\s|$))/i,
  /\bgit\s+(diff|log|show)\b[^\n]*--output(?:=|\s)/i,
  /\b(python|python3|py|node)\b[^\n]*\b(write_text|write_bytes|unlink|rmtree|writeFileSync|unlinkSync|rmSync|renameSync)\b/i,
];

// Strictly single-command safe read-only allowlist (no chaining, no redirection)
const SHELL_CHAIN_RE = /[;&|`]|\$\(|>>?|<\(/;
const SAFE_READ_CMD_PATTERNS = [
  /^(git\s+(status|log|diff|show|rev-parse|ls-files|describe))\b/i,
  /^git\s+branch(?:\s+(?:--list|-l|-a|--all|-r|--remotes|-v|-vv|--show-current))*\s*$/i,
  /^(ls|dir|pwd|whoami|where|which|Get-ChildItem|Get-Location|Test-Path)\b/i,
  /^(rg|findstr|Select-String|Get-Content|type|cat|head|tail|wc)\b/i,
  /^(node|python|python3|py|git|npm|pnpm|uv)\s+(--version|-v|-V|--help|-h)$/i,
];

function isSafePluginManagementCommand(commandLine, cwd = '') {
  if (!commandLine || typeof commandLine !== 'string') return false;
  const trimmed = commandLine.trim();
  if (!/^node(?:\.exe)?\s+/i.test(trimmed) || SHELL_CHAIN_RE.test(trimmed) || /[\r\n]/.test(trimmed)) {
    return false;
  }
  // Validate EVERY --config occurrence (no duplicates, no external paths!) and block --audit-log overrides
  if (/(?:^|\s)--audit-log(?:=|\s|$)/i.test(trimmed)) {
    return false;
  }
  const cfgFlagRe = /(?:^|\s)--config(?:=|\s+)(?:"([^"]+)"|'([^']+)'|(\S+))/gi;
  let normDefaultCfg;
  let cfgMatch;
  let cfgCount = 0;
  while ((cfgMatch = cfgFlagRe.exec(trimmed)) !== null) {
    cfgCount += 1;
    if (cfgCount > 1) return false;
    const cfgArg = cfgMatch[1] || cfgMatch[2] || cfgMatch[3] || '';
    normDefaultCfg ??= canonicalizePath(DEFAULT_CONFIG_PATH, { resolveSymlinks: true });
    const normCfgArg = canonicalizePath(cfgArg, { resolveSymlinks: true });
    if (!normCfgArg || normCfgArg !== normDefaultCfg) {
      return false;
    }
  }
  // Reject bare --config without value
  if (/(?:^|\s)--config\s*$/i.test(trimmed)) return false;

  // Must invoke node directly on manage-folder-permissions.js or sync-settings-snippet.js inside PLUGIN_ROOT
  const m = /^node(?:\.exe)?\s+(?:"([^"]+)"|'([^']+)'|(\S+))(.*)$/i.exec(trimmed);
  if (!m) return false;
  const scriptArg = m[1] || m[2] || m[3] || '';
  const tailArgs = (m[4] || '').trim();
  const manageExact = canonicalizePath(path.join(PLUGIN_ROOT, 'scripts', 'manage-folder-permissions.js'));
  const syncExact = canonicalizePath(path.join(PLUGIN_ROOT, 'scripts', 'sync-settings-snippet.js'));

  let resolvedArg = scriptArg;
  if (!isWindowsStylePath(scriptArg) && !scriptArg.startsWith('/')) {
    if (!cwd) return false;
    resolvedArg = isWindowsStylePath(cwd)
      ? path.win32.resolve(cwd, scriptArg)
      : path.posix.resolve(cwd, scriptArg);
  }
  const normArg = canonicalizePath(resolvedArg);
  if (normArg === syncExact) {
    // sync-settings-snippet.js takes an optional positional config path — disallow extra args to prevent external reads
    return tailArgs === '';
  }
  return normArg === manageExact;
}

// Exec wrappers that run their argument as a command (sudo rm ..., nohup rm ..., timeout 10 rm ...)
const EXEC_WRAPPER_RE =
  /^(?:[^\s"']*[\\/])?(sudo|doas|nohup|command|builtin|exec|time|nice|ionice|busybox|xargs|stdbuf|timeout|setsid|chrt|unbuffer)(?:\.exe)?(?:\s+|$)/i;
const WRAPPER_VALUE_FLAGS = new Set([
  '-u', '-g', '-n', '-c', '-p', '-h', '-C', '-s', '-k', '-o', '-e', '-l', '-P', '-d', '-a', '-I', '-L',
  '--user', '--group', '--signal', '--kill-after',
]);

function stripExecWrappers(stmt) {
  let cur = String(stmt || '').trim();
  for (let k = 0; k < 6; k++) {
    const m = EXEC_WRAPPER_RE.exec(cur);
    if (!m) break;
    const name = m[1].toLowerCase();
    let rest = cur.slice(m[0].length);
    for (let g = 0; g < 12; g++) {
      const fm = /^(\S+)(\s+|$)/.exec(rest);
      if (!fm) break;
      const tok = fm[1];
      if (tok.startsWith('-')) {
        rest = rest.slice(fm[0].length);
        if (!tok.includes('=') && WRAPPER_VALUE_FLAGS.has(tok)) {
          const vm = /^(\S+)(\s+|$)/.exec(rest);
          if (vm) rest = rest.slice(vm[0].length);
        }
        continue;
      }
      if (name === 'timeout' && /^\d+(?:\.\d+)?[smhd]?$/i.test(tok)) {
        rest = rest.slice(fm[0].length);
        continue;
      }
      break;
    }
    cur = stripShellCallPrefixes(rest.trim());
  }
  return cur;
}

// rm targets that mean filesystem root, drive root, or the whole home directory
const RM_ROOT_TARGET_RE =
  /^(?:(?:[a-z]:)?[\\/]+(?:\.[\\/]*)*(?:\*(?:\.\*)?)?|~(?:[\\/]\*?)?|\*|\$\{?HOME\}?(?:[\\/]\*?)?)$/i;

// Statically resolvable environment-variable path prefixes ($HOME, $env:USERPROFILE, %SystemDrive%, ...)
function buildEnvExpansionMap(options = {}) {
  const home = String(options.homeDir || os.homedir() || '');
  const env = options.env || process.env;
  const isWinHome = /^[a-zA-Z]:[\\/]/.test(home);
  const homeDrive = isWinHome ? home.slice(0, 2) : '';
  const systemDrive = isWinHome ? (/^[a-zA-Z]:$/.test(String(env.SystemDrive || '')) ? env.SystemDrive : homeDrive) : '';
  const map = { HOME: home, USERPROFILE: home };
  const tmp = os.tmpdir();
  if (tmp) {
    map.TEMP = tmp;
    map.TMP = tmp;
    map.TMPDIR = tmp;
  }
  if (isWinHome) {
    map.HOMEDRIVE = homeDrive;
    map.HOMEPATH = home.slice(2);
    map.SYSTEMDRIVE = systemDrive;
    map.SYSTEMROOT = `${systemDrive}\\Windows`;
    map.WINDIR = `${systemDrive}\\Windows`;
    map.APPDATA = path.win32.join(home, 'AppData', 'Roaming');
    map.LOCALAPPDATA = path.win32.join(home, 'AppData', 'Local');
  }
  return map;
}

function expandKnownEnvRefs(text, options = {}) {
  if (!text || typeof text !== 'string') return text || '';
  const map = buildEnvExpansionMap(options);
  const sub = (whole, name) => {
    const val = map[String(name).toUpperCase()];
    return val ? val : whole;
  };
  return text
    .replace(/\$env:([A-Za-z_][A-Za-z0-9_]*)/gi, sub)
    .replace(/%([A-Za-z_][A-Za-z0-9_]*)%/g, sub)
    .replace(/\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}/gi, sub)
    .replace(/\$([A-Za-z_][A-Za-z0-9_]*)\b(?!:)/g, sub);
}

// An env-var reference used as a path prefix that could not be resolved statically ($env:X\..., %X%\..., ${X}/...)
function findUnresolvedEnvPathRef(text) {
  if (!text || typeof text !== 'string') return null;
  const m = /(\$env:[A-Za-z_][A-Za-z0-9_]*|%[A-Za-z_][A-Za-z0-9_]*%|\$\{(?:env:)?[A-Za-z_][A-Za-z0-9_]*\}|\$[A-Za-z_][A-Za-z0-9_]*)[\\/]/i.exec(
    text
  );
  return m ? m[1] : null;
}

function isDestructiveRmRoot(cmd, depth = 0) {
  if (!cmd || depth >= 3) return false;
  for (const payload of extractEmbeddedCmdPayloads(cmd)) {
    if (payload !== cmd && isDestructiveRmRoot(payload, depth + 1)) return true;
  }
  const stmts = splitShellStatements(cmd);
  for (const stmt of stmts) {
    const cleaned = stripExecWrappers(stripShellCallPrefixes(stmt));
    const m = /^(?:(?:[^\s"']+[\\/])?rm(?:\.exe)?)\s+(.+)$/i.exec(cleaned);
    if (m) {
      const toks = [];
      const tokRe = /"([^"\r\n]*)"|'([^'\r\n]*)'|(\S+)/g;
      let tm;
      while ((tm = tokRe.exec(m[1])) !== null) {
        toks.push(tm[1] !== undefined ? tm[1] : tm[2] !== undefined ? tm[2] : tm[3]);
      }
      let hasRecursive = false;
      let hasForce = false;
      let afterDoubleDash = false;
      const targets = [];
      for (const t of toks) {
        if (!afterDoubleDash && t === '--') {
          afterDoubleDash = true;
          continue;
        }
        if (!afterDoubleDash && t.startsWith('--')) {
          const lower = t.toLowerCase();
          if (lower === '--recursive') hasRecursive = true;
          else if (lower === '--force') hasForce = true;
          continue;
        }
        if (!afterDoubleDash && t.startsWith('-') && t.length > 1) {
          if (/[rR]/.test(t)) hasRecursive = true;
          if (/f/.test(t)) hasForce = true;
          continue;
        }
        targets.push(t);
      }
      if (hasRecursive && hasForce) {
        for (const tgt of targets) {
          if (RM_ROOT_TARGET_RE.test(tgt)) {
            return true;
          }
        }
      }
    }
    const nested = extractNestedShellPayload(stmt) || extractGroupingBlockPayload(stmt);
    if (nested && nested !== stmt && isDestructiveRmRoot(nested, depth + 1)) {
      return true;
    }
  }
  return false;
}

function classifyCommandRisk(commandLine, options = {}) {
  const cmd = String(commandLine || '').trim();
  if (!cmd) {
    return { tier: RISK_TIERS.SAFE_READ, ruleId: null };
  }

  // Hardline checks run on BOTH the raw text and the env-expanded text ($env:SystemDrive\ -> C:\)
  const expanded = expandKnownEnvRefs(cmd, options);
  const variants = expanded !== cmd ? [cmd, expanded] : [cmd];
  for (const v of variants) {
    if (isDestructiveRmRoot(v)) {
      return { tier: RISK_TIERS.PRIVILEGED_DESTRUCTIVE, ruleId: 'rm-root' };
    }
    for (const rule of HARDLINE_DESTRUCTIVE_PATTERNS) {
      if (rule.re.test(v)) {
        return { tier: RISK_TIERS.PRIVILEGED_DESTRUCTIVE, ruleId: rule.id };
      }
    }
  }
  if (hasPowerShellEncodedFlag(cmd)) {
    return { tier: RISK_TIERS.OBFUSCATED, ruleId: 'ps-encoded-cmd' };
  }
  for (const rule of OBFUSCATED_EXEC_PATTERNS) {
    if (rule.re.test(cmd)) {
      return { tier: RISK_TIERS.OBFUSCATED, ruleId: rule.id };
    }
  }

  const hasChaining = SHELL_CHAIN_RE.test(cmd);
  const isWrite = WRITE_COMMAND_PATTERNS.some((re) => re.test(cmd));
  const isNetwork = NETWORK_PATTERNS.some((re) => re.test(cmd));

  if (isNetwork) {
    return { tier: RISK_TIERS.NETWORK_EXFIL, ruleId: 'network-command' };
  }
  if (isWrite) {
    return { tier: RISK_TIERS.WORKSPACE_WRITE, ruleId: 'write-command' };
  }
  if (!hasChaining && SAFE_READ_CMD_PATTERNS.some((re) => re.test(cmd))) {
    return { tier: RISK_TIERS.SAFE_READ, ruleId: 'safe-read-command' };
  }
  // Unknown/chained commands conservatively treated as WORKSPACE_WRITE (never silently SAFE_READ)
  return { tier: RISK_TIERS.WORKSPACE_WRITE, ruleId: 'unclassified-command' };
}

/**
 * Smart Windows & POSIX path extractor that handles spaces in folder/file names by:
 * 1) Extracting quoted paths verbatim,
 * 2) Matching longest known registered folder paths (even unquoted with spaces!),
 * 3) Extending unquoted Windows paths across spaces when the extended path exists on disk,
 * 4) Falling back to standard unquoted path tokens & "drive X" mentions.
 */
const NAV_VALUE_FLAGS = new Set([
  '-stackname', '-erroraction', '-ea', '-warningaction', '-wa',
  '-informationaction', '-infa', '-informationvariable', '-iv',
  '-progressaction', '-proga', '-errorvariable', '-ev',
  '-warningvariable', '-wv', '-outvariable', '-ov',
  '-outbuffer', '-ob', '-pipelinevariable', '-pv',
]);

function stripGroupingWrappers(stmt) {
  let s = String(stmt || '').trim();
  // Strip leading PowerShell/POSIX grouping: &, dot-source before {/(, $(, (, {, whitespace
  s = s.replace(/^(?:[&.]\s*(?=[({]))?[\s($@{]+/, '').trim();
  // Strip unbalanced trailing grouping delimiters
  s = s.replace(/[\s)}]+$/, '').trim();
  return s;
}

function parseNavTarget(stmt) {
  const cleanedStmt = stripGroupingWrappers(stmt);
  if (!cleanedStmt) return null;

  // Support cmd.exe no-space forms: cd.., cd\, cd/, cd\Restricted Folder, chdir.., chdir\foo
  const noSpaceCmd = /^(?:cd|chdir)(\.\.(?:[\\/].*)?|[\\/].*)$/i.exec(cleanedStmt);
  if (noSpaceCmd) {
    return noSpaceCmd[1].trim();
  }

  const head = /^["']?(?:cd|chdir|set-location|sl|pushd|push-location)["']?\s+(.+)$/i.exec(cleanedStmt);
  if (!head) return null;
  const rest = head[1].trim();
  const tokens = [];
  const tokRe = /"([^"\r\n]*)"|'([^'\r\n]*)'|(\S+)/g;
  let m;
  while ((m = tokRe.exec(rest)) !== null) {
    if (m[1] !== undefined) tokens.push({ value: m[1], quoted: true });
    else if (m[2] !== undefined) tokens.push({ value: m[2], quoted: true });
    else tokens.push({ value: m[3], quoted: false });
  }

  const positional = [];
  let explicitTarget = null;
  for (let i = 0; i < tokens.length; i++) {
    const t = tokens[i];
    if (!t.quoted) {
      const lower = t.value.toLowerCase();
      // cmd.exe "cd /d <dir>"
      if (lower === '/d') continue;
      // PowerShell -Path:<val> or -LiteralPath:<val> (may continue across unquoted spaces until next -flag!)
      const colonMatch = /^-(?:literalpath|path):(.*)$/i.exec(t.value);
      if (colonMatch) {
        const parts = [];
        if (colonMatch[1]) parts.push(colonMatch[1].replace(/^["']|["']$/g, ''));
        while (i + 1 < tokens.length && !tokens[i + 1].quoted && !tokens[i + 1].value.startsWith('-')) {
          parts.push(tokens[++i].value);
        }
        if (parts.length > 0) explicitTarget = parts.join(' ');
        continue;
      }
      if (lower === '-path' || lower === '-literalpath') {
        if (i + 1 < tokens.length) {
          const next = tokens[++i];
          if (next.quoted) {
            explicitTarget = next.value;
          } else {
            const parts = [next.value];
            while (i + 1 < tokens.length && !tokens[i + 1].quoted && !tokens[i + 1].value.startsWith('-')) {
              parts.push(tokens[++i].value);
            }
            explicitTarget = parts.join(' ');
          }
        }
        continue;
      }
      if (NAV_VALUE_FLAGS.has(lower)) {
        i += 1; // skip flag's value argument
        continue;
      }
      if (t.value.startsWith('-')) {
        // Skip boolean switches like -PassThru, -UseTransaction, or -ErrorAction:Stop
        continue;
      }
    }
    if (t.quoted) {
      if (positional.length === 0) return t.value;
      break;
    }
    positional.push(t.value);
    // Stop joining unquoted positional segments at the next flag token
    if (i + 1 < tokens.length && !tokens[i + 1].quoted && tokens[i + 1].value.startsWith('-')) {
      break;
    }
  }
  if (explicitTarget) return explicitTarget.trim();
  if (positional.length > 0) return positional.join(' ').trim();
  return null;
}

function extractBalancedBlock(s, openCh, closeCh) {
  let depth = 0;
  let quote = null;
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (quote) {
      if ((ch === '\\' || ch === '`') && i + 1 < s.length && (s[i + 1] === quote || s[i + 1] === ch)) {
        i += 1;
        continue;
      }
      if (ch === quote) {
        if (s[i + 1] === quote) { i += 1; continue; }
        quote = null;
      }
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      continue;
    }
    if (ch === openCh) depth += 1;
    else if (ch === closeCh) {
      depth -= 1;
      if (depth === 0) return s.slice(1, i).trim();
    }
  }
  return s.slice(1).trim();
}

function unwrapLeadingQuotedPayload(raw, options = {}) {
  let s = String(raw || '').trim();
  if (!s) return '';
  // Strip optional POSIX '-- ' end-of-options marker
  if (s.startsWith('--') && (s.length === 2 || /\s/.test(s[2]))) {
    s = s.slice(2).trim();
  }
  // Strip bash ANSI-C $'...' prefix and remember to unescape \n/\r/\t
  let isAnsiC = false;
  if (s.startsWith("$'")) {
    s = s.slice(1);
    isAnsiC = true;
  }
  if (!s) return '';

  // Balanced scriptblock { ... } or subshell ( ... )
  if (s[0] === '{') return extractBalancedBlock(s, '{', '}');
  if (s[0] === '(') return extractBalancedBlock(s, '(', ')');

  // Triple-quoted payload (e.g. powershell -Command """cd ..; ls""")
  if (s.startsWith('"""')) {
    const endTriple = s.indexOf('"""', 3);
    return (endTriple > 0 ? s.slice(3, endTriple) : s.slice(3)).trim();
  }

  // Windows cmd.exe /c strips ONLY the outermost first and last '"' (even when inner quotes exist anywhere inside!)
  if (options.cmdOutermost === true && s[0] === '"') {
    const lastQ = s.lastIndexOf('"');
    if (lastQ > 0) {
      return s.slice(1, lastQ).trim();
    }
  }

  // Fallback outer-quoted payload starting with a quoted token: ""exe" args & ..."
  if (s.startsWith('""') && !s.startsWith('"""')) {
    const lastQ = s.lastIndexOf('"');
    if (lastQ > 1) {
      return s.slice(1, lastQ).trim();
    }
  }

  // Escape-aware quoted string ("..." or '...'): handles \", `", "", '' even with trailing 2>&1 / > nul!
  if (s[0] === '"' || s[0] === "'") {
    const q = s[0];
    let out = '';
    for (let i = 1; i < s.length; i++) {
      const ch = s[i];
      if (isAnsiC && ch === '\\' && i + 1 < s.length) {
        const next = s[i + 1];
        if (next === 'n') { out += '\n'; i += 1; continue; }
        if (next === 'r') { out += '\r'; i += 1; continue; }
        if (next === 't') { out += '\t'; i += 1; continue; }
        if (next === "'" || next === '\\') { out += next; i += 1; continue; }
      }
      if (q === '"' && (ch === '\\' || ch === '`') && i + 1 < s.length) {
        const next = s[i + 1];
        if (next === '"' || next === '\\' || next === '`') {
          out += next;
          i += 1;
          continue;
        }
      }
      if (ch === q) {
        if (s[i + 1] === q) {
          out += q;
          i += 1;
          continue;
        }
        return out.trim();
      }
      out += ch;
    }
    return out.trim();
  }
  return s;
}

function extractGroupingBlockPayload(stmt) {
  const s = String(stmt || '').trim();
  // Match top-level PowerShell/POSIX grouping blocks: & { ... }, . { ... }, .{...}, { ... }, $( ... ), ( ... )
  const m = /^(?:(?:[&.]\s*)?([({])|\$\(([\s\S]*)\))$/.exec(s);
  if (!m) {
    const lead = /^(?:[&.]\s*)?(\$\(|[({])/.exec(s);
    if (!lead) return null;
    const tok = lead[1];
    const startIdx = s.indexOf(tok);
    const tail = tok === '$(' ? s.slice(startIdx + 1) : s.slice(startIdx);
    const open = tail[0];
    const close = open === '{' ? '}' : ')';
    const inner = extractBalancedBlock(tail, open, close);
    return inner || null;
  }
  if (m[2] !== undefined) return m[2].trim() || null;
  const startIdx = s.indexOf(m[1]);
  const open = m[1];
  const close = open === '{' ? '}' : ')';
  return extractBalancedBlock(s.slice(startIdx), open, close) || null;
}

function stripShellCallPrefixes(stmt) {
  let cleaned = stripGroupingWrappers(stmt);
  if (!cleaned) return '';
  // Strip PowerShell call/dot-source operators (&cmd, &"cmd.exe", & cmd, . powershell, ."cmd.exe")
  cleaned = cleaned.replace(/^(?:&\s*|\.\s+|\.(?=["']))+/, '').trim();
  // Strip inline POSIX VAR=VAL assignments AND env wrappers (/bin/env, env -u FOO, env --unset FOO, env --ignore-environment, env --, env FOO="a b")
  cleaned = cleaned
    .replace(/^(?:[A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|'[^']*'|[^\s]+)\s+)*/, '')
    .replace(
      /^(?:(?:\/[^\s]+\/)?env\s+(?:(?:-[uCS]\s+\S+|--(?:unset|chdir|default-signal|ignore-signal|block-signal)(?:=|\s+)\S+|--[a-z-]+|-[a-zA-Z0-9]+|--|[A-Za-z_][A-Za-z0-9_]*=(?:"[^"]*"|'[^']*'|[^\s]+))\s+)*)/i,
      ''
    )
    .trim();
  return cleaned;
}

function scanPowerShellInvocation(cleaned) {
  const execPrefix = '(?:["\\\'](?:[^"\\\'\\r\\n]*[\\\\/])?|[^\\s"\\\']+[\\\\/])?';
  const psHead = new RegExp(`^${execPrefix}(?:powershell|pwsh)(?:\\.exe)?["']?(?:\\s+|$)`, 'i').exec(cleaned);
  if (!psHead) return null;

  let i = psHead[0].length;
  let encodedFlag = false;
  while (i < cleaned.length) {
    while (i < cleaned.length && /\s/.test(cleaned[i])) i += 1;
    if (i >= cleaned.length) break;

    const ch = cleaned[i];
    // Reached positional quoted payload or scriptblock { ... }!
    if (ch === '"' || ch === "'" || ch === '{') {
      return { encodedFlag, payload: unwrapLeadingQuotedPayload(cleaned.slice(i)) };
    }
    if (ch === '-' || ch === '/') {
      const start = i;
      while (i < cleaned.length && !/\s/.test(cleaned[i]) && cleaned[i] !== ':' && cleaned[i] !== '"' && cleaned[i] !== "'") {
        i += 1;
      }
      const flagTok = cleaned.slice(start, i);
      const hasColon = i < cleaned.length && cleaned[i] === ':';
      if (PS_ENCODED_FLAG_RE.test(flagTok)) {
        encodedFlag = true;
        return { encodedFlag, payload: null };
      }
      if (PS_COMMAND_FLAG_RE.test(flagTok)) {
        if (hasColon) i += 1;
        while (i < cleaned.length && /\s/.test(cleaned[i])) i += 1;
        // Only unwrap payload for -Command/-c (not -File)
        if (/^[-/](c|cmd|co|com|comm|comma|comman|command)$/i.test(flagTok)) {
          return { encodedFlag, payload: unwrapLeadingQuotedPayload(cleaned.slice(i)) };
        }
        return { encodedFlag, payload: null };
      }
      if (hasColon) {
        // Consume :value (quoted or unquoted)
        i += 1;
        if (i < cleaned.length && (cleaned[i] === '"' || cleaned[i] === "'")) {
          const q = cleaned[i++];
          while (i < cleaned.length && cleaned[i] !== q) i += 1;
          if (i < cleaned.length) i += 1;
        } else {
          while (i < cleaned.length && !/\s/.test(cleaned[i])) i += 1;
        }
        continue;
      }
      const flagName = flagTok.slice(1).toLowerCase();
      if (isPowerShellValueFlag(flagName)) {
        // Skip the next space-separated value token ONLY if it does not itself start with '-' or '/'
        // (protects pwsh 7 boolean `-i` / `-Interactive` before `-Command` while handling PS 5.1 `-i Text`!)
        let j = i;
        while (j < cleaned.length && /\s/.test(cleaned[j])) j += 1;
        if (j < cleaned.length && cleaned[j] !== '-' && cleaned[j] !== '/') {
          i = j;
          if (cleaned[i] === '"' || cleaned[i] === "'") {
            const q = cleaned[i++];
            while (i < cleaned.length && cleaned[i] !== q) i += 1;
            if (i < cleaned.length) i += 1;
          } else {
            while (i < cleaned.length && !/\s/.test(cleaned[i])) i += 1;
          }
        }
      }
      continue;
    }
    // Unquoted positional command text
    return { encodedFlag, payload: cleaned.slice(i).trim() };
  }
  return { encodedFlag, payload: null };
}

function extractEnvChdir(stmt) {
  const cleaned = stripGroupingWrappers(stmt);
  if (!cleaned) return null;
  const envMatch = /^(?:(?:\/[^\s]+\/)?env\s+)([\s\S]+)$/i.exec(cleaned);
  if (!envMatch) return null;
  const cm = /(?:^|\s)(?:--chdir(?:=|\s+)|-C\s+)(?:"([^"]+)"|'([^']+)'|(\S+))/.exec(envMatch[1]);
  return cm ? (cm[1] || cm[2] || cm[3] || '').trim() : null;
}

function extractEmbeddedCmdPayloads(text) {
  const results = [];
  if (!text || typeof text !== 'string') return results;
  // Find cmd(.exe) /c "..." or /k "..." at start OR after statement separators (;, &, &&, |, \n)
  const cmdStartRe =
    /(?:^|[;&|\r\n]\s*)(?:(?:&\s*|\.\s+|\.(?=["']))*)?(?:["']?(?:[^"'\r\n]*[\\/])?)?cmd(?:\.exe)?["']?(?:\s*\/[a-z]+(?::[^\s/"']+)?)*\s*\/[ck](?:\s+|(?=["']))("[\s\S]*)$/gim;
  let m;
  while ((m = cmdStartRe.exec(text)) !== null) {
    const rest = m[1].trim();
    const lastQ = rest.lastIndexOf('"');
    if (lastQ > 0) {
      const inner = rest.slice(1, lastQ).trim();
      if (inner) results.push(inner);
    }
  }
  return results;
}

function hasPowerShellEncodedFlag(cmd, depth = 0) {
  if (!cmd || depth >= 3) return false;
  // Unwrap any embedded/chained cmd /c "..." outermost quotes BEFORE splitting statements (handles inner "a&b" / "a;b"!)
  for (const payload of extractEmbeddedCmdPayloads(cmd)) {
    if (payload !== cmd && hasPowerShellEncodedFlag(payload, depth + 1)) {
      return true;
    }
  }
  const stmts = splitShellStatements(cmd);
  for (const stmt of stmts) {
    const cleaned = stripShellCallPrefixes(stmt);
    const ps = scanPowerShellInvocation(cleaned);
    if (ps && ps.encodedFlag) return true;
    const nested = extractNestedShellPayload(stmt) || extractGroupingBlockPayload(stmt);
    if (nested && nested !== stmt && hasPowerShellEncodedFlag(nested, depth + 1)) {
      return true;
    }
  }
  return false;
}

function extractNestedShellPayload(stmt) {
  const cleaned = stripShellCallPrefixes(stmt);
  if (!cleaned) return null;

  // PowerShell / pwsh handled by token-accurate flag scanner (supports quoted/hyphenated value flags + positional + /c)
  const ps = scanPowerShellInvocation(cleaned);
  if (ps) {
    return ps.payload || null;
  }

  // Allows optional opening quote even for bare basenames ("cmd.exe", 'cmd') AND full paths
  const execPrefix = '(?:["\\\'](?:[^"\\\'\\r\\n]*[\\\\/])?|[^\\s"\\\']+[\\\\/])?';

  // cmd.exe: supports /s/c, /d/c, /v:on, /e:on, cmd/c, cmd /c"...", cmd /c (...), "cmd.exe" /c ...
  const cmdRe = new RegExp(
    `^${execPrefix}cmd(?:\\.exe)?["']?(?:\\s*\\/[a-z]+(?::[^\\s/"']+)?)*\\s*\\/[ck](?:\\s+|(?=["'({]))(.+)$`,
    'i'
  );
  const cmdMatch = cmdRe.exec(cleaned);
  if (cmdMatch && cmdMatch[1]) {
    const inner = unwrapLeadingQuotedPayload(cmdMatch[1], { cmdOutermost: true });
    if (inner) return inner;
  }

  // POSIX shells: sh / bash / zsh / dash / ksh with -c (supports -c"...", -c -- "...", -c $'...')
  const shRe = new RegExp(
    `^${execPrefix}(?:ba|z|da|k)?sh(?:\\.exe)?["']?\\b[^\\r\\n]*?\\s+-[a-z]*c(?:\\s+|(?=["'$({]))(.+)$`,
    'i'
  );
  const shMatch = shRe.exec(cleaned);
  if (shMatch && shMatch[1]) {
    const inner = unwrapLeadingQuotedPayload(shMatch[1]);
    if (inner) return inner;
  }

  return null;
}

function splitShellStatements(text) {
  const stmts = [];
  let cur = '';
  let quote = null;
  let braceDepth = 0;
  let parenDepth = 0;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quote) {
      cur += ch;
      if (quote === '"' && (ch === '\\' || ch === '`') && i + 1 < text.length && (text[i + 1] === '"' || text[i + 1] === ch)) {
        cur += text[++i];
        continue;
      }
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      cur += ch;
      continue;
    }
    if (ch === '{') { braceDepth += 1; cur += ch; continue; }
    if (ch === '}' && braceDepth > 0) { braceDepth -= 1; cur += ch; continue; }
    if (ch === '(') { parenDepth += 1; cur += ch; continue; }
    if (ch === ')' && parenDepth > 0) { parenDepth -= 1; cur += ch; continue; }

    if (braceDepth === 0 && parenDepth === 0) {
      if (ch === ';' || ch === '\n' || ch === '\r') {
        if (cur.trim()) stmts.push(cur.trim());
        cur = '';
        continue;
      }
      if ((ch === '&' && text[i + 1] === '&') || (ch === '|' && text[i + 1] === '|')) {
        if (cur.trim()) stmts.push(cur.trim());
        cur = '';
        i += 1;
        continue;
      }
      if (ch === '&') {
        const prev = i > 0 ? text[i - 1] : '';
        const next = i + 1 < text.length ? text[i + 1] : '';
        if (cur.trim().length > 0 && prev !== '>' && prev !== '<' && next !== '>') {
          stmts.push(cur.trim());
          cur = '';
          continue;
        }
      }
      if (ch === '|') {
        if (cur.trim()) stmts.push(cur.trim());
        cur = '';
        continue;
      }
    }
    cur += ch;
  }
  if (cur.trim()) stmts.push(cur.trim());
  return stmts;
}

function extractPathsFromText(text, options = {}) {
  if (!text || typeof text !== 'string') return [];
  // Resolve $HOME / $env:USERPROFILE / %SystemDrive% style prefixes to real paths before scanning
  if (options.expandEnv !== false && !options._depth) {
    text = expandKnownEnvRefs(text, { homeDir: options.homeDir, env: options.env });
  }
  const knownFolders = Array.isArray(options.knownFolders) ? options.knownFolders : [];
  const probeFs = options.probeFs !== false;
  const includeDriveWords = options.includeDriveWords === true;
  const cwd = typeof options.cwd === 'string' ? options.cwd : '';
  const homeDir = options.homeDir || os.homedir();
  const extraDenyPatterns = Array.isArray(options.extraDenyPatterns) ? options.extraDenyPatterns : [];
  const depth = typeof options._depth === 'number' ? options._depth : 0;

  const found = [];
  const seen = new Set();

  function addCandidate(raw) {
    if (!raw) return;
    const cleaned = String(raw).trim().replace(/[.,;:!?)]+$/, '');
    if (!cleaned) return;
    const norm = canonicalizePath(cleaned, { resolveSymlinks: false, homeDir });
    if (norm && !seen.has(norm)) {
      seen.add(norm);
      found.push(cleaned);
    }
  }

  function resolveRelativeAgainst(baseDir, rel) {
    if (!baseDir || !rel) return null;
    const cleaned = String(rel).trim().replace(/^["']|["']$/g, '').replace(/[;,]+$/, '');
    if (!cleaned) return null;
    if (cleaned === '~' || cleaned.startsWith('~/') || cleaned.startsWith('~\\')) {
      return canonicalizePath(cleaned, { resolveSymlinks: false, homeDir }) || cleaned;
    }
    if (isWindowsStylePath(cleaned)) {
      return cleaned;
    }
    if (isWindowsStylePath(baseDir)) {
      // On Windows cwd, a single leading '\' or '/' resolves against the current drive root (e.g. C:\Restricted Folder)
      return path.win32.resolve(baseDir, cleaned);
    }
    if (cleaned.startsWith('/')) {
      return cleaned;
    }
    return path.posix.resolve(baseDir, cleaned);
  }

  const knownNorms = knownFolders
    .map((k) => canonicalizePath(k, { resolveSymlinks: false, homeDir }))
    .filter(Boolean);
  const isWinBaseCwd = Boolean(cwd) && isWindowsStylePath(cwd);

  // Track character spans already matched by quoted or known-folder paths to avoid truncated duplicates
  const coveredSpans = [];
  const isCovered = (idx, end) =>
    coveredSpans.some(([s, e]) => idx >= s && end <= e);

  // 1. Quoted Windows, extended-prefix (\\?\, //?/, \\.\, //./, UNC), POSIX, or home (~/) paths
  const quotedRe = /["']((?:(?:\\\\|\/\/)[?.](?:\\|\/)(?:UNC[\\/])?)?(?:[a-zA-Z]:[\\/]|\\\\[^\\/\s]+[\\/]|~[\\/]|\/(?!\/))[^"'\r\n]+?|(?:(?:\\\\|\/\/)[?.](?:\\|\/)UNC[\\/][^"'\r\n]+?))["']/gi;
  let m;
  while ((m = quotedRe.exec(text)) !== null) {
    const raw = m[1].trim().replace(/[.,;:!?)]+$/, '');
    if (raw.length >= 2) {
      // On Windows cwd, bare quoted "/api/v1/chat" strings (e.g. rg "/api/v1/chat") are NOT POSIX paths
      // unless they match a registered POSIX folder (or get handled as Windows drive-root in Step 6 if matching a known folder)
      if (isWinBaseCwd && raw.startsWith('/') && !raw.startsWith('//')) {
        const posixMatch = knownNorms.some((kf) => !isWindowsStylePath(kf) && isPathInside(raw, kf));
        if (!posixMatch) continue;
      }
      coveredSpans.push([m.index, m.index + m[0].length]);
      addCandidate(raw);
    }
  }

  // 2. Match known registered folders (sorted longest first) even if unquoted & containing spaces!
  const sortedKnown = [...knownFolders]
    .filter((k) => typeof k === 'string' && k.trim().length > 3)
    .sort((a, b) => b.length - a.length);

  for (const kf of sortedKnown) {
    const escaped = kf.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\\\\/g, '[\\\\/]');
    const re = new RegExp(`(${escaped}(?:[\\\\/][^\\s"'\`,;!?()[\\]{}|&<>]+)*)`, 'gi');
    while ((m = re.exec(text)) !== null) {
      const start = m.index;
      const end = start + m[0].length;
      if (!isCovered(start, end)) {
        coveredSpans.push([start, end]);
        addCandidate(m[1]);
      }
    }
  }

  // 3. Unquoted Windows, standard UNC (\\server\share\...), & extended UNC paths (>D:\..., -Path:D:\..., //?/D:/..., //?/UNC/...)
  const winStartRe = /(?:^|[\s(,;=><:|])((?:(?:\\\\|\/\/)[?.](?:\\|\/))?(?:[a-zA-Z]:[\\/]|UNC[\\/]|\\\\[^\\/\s"'`,;!?()[\]{}|&<>]+[\\/])(?:[^\s"'`,;!?()[\]{}|&<>]+)?)/gi;
  while ((m = winStartRe.exec(text)) !== null) {
    const tokenOffset = m.index + (m[0].length - m[1].length);
    let raw = m[1];
    let end = tokenOffset + raw.length;
    if (isCovered(tokenOffset, end)) continue;

    // Try extending across up to 5 space-separated segments if filesystem confirms path exists
    // Never probe UNC network shares via fs.existsSync so unreachable SMB hosts cannot stall hooks
    const strippedForFs = raw.replace(/^(?:\\\\|\/\/)[?.](?:\\|\/)/, '');
    if (probeFs && isWindowsStylePath(strippedForFs) && !/^\\\\/.test(strippedForFs) && !/^UNC[\\/]/i.test(strippedForFs)) {
      const rest = text.slice(end);
      const segRe = /^(\s+[^\s"'`,;!?()[\]{}|&<>]+)/;
      let extended = raw;
      let cursor = rest;
      let bestExist = fs.existsSync(strippedForFs) ? extended : null;
      let bestEnd = end;
      let runningEnd = end;
      for (let step = 0; step < 5; step++) {
        const sm = segRe.exec(cursor);
        if (!sm) break;
        const candidate = extended + sm[1];
        runningEnd += sm[1].length;
        const cleanedCand = candidate.replace(/[.,;:!?)]+$/, '');
        if (fs.existsSync(cleanedCand.replace(/^(?:\\\\|\/\/)[?.](?:\\|\/)/, ''))) {
          bestExist = cleanedCand;
          bestEnd = runningEnd;
        }
        extended = candidate;
        cursor = cursor.slice(sm[1].length);
      }
      if (bestExist) {
        raw = bestExist;
        end = bestEnd;
      }
    }

    coveredSpans.push([tokenOffset, end]);
    addCandidate(raw);
  }

  // 4. Home-relative paths (~/... or ~\...)
  const homeRe = /(?:^|[\s(,;=><:|])(~[\\/][^\s"'`,;!?()[\]{}|&<>]+)/g;
  while ((m = homeRe.exec(text)) !== null) {
    const tokenOffset = m.index + (m[0].length - m[1].length);
    const end = tokenOffset + m[1].length;
    if (isCovered(tokenOffset, end)) continue;
    coveredSpans.push([tokenOffset, end]);
    addCandidate(m[1]);
  }

  // 5. Unquoted POSIX absolute paths (>= 2 segments like /etc/passwd, /home/user, /opt/app)
  const posixRe = /(?:^|[\s(,;=><:|])(\/[a-zA-Z0-9._-]+\/[a-zA-Z0-9._/-]*)/g;
  while ((m = posixRe.exec(text)) !== null) {
    const tokenOffset = m.index + (m[0].length - m[1].length);
    const end = tokenOffset + m[1].length;
    if (isCovered(tokenOffset, end)) continue;
    const before = text.slice(Math.max(0, tokenOffset - 8), tokenOffset);
    if (/:\/\/$/.test(before) || /[a-z0-9]$/i.test(before) || /\/$/.test(before)) continue;
    // Match Step 1 guard: on Windows cwd, skip unquoted /api/v1 patterns unless matching a registered POSIX folder
    if (isWinBaseCwd) {
      const posixMatch = knownNorms.some((kf) => !isWindowsStylePath(kf) && isPathInside(m[1], kf));
      if (!posixMatch) continue;
    }
    coveredSpans.push([tokenOffset, end]);
    addCandidate(m[1]);
  }

  // 6. Sequential statement walker tracking effectiveCwd across cd/Set-Location, relative .. traversal,
  //    AND canonicalized relative tokens matching global secrets or folder denyPatterns!
  if (cwd) {
    // Unwrap any embedded/chained cmd /c "..." outermost quotes BEFORE naive splitShellStatements()!
    if (depth < 3) {
      for (const payload of extractEmbeddedCmdPayloads(text)) {
        if (payload !== text) {
          const nestedPaths = extractPathsFromText(payload, {
            ...options,
            cwd,
            _depth: depth + 1,
          });
          for (const np of nestedPaths) {
            addCandidate(np);
          }
        }
      }
    }

    const allRelativeDenyPatterns = [...DEFAULT_GLOBAL_SECRET_PATTERNS, ...extraDenyPatterns];
    let effectiveCwd = cwd;
    const statements = splitShellStatements(text);

    for (const stmt of statements) {
      // Capture pre-statement effectiveCwd so stmt's own tokens & nested shells resolve against stmtBaseCwd!
      const stmtBaseCwd = effectiveCwd;

      // Apply env --chdir=DIR / -C DIR to nested shell base directory when present
      const envChdir = extractEnvChdir(stmt);
      const nestedBaseCwd = envChdir ? (resolveRelativeAgainst(stmtBaseCwd, envChdir) || stmtBaseCwd) : stmtBaseCwd;
      if (envChdir && nestedBaseCwd) {
        addCandidate(nestedBaseCwd);
      }

      // Recursively unwrap nested shell invocations (cmd /c "...", powershell -Command/-c "...", sh/bash -c "...")
      // AND top-level grouping blocks (& { ... }, . { ... }, $( ... ), ( ... ))
      if (depth < 3) {
        const innerPayload = extractNestedShellPayload(stmt) || extractGroupingBlockPayload(stmt);
        if (innerPayload && innerPayload !== stmt) {
          const nestedPaths = extractPathsFromText(innerPayload, {
            ...options,
            cwd: nestedBaseCwd,
            _depth: depth + 1,
          });
          for (const np of nestedPaths) {
            addCandidate(np);
          }
        }
      }

      // Compute navigation target now, but apply to effectiveCwd ONLY AFTER scanning stmt's own tokens!
      const navTarget = parseNavTarget(stmt);
      const resolvedNav = navTarget ? resolveRelativeAgainst(stmtBaseCwd, navTarget) : null;
      if (resolvedNav) {
        addCandidate(resolvedNav);
      }

      // Check unquoted relative known-folder suffixes inside stmtBaseCwd (catches "type Restricted Folder\secret.txt" from C:\!)
      const normStmtBase = canonicalizePath(stmtBaseCwd, { resolveSymlinks: false, homeDir });
      if (normStmtBase) {
        const isWinStmt = isWindowsStylePath(normStmtBase);
        const sep = isWinStmt ? '\\' : '/';
        const stmtLower = stmt.toLowerCase().replace(/\//g, sep);
        for (const kf of knownNorms) {
          if (kf.length > normStmtBase.length && isPathInside(kf, normStmtBase)) {
            const relPrefix = normStmtBase.endsWith(sep) ? normStmtBase : normStmtBase + sep;
            const relSuffix = kf.slice(relPrefix.length);
            if (relSuffix && stmtLower.includes(relSuffix.toLowerCase())) {
              addCandidate(kf);
            }
          }
        }
      }

      // Quoted or unquoted relative parent-traversal tokens resolved against stmtBaseCwd
      const relTravQuotedRe = /["']((?:\.\.[\\/])+[^"'\r\n]*)["']/g;
      while ((m = relTravQuotedRe.exec(stmt)) !== null) {
        const resolved = resolveRelativeAgainst(stmtBaseCwd, m[1]);
        if (resolved) addCandidate(resolved);
      }
      const relTravUnquotedRe = /(?:^|[\s(,;=><:|])((?:\.\.[\\/])+[^\s"'`,;!?()[\]{}|&<>]*)/g;
      while ((m = relTravUnquotedRe.exec(stmt)) !== null) {
        const resolved = resolveRelativeAgainst(stmtBaseCwd, m[1]);
        if (resolved) addCandidate(resolved);
      }

      // Check every token resolved & canonicalized against stmtBaseCwd:
      // 1) Unwrap PowerShell -Param:value and CLI --flag=value BEFORE skipping flags!
      // 2) Catch prefixed relative traversal (.\..\, docs\..\..\), Windows drive-root (\foo),
      //    nested stricter child folders (longest-prefix override), and registered folders after cd ..
      // 3) Avoid false positives on Windows single-letter /x CLI switches (dir /b, cmd /c, robocopy /E)
      // 4) Catch relative secret filenames & folder denyPatterns (incl. trailing \. / /.)
      const normOrigCwd = canonicalizePath(cwd, { resolveSymlinks: false, homeDir });
      const tokenRe = /"([^"\r\n]+)"|'([^'\r\n]+)'|([^\s"'`,;!?()[\]{}|&<>]+)/g;
      while ((m = tokenRe.exec(stmt)) !== null) {
        const tok = (m[1] || m[2] || m[3] || '').trim();
        if (!tok || isWindowsStylePath(tok)) continue;
        let val = tok;
        const flagValMatch = /^--?[a-z0-9_-]+[:=](.+)$/i.exec(tok);
        if (flagValMatch) {
          val = flagValMatch[1].replace(/^["']|["']$/g, '').trim();
        } else if (tok.startsWith('-')) {
          continue;
        }
        if (!val || val.startsWith('-') || isWindowsStylePath(val)) continue;
        // Skip URLs
        if (/^[a-z]+:\/\//i.test(val)) continue;
        const isWinCwd = isWindowsStylePath(stmtBaseCwd);
        if (!isWinCwd && val.startsWith('/')) continue;

        const resolved = resolveRelativeAgainst(stmtBaseCwd, val);
        if (!resolved) continue;
        const canon = canonicalizePath(resolved, { resolveSymlinks: false, homeDir });
        if (!canon) continue;

        const hasParentTrav = /(?:^|[\\/])\.\.(?:[\\/]|$)/.test(val);
        const matchesOtherOrNestedKnown = knownNorms.some(
          (kf) => isPathInside(canon, kf) && (kf.length > normOrigCwd.length || !isPathInside(normOrigCwd, kf))
        );
        const isBackslashDriveRoot = isWinCwd && /^\\[^\\]/.test(val);
        const isForwardSlashDriveRoot =
          isWinCwd &&
          /^\/[^/]/.test(val) &&
          (matchesOtherOrNestedKnown || (probeFs && fs.existsSync(resolved)));

        if (
          matchesDenyPattern(canon, allRelativeDenyPatterns) ||
          matchesOtherOrNestedKnown ||
          ((hasParentTrav || isBackslashDriveRoot || isForwardSlashDriveRoot) && !isPathInside(canon, normOrigCwd))
        ) {
          addCandidate(resolved);
        }
      }

      // Advance effectiveCwd ONLY AFTER scanning stmt's own tokens!
      if (resolvedNav) {
        effectiveCwd = resolvedNav;
      }
    }
  }

  // 7. Optional natural-language drive references ("drive D", "drive C")
  if (includeDriveWords) {
    const driveRe = /\bdrive\s+([a-zA-Z])\b/gi;
    while ((m = driveRe.exec(text)) !== null) {
      addCandidate(`${m[1].toUpperCase()}:\\`);
    }
  }

  return found;
}

function isCommandTargetingDifferentFolder(cwd, extractedPaths) {
  const normCwd = canonicalizePath(cwd);
  if (!normCwd) return extractedPaths;
  return extractedPaths.filter((p) => !isPathInside(p, normCwd));
}

module.exports = {
  RISK_TIERS,
  HARDLINE_DESTRUCTIVE_PATTERNS,
  OBFUSCATED_EXEC_PATTERNS,
  isSafePluginManagementCommand,
  classifyCommandRisk,
  extractPathsFromText,
  isCommandTargetingDifferentFolder,
  expandKnownEnvRefs,
  findUnresolvedEnvPathRef,
};
