#!/usr/bin/env node
// Conservative, single-navigation access assessment; NEVER attempts anti-bot evasion.
import { execFileSync } from 'node:child_process';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { assertSafeOutboundUrl, buildPinnedChromiumArgs, installPlaywrightOutboundGuard, isLoopbackHostname, startSsrfValidatingProxy } from './outbound_guard.mjs';

const args = process.argv.slice(2);
const target = args.find((s) => /^https?:\/\//i.test(s));
const get = (key, def) => {
  const n = args.indexOf(key);
  return n < 0 ? def : args[n + 1];
};
if (!target) {
  console.error('Usage: node access_assess.mjs https://example.com --out report.json');
  process.exit(2);
}
const u = new URL(target);
if (u.username || u.password) throw Error('Embedded URL credentials prohibited');
const allowLoopback = isLoopbackHostname(u.hostname);
const pinnedTarget = await assertSafeOutboundUrl(u.toString(), { allowLoopback });
const out = path.resolve(get('--out', 'docs/deepcloner/access-report.json'));

function classify(httpStatus, finalUrl, title, hints) {
  const pathname = new URL(finalUrl || u.toString()).pathname;
  if ([401, 403, 429].includes(httpStatus)) {
    return ['BLOCKED_OR_RESTRICTED', 'HTTP access restriction or rate limit'];
  }
  if (/captcha|verify you are human|checking your browser|access denied/i.test(`${title} ${hints}`)) {
    return ['MANUAL_REVIEW_REQUIRED', 'Potential challenge/access restriction detected'];
  }
  if (/login|sign in|log in|đăng nhập|登录/i.test(title) || /\/(login|signin|auth)(\/|$)/i.test(pathname)) {
    return ['LOGIN_REQUIRED_OR_REDIRECT', 'Possible login page; requires user review'];
  }
  return ['ACCESSIBLE_PUBLICLY', 'Initial HTML loaded; deeper access not verified'];
}

async function runNodePlaywright() {
  const pw = await import('playwright');
  const chromium = pw.chromium || pw.default?.chromium;
  if (!chromium) throw new Error('Playwright chromium export missing');
  const ssrfProxy = await startSsrfValidatingProxy({ allowLoopback });
  let browser;
  try {
    browser = await chromium.launch({
      headless: true,
      proxy: { server: ssrfProxy.serverUrl },
      args: [...buildPinnedChromiumArgs(pinnedTarget), ...ssrfProxy.chromiumArgs],
    });
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await installPlaywrightOutboundGuard(context, { allowLoopback });
    const page = await context.newPage();
    const response = await page.goto(u.toString(), { timeout: 20000, waitUntil: 'domcontentloaded' });
    const httpStatus = response?.status() ?? null;
    const finalUrl = new URL(page.url()).origin + new URL(page.url()).pathname;
    const title = (await page.title()).slice(0, 120);
    const hints = (await page.locator('body').innerText({ timeout: 4000 }).catch(() => '')).slice(0, 1600);
    await context.close();
    const [status, reason] = classify(httpStatus, finalUrl, title, hints);
    return { status, reason, httpStatus, finalUrl, title };
  } finally {
    if (browser) await browser.close();
    await ssrfProxy.close();
  }
}

function runPythonPlaywrightFallback() {
  const scriptsDir = path.dirname(new URL(import.meta.url).pathname).replace(/^\/([A-Za-z]:)/, '$1');
  const pyScript = [
    'import json, sys, urllib.parse',
    `sys.path.insert(0, ${JSON.stringify(scriptsDir)})`,
    'import discovery_engine',
    'from playwright.sync_api import sync_playwright',
    'url = sys.argv[1]',
    'pu0 = urllib.parse.urlparse(url)',
    'allow_lb = (pu0.hostname or "").lower() in {"127.0.0.1", "localhost", "::1"}',
    'ok, reason, pinned = discovery_engine.resolve_and_pin_url(url, allow_loopback=allow_lb, resolve_dns=True)',
    'if not ok: raise RuntimeError(f"SSRF blocked: {reason}")',
    'launch_args = [f"--host-resolver-rules=MAP {pu0.hostname} {pinned}"] if (pinned and not allow_lb and pu0.hostname != pinned) else []',
    'proxy = discovery_engine.SsrfValidatingProxy(allow_loopback=allow_lb)',
    'with sync_playwright() as p:',
    '  try:',
    '    b = p.chromium.launch(headless=True, proxy={"server": proxy.server_url}, args=[*launch_args, *proxy.chromium_args])',
    '    ctx = b.new_context(service_workers="block")',
    '    discovery_engine.install_playwright_outbound_guard(ctx, allow_loopback=allow_lb)',
    '    pg = ctx.new_page()',
    '    resp = pg.goto(url, timeout=20000, wait_until="domcontentloaded")',
    '    pu = urllib.parse.urlparse(pg.url)',
    '    hints = ""',
    '    try: hints = pg.locator("body").inner_text(timeout=4000)[:1600]',
    '    except Exception: pass',
    '    print(json.dumps({"httpStatus": resp.status if resp else None, "finalUrl": f"{pu.scheme}://{pu.netloc}{pu.path}", "title": (pg.title() or "")[:120], "hints": hints}))',
    '    ctx.close(); b.close()',
    '  finally:',
    '    proxy.close()',
  ].join('\n');
  const candidates = [process.env.DEEPCLONER_PYTHON, 'python3', 'python'].filter(Boolean);
  let lastErr = null;
  for (const py of candidates) {
    try {
      const raw = execFileSync(py, ['-c', pyScript, u.toString()], { encoding: 'utf8', timeout: 30000 });
      const data = JSON.parse(raw.trim().split('\n').pop());
      const [status, reason] = classify(data.httpStatus, data.finalUrl, data.title, data.hints || '');
      return { status, reason, httpStatus: data.httpStatus, finalUrl: data.finalUrl, title: data.title };
    } catch (err) {
      lastErr = err;
    }
  }
  throw lastErr || new Error('Neither Node playwright nor Python playwright is available');
}

let status = 'UNKNOWN';
let reason = '';
let title = '';
let finalUrl = '';
let httpStatus = null;

try {
  ({ status, reason, httpStatus, finalUrl, title } = await runNodePlaywright());
} catch (nodeErr) {
  const msg = String(nodeErr?.message || nodeErr);
  if (nodeErr?.code === 'ERR_MODULE_NOT_FOUND' || /Cannot find package 'playwright'/i.test(msg)) {
    try {
      ({ status, reason, httpStatus, finalUrl, title } = runPythonPlaywrightFallback());
    } catch (pyErr) {
      status = 'NAVIGATION_FAILED';
      reason = `Missing Playwright runtime (install via "npm install playwright" or "pip install playwright"): ${String(pyErr?.message || pyErr)}`.replace(/https?:\/\/[^\s]+/g, '[URL]').slice(0, 350);
    }
  } else {
    status = 'NAVIGATION_FAILED';
    reason = msg.replace(/https?:\/\/[^\s]+/g, '[URL]').slice(0, 350);
  }
}

await mkdir(path.dirname(out), { recursive: true });
const result = {
  schemaVersion: 1,
  targetOrigin: u.origin,
  status,
  reason,
  httpStatus,
  finalUrl,
  title,
  limitations: [
    'Heuristic access assessment; not permission determination',
    'No CAPTCHA/WAF bypass attempted',
    'No further crawling or credential capture',
  ],
};
await writeFile(out, JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify(result, null, 2));
