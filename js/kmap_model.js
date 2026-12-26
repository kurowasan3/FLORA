// 知識の地図の計算（表示から切り離した純粋な関数。tests/kmap.test.mjs で確かめる）
//   習得状況：概念に結びついた問題の最新の結果と、用語カードの記憶の状態から求める
//   前提をたどる・発展へ進む：関係（prerequisite）の向きにたどる
export const FILE_VERSION = '0.4.0';

// 判定の目安（docs/knowledge-map.md に書いた規則と同じ）
export const MASTERY = { minEvidence: 3, mastered: 0.7, weak: 0.5 };
export const STATUS_LABEL = { new: '未学習', learning: '学習中', weak: '要復習', mastered: '習得' };
// 色だけに頼らないための記号
export const STATUS_MARK = { new: '○', learning: '△', weak: '!', mastered: '✓' };

// 問題ごとの最新の結果：state.log の最後の記録（g: 1〜4）
export function lastGrades(log) {
  const m = new Map();
  for (const l of log || []) m.set(l.p, l);
  return m;
}

// 1問の最新の結果を 0〜1 に：完答（g≥3）1、一部・ヒント（g=2）0.5、解けず（g=1）0
export const problemValue = (g) => (g >= 3 ? 1 : g === 2 ? 0.5 : 0);

// 概念ごとの習得状況
//   index：data/kmap/index.json の concepts（id・ts（用語カード ID））
//   entries：公開中の問題の一覧（id・c（概念 ID））
//   state：学習記録（log・cstat）
//   retr：用語カードの記憶の状態 → 思い出せる確率（scheduler.js の retrievability）
// 返り値：Map(id → { status, score, nProb, nCard, nProbAll })
export function masteryMap(index, entries, state, retr, now = Date.now()) {
  const probsOf = new Map(index.map(c => [c.id, []]));
  for (const e of entries || []) for (const cid of e.c || []) if (probsOf.has(cid)) probsOf.get(cid).push(e.id);
  const last = lastGrades(state.log);
  const cstat = state.cstat || {};
  const out = new Map();
  for (const c of index) {
    let sum = 0, n = 0, nProb = 0, nCard = 0;
    for (const pid of probsOf.get(c.id)) {
      const l = last.get(pid);
      if (!l) continue;
      sum += problemValue(l.g); n++; nProb++;
    }
    for (const tid of c.ts || []) {
      const st = cstat[tid];
      if (!st || !st.reps) continue;
      sum += Math.max(0, Math.min(1, retr(st, now))); n++; nCard++;
    }
    // 少ない記録で極端にならないよう、0.5 に2つ分寄せる
    const score = n ? (sum + 1) / (n + 2) : null;
    const status = !n ? 'new' : n >= MASTERY.minEvidence && score >= MASTERY.mastered ? 'mastered'
      : n >= 2 && score < MASTERY.weak ? 'weak' : 'learning';
    out.set(c.id, { status, score, nProb, nCard, nProbAll: probsOf.get(c.id).length });
  }
  return out;
}

// 前提を遡る：直接の前提から順に、深さつきで（循環は validate_content.py が防いでいる。念のため訪問済みは飛ばす）
export function prerequisiteChain(id, byId) {
  const out = [], seen = new Set([id]);
  let frontier = [id], depth = 0;
  while (frontier.length) {
    depth++;
    const next = [];
    for (const x of frontier) for (const p of (byId.get(x) || {}).pre || []) {
      if (seen.has(p) || !byId.has(p)) continue;
      seen.add(p); out.push({ id: p, depth, via: x }); next.push(p);
    }
    frontier = next;
  }
  return out;
}

// 未習得の前提（遡ったうち、習得していないもの。近い順）
export function missingPrerequisites(id, byId, mastery) {
  return prerequisiteChain(id, byId).filter(x => (mastery.get(x.id) || {}).status !== 'mastered');
}

// 発展へ進む：この概念を前提としている概念
export function dependents(id, index) {
  return index.filter(c => (c.pre || []).includes(id)).map(c => c.id);
}

// 単元の概念を、単元の中の前提の深さで列に分ける（単元の図の配置に使う）
//   列 0：単元の要（topic）、列 1〜：単元の中で前提が無いものから順に
export function unitLayers(unitConcepts) {
  const ids = new Set(unitConcepts.map(c => c.id));
  const depth = new Map();
  const get = (c, stack = new Set()) => {
    if (depth.has(c.id)) return depth.get(c.id);
    if (stack.has(c.id)) return 1;
    stack.add(c.id);
    const pre = (c.pre || []).filter(p => ids.has(p)).map(p => unitConcepts.find(x => x.id === p)).filter(x => x && x.k !== 'topic');
    const d = c.k === 'topic' ? 0 : 1 + Math.max(0, ...pre.map(p => get(p, stack)));
    depth.set(c.id, d);
    return d;
  };
  unitConcepts.forEach(c => get(c));
  const cols = [];
  for (const c of unitConcepts) {
    const d = depth.get(c.id);
    (cols[d] || (cols[d] = [])).push(c);
  }
  return cols.filter(Boolean);
}

// 関係の見出し。part_of の相手が同じ単元の要（topic）のときは、構造の「一部」ではなく単元のまとまりを表すので、
// 「一部である・構成要素」とは書かない（例：突然変異は「転写・翻訳」の一部ではない）
//   from・to：関係の元と相手（index.json の概念）、rel：index.json の relations、rev：相手の側から読むとき
export function relationLabel(type, from, to, rel, rev = false) {
  if (type === 'part_of' && to && to.k === 'topic' && from && from.u === to.u) return rev ? 'この単元で学ぶ概念' : '単元の要';
  return rel[type][rev ? 1 : 0];
}

// 検索：名前・別名に語を含む概念（名前の一致 > 名前に含む > 別名に含む、同点は重要度の高い順）
export function searchConcepts(index, q, norm = (s) => String(s || '').normalize('NFKC').toLowerCase()) {
  const t = norm(q).trim();
  if (!t) return [];
  const scored = [];
  for (const c of index) {
    const n = norm(c.n);
    const s = n === t ? 3 : n.includes(t) ? 2 : (c.a || []).some(a => norm(a).includes(t)) ? 1 : 0;
    if (s) scored.push({ c, s });
  }
  return scored.sort((a, b) => b.s - a.s || b.c.i - a.c.i).map(x => x.c);
}
