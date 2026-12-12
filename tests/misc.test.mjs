// 誤概念の検出と補強（js/misc_model.js）と、データ（knowledge.json・選択肢）の整合
//   node tests/misc.test.mjs
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { detect, record, resolve, isActive, remedyFor } from '../js/misc_model.js';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => JSON.parse(fs.readFileSync(path.join(root, p), 'utf8'));
let fail = 0, pass = 0;
const ok = (cond, msg) => { if (cond) pass++; else { fail++; console.log('FAIL', msg); } };

const cm = { 0: { '16': 'MC-A' } };
const f = (pick) => [{ mode: 'choice', opts: ['20', '16', '40', '10'], pick }];
ok(JSON.stringify(detect({ fields: f(1), cm, m: ['MC-A', 'MC-B'], full: false })) === JSON.stringify({ strong: ['MC-A'], weak: ['MC-B'] }), '誤概念の誤答を選ぶと確か、ほかは疑い');
ok(detect({ fields: f(2), cm, m: ['MC-A'], full: false }).strong.length === 0, 'ほかの誤答は確かな検出にしない');
ok(detect({ fields: f(0), cm, m: ['MC-A'], full: true }).weak.length === 0 && detect({ fields: f(0), cm, m: ['MC-A'], full: true }).strong.length === 0, '完答なら何も検出しない');
ok(detect({ fields: [{ mode: 'plain' }], cm, m: [], full: false }).strong.length === 0, '入力式では誤答からの検出をしない');

const st = { misc: {} };
record(st, { strong: ['MC-A'], weak: ['MC-B'] }, 1000);
record(st, { strong: [], weak: ['MC-A'] }, 2000);
ok(st.misc['MC-A'].n === 2 && st.misc['MC-A'].s === 1 && st.misc['MC-A'].last === 2000, '回数・確かな回数・最後の時刻');
ok(isActive(st.misc['MC-A']), '検出のあとは「いま気をつけたい誤解」');
const mcs = [{ id: 'MC-A', remedy: ['P1', 'P2', 'P3'] }];
ok(resolve(st, 'P9', true, mcs, 3000).length === 0, '補強問題でない問題では直したことにしない');
ok(resolve(st, 'P1', false, mcs, 3000).length === 0, '完答でなければ直したことにしない');
ok(resolve(st, 'P1', true, mcs, 3000)[0] === 'MC-A' && !isActive(st.misc['MC-A']), '補強問題を完答したら解消');
record(st, { strong: ['MC-A'], weak: [] }, 4000);
ok(isActive(st.misc['MC-A']), 'また検出されたら、再び気をつけたい誤解に');
ok(remedyFor(mcs[0], { exclude: ['P1'], published: (x) => x !== 'P3' }).join() === 'P2', '補強問題：今の演習に入っているもの・非公開を除く');

// データ
const K = read('data/knowledge.json');
const idx = read('data/index.json');
const pub = new Set(idx.problems.map(e => e.id));
ok(K.misconceptions.every(m => m.remedy.length >= 1), 'すべての誤概念に公開中の補強問題がある');
ok(K.misconceptions.every(m => m.remedy.every(x => pub.has(x))), '補強問題はすべて公開中');
ok(K.misconceptions.every(m => (m.rs || []).every(x => m.remedy.includes(x))), '確認済みの補強問題は補強問題の中にある');
const misIds = new Set(K.misconceptions.map(m => m.id));
const ch = read('content/choices.json');
let nmc = 0;
for (const [pid, v] of Object.entries(ch)) for (const [k, mp] of Object.entries(v.mc || {})) for (const [val, mid] of Object.entries(mp)) {
  nmc++;
  ok(misIds.has(mid), `${pid}：誤概念 ${mid} がある`);
  ok(v.f[k] && v.f[k].includes(val) && v.f[k][0] !== val, `${pid}：誤概念の誤答 ${val} が選択肢にあり、正解ではない`);
}
ok(nmc >= 1, `誤概念から作った誤答がある（${nmc}）`);

console.log(`misc: ${pass} 件成功、${fail} 件失敗`);
process.exitCode = fail ? 1 : 0;
