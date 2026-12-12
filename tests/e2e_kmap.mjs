// 知識の地図のブラウザでの通し操作（Playwright・Chromium）
//   node tests/e2e_kmap.mjs [--shots <dir>]
// PC（1280×800）とスマートフォン（390×844）、ライトとダーク、オフライン、問題・用語カードからの移動を確かめる。
import fs from 'fs';
import http from 'http';
import path from 'path';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const shotDir = process.argv.includes('--shots') ? process.argv[process.argv.indexOf('--shots') + 1] : null;
if (shotDir) fs.mkdirSync(shotDir, { recursive: true });
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png',
  '.webmanifest': 'application/manifest+json', '.woff2': 'font/woff2', '.svg': 'image/svg+xml' };
const server = http.createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (p.endsWith('/')) p += 'index.html';
  if (p === '/js/config.js') {
    const v = fs.readFileSync(path.join(root, 'js/config.js'), 'utf8').match(/FILE_VERSION = '([^']+)'/)[1];
    res.writeHead(200, { 'Content-Type': 'text/javascript' });
    return res.end(`export const FILE_VERSION = '${v}'; export const SUPABASE_URL = ''; export const SUPABASE_KEY = '';`);
  }
  const f = path.join(root, p);
  if (!f.startsWith(root) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => server.listen(0, r));
const U = `http://localhost:${server.address().port}/`;
let fail = 0, pass = 0;
const ok = (cond, msg) => { if (cond) pass++; else { fail++; console.log('FAIL', msg); } };
const browser = await chromium.launch();
const I = JSON.parse(fs.readFileSync(path.join(root, 'data/kmap/index.json'), 'utf8'));
const IDX = JSON.parse(fs.readFileSync(path.join(root, 'data/index.json'), 'utf8'));

async function newPage({ w = 390, h = 844, scheme = 'light', state = null, sw = false } = {}) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: scheme, serviceWorkers: sw ? 'allow' : 'block' });
  if (state) await ctx.addInitScript((s) => { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('flora.v1', s); } }, JSON.stringify(state));
  const page = await ctx.newPage();
  page.errors = [];
  page.on('pageerror', e => page.errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') page.errors.push(m.text()); });
  return page;
}
const go = async (page, hash, wait = 900) => { await page.goto(U + hash); await page.waitForTimeout(wait); };
const noOverflow = (page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const shot = async (page, name) => { if (shotDir) await page.screenshot({ path: path.join(shotDir, name + '.png'), fullPage: true }); };

// 光合成の要の概念の1つ下：カルビン回路（前提・関連が多い）
const target = I.concepts.find(c => c.id === 'calvin-cycle') || I.concepts.find(c => c.k !== 'topic' && c.pre.length && c.np);
const probFor = IDX.problems.find(p => (p.c || []).includes(target.id));
// 記録：target の問題を2問とも解けなかった → 要復習
const tp = IDX.problems.filter(p => (p.c || []).includes(target.id)).slice(0, 2);
const weakState = { schema: 5, problems: Object.fromEntries(tp.map(p => [p.id, { n: 1, last: 1 }])), log: tp.map((p, i) => ({ p: p.id, g: 1, t: Date.now() - 1000 * (i + 1) })), cstat: {} };

try {
  for (const [w, h, scheme, tag] of [[390, 844, 'light', 'mobile-light'], [390, 844, 'dark', 'mobile-dark'], [1280, 800, 'light', 'pc-light'], [1280, 800, 'dark', 'pc-dark']]) {
    const page = await newPage({ w, h, scheme });
    await go(page, '#learn');
    ok(await page.locator('a.zk-card[href="#kmap"]').count() === 1, `${tag}：学ぶに「知識の地図」の入口`);
    await page.click('a.zk-card[href="#kmap"]'); await page.waitForTimeout(900);
    ok(await page.locator('.km h1').innerText() === '知識の地図', `${tag}：地図の一覧が開く`);
    ok(await page.locator('.km-unit').count() === IDX.fields.length, `${tag}：すべての単元が並ぶ`);
    ok(await page.locator('.tabbar a.on').getAttribute('data-tab') === 'learn', `${tag}：下のタブは「学ぶ」`);
    ok(await noOverflow(page), `${tag}：一覧が横にはみ出さない`);
    await shot(page, `${tag}-home`);
    // 検索
    await page.fill('#kmq', target.n.replace(/（.*/, ''));
    await page.waitForTimeout(200);
    ok(await page.locator(`#kmres a[href="#concept=${target.id}"]`).count() === 1, `${tag}：概念を名前で検索できる`);
    // 単元の図
    await go(page, '#kmap=' + target.u);
    const nUnit = I.concepts.filter(c => c.u === target.u).length;
    ok(await page.locator('.km-graph .km-node').count() === nUnit, `${tag}：単元の図に概念がすべて出る（${nUnit}）`);
    ok(await page.locator('.km-graph .km-s').first().textContent().then(t => /[○△!✓]/.test(t)), `${tag}：状態を記号でも示す`);
    ok(await noOverflow(page), `${tag}：単元の図が横にはみ出さない`);
    await shot(page, `${tag}-unit`);
    await page.locator(`.km-graph .km-node[data-id="${target.id}"]`).click(); await page.waitForTimeout(900);
    ok(decodeURIComponent(new URL(page.url()).hash) === '#concept=' + target.id, `${tag}：図の概念を選ぶと詳細へ`);
    ok((await page.locator('.km h1').innerText()).length > 0 && await page.locator('.km-def').count() === 1, `${tag}：定義が出る`);
    ok(await page.locator('svg.ego .km-center').count() === 1, `${tag}：概念を中心にしたつながりの図`);
    ok(await page.locator('.km-chain li').count() >= target.pre.length, `${tag}：前提を遡る`);
    ok(await page.locator('#kmgo').count() === 1, `${tag}：関連する問題へのボタン`);
    ok(await noOverflow(page), `${tag}：詳細が横にはみ出さない`);
    await shot(page, `${tag}-concept`);
    ok(page.errors.length === 0, `${tag}：ページのエラーなし ${page.errors}`);
    await page.context().close();
  }

  // 習得状況：記録から要復習になり、一覧の「理解が不十分な概念」に出る
  {
    const page = await newPage({ state: weakState });
    await go(page, '#concept=' + target.id);
    ok((await page.locator('.km-head .km-st').innerText()).includes('要復習'), '解けなかった問題2問 → 要復習');
    await go(page, '#kmap');
    ok(await page.locator(`.km-list a[href="#concept=${target.id}"]`).count() >= 1, '一覧の「理解が不十分な概念」に出る');
    await page.selectOption('#kmstatus', 'weak'); await page.waitForTimeout(200);
    ok(await page.locator(`#kmfilt a[href="#concept=${target.id}"]`).count() === 1, '状態で絞り込める');
    await go(page, '#kmap');
    ok(await page.locator('#kmstatus').inputValue() === 'weak', '絞り込みを覚えている');
    // 関連する問題を解く
    await go(page, '#concept=' + target.id);
    await page.click('#kmgo'); await page.waitForTimeout(1500);
    const pid = await page.evaluate(() => document.querySelector('[data-pid]')?.dataset.pid || '');
    ok(await page.locator('.qhtml, .statement, #inputs').count() > 0, `関連する問題が開く ${pid}`);
    ok(page.errors.length === 0, `ページのエラーなし ${page.errors}`);
    await page.context().close();
  }

  // 問題の解説 → 概念、用語カード → 概念
  {
    const page = await newPage();
    await go(page, '#today');
    await page.evaluate(`__flora.open(['${probFor.id}'])`); await page.waitForTimeout(1500);
    // 解説を出す（自己採点の問題でも「解答を見る」相当のボタンがある）
    // 誤った答えで判定 → 解説が出る
    if (await page.locator('#conf button').count()) await page.locator('#conf button').nth(0).click();
    await page.locator('#inputs input').first().fill('わからない').catch(() => {});
    await page.click('#judge'); await page.waitForTimeout(900);
    if (await page.locator('#giveup').count()) { await page.click('#giveup'); await page.waitForTimeout(900); }
    const chip = page.locator(`.concept-box a[href="#concept=${target.id}"]`);
    if (await page.locator('.concept-box').count()) {
      ok(await chip.count() === 1, '解説の「確かめる概念」から知識の地図へ');
    } else console.log('  (解説を開けなかったため、問題 → 概念のリンクは未確認)');
    const L = JSON.parse(fs.readFileSync(path.join(root, 'data/learn.json'), 'utf8'));
    const t = L.terms.find(x => (x.c || []).includes(target.id));
    if (t) {
      await go(page, '#learn=cards/' + t.unit);
      const list = page.locator('#clist');
      if (await list.count()) {
        await page.fill('input[type=search]', t.term).catch(() => {});
        await page.waitForTimeout(300);
        await page.locator('#clist details').first().click().catch(() => {});
        ok(await page.locator(`#clist a[href="#concept=${target.id}"]`).count() >= 1, '用語カードから知識の地図へ');
      }
    }
    ok(page.errors.length === 0, `ページのエラーなし ${page.errors}`);
    await page.context().close();
  }

  // オフライン：一度開いた知識の地図は、通信が切れても開ける
  {
    const page = await newPage({ sw: true });
    await go(page, '#today', 600);
    await page.waitForFunction(() => navigator.serviceWorker.controller, null, { timeout: 15000 }).catch(() => {});
    await page.reload(); await page.waitForTimeout(1000);
    await go(page, '#concept=' + target.id, 1500);
    await go(page, '#kmap=' + target.u, 1000);
    await page.context().setOffline(true);
    await go(page, '#concept=' + target.id, 1500);
    ok(await page.locator('.km-def').count() === 1, 'オフラインでも概念の詳細が開ける');
    await go(page, '#kmap=' + target.u, 1000);
    ok(await page.locator('.km-graph .km-node').count() > 0, 'オフラインでも単元の図が開ける');
    await page.context().setOffline(false);
    await page.context().close();
  }
  // 存在しない概念
  {
    const page = await newPage();
    await go(page, '#concept=no-such-concept');
    ok((await page.locator('#view').innerText()).includes('見つかりません'), '存在しない概念は「見つかりません」');
    await page.context().close();
  }
} finally {
  await browser.close();
  server.close();
}
console.log(`e2e_kmap: ${pass} 件成功、${fail} 件失敗`);
process.exitCode = fail ? 1 : 0;
