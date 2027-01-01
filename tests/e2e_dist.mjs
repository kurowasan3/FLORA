// 配信用の dist/ を、CSP つきで配信して、アプリが動くかを確かめる（Playwright・Chromium。Lemma v0.70.11 と同じ考え方）
//   node tests/e2e_dist.mjs
// CSP を厳しくしすぎてアプリが動かなくなる事故（採点・KaTeX・問題の図・学ぶ・知識の地図・同期の通信）を、公開前に見つけるため。
// 2つの配信で確かめる：
//   ヘッダーつき（Cloudflare Pages の代わり。_headers の CSP などを付ける）
//   ヘッダーなし（GitHub Pages の代わり。CSP は HTML の meta だけで効く）
import fs from 'fs';
import http from 'http';
import os from 'os';
import path from 'path';
import { execFileSync } from 'child_process';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const dist = fs.mkdtempSync(path.join(os.tmpdir(), 'flora-dist-'));
execFileSync(process.env.PYTHON || 'python3', [path.join(root, 'tools/build_dist.py'), dist], { stdio: 'pipe' });

// _headers（Cloudflare Pages の書式）を読んで、パスに合うヘッダーを付ける
const rules = [];
let cur = null;
for (const line of fs.readFileSync(path.join(dist, '_headers'), 'utf8').split('\n')) {
  if (!line.trim()) continue;
  if (!/^\s/.test(line)) { cur = { pat: line.trim(), h: {} }; rules.push(cur); continue; }
  const i = line.indexOf(':'); cur.h[line.slice(0, i).trim()] = line.slice(i + 1).trim();
}
const match = (pat, p) => new RegExp('^' + pat.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*') + '$').test(p);
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.webmanifest': 'application/manifest+json', '.woff2': 'font/woff2', '.txt': 'text/plain' };
const serve = (withHeaders) => http.createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (p.endsWith('/')) p += 'index.html';
  const f = path.join(dist, p);
  if (!f.startsWith(dist) || !fs.existsSync(f) || fs.statSync(f).isDirectory() || p.startsWith('/_headers')) { res.writeHead(404); return res.end(); }
  const h = { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' };
  if (withHeaders) for (const r of rules) if (match(r.pat, p)) Object.assign(h, r.h);
  res.writeHead(200, h);
  fs.createReadStream(f).pipe(res);
});
const server = serve(true), plain = serve(false);
await new Promise(r => server.listen(0, r));
await new Promise(r => plain.listen(0, r));
const U = `http://localhost:${server.address().port}/`;
const P = `http://localhost:${plain.address().port}/`;

let fail = 0, pass = 0;
const ok = (c, m) => { if (c) pass++; else { fail++; console.log('FAIL', m); } };
const browser = await chromium.launch();

// アプリの主な機能を一通り動かす（どちらの配信でも同じ）
async function walk(page, base, name) {
  await page.goto(base + '#today'); await page.waitForTimeout(1500);
  ok(await page.locator('.tabbar a').count() === 5, `${name}：ホームが出る`);
  // 一問一答の入力と採点（図のラベル付けの問題。問題の図は SVG を読み込んで埋め込む）
  await page.evaluate("__flora.open(['CEL-CST-002'])"); await page.waitForTimeout(1500);
  ok(await page.locator('.question figure.pfig svg').count() === 1, `${name}：問題の図（SVG）が出る`);
  await page.locator('#conf button').nth(1).click();
  const inp = page.locator('#inputs input');
  for (const [i, v] of ['核小体', 'ゴルジ体', '中心体', 'リソソーム'].entries()) await inp.nth(i).fill(v);
  await page.click('#judge'); await page.waitForTimeout(800);
  ok((await page.locator('.verdict').innerText()).includes('完答'), `${name}：入力して採点できる`);
  // 数式（KaTeX）と、tools/figlib.py で描いた図
  await page.evaluate("__flora.open(['ECO-POP-013'])"); await page.waitForTimeout(1500);
  ok(await page.locator('.katex').count() > 0, `${name}：KaTeX で数式が出る`);
  ok(await page.locator('.question figure.pfig svg.dg.ch').count() === 1, `${name}：描いた図が出る`);
  // 学ぶ（図へのラベル付け）・知識の地図
  await page.goto(base + '#learn=labels'); await page.waitForTimeout(1500);
  ok(await page.locator('svg').count() > 0, `${name}：学ぶの図が出る`);
  await page.goto(base + '#kmap'); await page.waitForTimeout(1800);
  ok((await page.locator('#view').innerText()).length > 50, `${name}：知識の地図が出る`);
  for (const f of ['privacy.html', 'terms.html']) { await page.goto(base + f); ok(await page.locator('h1').count() === 1, `${name}：${f} が出る`); }
}

try {
  // ヘッダーつき（Cloudflare Pages の代わり）
  {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block' });
    const page = await ctx.newPage();
    const errs = [];
    page.on('pageerror', e => errs.push(String(e)));
    page.on('console', m => { if (m.type() === 'error' || /Content Security Policy/.test(m.text())) errs.push(m.text()); });
    const resp = await page.goto(U + '#today');
    ok(/script-src 'self'/.test(resp.headers()['content-security-policy'] || ''), 'CSP ヘッダーが付いている');
    await walk(page, U, 'ヘッダーつき');
    for (const p of ['content/meta.json', 'tools/build_data.py', 'tests/run.mjs', 'README.md', 'supabase/schema.sql', 'private/GUIDE.md']) {
      const r = await page.request.get(U + p);
      ok(r.status() === 404, `${p} は配信されない`);
    }
    ok((await (await page.request.get(U + 'robots.txt')).text()).includes('Disallow: /'), 'robots.txt で収集を断る');
    ok(errs.length === 0, `ヘッダーつき：CSP 違反・エラーなし ${errs.join(' / ')}`);
    await ctx.close();
  }
  // Service Worker（CSP つき）：一度開いた問題はオフラインでも開ける
  {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'allow' });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', e => errs.push(String(e))); page.on('console', m => { if (/Content Security Policy/.test(m.text())) errs.push(m.text()); });
    await page.goto(U + '#today'); await page.waitForFunction(() => navigator.serviceWorker.controller, null, { timeout: 20000 }).catch(() => {});
    await page.reload(); await page.waitForTimeout(1500);
    await page.evaluate("__flora.open(['ECO-POP-013'])"); await page.waitForTimeout(1500);
    await ctx.setOffline(true);
    await page.reload().catch(() => {}); await page.waitForTimeout(1500);
    await page.evaluate("__flora.open(['ECO-POP-013'])"); await page.waitForTimeout(1500);
    ok(await page.locator('.question').count() === 1, 'Service Worker：オフラインでも開いた問題が開ける');
    ok(errs.length === 0, `Service Worker でも CSP 違反・エラーなし ${errs.join(' / ')}`);
    await ctx.close();
  }
  // ヘッダーなし（GitHub Pages の代わり）：CSP は HTML の meta だけで効き、アプリが動く
  {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block' });
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', e => errs.push(String(e))); page.on('console', m => { if (m.type() === 'error' || /Content Security Policy/.test(m.text())) errs.push(m.text()); });
    const r = await page.goto(P + '#today');
    ok(!r.headers()['content-security-policy'], 'ヘッダーなしの配信（GitHub Pages の代わり）では CSP ヘッダーが無い');
    ok(/script-src 'self'/.test(await page.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content') || ''), 'HTML の meta に CSP がある');
    // わざと違反を1つ起こして、meta の CSP が効いていることを確かめる（この違反だけは下のエラーの数から除く）
    const blocked = await page.evaluate(() => new Promise((res) => {
      document.addEventListener('securitypolicyviolation', (e) => res(e.violatedDirective), { once: true });
      try { new Worker('data:text/javascript,1'); } catch { res('worker-src'); }
      setTimeout(() => res(null), 1500);
    }));
    ok(/worker-src/.test(blocked || ''), `meta の CSP が効いている（data: の Worker を断る：${blocked}）`);
    await walk(page, P, 'ヘッダーなし');
    const real = errs.filter(t => !t.includes('data:text/javascript,1'));
    ok(real.length === 0, `ヘッダーなし：CSP 違反・エラーなし ${real.join(' / ')}`);
    await ctx.close();
  }
} finally {
  await browser.close();
  server.close();
  plain.close();
  fs.rmSync(dist, { recursive: true, force: true });
}
console.log(`dist: ${pass} 件 OK${fail ? `、${fail} 件失敗` : ''}`);
process.exitCode = fail ? 1 : 0;
