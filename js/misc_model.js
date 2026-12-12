// 誤概念の検出と補強（表示から切り離した純粋な関数。tests/misc.test.mjs で確かめる）
//   検出のしかた（docs/misconceptions.md）
//     確か …… 選択式で、誤概念から作った誤答（choices.json の mc）を選んだ
//     疑い …… 誤概念に結びついた問題（problem.json の misconceptions）を完答できなかった（原因は誤概念とは限らない）
//   記録：state.misc[誤概念ID] = { n: 検出の回数, s: うち確かな検出, last: 最後に検出した時刻, fix: 補強問題を完答した時刻 }
//   「いま気をつけたい誤解」：最後の検出のあとに、その誤概念の補強問題を完答していないもの
export const FILE_VERSION = '0.4.0';

// fields：[{ mode, opts, pick }]（選択式の欄）、cm：{ 欄: { 値: 誤概念ID } }、m：問題の誤概念 ID、full：完答したか
export function detect({ fields = [], cm = null, m = [], full = false }) {
  const strong = new Set();
  if (cm) fields.forEach((x, k) => {
    if (x && x.mode === 'choice' && x.pick !== null && x.pick !== undefined && x.pick !== 0) {
      const id = (cm[k] || {})[x.opts[x.pick]];
      if (id) strong.add(id);
    }
  });
  const weak = full ? [] : (m || []).filter(id => !strong.has(id));
  return { strong: [...strong], weak };
}

export function record(state, { strong = [], weak = [] }, now = Date.now()) {
  state.misc = state.misc || {};
  for (const id of [...strong, ...weak]) {
    const r = state.misc[id] || { n: 0, s: 0 };
    state.misc[id] = { ...r, n: (r.n || 0) + 1, s: (r.s || 0) + (strong.includes(id) ? 1 : 0), last: now };
  }
}

// 補強問題を完答したら「直した」時刻を残す（misconceptions：data/knowledge.json の一覧）
export function resolve(state, pid, full, misconceptions, now = Date.now()) {
  if (!full) return [];
  const done = [];
  for (const mc of misconceptions || []) {
    const r = (state.misc || {})[mc.id];
    if (r && (mc.remedy || []).includes(pid) && (r.last || 0) <= now) { state.misc[mc.id] = { ...r, fix: now }; done.push(mc.id); }
  }
  return done;
}

export const isActive = (r) => !!(r && r.n && (r.last || 0) > (r.fix || 0));

// 補強問題のうち、まだ出していないもの（exclude：今の演習に入っている問題）
export function remedyFor(mc, { exclude = [], published = () => true, max = 2 } = {}) {
  return (mc.remedy || []).filter(pid => !exclude.includes(pid) && published(pid)).slice(0, max);
}
