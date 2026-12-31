// Phase 2 のブラウザでの通し操作：出典の確認中の印・誤概念の検出と補強問題・知識の地図の結びつきの確かさ・確認の画面
//   node tests/e2e_phase2.mjs
import fs from 'fs';
import http from 'http';
import os from 'os';
import path from 'path';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';
import { spawnSync } from 'child_process';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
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
const wait = (ms) => new Promise(r => setTimeout(r, ms));
const browser = await chromium.launch();
const IDX = JSON.parse(fs.readFileSync(path.join(root, 'data/index.json'), 'utf8'));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'flora-p2-'));

async function newPage(opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block', acceptDownloads: true, ...opts });
  const page = await ctx.newPage();
  page.errors = [];
  page.on('pageerror', e => page.errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') page.errors.push(m.text()); });
  page.on('dialog', d => d.accept());
  return page;
}
const LS = (page) => page.evaluate(() => JSON.parse(localStorage.getItem('flora.v1')));

try {
  // 1. 出典の確認中の印
  {
    const page = await newPage();
    const prov = IDX.problems.find(e => e.rv === 'p');
    const own = IDX.problems.find(e => !e.rv);
    await page.goto(U + '#ids=' + prov.id); await wait(1500);
    ok((await page.locator('.chip.rv').count()) === 1, '確認中の問題に「出典の確認中」の印');
    ok(((await page.locator('.chip.rv').getAttribute('title')) || '').includes('まだ人が確かめていません'), '印の説明');
    await page.goto(U + '#ids=' + own.id); await wait(1500);
    ok((await page.locator('.chip.rv').count()) === 0, '自作の問題には印が出ない');
    await page.goto(U + 'terms.html'); await wait(300);
    ok((await page.locator('body').innerText()).includes('出典の確認中'), '利用規約に説明がある');
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    await page.context().close();
  }

  // 1'. 権利の確認ができるまで外した問題（content/rights/withheld.json）：学習記録を残したまま、出題・検索・復習・定着度・同期が壊れない
  {
    const W = JSON.parse(fs.readFileSync(path.join(root, 'content/rights/withheld.json'), 'utf8')).ids;
    // 台帳が空のときは、公開データに入っていない問題（非公開の問題、それもなければ公開データにない ID）で同じことを確かめる
    const pub = new Set(IDX.problems.map(e => e.id));
    const pdir = path.join(root, 'content/problems');
    const hidden = fs.readdirSync(pdir).flatMap(f => fs.readdirSync(path.join(pdir, f))).filter(id => !pub.has(id)).sort();
    const wid = W[0] ?? hidden[0] ?? 'GEN-ZZZ-999';   // 非公開の問題もないときは、公開データにない ID の記録で確かめる（取り下げた問題の記録と同じ扱い）
    const pid = IDX.problems.find(e => e.rv === 'p').id;
    ok(!W.some(id => pub.has(id)) && wid && !pub.has(wid), `台帳で外した ${W.length}問は公開データに無い（調べた非公開の問題 ${wid}）`);
    const now = Date.now();
    const seed = { schema: 5, log: [{ p: wid, t: now - 5 * 86400000, g: 1 }, { p: pid, t: now - 5 * 86400000, g: 1 }],
      problems: { [wid]: { last: now - 5 * 86400000, n: 1 }, [pid]: { last: now - 5 * 86400000, n: 1 } },
      pstat: { [wid]: { S: 1, D: 5, due: now - 86400000, last: now - 5 * 86400000, reps: 1, lapses: 1 }, [pid]: { S: 1, D: 5, due: now - 86400000, last: now - 5 * 86400000, reps: 1, lapses: 1 } },
      bookmarks: { [wid]: { on: true, t: now }, [pid]: { on: true, t: now } }, explains: { [wid]: [{ t: now, text: 'メモ' }] }, cstat: {}, misc: {} };
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, serviceWorkers: 'block', acceptDownloads: true });
    await ctx.addInitScript((s) => { if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('flora.v1', s); } }, JSON.stringify(seed));
    const page = await ctx.newPage();
    page.errors = [];
    page.on('pageerror', e => page.errors.push(String(e)));
    page.on('console', m => { if (m.type() === 'error') page.errors.push(m.text()); });
    for (const h of ['#today', '#map', '#search=' + encodeURIComponent('酵素'), '#learn', '#kmap', '#settings', '#ids=' + wid]) { await page.goto(U + h); await wait(1000); }
    ok(!(await page.locator('#view').innerText()).includes(wid), '外した問題は出題・検索・一覧に出ない');
    await page.goto(U + '#today'); await wait(1000);
    const btn = page.locator('#bmset');
    if (await btn.count()) { await btn.click(); await wait(1200); ok(await page.locator('[data-pid], #inputs, .qhtml').count() > 0, 'ブックマークから出題（外した問題は除いて）'); }
    await page.goto(U + '#ids=' + pid); await wait(1500);
    await page.locator('#conf button').nth(0).click().catch(() => {});
    if (await page.locator('#inputs input').count()) { await page.locator('#inputs input').first().fill('x'); await page.click('#judge'); await wait(500); }
    if (await page.locator('#giveup').count()) { await page.click('#giveup'); await wait(500); }
    if (await page.locator('#self button[data-g="none"]').count()) { await page.click('#self button[data-g="none"]'); await wait(500); }
    const st = await LS(page);
    ok(st.log.some(l => l.p === wid) && st.pstat[wid] && st.problems[wid] && st.bookmarks[wid].on && st.explains[wid], '外した問題の学習記録（解答・復習・ブックマーク・メモ）は保存しても残る');
    const S = await import('../js/store.js');
    const merged = S.mergeState(structuredClone(st), structuredClone(seed));
    ok(merged.log.filter(l => l.p === wid).length === 1 && merged.pstat[wid] && merged.bookmarks[wid].on, '同期で合わせても外した問題の記録は消えない・増えない');
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    await ctx.close();
  }

  // 2. 誤概念：選択式で誤概念から作った誤答を選ぶ → 記録・補強問題を次に追加 → 補強問題を完答すると解消
  {
    const page = await newPage();
    await page.goto(U + '#settings'); await wait(800);
    await page.click('#amode button[data-m="choice"]'); await wait(300);
    await page.goto(U + '#ids=GEN-MIT-034'); await wait(1500);
    const i28 = await page.locator('#inputs [data-chk="0"]').evaluateAll(bs => bs.find(b => b.innerText.includes('28'))?.dataset.i);
    await page.click(`#inputs [data-chk="0"][data-i="${i28}"]`);
    for (const k of [1, 2]) await page.click(`#inputs [data-pick="${k}"][data-i="1"]`);
    await page.locator('#conf button').nth(1).click();
    await page.click('#judge'); await wait(900);
    ok((await page.locator('.misc-alert').innerText()).includes('選んだ答えは、次の誤解から生まれやすい答えです'), '誤概念の誤答 → 確かな検出として知らせる');
    const st = await LS(page);
    ok(st.misc['MC-DNA-DOUBLE'] && st.misc['MC-DNA-DOUBLE'].s === 1 && st.log.at(-1).mc[0] === 'MC-DNA-DOUBLE', '記録に残る（state.misc・log.mc）');
    await page.click('[data-remedy="MC-DNA-DOUBLE"]'); await wait(1200);
    ok((await page.locator('[data-remedy="MC-DNA-DOUBLE"]').innerText()).includes('追加しました'), '補強問題を次に追加');
    await page.click('#next'); await wait(1200);
    ok(((await page.locator('.why').innerText().catch(() => '')) || '').includes('誤解の確認'), '次の問題に「誤解の確認」の理由');
    await page.screenshot({ path: path.join(tmp, 'misc.png') });
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    // 知識の地図の概念ページに、検出の記録
    await page.goto(U + '#concept=cell-cycle'); await wait(1500);
    ok((await page.locator('.km').innerText()).includes('いま気をつけたい誤解'), '知識の地図：いま気をつけたい誤解');
    ok((await page.locator('.km').innerText()).includes('自動で推定した候補'), '知識の地図：問題との結びつきが自動推定の候補であることを示す');
    ok((await page.locator('.km').innerText()).includes('目安'), '知識の地図：習得は目安として示す');
    await page.context().close();
  }

  // 2'. 補強問題がすべて今の演習に入っているとき：検出は知らせるが、足せる問題がないので「次に追加」は出さない
  {
    const mc = JSON.parse(fs.readFileSync(path.join(root, 'data/knowledge.json'), 'utf8')).misconceptions.find(m => m.id === 'MC-HUMAN-CHIMP');
    const page = await newPage();
    await page.goto(U + '#ids=' + ['EVO-PHY-047', ...mc.remedy.filter(x => x !== 'EVO-PHY-047')].join()); await wait(1500);
    for (const [k, i] of [0, 0, 2].entries()) await page.click(`#inputs [data-pick="${k}"][data-i="${i}"]`);
    await page.locator('#conf button').nth(1).click();
    await page.click('#judge'); await wait(500);
    await page.click('#giveup'); await wait(700);
    ok((await page.locator('.misc-alert').innerText()).includes('次の誤解が原因かもしれません'), '足せる補強問題がなくても、疑いとして知らせる');
    ok(await page.locator('[data-remedy]').count() === 0, '足せる問題がなければボタンを出さない');
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    await page.context().close();
  }

  // 3. 確認の画面：束を読み、判断を書き出し、反映できる形になっている
  {
    const r = spawnSync('python3', ['tools/review_bundle.py', '--unit', 'CEL-04', '--limit', '3', '--out', 'reports/review/e2e.json'], { cwd: root, encoding: 'utf8' });
    ok(r.status === 0, `束を作れる ${r.stderr}`);
    const page = await newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto(U + 'tools/review/?b=reports/review/e2e.json'); await wait(1500);
    ok(await page.locator('#list button').count() === 3, '束の問題が並ぶ');
    ok(await page.locator('.katex').count() > 0 || !(await page.locator('.tex').innerText()).includes('$'), '数式を描画する');
    await page.fill('#who', 'e2e'); await page.locator('#who').dispatchEvent('change');
    ok(await page.locator('[data-rc="originality"]').isDisabled(), '部分ごとに比べるまで「独自性を確認した」は付けられない');
    for (const c of ['statement', 'numbers', 'figures', 'choices', 'setup']) { await page.check(`[data-cmp="${c}"]`); await wait(80); }
    for (const k of ['source', 'originality']) { await page.check(`[data-rc="${k}"]`); await wait(100); }
    await page.check('#unsure'); await wait(50);
    ok((await page.locator('.verdict-line').innerText()).includes('公開の状態は変わりません'), '公開の承認が無ければ確認済みにならないと示す');
    await page.check('[data-rc="approved"]'); await wait(100);
    ok((await page.locator('.verdict-line').innerText()).includes('確認済みとして記録'), '4項目のうち必要なものがそろうと確認済み');
    await page.check('input[name="content"][value="ok"]');
    const c0 = await page.locator('input[name^="c:"]').first().getAttribute('name');
    await page.check(`input[name="${c0}"][value="confirmed"]`);
    const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#export')]);
    const out = path.join(tmp, 'dec.json');
    await dl.saveAs(out);
    const dec = JSON.parse(fs.readFileSync(out, 'utf8'));
    const first = Object.values(dec.decisions)[0];
    ok(dec.schema === 'flora.review-decisions/1' && dec.by === 'e2e' && first.rights.source && first.rights.originality && first.rights.approved && !first.rights.license && first.rights.compared.numbers && first.unsure === true && first.ms > 0 && first.content.status === 'ok' && first.concepts[c0.slice(2)] === 'confirmed', '確認の結果を書き出せる');
    const dry = spawnSync('python3', ['tools/apply_review.py', out, '--dry-run'], { cwd: root, encoding: 'utf8' });
    ok(dry.status === 0 && dry.stdout.includes('反映します（試し）'), `反映ツールが読める ${dry.stderr}`);
    const st2 = spawnSync('python3', ['tools/review_stats.py', out], { cwd: root, encoding: 'utf8' });
    ok(st2.status === 0 && st2.stdout.includes('確認した問題 1問') && st2.stdout.includes('判断に迷った 100.0%') && st2.stdout.includes('確認済み（公開の条件を満たした）100.0%'), `確認の手間と結果を集計できる ${st2.stdout}${st2.stderr}`);
    ok(page.errors.length === 0, `エラーなし ${page.errors}`);
    await page.context().close();
    fs.rmSync(path.join(root, 'reports/review/e2e.json'), { force: true });
  }
} finally {
  await browser.close();
  server.close();
  fs.rmSync(tmp, { recursive: true, force: true });
}
console.log(`e2e_phase2: ${pass} 件成功、${fail} 件失敗`);
process.exitCode = fail ? 1 : 0;
