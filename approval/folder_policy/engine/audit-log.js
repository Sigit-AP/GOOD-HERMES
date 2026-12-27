'use strict';

const fs = require('fs');
const path = require('path');
const { PLUGIN_ROOT } = require('./policy-core.js');

const DEFAULT_AUDIT_LOG_PATH = path.join(PLUGIN_ROOT, 'audit.jsonl');
const MAX_AUDIT_BYTES = 2 * 1024 * 1024; // 2 MiB rotation threshold

// Redact common secret tokens so audit logs never persist credentials
const SECRET_PATTERNS = [
  /\bgh[pousr]_[A-Za-z0-9_]{16,}\b/g,
  /\bgithub_pat_[A-Za-z0-9_]{20,}\b/g,
  /\bsk-[A-Za-z0-9_-]{20,}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}\b/g,
  /\bxox[baprs]-[0-9A-Za-z-]{10,}\b/g,
  /\bAKIA[0-9A-Z]{16}\b/g,
  /(Authorization\s*:\s*(?:Bearer|Basic)\s+)[A-Za-z0-9._~+/=-]+/gi,
  /((?:token|password|secret|api[_-]?key)\s*[:=]\s*["']?)[^\s"';,&]+/gi,
];

function redactSecrets(input) {
  if (input === null || input === undefined) return '';
  let text = String(input);
  for (const re of SECRET_PATTERNS) {
    text = text.replace(re, (match, prefix) => (prefix ? `${prefix}[REDACTED]` : '[REDACTED]'));
  }
  return text;
}

function rotateIfNeeded(logPath) {
  try {
    if (!fs.existsSync(logPath)) return;
    const stat = fs.statSync(logPath);
    if (stat.size >= MAX_AUDIT_BYTES) {
      const backup = `${logPath}.1`;
      try { fs.unlinkSync(backup); } catch { /* ignore */ }
      fs.renameSync(logPath, backup);
    }
  } catch {
    // Best-effort rotation; never break tool enforcement
  }
}

function appendAuditEvent(event, logPath = DEFAULT_AUDIT_LOG_PATH) {
  if (!logPath) return;
  try {
    rotateIfNeeded(logPath);
    const record = {
      ts: new Date().toISOString(),
      conversationId: String(event.conversationId || ''),
      tool: String(event.tool || ''),
      capability: String(event.capability || ''),
      targetPath: redactSecrets(event.targetPath || ''),
      commandRisk: event.commandRisk || null,
      decision: String(event.decision || ''),
      matchedFolder: event.matchedFolder || null,
      rule: event.rule || null,
      reason: redactSecrets(event.reason || '').slice(0, 400),
    };
    if (event.commandPreview) {
      record.commandPreview = redactSecrets(event.commandPreview).slice(0, 240);
    }
    fs.mkdirSync(path.dirname(logPath), { recursive: true });
    fs.appendFileSync(logPath, JSON.stringify(record) + '\n', 'utf8');
  } catch {
    // Audit logging must never crash PreToolUse hooks
  }
}

function readAuditEvents(options = {}) {
  const logPath = options.logPath || DEFAULT_AUDIT_LOG_PATH;
  const tail = typeof options.tail === 'number' && options.tail > 0 ? options.tail : 50;
  const decisionFilter = options.decision ? String(options.decision).toLowerCase() : null;
  if (!fs.existsSync(logPath)) return [];
  const lines = fs.readFileSync(logPath, 'utf8').split(/\r?\n/).filter(Boolean);
  const events = [];
  for (const line of lines) {
    try {
      const parsed = JSON.parse(line);
      if (decisionFilter && String(parsed.decision || '').toLowerCase() !== decisionFilter) {
        continue;
      }
      events.push(parsed);
    } catch {
      // skip corrupt line
    }
  }
  return events.slice(-tail);
}

module.exports = {
  DEFAULT_AUDIT_LOG_PATH,
  MAX_AUDIT_BYTES,
  redactSecrets,
  appendAuditEvent,
  readAuditEvents,
};
