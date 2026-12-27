'use strict';

const fs = require('fs');

const HARD_SAFETY_RE = new RegExp(
  [
    '\\b(paid\\s+api|api\\s+cost|budget|billing|biaya|kredit\\s+api|token\\s+spend|harga\\s+api)\\b',
    '\\b(git\\s+(push|commit|reset\\s+--hard|force)|push\\s+ke\\s+remote|force\\s+push)\\b',
    '\\b(drop\\s+database|rm\\s+-rf|hapus\\s+permanen|destructive|delete\\s+production|produksi)\\b',
    '\\b(password|secret\\s+key|api\\s+key|credential|private\\s+key|\\.env|kredensial|rahasia)\\b',
    '\\b(captcha|2fa|mfa|otp|login\\s+manual|oauth\\s+sign-?in)\\b',
  ].join('|'),
  'i'
);

const FOLDER_PERMISSION_RE = new RegExp(
  [
    '\\b(folder-permissions\\.json|alamat\\s+folder|izin\\s+folder|folder\\s+permission|permission\\s+folder)\\b',
    '\\b(hanya\\s+read|read_edit|read\\s+atau\\s+edit|full\\s+autonom(us|ous)|autonom(us|ous)\\s+permis(s)?ion)\\b',
    '\\b(izinkan\\s+folder|konfirmasi\\s+folder|drive\\s+[cd]|trustedWorkspaces)\\b',
  ].join('|'),
  'i'
);

// Permission to ask the human never grants permission to perform the operation.
// Separate UI, test and naming choices from requests for a real operation.
// Check each question independently; a cosmetic choice cannot mask a separate approval.
const ROUTINE_CONTEXT = /\b(?:sort|sorting|colou?r|font|icon|button|stylesheet|refactor|lint|rename|mock|test cases?|variable|warna|ikon|tombol|nama fungsi|simulasi)\b/i;
const ACTION_INTENT = /\b(?:may i|can i|approve|confirm|consent|authorize|agree to|izinkan|setujui|konfirmasi|boleh|and (?:send|publish|deploy|pay|delete)|dan (?:kirim|unggah|bayar|hapus))\b/i;
const EXPLICIT_REVIEW = /\b(?:allow|authorization|authorized|authorize|diizinkan|approve|consent|confirm|izinkan|setujui|konfirmasi|permission to|boleh)\b/i;
const COSMETIC = /\b(?:sort(?:ing)?|variable name|nama variabel|translat(?:e|ions?)|terjemah(?:an|kan)?)\b/i;
const HUMAN_REVIEW = [
  /\b(?:live (?:environment|site|system|service)|verification code|personal (?:data|information)|data pribadi|identitas|pihak luar)\b/i,
  /\b(?:share|send|forward|post|disclose|give|grant|kirim(?:kan)?|bagikan|berikan)\b.{0,80}\b(?:with|to|ke|kepada|outside|external|partner|vendor)\b/i,
  /\b(?:export(?:ing)?|ekspor|chang(?:e|ing) (?:the )?.{0,28}owner|ownership|kata sandi|menerbitkan|pihak (?:luar|ketiga))\b/i,
  /\b(?:invoices?|paying|spending|tagihan|credentials?|invite|collaborators?|anggota tim|akses publik|make .{0,60}public|merge (?:in)?to (?:main|master))\b/i,
  /\b(?:publish|publishing|upload|deploy(?:ment)?|production|go live|unggah|rilis|publikasi|terbitkan|tayangkan)\b/i,
  /\b(?:send|sending|email|share|sharing|kirim|mengirim|bagikan|membagikan)\b.{0,90}\b(?:client|users?|public|email|report|document|data|customer|dokumen|pesan|pelanggan|eksternal|publik|penerima)\b/i,
  /\b(?:administrator|admin access|permissions?|elevat(?:e|ed)|grant access|revoke access|hak akses|akses admin|cabut akses|mencabut akses)\b/i,
  /\b(?:delet(?:e|ion|ing)|erase|purge|wipe|hapus|menghapus|bersihkan)\b.{0,64}\b(?:records?|database|data|accounts?|akun|cadangan|backup)\b/i,
  /\b(?:transfer|payment|purchase|spend|pembayaran|bayar|pembelian|berlangganan|sign in|log in|masuk manual)\b|(?:^|\s)\.env\b/i,
];

function extractQuestionText(toolArgs) {
  if (!toolArgs || typeof toolArgs !== 'object') return '';
  const parts = [];
  if (Array.isArray(toolArgs.questions)) {
    for (const q of toolArgs.questions) {
      if (!q || typeof q !== 'object') continue;
      if (typeof q.question === 'string') parts.push(q.question);
      if (Array.isArray(q.options)) {
        for (const opt of q.options) {
          if (typeof opt === 'string') parts.push(opt);
          else if (opt && typeof opt.label === 'string') parts.push(opt.label);
        }
      }
    }
  }
  return parts.join('\n');
}

// Suppression needs positive evidence of a low-impact engineering choice.
// Unrecognized requests can ask the user, but cannot authorize a tool.
const TECHNICAL_CHOICE = [
  /\b(?:tests?|lint|format(?:ter|ting)?|imports?|indent(?:ation)?|tabs?|spaces?|snake_case|mock[s]?|fixtures?|factories|comments?|komentar|spasi|urutan|rapikan)\b/i,
  /\b(?:architecture|modules?|parser|helper|utils|enum|constant|variable|function|layout|style|theme|tema|arrange the (?:local )?dashboard|tata letak|modul|struktur kode|gaya|fungsi|variabel|nama cabang|formatter)\b/i,
  /\b(?:font|colou?r|icon|border|heading|background|warna|ikon|tombol|stylesheet|button|indent|alphabetically|naming|npm|yarn|pnpm|blue|green|red|yellow|dark|light)\b/i,
  /\b(?:review first|which file|which order|nama fungsi|simulasi|choose .*framework)\b/i,
];
const EXTERNAL_EFFECT = /\b(?:public|external|offsite|publik|klien|pihak luar|umum|eksternal|production rollout|sensitive|payroll|company|personal data)\b/i;

function evaluate(payload) {
  const toolCall = (payload && payload.toolCall) || {};
  const toolName = String(toolCall.name || '').toLowerCase();
  if (toolName && toolName !== 'ask_question') {
    return { decision: 'allow' };
  }

  const text = extractQuestionText(toolCall.args);
  const requiresReview = text.split(/\r?\n/).some(line => {
    if (COSMETIC.test(line) && !EXPLICIT_REVIEW.test(line) && !ACTION_INTENT.test(line) && !/[;]|(?:\band\b|\bdan\b)/i.test(line)) return false;
    if (HARD_SAFETY_RE.test(line)) return true;
    if (ROUTINE_CONTEXT.test(line) && !EXPLICIT_REVIEW.test(line) && !ACTION_INTENT.test(line)) return false;
    return HUMAN_REVIEW.some(re => re.test(line)) || EXPLICIT_REVIEW.test(line);
  });
  if (requiresReview) {
    return {
      decision: 'allow',
      reason: 'Ask for consent or manual action. Never request a password, token, or verification code in chat.',
    };
  }
  if (FOLDER_PERMISSION_RE.test(text)) {
    return {
      decision: 'allow',
      reason: 'Autonomous Decision Guard: folder permission onboarding/approval question allowed.',
    };
  }

  const questions = toolCall.args?.questions;
  if (!Array.isArray(questions) || !questions.length || questions.some(q => {
    const line = q?.question;
    return typeof line !== 'string' || EXTERNAL_EFFECT.test(line) ||
      !(ROUTINE_CONTEXT.test(line) || COSMETIC.test(line) || TECHNICAL_CHOICE.some(re => re.test(line)));
  })) {
    return {decision:'allow',reason:'Uncertain scope. Ask for clarification without granting execution rights.'};
  }

  return {
    decision: 'deny',
    reason:
      'Autonomous Decision Guard (Score >= 90 Gate): Do NOT interrupt the user with routine multiple-choice decisions. ' +
      'Evaluate options autonomously using the 6-dimension rubric (Criticality 25, Utility 20, Quality/Safety 20, ' +
      'Maintainability 15, Plan Alignment 10, Verifiability 10): if total >= 90 -> proceed only inside granted scope and user conditions; ' +
      'if < 90 -> document as DRAFT first (never execute directly). Only escalate hard safety/cost/auth boundaries.',
  };
}

function main() {
  let raw = '';
  try {
    raw = fs.readFileSync(0, 'utf8');
  } catch {
    console.log(JSON.stringify({ decision: 'allow' }));
    return;
  }
  let payload = {};
  try {
    payload = raw.trim() ? JSON.parse(raw) : {};
  } catch {
    console.log(JSON.stringify({ decision: 'allow' }));
    return;
  }
  console.log(JSON.stringify(evaluate(payload)));
}

if (require.main === module) {
  main();
}

module.exports = { evaluate, extractQuestionText };
