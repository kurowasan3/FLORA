// 誤概念の検出と補強（表示から切り離した純粋な関数。tests/misc.test.mjs で確かめる）
//   検出のしかた（docs/misconceptions.md）
//     確か …… 選択式で、誤概念から作った誤答（choices.json の mc）を選んだ
//     疑い …… 誤概念に結びついた問題（problem.json の misconceptions）を完答できなかった（原因は誤概念とは限らない）
//   記録：state.misc[誤概念ID] = { n: 検出の回数, s: うち確かな検出, last: 最後に検出した時刻,
//                                 tr: 補強問題に取り組み始めた時刻, fix: 検出のあと初めて補強問題を完答した時刻,
//                                 chk: [時間を空けて再び完答した時刻…] }
//   段階（stage）：補強問題を1回完答しただけでは「解消」としない。偶然の正解や、直前の解説を覚えていただけのことがあるため。
//     未確認 → 誤解の可能性あり → 補強学習中 → 補強問題を完答 → 時間を空けた再確認済み → 解消の可能性が高い
//     再び検出されたら「誤解の可能性あり」に戻る。どの段階も推定で、誤解が無くなったことを保証するものではない。
//   間隔（RECHECK）は仮の値（学習効果の実験から決めたものではない。docs/misconceptions.md）
export const FILE_VERSION = '0.4.0';

const DAY = 86400000;
export const RECHECK = { gap: 3 * DAY, likelyChecks: 2, likelySpan: 7 * DAY };
export const STAGE_LABEL = {
  none: '未確認', suspected: '誤解の可能性あり', practicing: '補強学習中', remedied: '補強問題を完答',
  rechecked: '時間を空けた再確認済み', likely: '解消の可能性が高い',
};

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

// 補強問題に取り組み始めた（「確かめる問題を次に追加」を押した）
export function startPractice(state, id, now = Date.now()) {
  const r = (state.misc || {})[id];
  if (r && r.n) state.misc[id] = { ...r, tr: now };
}

// 完答を、その誤概念が解けている証拠として残す（検出のあとだけ）
//   証拠になる問題：その誤概念の補強問題、または誤概念に結びついた問題（m）
//   1回目 → fix、その後 RECHECK.gap 以上空けて完答するごとに chk に足す（間を空けずに何問解いても1回）
export function resolve(state, pid, full, misconceptions, m = [], now = Date.now()) {
  if (!full) return [];
  const done = [];
  for (const mc of misconceptions || []) {
    const r = (state.misc || {})[mc.id];
    if (!r || !r.n) continue;
    if (!(mc.remedy || []).includes(pid) && !(m || []).includes(mc.id)) continue;
    if (!(r.fix > r.last)) {
      state.misc[mc.id] = { ...r, fix: now, chk: [] };
    } else {
      const prev = Math.max(r.fix, ...(r.chk || []));
      if (now - prev < RECHECK.gap) continue;
      state.misc[mc.id] = { ...r, chk: [...(r.chk || []), now] };
    }
    done.push(mc.id);
  }
  return done;
}

export function stage(r) {
  if (!r || !r.n) return 'none';
  if (!(r.fix > r.last)) return r.tr > r.last ? 'practicing' : 'suspected';
  const chk = r.chk || [];
  if (chk.length >= RECHECK.likelyChecks && chk[chk.length - 1] - r.fix >= RECHECK.likelySpan) return 'likely';
  if (chk.length) return 'rechecked';
  return 'remedied';
}

// 「いま気をつけたい誤解」：時間を空けた再確認がまだのもの
export const isActive = (r) => ['suspected', 'practicing', 'remedied'].includes(stage(r));

// 補強問題のうち、まだ出していないもの（exclude：今の演習に入っている問題）
export function remedyFor(mc, { exclude = [], published = () => true, max = 2 } = {}) {
  return (mc.remedy || []).filter(pid => !exclude.includes(pid) && published(pid)).slice(0, max);
}
