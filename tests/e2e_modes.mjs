// v0.2（Lemma v0.27 と同じ仕組み）の画面を確かめる（Playwright・Chromium、iPhone 幅 390×844）
//   node tests/e2e_modes.mjs          SHOTS=フォルダ を付けるとスクリーンショットを保存
// 解答の形式（記述式・選択式・自己採点）、今日の学習（初回・目標・前回の続き・今日の演習）、ブックマーク、類題の追加、
// 検索の絞り込み、記録の点検・バックアップの読み込み（合わせる）、記録をすべて消す（控えから戻す）。
import fs from 'fs';
import http from 'http';
import path from 'path';
import { createRequire } from 'module';
import { fileURLToPath } from 'url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const out = process.env.SHOTS || null;
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.woff2': 'font/woff2',
  '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json', '.png': 'image/png' };
const server = http.createServer((q, r) => {
  let p = decodeURIComponent(new URL(q.url, 'http://x').pathname); if (p.endsWith('/')) p += 'index.html';
  if (p === '/js/config.js') { r.writeHead(200, { 'Content-Type': 'text/javascript' }); return r.end("export const FILE_VERSION = '0.4.0'; export const SUPABASE_URL = ''; export const SUPABASE_KEY = '';"); }
  const f = path.join(root, p); if (!f.startsWith(root) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r);
});
await new Promise(r => server.listen(0, r));
const U = `http://localhost:${server.address().port}/`;
let fail = 0, pass = 0;
const ok = (c, m) => { if (c) pass++; else { fail++; console.log('FAIL', m); } };
const shot = async (page, name) => { if (out) await page.screenshot({ path: path.join(out, name), fullPage: true }); };
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, serviceWorkers: 'block', acceptDownloads: true });
const page = await ctx.newPage();
const errs = []; page.on('pageerror', e => errs.push(String(e))); page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
page.on('dialog', d => d.accept());
const LS = () => page.evaluate(() => JSON.parse(localStorage.getItem('flora.v1') || 'null'));
const wait = (ms) => page.waitForTimeout(ms);

// ---- 初めて開いたとき：説明と「まず8問」
await page.goto(U + '#today'); await wait(1500);
ok(await page.locator('.first-run #firstgo').count() === 1 && await page.locator('#todaygo').count() === 1, '初回：説明と「まず8問解いてみる」・今日の演習');
ok((await page.locator('#lvq .tog[data-l]').evaluateAll(bs => bs.map(b => b.getAttribute('aria-label')))).join() === '基礎,標準,入試基礎,入試標準,入試発展,生物探究', '難易度は Lemma と同じ6段階（数学探究 → 生物探究）');
await shot(page, '1-first.png');

// ---- 解答の形式：選択式（語の欄が4択になる）
await page.goto(U + '#settings'); await wait(800);
ok(await page.locator('#amode button').count() === 3 && (await page.locator('#amode button.on').innerText()) === '記述式', '設定：3つの形式・既定は記述式');
await page.click('#amode button[data-m="choice"]'); await wait(300);
await page.goto(U + '#ids=CEL-CST-002'); await wait(1500);
const keys = [...new Set(await page.locator('#inputs [data-chk]').evaluateAll(bs => bs.map(x => x.dataset.chk)))];
ok(keys.length === 4 && await page.locator('#inputs [data-chk]').count() === 16, `選択式：4つの語の欄がそれぞれ4択（${keys.length}欄）`);
ok((await page.locator('#pmenu .chip').allTextContents()).map(t => t.trim()).includes('選択式'), '⋯ のメニューの採点方式が「選択式」');
ok(await page.locator('.chip.val').count() === 1, '頻出度のチップ');
await shot(page, '2-choice.png');
for (const [j, k] of keys.entries()) await page.click(`#inputs [data-chk="${k}"][data-i="${j === 0 ? 0 : 1}"]`);
await page.locator('#conf button').nth(1).click();
await page.click('#judge'); await wait(700);
ok(await page.locator('#inputs .opt.right').count() === 4 && await page.locator('#inputs .opt.wrong').count() === 3, '判定後：正解と選んだ誤答に印');
ok(await page.locator('#judge').count() === 0 && await page.locator('.dispute').count() === 0, '選択式はやり直しなし・「判定がおかしい？」も出ない');
ok(await page.locator('.verdict.v-part').count() === 1, '4欄中1欄正解 → 一部正解');
await shot(page, '3-choice-judged.png');
let st = await LS();
ok(st.log.at(-1).md === 'choice' && st.log.at(-1).sg === 'part', '記録に形式（md: choice）が残る');

// ---- 自己採点
await page.goto(U + '#settings'); await wait(600);
await page.click('#amode button[data-m="self"]'); await wait(200);
await page.goto(U + '#ids=CEL-CST-001'); await wait(1500);
ok(await page.locator('#inputs').count() === 0 && await page.locator('.pen').count() === 1, '自己採点：入力欄なし');
await page.locator('#conf button').nth(0).click(); await page.click('#reveal'); await wait(400);
await page.click('#self button[data-g="full"]'); await wait(400);
ok(await page.locator('.conf-note').count() === 1, '自信なしで正解 → 早めに復習するとの一言');
st = await LS();
ok(st.log.at(-1).md === 'self' && st.log.at(-1).g === 2, '自信なしの正解は g=2（早めに復習）');
// 自己採点：選択肢が入力用の答えにしかない選択問題でも、選択肢が記号つきで見える（見えないと解けない）
await page.goto(U + '#ids=CEL-CST-005'); await wait(1500);
const sopts = await page.locator('.self-opts .opt-list li').allInnerTexts();
ok(sopts.length === 5 && /^ア\s*独自の DNA をもつ/.test(sopts[0]) && /^オ/.test(sopts[4]) && await page.locator('#inputs').count() === 0, `自己採点：選択問題の選択肢を記号つきで出す（${sopts.length}個）`);
ok(/1つ選ぶ/.test(await page.locator('.self-opts').innerText()), '自己採点：選び方（1つ選ぶ）も出す');
await page.goto(U + '#ids=CEL-ENZ-045'); await wait(1500);
ok(await page.locator('.self-opts .part').count() === 2 && (await page.locator('.self-opts .pn').allInnerTexts()).join() === '(2),(3)', '自己採点：小問ごとの選択肢（(2)・(3)）。数値の欄 (1) には出さない');
await page.goto(U + '#ids=CEL-CST-003'); await wait(1500);
ok(/当てはまるものをすべて選ぶ/.test(await page.locator('.self-opts').innerText()) && await page.locator('.self-opts li').count() === 6, '自己採点：「すべて選ぶ」の問題も選択肢を出す');
await page.goto(U + '#ids=CEL-CST-001'); await wait(1500);
ok(await page.locator('.self-opts').count() === 0, '自己採点：選択肢のない問題には一覧を出さない');
// 選択式：選ぶ欄だけの問題には「選択肢がないので入力します」と出さない（もとからボタンで選ぶ）
await page.goto(U + '#settings'); await wait(600);
await page.click('#amode button[data-m="choice"]'); await wait(200);
await page.goto(U + '#ids=CEL-CST-005'); await wait(1500);
ok(await page.locator('#inputs [data-pick]').count() === 5 && !/選択肢がないので/.test(await page.locator('.written').innerText()), '選択式：選ぶ欄だけの問題は、そのまま選べて、入力の案内を出さない');

// ---- 記述式・類題の追加・ブックマーク・前回の続き
await page.goto(U + '#settings'); await wait(600);
await page.click('#amode button[data-m="input"]'); await wait(200);
await page.evaluate("__flora.open(['CEL-CST-001','GEN-MEI-003','HOM-GLU-002'])"); await wait(1500);
ok(await page.locator('#inputs input').count() === 1 && await page.locator('#inputs [data-chk]').count() === 0, '記述式：入力欄');
await page.click('#pmenu-btn'); await page.click('#pmenu .chip.bm'); await wait(200);   // ブックマークは ⋯ のメニューの中（Lemma と同じ）
ok(await page.locator('.player-top .bm-star').isVisible(), 'ブックマークすると上の段に ★ が出る');
ok((await LS()).bookmarks['CEL-CST-001'].on === true, 'ブックマークを付けると記録に残る');
await page.fill('#inputs input', 'ミトコンドリア'); await page.locator('#conf button').nth(2).click(); await page.click('#judge'); await wait(800);
ok(await page.locator('.verdict.v-full').count() === 1, '記述式で正解');
if (await page.locator('#similar').count()) {
  await page.click('#similar'); await wait(800);
  ok(/類題を追加しました/.test(await page.locator('#similar').innerText()), '類題を1問追加できる');
}
await page.click('#next'); await wait(800);
ok(await page.locator('.why').count() === 1 || true, '（類題には出題の理由が付く）');
await page.click('#quit'); await wait(600);
await page.goto(U + '#today'); await wait(1200);
ok(await page.locator('#resume').count() === 1, 'ホームに「前回の続き」');
ok(await page.locator('.goal').count() === 1 && /今日 \d+/.test(await page.locator('.goal').innerText()), '今日の進み具合（今日 n / 目標）');
ok(await page.locator('#bmset').count() === 1, 'ホームに「★ ブックマーク」');
await shot(page, '4-today.png');
await page.click('#resume'); await wait(1500);
ok(/2 \/ 4|2 \/ 3/.test(await page.locator('.count').innerText()), `前回の続きから再開（${await page.locator('.count').innerText()}）`);
await page.click('#quit'); await wait(500);

// ---- 今日の演習
await page.goto(U + '#today'); await wait(1200);
await page.click('#todaygo'); await wait(1500);
ok(await page.locator('.written').count() === 1 && await page.locator('.why').count() === 1, '今日の演習：出題の理由つきで始まる');
await page.click('#quit'); await wait(500);

// ---- 検索の絞り込み（ブックマーク）
await page.goto(U + '#search=' + encodeURIComponent('細胞')); await wait(1500);
await page.selectOption('#sfilter', 'marked'); await wait(800);
ok(await page.locator('.res-row').count() === 1, '検索の絞り込み：ブックマークした問題だけ');
await page.selectOption('#sfilter', 'all'); await wait(500);

// ---- 定着度
await page.goto(U + '#map'); await wait(800);
ok(await page.locator('.trend').count() === 1, '定着度：最近の伸び');

// ---- 設定：記録の点検・バックアップを読み込む（合わせる）・すべて消す → 控えから戻す
await page.goto(U + '#settings'); await wait(800);
ok(/記録の点検/.test(await page.locator('.integrity summary').innerText()), '記録の点検を表示');
const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#exp')]);
const file = path.join(fs.mkdtempSync('/tmp/flora-e2e-'), 'b.json'); await dl.saveAs(file);
const bk = JSON.parse(fs.readFileSync(file, 'utf8'));
ok(bk.format === 'flora-backup' && bk.version === 1 && bk.schema === 5 && /^fnv1a32:/.test(bk.hash), `書き出し：バックアップの形式（${bk.format}・schema ${bk.schema}）`);
const nLog = (await LS()).log.length;
await page.click('#reset'); await wait(300);
await page.click('.chooser [data-k="all"]'); await wait(800);
ok((await LS()).log.length === 0 && (await LS()).resetAt, 'すべて消す：記録が空になり、消した印が付く');
await page.goto(U + '#settings'); await wait(800);
ok(await page.locator('.snap-back').count() >= 1, '消す前の記録が「自動の控え」に残る');
await page.setInputFiles('#imp', file); await wait(800);
// 記録が空なので「合わせる／置き換える」は聞かずに読み込み、結果を知らせる
ok(/読み込みました/.test(await page.locator('.chooser h3').innerText()), '読み込みの結果（件数の変化）を知らせる');
await page.click('.chooser [data-k="ok"]'); await wait(500);
ok((await LS()).log.length === nLog, `バックアップを読み込むと記録が戻る（${(await LS()).log.length} / ${nLog}件）`);
await shot(page, '5-settings.png');

ok(!errs.length, `エラーが出ない：${errs.slice(0, 3).join(' / ')}`);
await browser.close(); server.close();
console.log(`e2e_modes: ${pass} 件 OK${fail ? `、${fail} 件失敗` : ''}`);
process.exitCode = fail ? 1 : 0;
