/**
 * secret-guard — stops secrets from being committed or pushed, in every project.
 *
 * GitHub's own push protection is not available for private repositories on the free plan
 * (checked 2026-11-04), so this local guard is the main line of defence.
 *
 * Two ways to run it:
 *   Hook  PreToolUse on Bash|PowerShell (JSON on stdin). Acts only on `git commit` / `git push`:
 *           commit — scans the staged diff (added lines only) and the staged file names;
 *           push   — scans the added lines of the commits about to be pushed (@{upstream}..HEAD,
 *                    or the last 20 commits when there is no upstream).
 *         On a finding it denies the tool call and tells Claude where (file:line, type) — never
 *         the value. Silent otherwise. Fails open on its own errors (logged).
 *   CI    node secret-guard.js --range <rev-range> [repo]   e.g. origin/main..HEAD
 *         Scans only that range; exit 1 on findings (used by the CI template, copied to
 *         .github/scripts/secret-guard.js in each hardened project).
 *   CLI   node secret-guard.js --history <repo> [--json]
 *         Read-only scan of the whole history (all branches): which commits added what kind of
 *         secret in which file. Values are never printed.
 *
 * Never reads the content of signing/secret files (keystores, key.properties, SECRETS.local.*,
 * أسرار*): those are reported by name only, so projects that forbid reading them stay obeyed.
 *
 * Allowing a false positive: put `secret-guard: allow` on the same line, or list a path glob in
 * <repo>/.claude/secret-guard-allow.txt (one per line, # for comments).
 */
const fs = require('fs');
const path = require('path');
const os = require('os');
const { execFileSync } = require('child_process');

const STATE_DIR = path.join(os.homedir(), '.claude', 'state');
const LOG = path.join(STATE_DIR, 'secret-guard.log');

/** Secret patterns: [type shown to the user, regex]. Values are matched, never echoed. */
const PATTERNS = [
  ['مفتاح خاص (PEM)', /-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----/],
  ['مفتاح AWS', /\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/],
  ['توكِن GitHub', /\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{60,}\b/],
  ['مفتاح Google API', /\bAIza[0-9A-Za-z_-]{35}\b/],
  ['توكِن Slack', /\bxox[abposr]-[A-Za-z0-9-]{10,}\b/],
  ['مفتاح Stripe حيّ', /\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b/],
  ['مفتاح Anthropic/OpenAI', /\bsk-(?:ant-[A-Za-z0-9_-]{20,}|proj-[A-Za-z0-9_-]{20,}|[A-Za-z0-9]{40,})\b/],
  ['توكِن JWT', /\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/],
  ['حساب خدمة Google', /"private_key"\s*:\s*"-----BEGIN/],
  ['رابط فيه كلمة مرور', /\b[a-z][a-z0-9+.-]*:\/\/[^\s:@/'"]+:[^\s@/'"]{4,}@[^\s'"]+/i],
  // Names may be compound (db_password, DB_PASS, githubToken, storePassword); the value must be
  // a quoted run of 8+ non-space characters, so UI labels with spaces do not trigger it.
  ['قيمة سرّية مكتوبة', /\b([\w-]*(?:password|passwd|pass|pwd|secret|api[_-]?key|apikey|token|private[_-]?key|signing[_-]?key|encryption[_-]?key)[\w-]*)\b["']?\s*[:=]\s*["']([^"'\s]{8,})["']/i],
];

/** Values that look like placeholders, not real secrets. */
const PLACEHOLDER = /^(?:x+|\*+|\.+|<.*>|\$\{.*\}|\{\{.*\}\}|%.*%|changeme|change_me|example|your[_-].*|dummy|test|testing|fake|sample|placeholder|password|secret|none|null|undefined|todo|xxx.*|redacted)$/i;

/** Test code, fixtures and vectors: fake named values are expected there. */
const TEST_PATH = /(?:^|\/)(?:tests?|spec|specs|fixtures?|vectors?|__tests__|testdata|test-data)\/|(?:^|\/)test_[^/]*$|_test\.[a-z]+$|\.(?:test|spec)\.[a-z]+$/i;

/** Files that must never be committed, matched on the path; their content is never read. */
const SECRET_FILES = /(?:^|\/)(?:\.env(?:\.[\w-]+)?|[^/]*\.(?:jks|keystore|pfx|p12|snk|pem|key)|key\.properties|keystore\.properties|local\.properties|SECRETS\.local\.[^/]*|[^/]*أسرار[^/]*|id_(?:rsa|ed25519|ecdsa)|credentials\.json|service-account[^/]*\.json)$/i;
/** .env templates are fine. */
const SAFE_FILES = /(?:^|\/)\.env\.(?:example|sample|template|dist)$|\.(?:md|lock)$|(?:^|\/)(?:package-lock\.json|yarn\.lock|pnpm-lock\.yaml)$/i;

/** Appends one diagnostic line; never throws. */
function log(msg) {
  try {
    fs.mkdirSync(STATE_DIR, { recursive: true });
    fs.appendFileSync(LOG, `${new Date().toISOString()}  ${msg}\n`, 'utf8');
  } catch { /* ignore */ }
}

/** Runs git and returns stdout, or null on failure. Large buffer for history scans. */
function git(dir, args) {
  try {
    return execFileSync('git', ['-C', dir, ...args],
      { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 512 * 1024 * 1024 });
  } catch { return null; }
}

/** Reads <root>/.claude/secret-guard-allow.txt into a list of RegExps (simple * and ** globs). */
function allowList(root) {
  let text = '';
  try { text = fs.readFileSync(path.join(root, '.claude', 'secret-guard-allow.txt'), 'utf8'); } catch { return []; }
  return text.split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('#')).map(g =>
    new RegExp('^' + g.replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*\*/g, '\u0000').replace(/\*/g, '[^/]*')
      .replace(/\u0000/g, '.*') + '$', 'i'));
}

/** True when a path is allowed by the project's allow list. */
function allowed(file, allow) { return allow.some(re => re.test(file)); }

/**
 * Scans one added line; returns the secret type found, or null. For named values the variable
 * name is added (a name is not secret, and it tells real secrets from false positives).
 */
function scanLine(line, file) {
  if (/secret-guard:\s*allow/i.test(line)) return null;
  for (const [type, re] of PATTERNS) {
    const m = re.exec(line);
    if (!m) continue;
    if (m[2] !== undefined) {
      // Named values only (known key formats above are always reported, even in tests):
      // test files and vectors hold fake values on purpose;
      if (file && TEST_PATH.test(file)) continue;
      // placeholders, environment lookups, URLs/paths (a URL with a password has its own pattern),
      // header names (X-…), bare file names (key.pass), and values that say they are fake.
      if (PLACEHOLDER.test(m[2]) || /^\$|^process\.env|^os\.environ|getenv|:\/\/|^[./\\]/i.test(m[2])) continue;
      if (/^X-[\w-]+$/i.test(m[2]) || /^[\w-]+\.[a-z0-9]{2,5}$/i.test(m[2]) || /test|dummy|fake|example|sample|wrong|invalid|demo/i.test(m[2])) continue;
      return `${type} (${m[1]})`;
    }
    return type;
  }
  return null;
}

/**
 * Parses a unified diff (git diff / git log -p, with --unified=0) and returns findings
 * [{file, line, type, commit?}] for added lines. Skips secret files' content (reported by name).
 */
function scanDiff(diff, allow) {
  const out = [];
  let file = null, lineNo = 0, commit = null, skip = false;
  for (const raw of diff.split('\n')) {
    if (raw.startsWith('commit ')) { commit = raw.slice(7, 19); continue; }
    if (raw.startsWith('+++ ')) {
      file = raw.slice(4).replace(/^b\//, '').trim();
      skip = file === '/dev/null' || SAFE_FILES.test(file) || allowed(file, allow);
      if (!skip && SECRET_FILES.test(file)) { out.push({ file, line: 0, type: 'ملف أسرار أو مفتاح', commit }); skip = true; }
      continue;
    }
    const h = /^@@ -\d+(?:,\d+)? \+(\d+)/.exec(raw);
    if (h) { lineNo = Number(h[1]); continue; }
    if (!file || skip) continue;
    if (raw.startsWith('+') && !raw.startsWith('+++')) {
      const type = scanLine(raw.slice(1), file);
      if (type) out.push({ file, line: lineNo, type, commit });
      lineNo++;
    }
  }
  return out;
}

/** Binary secret files (keystores…) have no text diff: catch them from the name list. */
function scanNames(names, allow) {
  return names.filter(f => f && SECRET_FILES.test(f) && !SAFE_FILES.test(f) && !allowed(f, allow))
    .map(file => ({ file, line: 0, type: 'ملف أسرار أو مفتاح' }));
}

/** Removes duplicate findings (same file, line, type). */
function uniq(list) {
  const seen = new Set();
  return list.filter(f => { const k = `${f.file}|${f.line}|${f.type}|${f.commit || ''}`; if (seen.has(k)) return false; seen.add(k); return true; });
}

/** Directory a shell command acts on: `cd <dir> &&`, `git -C <dir>`, or the hook's cwd. */
function targetDir(cmd, cwd) {
  const c = /(?:^|[;&|]\s*)(?:cd|Set-Location|sl)\s+(?:-Path\s+)?("([^"]+)"|'([^']+)'|(\S+))/i.exec(cmd);
  const g = /\bgit\s+-C\s+("([^"]+)"|'([^']+)'|(\S+))/i.exec(cmd);
  const pick = g || c;
  if (!pick) return cwd;
  const d = pick[2] || pick[3] || pick[4];
  return path.isAbsolute(d) ? d : path.resolve(cwd, d);
}

/** Hook mode. Returns a deny decision or nothing. */
function hook(input) {
  const cmd = input && input.tool_input && input.tool_input.command;
  if (!cmd) return;
  const isCommit = /\bgit\b[^;&|\n]*\bcommit\b/i.test(cmd);
  const isPush = /\bgit\b[^;&|\n]*\bpush\b/i.test(cmd);
  if (!isCommit && !isPush) return;
  const dir = targetDir(cmd, input.cwd || process.cwd());
  const root = (git(dir, ['rev-parse', '--show-toplevel']) || '').trim();
  if (!root) return;
  const allow = allowList(root);
  let findings = [];

  if (isCommit) {
    // `git commit -a` / `-am` also commits tracked changes that are not staged yet.
    const all = /\bcommit\b[^;&|\n]*\s-(?:[a-z]*a[a-z]*)\b|\s--all\b/i.test(cmd);
    const diffArgs = all ? ['diff', 'HEAD', '--unified=0', '--no-color'] : ['diff', '--cached', '--unified=0', '--no-color'];
    const nameArgs = all ? ['diff', 'HEAD', '--name-only'] : ['diff', '--cached', '--name-only'];
    findings = findings.concat(scanDiff(git(root, diffArgs) || '', allow),
      scanNames((git(root, nameArgs) || '').split(/\r?\n/), allow));
  }
  if (isPush) {
    const upstream = git(root, ['rev-parse', '--abbrev-ref', '@{upstream}']);
    const range = upstream ? [`${upstream.trim()}..HEAD`] : ['-20', 'HEAD'];
    findings = findings.concat(scanDiff(git(root, ['log', '-p', '--unified=0', '--no-color', ...range]) || '', allow),
      scanNames((git(root, ['log', '--name-only', '--format=', ...range]) || '').split(/\r?\n/), allow));
  }
  findings = uniq(findings);
  if (!findings.length) return;

  const where = findings.slice(0, 15).map(f => `- ${f.file}${f.line ? ':' + f.line : ''} — ${f.type}${f.commit ? ` (commit ${f.commit})` : ''}`).join('\n');
  const more = findings.length > 15 ? `\n… و${findings.length - 15} غيرها` : '';
  const reason = `حارس الأسرار أوقف ${isPush ? 'الدفع' : 'الإيداع'}: وُجد ما يشبه سرًّا (لم تُعرض القيم):\n${where}${more}\n` +
    'المطلوب: انقل السرّ إلى إعدادات البرنامج/لوحة التحكم المشفّرة أو ملف مستثنى من git، وأزله من المرحلة ' +
    '(git restore --staged / تعديل الملف)، وإن كان قد أُودع من قبل فأخبر المستخدم (يلزم تغيير السرّ نفسه). ' +
    'وإن كان إنذارًا كاذبًا فأضِف `secret-guard: allow` في السطر نفسه أو المسار في .claude/secret-guard-allow.txt بعد موافقة المستخدم.';
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: reason },
    systemMessage: `حارس الأسرار أوقف ${isPush ? 'الدفع' : 'الإيداع'}: ${findings.length} موضع يشبه سرًّا.`,
  }));
}

/** CLI history scan of a whole repository. */
function history(dir, asJson) {
  const root = (git(dir, ['rev-parse', '--show-toplevel']) || '').trim();
  if (!root) { console.log('ليس مستودع git.'); return; }
  const allow = allowList(root);
  const diff = git(root, ['log', '--all', '-p', '--unified=0', '--no-color', '--format=commit %H']) || '';
  const names = (git(root, ['log', '--all', '--name-only', '--format=commit %H']) || '').split(/\r?\n/);
  let commit = null; const nameFindings = [];
  for (const n of names) {
    if (n.startsWith('commit ')) { commit = n.slice(7, 19); continue; }
    if (n && SECRET_FILES.test(n) && !SAFE_FILES.test(n) && !allowed(n, allow)) nameFindings.push({ file: n, line: 0, type: 'ملف أسرار أو مفتاح', commit });
  }
  const findings = uniq([...scanDiff(diff, allow), ...nameFindings]);
  const tracked = (git(root, ['ls-files']) || '').split(/\r?\n/);
  for (const f of findings) f.stillTracked = tracked.includes(f.file);
  if (asJson) { console.log(JSON.stringify({ root, findings }, null, 2)); return; }
  console.log(`المستودع: ${root} — مواضع تشبه أسرارًا في التاريخ: ${findings.length}`);
  for (const f of findings) console.log(`${f.commit || '?'}  ${f.file}${f.line ? ':' + f.line : ''} — ${f.type}${f.stillTracked ? ' [ما زال متتبَّعًا]' : ''}`);
}

/**
 * CI mode: scans only the commits of a range (e.g. origin/main..HEAD of a pull request) and
 * exits 1 when anything is found, so old leaks already in history do not fail every build.
 */
function range(dir, rev) {
  const root = (git(dir, ['rev-parse', '--show-toplevel']) || '').trim() || dir;
  const allow = allowList(root);
  const diff = git(root, ['log', '-p', '--unified=0', '--no-color', '--format=commit %H', rev]);
  if (diff === null) { console.log(`تعذّر قراءة المدى ${rev}`); process.exit(2); }
  const names = (git(root, ['log', '--name-only', '--format=', rev]) || '').split(/\r?\n/);
  const findings = uniq([...scanDiff(diff, allow), ...scanNames(names, allow)]);
  console.log(`secret-guard: ${findings.length} finding(s) in ${rev}`);
  for (const f of findings) console.log(`${f.commit || ''}  ${f.file}${f.line ? ':' + f.line : ''} — ${f.type}`);
  process.exit(findings.length ? 1 : 0);
}

try {
  const args = process.argv.slice(2);
  const i = args.indexOf('--history');
  const r = args.indexOf('--range');
  if (r >= 0) range(args[r + 2] || process.cwd(), args[r + 1]);
  else if (i >= 0) history(args[i + 1] || process.cwd(), args.includes('--json'));
  else {
    let raw = '';
    try { raw = fs.readFileSync(0, 'utf8'); } catch { /* none */ }
    hook(raw ? JSON.parse(raw) : null);
  }
} catch (e) { log(`error: ${e && e.stack || e}`); }
process.exit(0);
