// 知識の地図（v0.3）
//   #kmap            … 単元の一覧・概念の検索・絞り込み・理解が不十分な概念
//   #kmap=<単元>     … 単元の概念の図（前提の向きに上から下へ）と一覧
//   #concept=<ID>    … 概念の詳細：定義・説明・関係の図・前提を遡る・発展へ進む・関連する問題・用語カード・学ぶ・法則・誤解
// 計算（習得状況・前提のたどり方）は js/kmap_model.js。表示だけをここに置く。
import { isActive, stage, STAGE_LABEL } from './misc_model.js';
import { MASTERY, STATUS_LABEL, STATUS_MARK, masteryMap, prerequisiteChain, missingPrerequisites, dependents, unitLayers, searchConcepts, relationLabel } from './kmap_model.js';

export const FILE_VERSION = '0.4.0';

let C = null;   // app.js から渡すもの（esc・math・状態・問題の一覧・開く関数など）
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const e = (s) => C.esc(s);

const shortName = (n) => n.replace(/（.*?）/g, '').trim();
const statusChip = (m) => `<span class="km-st st-${m.status}" title="${e(statusNote(m))}"><b aria-hidden="true">${STATUS_MARK[m.status]}</b>${STATUS_LABEL[m.status]}</span>`;
function statusNote(m) {
  if (m.status === 'new') return m.nProbAll ? `まだ記録がありません（関連する問題 ${m.nProbAll}問）` : 'まだ記録がありません';
  return `問題 ${m.nProb}問・用語カード ${m.nCard}枚の記録から求めた目安（得点 ${Math.round(m.score * 100)}）`;
}
const stars = (i) => `<span class="km-imp" aria-label="入試での重要度 ${i}">${'★'.repeat(i)}${'☆'.repeat(3 - i)}</span>`;

export async function renderKmap(view, arg, ctx) {
  C = ctx;
  view.innerHTML = '<p class="muted" style="padding:40px 4px">読み込んでいます…</p>';
  let I;
  try { I = await C.loadKmapIndex(); } catch (err) { view.innerHTML = `<p class="muted">${e(err.message)}</p>`; return; }
  const index = I.concepts;
  const byId = new Map(index.map(c => [c.id, c]));
  const mastery = masteryMap(index, C.entries(), C.state(), C.retrievability);
  const env = { I, index, byId, mastery };
  const [mode, key] = arg || [];
  if (mode === 'concept') return conceptPage(view, env, key);
  if (mode === 'unit' && C.FIELDS.some(f => f.key === key)) return unitPage(view, env, key);
  return homePage(view, env);
}

// ---------------------------------------------------------------- 一覧
function homePage(view, env) {
  const { index, mastery, I } = env;
  const prefs = C.prefs;
  const stage = prefs.kmStage || 'all', st = prefs.kmStatus || 'all';
  const count = (list, s) => list.filter(c => mastery.get(c.id).status === s).length;
  const weak = index.filter(c => c.k !== 'topic' && mastery.get(c.id).status === 'weak')
    .sort((a, b) => mastery.get(a.id).score - mastery.get(b.id).score).slice(0, 6);
  const subjects = [...new Set(C.FIELDS.map(f => f.subject))];
  view.innerHTML = `<div class="fade-in km">
    <a class="back" href="#learn">‹ 学ぶ</a>
    <div class="kicker">FLORA · 学ぶ</div>
    <h1>知識の地図</h1>
    <p class="sub">高校生物の概念 ${index.length}個と、そのつながり（前提・構成・働き・因果など）の地図です。概念から、関連する問題・用語カード・図・アニメーションへ移れます。</p>
    <form class="search" id="kmform" role="search"><input type="search" id="kmq" placeholder="概念を探す（例：カルビン回路）" autocomplete="off" enterkeyhint="search"></form>
    <div id="kmres"></div>
    <div class="km-filters">
      <label>段階 <select id="kmstage">${[['all', 'すべて'], ...Object.entries(I.stages)].map(([k, v]) => `<option value="${k}" ${k === stage ? 'selected' : ''}>${e(v)}</option>`).join('')}</select></label>
      <label>状態 <select id="kmstatus">${[['all', 'すべて'], ...Object.entries(STATUS_LABEL)].map(([k, v]) => `<option value="${k}" ${k === st ? 'selected' : ''}>${e(v)}</option>`).join('')}</select></label>
    </div>
    <div id="kmfilt"></div>
    ${weak.length ? `<h2>理解が不十分かもしれない概念</h2><p class="muted small km-note">最近の問題・用語カードの結果からの目安です。前提の概念から確かめると効果的です。</p>
      <div class="km-list">${weak.map(c => row(c, mastery)).join('')}</div>` : ''}
    <h2>単元から探す</h2>
    <p class="muted small km-note">記号：${Object.entries(STATUS_LABEL).map(([k, v]) => `${STATUS_MARK[k]} ${v}`).join('　')}。習得の状態は、問題と用語カードの記録から機械的に求めた<b>目安</b>です（記録が ${MASTERY.minEvidence} つ以上で得点 ${Math.round(MASTERY.mastered * 100)} 以上なら「習得」、記録が2つ以上で得点 ${Math.round(MASTERY.weak * 100)} 未満なら「要復習」。この基準は仮のもので、実際の理解度を保証するものではありません）。</p>
    ${subjects.map(sub => `<h3 class="km-sub">${e(sub)}</h3><div class="km-units">${C.FIELDS.filter(f => f.subject === sub).map(f => {
      const list = index.filter(c => c.u === f.key);
      const m = count(list, 'mastered'), w = count(list, 'weak');
      return `<a class="km-unit" href="#kmap=${e(f.key)}"><b>${e(f.name)}</b><span class="muted small">${list.length}個${m ? `・${STATUS_MARK.mastered} 習得 ${m}` : ''}${w ? `・${STATUS_MARK.weak} 要復習 ${w}` : ''}</span>
        <span class="bar" aria-hidden="true"><div style="width:${list.length ? Math.round(m / list.length * 100) : 0}%"></div></span></a>`;
    }).join('')}</div>`).join('')}
  </div>`;
  const drawFilter = () => {
    const s1 = $('#kmstage').value, s2 = $('#kmstatus').value;
    prefs.kmStage = s1; prefs.kmStatus = s2; C.save();
    if (s1 === 'all' && s2 === 'all') { $('#kmfilt').innerHTML = ''; return; }
    const list = index.filter(c => (s1 === 'all' || c.s === s1) && (s2 === 'all' || mastery.get(c.id).status === s2));
    $('#kmfilt').innerHTML = `<h2>絞り込んだ概念（${list.length}個）</h2>${list.length ? `<div class="km-list">${list.slice(0, 80).map(c => row(c, mastery)).join('')}</div>${list.length > 80 ? '<p class="muted small">先頭の80個を表示しています。</p>' : ''}` : '<p class="muted">当てはまる概念はありません。</p>'}`;
  };
  $('#kmstage').addEventListener('change', drawFilter);
  $('#kmstatus').addEventListener('change', drawFilter);
  drawFilter();
  const drawSearch = () => {
    const q = $('#kmq').value;
    const hits = searchConcepts(index, q, C.normText);
    $('#kmres').innerHTML = q.trim() ? (hits.length ? `<div class="km-list">${hits.slice(0, 20).map(c => row(c, mastery)).join('')}</div>` : '<p class="muted">見つかりませんでした。</p>') : '';
  };
  $('#kmq').addEventListener('input', drawSearch);
  $('#kmform').addEventListener('submit', (ev) => { ev.preventDefault(); const h = searchConcepts(index, $('#kmq').value, C.normText); if (h.length === 1) location.hash = '#concept=' + h[0].id; });
}

function row(c, mastery, note = '') {
  const m = mastery.get(c.id);
  return `<a class="km-row" href="#concept=${e(c.id)}"><span class="nm">${e(shortName(c.n))}${note ? `<small class="muted"> ${e(note)}</small>` : ''}</span><span class="meta">${C.unitName(c.u) ? `<span class="muted small">${e(C.unitName(c.u))}</span>` : ''}${statusChip(m)}</span></a>`;
}

// ---------------------------------------------------------------- 単元
function unitPage(view, env, unit) {
  const { index, byId, mastery, I } = env;
  const list = index.filter(c => c.u === unit);
  const ids = new Set(list.map(c => c.id));
  const outside = [...new Set(list.flatMap(c => c.pre).filter(p => !ids.has(p) && byId.has(p)))].map(p => byId.get(p));
  const f = C.FIELDS.find(x => x.key === unit);
  view.innerHTML = `<div class="fade-in km">
    <a class="back" href="#kmap">‹ 知識の地図</a>
    <div class="kicker">${e(f.subject)} · 知識の地図</div>
    <h1>${e(f.name)}</h1>
    <p class="sub">上から下へ、前提となる概念から順に並べています。矢印は「前提 → それを使う概念」。概念を選ぶと詳しい説明に移ります。</p>
    <div class="km-graph-wrap">${unitSVG(list, mastery)}</div>
    ${outside.length ? `<p class="km-outside"><b>ほかの単元の前提：</b>${outside.map(c => `<a class="chip link" href="#concept=${e(c.id)}">${STATUS_MARK[mastery.get(c.id).status]} ${e(shortName(c.n))}</a>`).join('')}</p>` : ''}
    <h2>この単元の概念（${list.length}個）</h2>
    <div class="km-list">${list.map(c => row(c, mastery, I.kinds[c.k] || '')).join('')}</div>
    <div class="btn-row"><button class="btn primary" id="kmunitgo">この単元の問題を解く</button><a class="btn" href="#learn=cards/${e(unit)}">この単元の用語カード</a></div>
  </div>`;
  $('#kmunitgo').addEventListener('click', () => C.practiceUnit(unit));
  $$('.km-node', view).forEach(g => {
    g.addEventListener('click', () => { location.hash = '#concept=' + g.dataset.id; });
    g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); location.hash = '#concept=' + g.dataset.id; } });
  });
}

// 単元の図：行＝前提の深さ（0 行目は単元の要）。1行に最大3つ（スマートフォンの幅でも読める大きさ）
function unitSVG(list, mastery) {
  const layers = unitLayers(list);
  const W = 360, NW = 108, NH = 52, GX = 12, GY = 34, PER = 3;
  const pos = new Map();
  let y = 8;
  const rows = [];
  // 同じ段が1行に収まらないときは、間を詰めて続けて並べる（段どうしの間は広く空ける）
  layers.forEach((layer, li) => {
    if (li) y += GY;
    for (let i = 0; i < layer.length; i += PER) {
      if (i) y += 10;
      const chunk = layer.slice(i, i + PER);
      const total = chunk.length * NW + (chunk.length - 1) * GX;
      chunk.forEach((c, j) => pos.set(c.id, { x: (W - total) / 2 + j * (NW + GX), y, row: rows.length }));
      rows.push(chunk);
      y += NH;
    }
  });
  const H = y + 8;
  const ids = new Set(list.map(c => c.id));
  const edges = [];
  for (const c of list) for (const p of c.pre) {
    if (!ids.has(p)) continue;
    const a = pos.get(p), b = pos.get(c.id);
    const x1 = a.x + NW / 2, y1 = a.y + NH, x2 = b.x + NW / 2, y2 = b.y;
    if (y2 <= y1) edges.push(`<path class="km-e pre" d="M${a.x + NW} ${a.y + NH / 2} C ${a.x + NW + 24} ${a.y + NH / 2}, ${b.x + NW + 24} ${b.y + NH / 2}, ${b.x + NW} ${b.y + NH / 2}" marker-end="url(#kmarrow)"/>`);
    else if (b.row - a.row > 1) {
      // 間の行の概念を突き抜けないよう、外側を回る
      const side = x1 + x2 < W ? 4 : W - 4;
      edges.push(`<path class="km-e pre" d="M${x1} ${y1} C ${x1} ${y1 + 16}, ${side} ${y1 + 16}, ${side} ${(y1 + y2) / 2} S ${x2} ${y2 - 18}, ${x2} ${y2 - 2}" marker-end="url(#kmarrow)"/>`);
    } else edges.push(`<path class="km-e pre" d="M${x1} ${y1} C ${x1} ${(y1 + y2) / 2}, ${x2} ${(y1 + y2) / 2}, ${x2} ${y2 - 2}" marker-end="url(#kmarrow)"/>`);
  }
  const nodes = list.map(c => {
    const p = pos.get(c.id), m = mastery.get(c.id);
    const lines = wrap(shortName(c.n), 8).slice(0, 2);
    return `<g class="km-node ${c.k === 'topic' ? 'topic' : ''} st-${m.status}" data-id="${e(c.id)}" role="link" tabindex="0" aria-label="${e(shortName(c.n))}（${STATUS_LABEL[m.status]}）">
      <rect x="${p.x}" y="${p.y}" width="${NW}" height="${NH}" rx="9"/>
      <text x="${p.x + NW / 2}" y="${p.y + (lines.length === 1 ? 24 : 17)}" class="km-t">${lines.map((l, i) => `<tspan x="${p.x + NW / 2}" dy="${i ? 14 : 0}">${e(l)}</tspan>`).join('')}</text>
      <text x="${p.x + NW / 2}" y="${p.y + NH - 6}" class="km-s">${STATUS_MARK[m.status]} ${STATUS_LABEL[m.status]}</text>
    </g>`;
  }).join('');
  return `<svg class="km-graph" viewBox="0 0 ${W} ${H}" role="group" aria-label="単元の概念の図">
    <defs><marker id="kmarrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" class="km-ah"/></marker></defs>
    ${edges.join('')}${nodes}</svg>`;
}
function wrap(s, n) {
  const out = [];
  let cur = '';
  for (const ch of s) {
    if (cur.length >= n) { out.push(cur); cur = ''; }
    cur += ch;
  }
  if (cur) out.push(cur);
  if (out.length > 2) out[1] = out[1].slice(0, n - 1) + '…';
  return out;
}

// ---------------------------------------------------------------- 概念
async function conceptPage(view, env, id) {
  const { index, byId, mastery, I } = env;
  const ci = byId.get(id);
  if (!ci) { view.innerHTML = '<p class="muted" style="padding:20px 4px">この概念は見つかりません。<a href="#kmap">知識の地図へ</a></p>'; return; }
  const field = (C.FIELDS.find(f => f.key === ci.u) || {}).fieldKey;
  let D, L, K;
  try { [D, L, K] = await Promise.all([C.loadKmapField(field), C.loadLearn().catch(() => null), C.loadKnowledge().catch(() => null)]); }
  catch (err) { view.innerHTML = `<p class="muted">${e(err.message)}</p>`; return; }
  const c = D.concepts.find(x => x.id === id);
  const m = mastery.get(id);
  const rel = I.relations;
  const nm = (x) => shortName((byId.get(x) || { n: x }).n);
  const chip = (x) => byId.has(x) ? `<a class="chip link km-c" href="#concept=${e(x)}"><b aria-hidden="true">${STATUS_MARK[mastery.get(x).status]}</b>${e(nm(x))}</a>` : '';
  const chain = prerequisiteChain(id, byId);
  const missing = missingPrerequisites(id, byId, mastery);
  const deps = dependents(id, index);
  const parts = c.in.filter(r => r.type === 'part_of').map(r => r.from);
  const unitParts = byId.get(id).k === 'topic' ? parts.filter(p => byId.get(p).u === byId.get(id).u) : [];   // 単元への所属
  const realParts = parts.filter(p => !unitParts.includes(p));   // 構造としての一部
  const advanced = [...new Set([...deps, ...parts.filter(p => byId.get(p).s === 'adv')])];
  // 関係（両向き）を種類ごとに
  const groups = [];
  for (const r of c.out) groups.push({ label: relationLabel(r.type, byId.get(id), byId.get(r.to), rel), id: r.to, note: r.note });
  for (const r of c.in) if (!['contrasts_with', 'related_to'].includes(r.type) || !c.out.some(o => o.type === r.type && o.to === r.from)) groups.push({ label: relationLabel(r.type, byId.get(r.from), byId.get(id), rel, true), id: r.from, note: r.note });
  const byLabel = new Map();
  for (const g of groups) { if (!byLabel.has(g.label)) byLabel.set(g.label, []); byLabel.get(g.label).push(g); }
  // 学ぶのページの名前
  const learnName = (x) => {
    const [pg, key] = x.split('/');
    if (!L) return x;
    const t = pg === 'labels' ? (L.diagrams.find(d => d.id === key) || {}).title : pg === 'anim' ? (L.anims.find(a => a.id === key) || {}).title
      : pg === 'causal' ? (L.causal.find(n => n.id === key) || {}).title : pg === 'tree' ? ((L.tree.trees.find(t2 => t2.id === key) || {}).title || { eras: '地質時代', popgen: '集団遺伝', ranks: '分類の階級' }[key]) : '';
    return `${{ labels: '図', anim: 'アニメ', causal: '因果', tree: '系統' }[pg] || ''}：${t || key}`;
  };
  const terms = L ? c.terms.map(t => L.terms.find(x => x.id === t)).filter(Boolean) : [];
  const probs = c.problems.map(p => C.entryById.get(p)).filter(Boolean);
  const solved = probs.filter(p => C.state().problems[p.id]).length;
  const laws = K ? c.laws.map(x => K.law[x]).filter(Boolean) : [];
  const miscs = K ? c.misconceptions.map(x => K.misconception[x]).filter(Boolean) : [];
  const f = C.FIELDS.find(x => x.key === c.unit);
  view.innerHTML = `<div class="fade-in km">
    <a class="back" href="#kmap=${e(c.unit)}">‹ ${e(f.name)}</a>
    <div class="kicker">${e(f.subject)} · ${e(I.kinds[c.kind] || '')} · ${e(I.stages[c.stage])}</div>
    <h1>${e(c.name)}</h1>
    <div class="km-head">${statusChip(m)}<span class="muted small">${e(statusNote(m))}</span>${stars(c.importance)}</div>
    ${c.aliases.length ? `<p class="muted small km-alias">関連する語：${c.aliases.map(e).join('・')}</p>` : ''}
    <div class="km-def qhtml">${e(c.def)}</div>
    ${c.detail ? `<p class="km-detail qhtml">${e(c.detail)}</p>` : ''}
    ${c.exam ? `<p class="km-exam"><b>入試では</b>${e(c.exam)}</p>` : ''}
    <h2>つながり</h2>
    <div class="km-graph-wrap">${egoSVG(c, byId, mastery, rel)}</div>
    <div class="km-rels">${[...byLabel].map(([label, gs]) => `<div class="km-rel"><b>${e(label)}</b><span>${gs.map(g => chip(g.id)).join('')}${gs.filter(g => g.note).map(g => `<small class="muted km-rnote">${e(nm(g.id))}：${e(g.note)}</small>`).join('')}</span></div>`).join('')}</div>
    ${chain.length ? `<h2>前提を遡る</h2>
      ${missing.length ? `<p class="km-warn"><b aria-hidden="true">!</b> まだ習得していない前提が ${missing.length}個あります。近いものから確かめると効果的です。</p>` : '<p class="muted small">前提の概念はすべて習得しています。</p>'}
      <ol class="km-chain">${chain.map(x => `<li style="--d:${x.depth - 1}"><a href="#concept=${e(x.id)}">${STATUS_MARK[mastery.get(x.id).status]} ${e(nm(x.id))}</a><span class="muted small">${x.depth === 1 ? '直接の前提' : `${x.depth}段前（${e(nm(x.via))} の前提）`}</span></li>`).join('')}</ol>` : ''}
    ${advanced.length || parts.length ? `<h2>発展へ進む</h2>
      ${deps.length ? `<p class="muted small">この概念を前提とする概念：</p><div class="km-chips">${deps.map(chip).join('')}</div>` : ''}
      ${unitParts.length ? `<p class="muted small">この単元で学ぶ概念：</p><div class="km-chips">${unitParts.map(chip).join('')}</div>` : ''}
      ${realParts.length ? `<p class="muted small">この概念を構成する概念：</p><div class="km-chips">${realParts.map(chip).join('')}</div>` : ''}` : ''}
    <h2>関連する問題</h2>
    ${probs.length ? `<p class="muted small">${probs.length}問（解いた問題 ${solved}問）。単元をまたぐ問題も含みます。${km_linkNote(c)}</p>
      <div class="btn-row"><button class="btn primary" id="kmgo">この概念の問題を解く</button>${probs.length > solved ? '<button class="btn" id="kmnew">まだ解いていない問題から</button>' : ''}</div>`
      : '<p class="muted">この概念に結びついた公開中の問題はまだありません。</p>'}
    ${terms.length ? `<h2>用語カード（${terms.length}枚）</h2><div class="km-terms">${terms.map(t => `<details class="km-term"><summary>${e(t.term)}</summary><p>${e(t.def)}</p></details>`).join('')}</div>
      <p><a class="btn small" href="#learn=cards/${e(c.unit)}">この単元の用語カードで練習</a></p>` : ''}
    ${c.learn.length ? `<h2>学ぶで確かめる</h2><div class="km-chips">${c.learn.map(x => `<a class="chip link" href="#learn=${e(x)}">${e(learnName(x))}</a>`).join('')}</div>` : ''}
    ${laws.length ? `<h2>法則</h2><div class="km-chips">${laws.map(l => `<a class="chip link" href="#law=${e(l.id)}">${e(l.name)}</a>`).join('')}</div>` : ''}
    ${miscs.length ? `<h2>よくある誤解</h2><div class="misc-list">${miscs.map(x => {
      const r = (C.state().misc || {})[x.id];
      const rem = (x.remedy || []).filter(p => C.entryById.has(p));
      return `<div class="misc"><span class="wrong">✗ ${e(x.wrong)}</span><span class="right">→ ${e(x.right)}</span>
        ${r && r.n ? `<span class="muted small">${isActive(r) ? '<b>! いま気をつけたい誤解</b>' : ''}（${STAGE_LABEL[stage(r)]}・推定）：これまでに ${r.n}回検出（選んだ誤答から確かに ${r.s || 0}回）</span>` : ''}
        ${rem.length ? `<button class="btn small" data-remedy="${e(rem.join(','))}">確かめる問題（${rem.length}問）</button>` : ''}</div>`;
    }).join('')}</div>` : ''}
  </div>`;
  C.math(view);
  $$('.km-node', view).forEach(g => {
    g.addEventListener('click', () => { location.hash = '#concept=' + g.dataset.id; });
    g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); location.hash = '#concept=' + g.dataset.id; } });
  });
  const ids = probs.map(p => p.id);
  $$('[data-remedy]', view).forEach(btn => btn.addEventListener('click', () => C.openIds(btn.dataset.remedy.split(','))));
  $('#kmgo')?.addEventListener('click', () => C.openIds(C.shuffle(ids.slice()).slice(0, 30)));
  $('#kmnew')?.addEventListener('click', () => C.openIds(C.shuffle(ids.filter(x => !C.state().problems[x])).slice(0, 30)));
}

// 問題との結びつきの確かさ：人が確認したものと、自動推定の候補を分けて示す（docs/knowledge-map.md）
function km_linkNote(c) {
  const v = (c.confirmed || []).length, n = c.problems.length;
  return v === n ? '結びつきはすべて人が確認済みです。'
    : v ? `うち ${v}問は人が結びつきを確認済み、残り ${n - v}問は問題文の語から自動で推定した候補です。`
    : 'どの問題も、問題文の語から自動で推定した候補です（人の確認はまだ）。';
}

// 概念を中心にした図：上＝上位（一部である・一種である）、左＝前提、右＝これを前提とする、下＝そのほかの関係（矢印の言葉つき）
function egoSVG(c, byId, mastery, rel) {
  const W = 360, NW = 100, NH = 36, cx = W / 2, MAX = 4;
  const up = c.out.filter(r => r.type === 'part_of' || r.type === 'is_a').map(r => ({ id: r.to, label: relationLabel(r.type, byId.get(c.id), byId.get(r.to), rel) }));
  const left = c.out.filter(r => r.type === 'prerequisite').map(r => ({ id: r.to, label: '前提' }));
  const right = c.in.filter(r => r.type === 'prerequisite').map(r => ({ id: r.from, label: 'これを前提' }));
  const used = new Set([...up, ...left, ...right].map(x => x.id));
  const down = [
    ...c.out.filter(r => !['part_of', 'is_a', 'prerequisite'].includes(r.type)).map(r => ({ id: r.to, label: rel[r.type][0] })),
    ...c.in.filter(r => !['part_of', 'is_a', 'prerequisite'].includes(r.type)).map(r => ({ id: r.from, label: rel[r.type][1] })),
  ].filter(x => !used.has(x.id) && (used.add(x.id), true));
  const sideH = Math.max(Math.min(left.length, MAX), Math.min(right.length, MAX), 1) * (NH + 10);
  const topH = up.length ? NH + 34 : 0;
  // 左右の列（見出し・「ほか n」を含む）が図の外に出たり、下の段に重なったりしないように取る
  const sideMore = left.length > MAX || right.length > MAX ? 16 : 0;
  const midY = topH + sideH / 2 + 18;
  const downY = midY + Math.max(NH / 2 + 30, left.length || right.length ? sideH / 2 + sideMore + 18 : 0);
  const downRows = Math.ceil(Math.min(down.length, 6) / 3);
  const H = downRows ? downY + downRows * (NH + 26) : midY + sideH / 2 + sideMore + 6;
  const node = (x, y, it, cls = '') => {
    const m = mastery.get(it.id) || { status: 'new' };
    const n = byId.get(it.id);
    if (!n) return '';
    const lines = wrap(shortName(n.n), 7).slice(0, 2);
    return `<g class="km-node small ${cls} st-${m.status}" data-id="${e(it.id)}" role="link" tabindex="0" aria-label="${e(shortName(n.n))}（${e(it.label || '')}）">
      <rect x="${x}" y="${y}" width="${NW}" height="${NH}" rx="8"/>
      <text x="${x + NW / 2}" y="${y + (lines.length === 1 ? 22 : 15)}" class="km-t">${lines.map((l, i) => `<tspan x="${x + NW / 2}" dy="${i ? 13 : 0}">${e(l)}</tspan>`).join('')}</text></g>`;
  };
  const parts = [];
  const center = { x: cx - 64, y: midY - 24, w: 128, h: 48 };
  const more = (n, x, y) => (n > MAX ? `<text x="${x}" y="${y}" class="km-more">ほか ${n - MAX}</text>` : '');
  // 上
  up.slice(0, 3).forEach((it, i, arr) => {
    const x = cx - (arr.length * (NW + 10) - 10) / 2 + i * (NW + 10), y = 4;
    parts.push(`<path class="km-e up" d="M${x + NW / 2} ${y + NH} L${cx} ${center.y}"/><text class="km-el" x="${(x + NW / 2 + cx) / 2 + 4}" y="${(y + NH + center.y) / 2}">${e(it.label)}</text>`);
    parts.push(node(x, y, it));
  });
  // 左右
  const side = (list, x, dir) => {
    const n = Math.min(list.length, MAX);
    list.slice(0, MAX).forEach((it, i) => {
      const y = midY - (n * (NH + 10) - 10) / 2 + i * (NH + 10);
      const ex = dir < 0 ? x + NW : x, cxEdge = dir < 0 ? center.x : center.x + center.w;
      parts.push(dir < 0
        ? `<path class="km-e pre" d="M${ex} ${y + NH / 2} L${cxEdge - 2} ${midY}" marker-end="url(#kmarrow2)"/>`
        : `<path class="km-e pre" d="M${cxEdge} ${midY} L${ex - 2} ${y + NH / 2}" marker-end="url(#kmarrow2)"/>`);
      parts.push(node(x, y, it));
    });
    if (list.length > MAX) parts.push(more(list.length, dir < 0 ? x + 6 : x + 6, midY + (n * (NH + 10)) / 2 + 12));
  };
  side(left, 2, -1);
  side(right, W - NW - 2, 1);
  if (left.length) parts.push(`<text class="km-cap" x="${2 + NW / 2}" y="${midY - (Math.min(left.length, MAX) * (NH + 10)) / 2 - 4}">前提</text>`);
  if (right.length) parts.push(`<text class="km-cap" x="${W - NW / 2 - 2}" y="${midY - (Math.min(right.length, MAX) * (NH + 10)) / 2 - 4}">これを前提</text>`);
  // 下
  down.slice(0, 6).forEach((it, i) => {
    const r = Math.floor(i / 3), k = i % 3, inRow = Math.min(3, Math.min(down.length, 6) - r * 3);
    const x = cx - (inRow * (NW + 14) - 14) / 2 + k * (NW + 14), y = downY + r * (NH + 26);
    parts.push(`<path class="km-e oth" d="M${cx} ${center.y + center.h} L${x + NW / 2} ${y}"/><text class="km-el" x="${x + NW / 2}" y="${y - 4}">${e(it.label)}</text>`);
    parts.push(node(x, y, it));
  });
  const cl = wrap(shortName(c.name), 8).slice(0, 2);
  const cm = mastery.get(c.id);
  parts.push(`<g class="km-center st-${cm.status}"><rect x="${center.x}" y="${center.y}" width="${center.w}" height="${center.h}" rx="10"/>
    <text x="${cx}" y="${center.y + (cl.length === 1 ? 29 : 21)}" class="km-t big">${cl.map((l, i) => `<tspan x="${cx}" dy="${i ? 15 : 0}">${e(l)}</tspan>`).join('')}</text></g>`);
  return `<svg class="km-graph ego" viewBox="0 0 ${W} ${H}" role="group" aria-label="${e(shortName(c.name))}とつながる概念">
    <defs><marker id="kmarrow2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" class="km-ah"/></marker></defs>
    ${parts.join('')}${down.length > 6 ? `<text x="${cx}" y="${H - 4}" class="km-more">ほか ${down.length - 6}（下の一覧）</text>` : ''}</svg>`;
}
