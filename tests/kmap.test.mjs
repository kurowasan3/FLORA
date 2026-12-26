// 知識の地図の単体テスト：計算（js/kmap_model.js）と、作ったデータ（data/kmap/）の整合
//   node tests/kmap.test.mjs
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import {
  MASTERY, problemValue, masteryMap, prerequisiteChain, missingPrerequisites, dependents, unitLayers, searchConcepts, relationLabel,
} from '../js/kmap_model.js';
import { retrievability } from '../js/scheduler.js';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => JSON.parse(fs.readFileSync(path.join(root, p), 'utf8'));
let fail = 0, pass = 0;
const ok = (cond, msg) => { if (cond) pass++; else { fail++; console.log('FAIL', msg); } };

// ---------- 計算（小さな手作りの例） ----------
const idx = [
  { id: 'hub', n: '単元', a: [], u: 'X-01', k: 'topic', s: 'basic', i: 3, pre: [], ts: [] },
  { id: 'a', n: '基礎A', a: ['えー'], u: 'X-01', k: 'process', s: 'basic', i: 2, pre: ['hub'], ts: ['t1'] },
  { id: 'b', n: '応用B', a: [], u: 'X-01', k: 'process', s: 'bio', i: 3, pre: ['a'], ts: [] },
  { id: 'c', n: '発展C（応用B の先）', a: [], u: 'X-01', k: 'process', s: 'adv', i: 1, pre: ['b', 'a'], ts: [] },
  { id: 'z', n: '別単元Z', a: ['基礎'], u: 'X-02', k: 'topic', s: 'basic', i: 1, pre: [], ts: [] },
];
const byId = new Map(idx.map(c => [c.id, c]));
const entries = [{ id: 'P1', c: ['a'] }, { id: 'P2', c: ['a'] }, { id: 'P3', c: ['a', 'b'] }, { id: 'P4', c: ['b'] }, { id: 'P5', c: ['c'] }];
ok(problemValue(4) === 1 && problemValue(3) === 1 && problemValue(2) === 0.5 && problemValue(1) === 0, '問題の結果の換算');
const now = Date.now();
const state = {
  log: [{ p: 'P1', g: 1 }, { p: 'P1', g: 4 }, { p: 'P2', g: 4 }, { p: 'P3', g: 3 }, { p: 'P4', g: 1 }, { p: 'P3', g: 1 }],
  cstat: { t1: { reps: 2, S: 30, last: now } },
};
const m = masteryMap(idx, entries, state, retrievability, now);
ok(m.get('hub').status === 'new' && m.get('hub').score === null, '記録が無い概念は未学習');
ok(m.get('c').status === 'new' && m.get('c').nProbAll === 1, '問題があっても解いていなければ未学習');
// a：P1=1（最新）・P2=1・P3=0（最新は g1）・カード≈1 → (3+1)/(4+2)=0.67 → 学習中（習得は 0.7 以上）
ok(m.get('a').nProb === 3 && m.get('a').nCard === 1, '最新の結果だけを数える（同じ問題の2回目は上書き）');
ok(Math.abs(m.get('a').score - (1 + 1 + 0 + retrievability(state.cstat.t1, now) + 1) / 6) < 1e-9, '得点＝(和+1)/(数+2)');
ok(m.get('a').status === 'learning', `0.67 は学習中（${m.get('a').score}）`);
// b：P3=0・P4=0 → 1/4=0.25 → 記録2つで要復習
ok(m.get('b').status === 'weak', '記録2つで得点 0.5 未満なら要復習');
// 1問だけ解けなかった → (0+1)/3 = 0.33 でも記録1つなので学習中（1回の失敗で要復習にしない）
const m1 = masteryMap(idx, entries, { log: [{ p: 'P5', g: 1 }], cstat: {} }, retrievability, now);
ok(m1.get('c').status === 'learning', '記録1つでは要復習にしない');
// 3問すべて正解 → (3+1)/5 = 0.8 → 習得
const m2 = masteryMap(idx, entries, { log: [{ p: 'P1', g: 4 }, { p: 'P2', g: 3 }, { p: 'P3', g: 4 }], cstat: {} }, retrievability, now);
ok(m2.get('a').status === 'mastered', '記録3つで得点 0.7 以上なら習得');
const m3 = masteryMap(idx, entries, { log: [{ p: 'P1', g: 4 }, { p: 'P2', g: 4 }], cstat: {} }, retrievability, now);
ok(m3.get('a').status === 'learning', `記録2つでは全問正解でも習得にしない（${MASTERY.minEvidence}つ以上）`);
ok(masteryMap(idx, entries, { log: [], cstat: { t1: { reps: 0 } } }, retrievability, now).get('a').status === 'new', '一度もめくっていないカードは数えない');

const chain = prerequisiteChain('c', byId);
ok(chain.map(x => x.id).join() === 'b,a,hub', `前提を近い順に遡る（${chain.map(x => x.id)}）`);
ok(chain.find(x => x.id === 'a').depth === 1 && chain.find(x => x.id === 'hub').depth === 2, '深さ（直接の前提が 1）');
ok(missingPrerequisites('c', byId, m2).every(x => x.id !== 'a'), '習得した前提は「未習得の前提」に出ない');
ok(dependents('a', idx).sort().join() === 'b,c', '発展へ：この概念を前提とするもの');
const cyc = new Map([['p', { id: 'p', pre: ['q'] }], ['q', { id: 'q', pre: ['p'] }]]);
ok(prerequisiteChain('p', cyc).length === 1, '万一の循環でも止まる');
const layers = unitLayers(idx.filter(c => c.u === 'X-01'));
ok(layers.map(l => l.map(c => c.id).join('')).join('|') === 'hub|a|b|c', `単元の図の段（${layers.map(l => l.map(c => c.id).join(''))}）`);
const s = searchConcepts(idx, '基礎');
ok(s[0].id === 'a' && s[1].id === 'z', '検索：名前に含む > 別名に含む');
ok(searchConcepts(idx, '  ').length === 0, '空の検索は何も返さない');

// ---------- 関係の見出し ----------
{
  const rel = { part_of: ['一部である', '構成要素'], causes: ['引き起こす', '原因'] };
  const topic = { id: 't', u: 'GEN-03', k: 'topic' }, mut = { id: 'm', u: 'GEN-03', k: 'phenomenon' }, st = { id: 's', u: 'CEL-01', k: 'structure' };
  ok(relationLabel('part_of', mut, topic, rel) === '単元の要' && relationLabel('part_of', mut, topic, rel, true) === 'この単元で学ぶ概念', '単元の要への part_of は「一部」と書かない');
  ok(relationLabel('part_of', mut, st, rel) === '一部である' && relationLabel('part_of', mut, st, rel, true) === '構成要素', '構造としての part_of はそのまま');
  ok(relationLabel('part_of', st, topic, rel) === '一部である', '別の単元の要への part_of はそのまま');
  ok(relationLabel('causes', mut, topic, rel, true) === '原因', 'ほかの関係は relations のとおり');
}

// ---------- data/kmap/ の整合 ----------
const I = read('data/kmap/index.json');
const meta = read('data/index.json');
ok(I.dataVersion === meta.dataVersion, 'index.json の dataVersion');
const ids = new Set(I.concepts.map(c => c.id));
ok(ids.size === I.concepts.length, '概念 ID が重複しない');
const units = new Set(meta.fields.map(f => f.key));
ok(I.concepts.every(c => units.has(c.u)), 'すべての概念が実在する単元に属する');
for (const u of units) ok(I.concepts.some(c => c.u === u && c.k === 'topic'), `単元 ${u} に要の概念がある`);
ok(I.concepts.every(c => c.pre.every(p => ids.has(p)) && c.up.every(p => ids.has(p))), '前提・上位の参照先がすべて実在する');
// どの概念も単元の要からたどれる（前提・上位・関係を無向にたどる）
const fieldFiles = [...new Set(meta.fields.map(f => f.fieldKey))].map(f => read(`data/kmap/${f}.json`));
const detail = new Map(fieldFiles.flatMap(f => f.concepts.map(c => [c.id, c])));
ok(detail.size === ids.size && [...ids].every(x => detail.has(x)), '詳細（分野ごとのファイル）に全概念がある');
ok(fieldFiles.every(f => f.dataVersion === meta.dataVersion), '分野ごとのファイルの dataVersion');
const adj = new Map([...ids].map(x => [x, new Set()]));
for (const c of detail.values()) for (const r of c.out) { adj.get(c.id).add(r.to); adj.get(r.to).add(c.id); }
const seen = new Set(), queue = I.concepts.filter(c => c.k === 'topic').map(c => c.id);
queue.forEach(x => seen.add(x));
while (queue.length) for (const y of adj.get(queue.shift())) if (!seen.has(y)) { seen.add(y); queue.push(y); }
ok(seen.size === ids.size, `すべての概念が地図のどこかにつながっている（孤立：${[...ids].filter(x => !seen.has(x)).slice(0, 5)}）`);
// 関係の向きの整合：out と in が対応する
let mismatch = 0;
for (const c of detail.values()) for (const r of c.out) if (!detail.get(r.to).in.some(x => x.from === c.id && x.type === r.type)) mismatch++;
ok(mismatch === 0, `out と in が対応する（不一致 ${mismatch}）`);
ok([...detail.values()].every(c => c.out.every(r => I.relations[r.type])), '関係の種類にすべて名前がある');
// 問題と概念
const entryC = new Map();
const catIdx = read('data/index.json');
for (const e of catIdx.problems) entryC.set(e.id, e.c || []);
ok(entryC.size > 0, `公開中の問題の一覧を読める（${entryC.size}）`);
ok([...entryC.values()].every(c => c.length >= 1), 'すべての公開問題が概念に結びついている');
ok([...entryC.values()].every(c => c.every(x => ids.has(x))), '問題の概念がすべて知識の地図にある');
let linkErr = 0;
for (const c of detail.values()) for (const p of c.problems) if (!(entryC.get(p) || []).includes(c.id)) linkErr++;
ok(linkErr === 0, `概念 → 問題 の対応が問題側と一致する（不一致 ${linkErr}）`);
ok([...detail.values()].every(c => c.problems.length === I.concepts.find(x => x.id === c.id).np), '問題数（一覧）と詳細が一致');
// 用語カード・学ぶ
const L = read('data/learn.json');
const tids = new Set(L.terms.map(t => t.id));
ok([...detail.values()].every(c => c.terms.every(t => tids.has(t))), '概念の用語カードがすべて実在する');
ok(L.terms.every(t => (t.c || []).every(x => ids.has(x) && L.conceptNames[x])), '用語カード → 概念 の参照と表示名');
const learnOk = (ref) => {
  const [pg, key] = ref.split('/');
  if (pg === 'labels') return L.diagrams.some(d => d.id === key);
  if (pg === 'anim') return L.anims.some(a => a.id === key);
  if (pg === 'causal') return L.causal.some(n => n.id === key);
  if (pg === 'tree') return L.tree.trees.some(t => t.id === key) || ['eras', 'popgen', 'ranks'].includes(key);
  return false;
};
const badLearn = [...detail.values()].flatMap(c => c.learn.filter(x => !learnOk(x)).map(x => `${c.id}:${x}`));
ok(badLearn.length === 0, `学ぶへのリンクがすべて開ける（${badLearn.slice(0, 5)}）`);
const K = read('data/knowledge.json');
ok([...detail.values()].every(c => c.laws.every(x => K.laws.some(l => l.id === x)) && c.misconceptions.every(x => K.misconceptions.some(m => m.id === x))), '法則・誤概念の参照が実在する');
ok([...detail.values()].every(c => c.def && c.def.length >= 10), 'すべての概念に定義がある');

console.log(`kmap: ${pass} 件成功、${fail} 件失敗`);
process.exitCode = fail ? 1 : 0;
