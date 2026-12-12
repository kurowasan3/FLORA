// 誤概念の検出と補強（js/misc_model.js）と、データ（knowledge.json・選択肢）の整合
//   node tests/misc.test.mjs
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { detect, record, resolve, isActive, remedyFor, stage, startPractice } from '../js/misc_model.js';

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

const D = 86400000;
const st = { misc: {} };
const mcs = [{ id: 'MC-A', remedy: ['P1', 'P2', 'P3'] }];
ok(stage(st.misc['MC-A']) === 'none', '記録なし → 未確認');
record(st, { strong: ['MC-A'], weak: ['MC-B'] }, 1000);
record(st, { strong: [], weak: ['MC-A'] }, 2000);
ok(st.misc['MC-A'].n === 2 && st.misc['MC-A'].s === 1 && st.misc['MC-A'].last === 2000, '回数・確かな回数・最後の時刻');
ok(stage(st.misc['MC-A']) === 'suspected' && isActive(st.misc['MC-A']), '検出 → 誤解の可能性あり');
startPractice(st, 'MC-A', 2500);
ok(stage(st.misc['MC-A']) === 'practicing', '補強問題を追加 → 補強学習中');
ok(resolve(st, 'P9', true, mcs, [], 3000).length === 0, '補強問題でも結びついた問題でもなければ証拠にしない');
ok(resolve(st, 'P1', false, mcs, [], 3000).length === 0, '完答でなければ証拠にしない');
ok(resolve(st, 'P1', true, mcs, [], 3000)[0] === 'MC-A' && stage(st.misc['MC-A']) === 'remedied', '補強問題を完答 → 「補強問題を完答」（解消とはしない）');
ok(isActive(st.misc['MC-A']), '完答しただけでは、まだ気をつけたい誤解のまま');
ok(resolve(st, 'P2', true, mcs, [], 3000 + D).length === 0 && stage(st.misc['MC-A']) === 'remedied', '間を空けずに続けて完答しても再確認にしない');
ok(resolve(st, 'P9', true, mcs, ['MC-A'], 3000 + 3 * D)[0] === 'MC-A' && stage(st.misc['MC-A']) === 'rechecked', '3日以上空けて、誤概念に結びついた問題を完答 → 時間を空けた再確認済み');
ok(!isActive(st.misc['MC-A']), '再確認のあとは「いま気をつけたい」から外れる');
resolve(st, 'P3', true, mcs, [], 3000 + 6 * D);
ok(stage(st.misc['MC-A']) === 'rechecked', '再確認2回でも、最初の完答から7日たっていなければ「解消の可能性が高い」にしない');
resolve(st, 'P1', true, mcs, [], 3000 + 9 * D);
ok(stage(st.misc['MC-A']) === 'likely', '時間を空けた再確認を重ね、7日以上 → 解消の可能性が高い');
record(st, { strong: ['MC-A'], weak: [] }, 3000 + 10 * D);
ok(stage(st.misc['MC-A']) === 'suspected' && isActive(st.misc['MC-A']), 'また検出されたら、誤解の可能性ありに戻る');
resolve(st, 'P2', true, mcs, [], 3000 + 10 * D + 1);
ok(stage(st.misc['MC-A']) === 'remedied' && st.misc['MC-A'].chk.length === 0, '再検出のあとの完答は、補強をやり直し');
ok(remedyFor(mcs[0], { exclude: ['P1'], published: (x) => x !== 'P3' }).join() === 'P2', '補強問題：今の演習に入っているもの・非公開を除く');

// 2台の端末の記録を合わせる（store.js の mergeState）
const { mergeState, freshState } = await import('../js/store.js');
const A = { ...freshState(), misc: { X: { n: 1, s: 1, last: 100, fix: 200, chk: [500] } } };
const B2 = { ...freshState(), misc: { X: { n: 2, s: 1, last: 100, fix: 300, chk: [600] } } };
const mx = mergeState(A, B2).misc.X;
ok(JSON.stringify(mergeState(structuredClone(mergeState(A, B2)), B2).misc) === JSON.stringify(mergeState(A, B2).misc), '何度合わせても同じ');
ok(mx.n === 2 && mx.fix === 200 && mx.chk.join() === '500,600', '補強の記録を合わせる（最初の完答・再確認は両方）');
const C2 = { ...freshState(), misc: { X: { n: 3, s: 2, last: 400 } } };
const my = mergeState(A, C2).misc.X;
ok(my.last === 400 && my.fix === undefined && stage(my) === 'suspected', '片方の端末で後から検出されていたら、補強はやり直し');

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
