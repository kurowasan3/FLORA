// データからのグラフ（plot-json）と、別解・補足の表示の通し操作（Playwright・Chromium）
//   node tests/e2e_plot.mjs
// 本物のデータは変えず、別解・補足とテスト用の図は page.route で本文データに差し込む。
// グラフを付けた問題（reviews/plot-pilot/manifest.json の6問）は本物のデータで確かめる。
import fs from 'fs';
import http from 'http';
import path from 'path';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml',
  '.png': 'image/png', '.webmanifest': 'application/manifest+json', '.woff2': 'font/woff2' };
const server = http.createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  if (p.endsWith('/')) p += 'index.html';
  if (p === '/js/config.js') {
    const v = fs.readFileSync(path.join(root, 'js/config.js'), 'utf8').match(/FILE_VERSION = '([^']+)'/)[1];
    res.writeHead(200, { 'Content-Type': 'text/javascript' });
    return res.end(`export const FILE_VERSION = '${v}'; export const SUPABASE_URL = ''; export const SUPABASE_KEY = '';`);
  }
  const f = path.join(root, p);
  if (!f.startsWith(root) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
});
await new Promise(r => server.listen(0, r));
const U = `http://localhost:${server.address().port}/`;
let fail = 0, pass = 0;
const ok = (c, m) => { if (c) pass++; else { fail++; console.log('FAIL', m); } };
const wait = (ms) => new Promise(r => setTimeout(r, ms));
const browser = await chromium.launch();

async function newPage({ w = 390, h = 844, scheme = 'light', route = null, sw = false } = {}) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: scheme, serviceWorkers: sw ? 'allow' : 'block' });
  const page = await ctx.newPage();
  page.errors = [];
  page.on('pageerror', e => page.errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') page.errors.push(m.text()); });
  page.on('dialog', d => d.accept());
  if (route) await route(page);
  return page;
}

// 問題を開いて、解答・解説が出るところまで進める（自己採点の問題は「答え合わせ」で解説が出る）
async function toSolution(page, pid) {
  await page.goto(U + '#today'); await wait(1000);
  await page.evaluate(`__flora.open(['${pid}'])`); await wait(900);
  await page.locator('#conf button').nth(1).click().catch(() => {});
  await wait(200);
  if (await page.locator('#inputs input').count()) { await page.locator('#inputs input').first().fill('0'); }
  if (await page.locator('#judge').count()) { await page.click('#judge'); await wait(500); }
  if (await page.locator('#giveup').count()) { await page.click('#giveup'); await wait(500); }
  if (await page.locator('#reveal').count()) { await page.click('#reveal'); await wait(500); }
  await page.waitForSelector('#solbox', { timeout: 5000 }).catch(() => {});
  await wait(700);
}

// SVG のグラフの中身を調べる
const plotInfo = (loc) => loc.evaluate((fig) => {
  const svg = fig.querySelector('svg.plot');
  if (!svg) return null;
  const html = svg.outerHTML;
  const marks = {};
  for (const g of svg.querySelectorAll('g.series[data-series]')) marks[g.dataset.series] = g.querySelectorAll('.mk').length + (g.querySelector('polyline') ? 1000 : 0);
  const r = svg.getBoundingClientRect();
  // 目盛りの文字どうしが重ならないか
  const boxes = [...svg.querySelectorAll('text.tick')].map(t => t.getBoundingClientRect());
  let overlap = false;
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const a = boxes[i], b = boxes[j];
    if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) overlap = true;
  }
  const axisColor = getComputedStyle(svg.querySelector('.atitle')).fill;
  const bg = getComputedStyle(document.body).backgroundColor;
  return { nan: /NaN|Infinity|undefined/.test(html), marks, w: r.width, h: r.height, overlap, axisColor, bg, inView: r.right <= innerWidth + 1 };
});

// 色のコントラスト（WCAG の相対輝度）
function contrast(a, b) {
  const L = (c) => { const v = c.match(/[\d.]+/g).slice(0, 3).map(Number).map(x => x / 255).map(x => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4)); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const [x, y] = [L(a), L(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

const TEST_PLOT = {
  schema: 'flora-plot/1', schematic: false,
  x: { label: '時間', unit: '分', scale: 'linear', min: 0, max: 4 },
  y: { label: '温度', unit: '℃', scale: 'linear', min: 15, max: 45 },
  series: [
    { id: 'a', label: '大型種', mark: 'circle', line: 'none', source: { kind: 'table', table: 0, x: { row: 0, from: 1, to: 5 }, y: { row: 1, from: 1, to: 5 } }, points: [[0, 40], [1, 37], [2, 34.5], [3, 32.3], [4, 30.4]] },
    { id: 'b', label: '小型種', mark: 'square', line: 'none', source: { kind: 'table', table: 0, x: { row: 0, from: 1, to: 5 }, y: { row: 2, from: 1, to: 5 } }, points: [[0, 40], [1, 28], [2, 23.2], [3, 21.3], [4, 20.5]] },
  ],
  refs: [{ axis: 'y', value: 20, label: '室温' }], note: '測定点のみ',
};
const STRESS_PLOT = {
  schema: 'flora-plot/1', schematic: false,
  x: { label: 'パルスを与え始めてから標識を調べるまでの時間', unit: '秒', scale: 'linear', min: 0, max: 120 },
  y: { label: '葉の全放射能に対する標識された物質の割合', unit: '%', scale: 'linear', min: 0, max: 100 },
  series: [
    { id: 'a', label: '草本 X のホスホグリセリン酸', mark: 'circle', line: 'none', source: { kind: 'table' }, points: [[5, 85], [15, 60], [30, 40], [60, 25], [120, 15]] },
    { id: 'b', label: '草本 X の C₄ 化合物（リンゴ酸など）', mark: 'square', line: 'none', source: { kind: 'table' }, points: [[5, 3], [15, 3], [30, 3], [60, 3], [120, 3]] },
    { id: 'c', label: '草本 X の糖リン酸・スクロース', mark: 'triangle', line: 'none', source: { kind: 'table' }, points: [[5, 12], [15, 37], [30, 57], [60, 72], [120, 82]] },
    { id: 'f', label: '比べるための直線（式）', mark: 'none', line: 'dashed', join: 'formula', formulaLabel: 'y = x / 2', source: { kind: 'formula', x: { from: 5, to: 120 } }, points: [[5, 2.5], [120, 60]] },
  ],
  refs: [{ axis: 'y', value: 50, label: '半分' }],
};
const INDEX = JSON.parse(fs.readFileSync(path.join(root, 'data/index.json'), 'utf8')).problems;
function figSpec(pid) {   // その問題の plot-json（ビルド後の data/assets/）
  const unit = INDEX.find(e => e.id === pid).f;
  const b = JSON.parse(fs.readFileSync(path.join(root, `data/f-${unit}.json`), 'utf8'))[pid];
  const fig = Object.values(b.figs).find(x => x.format === 'plot-json');
  return JSON.parse(fs.readFileSync(path.join(root, fig.src), 'utf8'));
}
const svgAsset = 'data/assets/RES-NEU-001/' + fs.readdirSync(path.join(root, 'data/assets/RES-NEU-001')).find(f => f.endsWith('.svg'));

try {
  // 1. 別解・補足（差し込み）：閉じた details の中の図・数式、開閉のくり返し
  {
    const page = await newPage({ route: async (p) => {
      await p.route('**/data/test-plot.json', r => r.fulfill({ contentType: 'application/json', body: JSON.stringify(TEST_PLOT) }));
      await p.route('**/data/f-CEL-04.json', async (r) => {
        const res = await r.fetch(); const d = await res.json(); const b = d['CEL-ENZ-027'];
        b.alt = [
          { id: 'alt1', kind: 'alt', html: '別解の本文 $x^2$ です。<figure class="pfig" data-fig="t-plot"></figure>' },
          { id: 'note1', kind: 'note', html: '補足の本文。<figure class="pfig" data-fig="t-svg"></figure>' },
        ];
        b.figs = { ...(b.figs || {}),
          't-plot': { role: 'answer', kind: 'graph', format: 'plot-json', alt: 'テスト用のグラフ', src: 'data/test-plot.json', cap: 'テストの表の値' },
          't-svg': { role: 'answer', kind: 'diagram', format: 'svg', alt: 'テスト用の図', src: svgAsset } };
        await r.fulfill({ response: res, body: JSON.stringify(d) });
      });
    } });
    await toSolution(page, 'CEL-ENZ-027');
    const det = page.locator('details.sol-alt');
    ok(await det.count() === 2, `別解と補足が開閉式で2つ出る（${await det.count()}）`);
    ok((await det.nth(0).locator(':scope > summary').innerText()) === '別解' && (await det.nth(1).locator(':scope > summary').innerText()) === '補足', '見出しが「別解」「補足」');
    ok(!(await det.nth(0).evaluate(e => e.open)), '最初は閉じている');
    ok(await det.nth(0).locator('svg.plot').count() === 1, '閉じた状態でも別解の中のグラフが作られている');
    await det.nth(0).locator(':scope > summary').click(); await wait(300);
    const info = await plotInfo(det.nth(0).locator('figure.pfig'));
    ok(info && !info.nan && info.marks.a === 5 && info.marks.b === 5, `開くと別解の中のグラフの印の数が points と一致し NaN がない ${JSON.stringify(info?.marks)}`);
    ok(info && info.w > 200 && info.h > 100, `開いたあとグラフに大きさがある ${info?.w}×${info?.h}`);
    ok(await det.nth(0).locator('.katex').count() >= 1, '別解の中の数式が描かれている');
    await det.nth(1).locator(':scope > summary').click(); await wait(300);
    ok(await det.nth(1).locator('figure.pfig svg').count() === 1, '補足の中の SVG の図が描かれている');
    const katex0 = await det.nth(0).locator('.katex').count();
    for (let k = 0; k < 3; k++) {   // 開閉を3回くり返す
      for (const d of [det.nth(0), det.nth(1)]) { await d.locator(':scope > summary').click(); await wait(120); await d.locator(':scope > summary').click(); await wait(200); }
      const i2 = await plotInfo(det.nth(0).locator('figure.pfig'));
      ok(await det.nth(0).locator('svg.plot').count() === 1 && await det.nth(0).locator('details.plot-data').count() === 1
        && await det.nth(1).locator('figure.pfig svg').count() === 1, `開閉 ${k + 1} 回目：図が二重に作られない`);
      ok(i2 && !i2.nan && i2.marks.a === 5 && i2.marks.b === 5 && i2.w > 200, `開閉 ${k + 1} 回目：グラフが正しく表示される`);
      ok(await det.nth(0).locator('.katex').count() === katex0 && katex0 >= 1, `開閉 ${k + 1} 回目：数式が描かれたまま（${katex0}）`);
      ok(await det.nth(0).evaluate(e => e.open) && await det.nth(1).evaluate(e => e.open), `開閉 ${k + 1} 回目：開いた状態に戻る`);
    }
    await det.nth(0).locator('details.plot-data summary').click(); await wait(200);
    const th = await det.nth(0).locator('table.plot-table thead th').allInnerTexts();
    ok(JSON.stringify(th) === JSON.stringify(['時間（分）', '温度（℃）', '大型種', '小型種']), `「表で見る」に系列名・軸名・単位 ${th}`);
    ok((await det.nth(0).locator('table.plot-table caption').innerText()) === 'テストの表の値', '「表で見る」の見出しは図の caption');
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    await page.context().close();
  }
  // 1b. 崩れやすい形：4系列・長い系列名（凡例が複数行）・長い軸名・式の系列。文字が重ならず、枠の中に収まる
  for (const [w, scheme] of [[375, 'light'], [375, 'dark'], [1280, 'light']]) {
    const page = await newPage({ w, scheme, route: async (p) => {
      await p.route('**/data/stress-plot.json', r => r.fulfill({ contentType: 'application/json', body: JSON.stringify(STRESS_PLOT) }));
      await p.route('**/data/f-CEL-04.json', async (r) => {
        const res = await r.fetch(); const d = await res.json(); const b = d['CEL-ENZ-021'];
        b.s = '<figure class="pfig" data-fig="t-stress"></figure>' + b.s;
        b.figs = { ...(b.figs || {}), 't-stress': { role: 'answer', kind: 'graph', format: 'plot-json', alt: 'テスト', src: 'data/stress-plot.json', cap: 'テスト' } };
        await r.fulfill({ response: res, body: JSON.stringify(d) });
      });
    } });
    await toSolution(page, 'CEL-ENZ-021');
    const r = await page.locator('#solbox svg.plot').evaluate((svg) => {
      const vb = svg.getBoundingClientRect();
      const t = [...svg.querySelectorAll('text')].map(e => ({ s: e.textContent, b: e.getBoundingClientRect() }));
      const over = [];
      for (let i = 0; i < t.length; i++) for (let j = i + 1; j < t.length; j++) {
        const a = t[i].b, c = t[j].b;
        if (a.left < c.right - 1 && c.left < a.right - 1 && a.top < c.bottom - 1 && c.top < a.bottom - 1) over.push(`${t[i].s}／${t[j].s}`);
      }
      const out = t.filter(x => x.b.left < vb.left - 1 || x.b.right > vb.right + 1 || x.b.top < vb.top - 1 || x.b.bottom > vb.bottom + 1).map(x => x.s);
      const fs = Math.min(...[...svg.querySelectorAll('text')].map(e => e.getBoundingClientRect().height));
      const legendRows = new Set([...svg.querySelectorAll('g.key text')].map(e => Math.round(e.getAttribute('y')))).size;
      const formula = svg.querySelector('g.series[data-series="f"]');
      return { over, out, fs, legendRows, html: svg.outerHTML.length,
        formulaLine: !!formula?.querySelector('polyline'), formulaMarks: formula?.querySelectorAll('.mk').length,
        tableLines: [...svg.querySelectorAll('g.series[data-series]:not([data-series="f"])')].map(g => g.querySelectorAll('polyline').length) };
    });
    ok(r.over.length === 0, `${w}px・${scheme}：文字が重ならない ${r.over.slice(0, 3)}`);
    ok(r.out.length === 0, `${w}px・${scheme}：文字がグラフの枠からはみ出さない ${r.out.slice(0, 3)}`);
    ok(r.legendRows >= 2, `${w}px：凡例が複数行になる（${r.legendRows} 行）`);
    ok(r.fs >= 8, `${w}px：いちばん小さい文字の高さ ${r.fs.toFixed(1)}px`);
    ok(r.formulaLine && r.formulaMarks === 0 && r.tableLines.every(n => n === 0), '式の系列は線だけ、測定値は印だけ（見た目で区別できる）');
    if (w === 375) await page.locator('#solbox figure.pfig').first().screenshot({ path: path.join(root, 'reports/e2e-plot', `stress-${w}-${scheme}.png`) });
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    await page.context().close();
  }
  // 2. 別解・補足のない問題では枠が出ない
  {
    const page = await newPage();
    await toSolution(page, 'CEL-ENZ-021');
    ok(await page.locator('#solbox').count() === 1 && await page.locator('details.sol-alt').count() === 0, '別解・補足のない問題では枠が出ない');
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    await page.context().close();
  }
  // 3. グラフを付けた問題（本物のデータ）：答え合わせの前は出ない・後に出る、ライト・ダーク、PC・スマートフォン
  const manifest = path.join(root, 'reviews/plot-pilot/manifest.json');
  const pilot = fs.existsSync(manifest) ? JSON.parse(fs.readFileSync(manifest, 'utf8')).items.map(x => x.id)
    .filter(id => fs.existsSync(path.join(root, 'reviews/plot-pilot/records', id + '.json'))) : [];
  ok(pilot.length > 0 || process.env.PLOT_E2E_ALLOW_EMPTY, 'グラフを付けた問題がある（reviews/plot-pilot/manifest.json）');
  const shots = path.join(root, "reports/e2e-plot"); fs.mkdirSync(shots, { recursive: true });
  for (const [w, h, scheme] of [[375, 812, 'light'], [375, 812, 'dark'], [1280, 900, 'light'], [1280, 900, 'dark']]) {
    const page = await newPage({ w, h, scheme });
    for (const pid of pilot) {
      await page.goto(U + '#today'); await wait(800);
      await page.evaluate(`__flora.open(['${pid}'])`); await wait(900);
      ok(await page.locator('svg.plot').count() === 0, `${pid}（${w}px・${scheme}）：答え合わせの前はグラフが出ない`);
      await toSolution(page, pid);
      const fig = page.locator('#solbox figure.pfig.fig-plot-box').first();
      ok(await fig.count() === 1, `${pid}（${w}px・${scheme}）：答え合わせのあと解説にグラフが出る`);
      if (!(await fig.count())) continue;
      const info = await plotInfo(fig);
      ok(info && !info.nan, `${pid}：NaN・Infinity がない`);
      ok(info && !info.overlap, `${pid}（${w}px）：目盛りの文字が重ならない`);
      ok(info && info.inView, `${pid}（${w}px）：グラフが画面の幅に収まる`);
      ok(info && contrast(info.axisColor, info.bg) >= 4.5, `${pid}（${scheme}）：軸の文字のコントラスト ${info && contrast(info.axisColor, info.bg).toFixed(1)}`);
      const spec = figSpec(pid);
      const want = Object.fromEntries(spec.series.map(s => [s.id, (s.mark === 'none' ? 0 : s.points.length + 1) + (s.line !== 'none' ? 1000 : 0)]));
      ok(info && JSON.stringify(info.marks) === JSON.stringify(Object.fromEntries(spec.series.map(s => [s.id, want[s.id] - (s.mark === 'none' ? 0 : 1)]))),
        `${pid}：系列ごとの印の数が points と一致し、線は結ぶ系列だけ ${JSON.stringify(info?.marks)}`);
      if (pid === pilot[0] || w === 375) await fig.screenshot({ path: path.join(shots, `plot-${pid}-${w}-${scheme}.png`) });
    }
    ok(page.errors.length === 0, `エラーなし（${w}px・${scheme}）${page.errors}`);
    await page.context().close();
  }
  // 4. オフライン：Service Worker が入ったあと、ネットなしでグラフが出る
  if (pilot.length) {
    const page = await newPage({ sw: true });
    await page.goto(U + '#today'); await wait(2500);
    await page.reload(); await wait(1500);
    await toSolution(page, pilot[0]);   // グラフの JSON をデータ用の対象に入れる
    await page.context().setOffline(true);
    await page.reload(); await wait(1500);
    await toSolution(page, pilot[0]);
    const info = await plotInfo(page.locator('#solbox figure.pfig.fig-plot-box').first()).catch(() => null);
    ok(info && !info.nan, 'オフラインでもグラフが出る');
    await page.context().setOffline(false);
    await page.context().close();
  }
} finally {
  await browser.close();
  server.close();
}
console.log(fail ? `e2e（グラフ・別解）：${fail} 件失敗（${pass} 件成功）` : `✓ e2e（グラフ・別解）：${pass} 件すべて成功`);
process.exit(fail ? 1 : 0);
