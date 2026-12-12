// 人による確認の画面（手元用・配信しない）。束（tools/review_bundle.py が作る）を読み、
// 1問ずつ「出典・権利」「内容の正しさ」「概念との結びつき」「補強問題としての適否」を記録して JSON に書き出す。
// 書き出した JSON は tools/apply_review.py で content/ に反映する。決めるのは人で、この画面は何も自動で判定しない。
const KEY = 'flora.review.v1';
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
let B = null, cur = 0;
let D = {};
try { D = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch { D = {}; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(D)); } catch { /* 保存できない環境 */ } count(); };

// 出典・権利は4つの確認を別々に記録する（「公開の承認」＋（「出典の特定」と「独自性の確認」、または「利用許諾」）で確認済み）
const RCHECKS = [
  ['source', '出典を特定した', '参考元の問題を手元で開いて、この問題と照らした'],
  ['originality', '独自性を確認した', '下の5つをすべて元の問題と比べ、どれも写していない（比べた記録が残る）。考え方や生物学の事実が同じなのは問題ない'],
  ['license', '利用許諾を得た', '権利者から、この使い方（公開・改変・有料での提供を含む）の許諾を得た。条件はメモに'],
  ['approved', '公開を承認する', '運営者として、この問題を公開してよいと判断した'],
];
// 独自性は部分ごとに比べた記録を残す（すべて比べたときだけ「独自性を確認した」を付けられる）
const COMPARE = [['statement', '問題文の文面'], ['numbers', '数値・データ（表やグラフの値）'], ['figures', '図表'], ['choices', '選択肢'], ['setup', '実験・状況の設定の組み立て']];
const allCompared = (r) => COMPARE.every(([k]) => (r.compared || {})[k]);
const OUTCOME = [['', '（下の2つでなければ空のまま）'], ['needs-rewrite', '書き直しが必要：元の問題に似すぎている部分がある'], ['rejected', '使わない'], ['provisional', '保留（確認中のまま）']];
const CONTENT = [['ok', '正しい'], ['fix', '直す必要がある'], ['hold', '判断を保留する']];
// 内容の指摘は1件ずつ記録する（AI の事前点検と同じ尺度で突き合わせるため。docs/ai-check-comparison.md）
const KINDS = ['計算・数値', '生物学の事実', '論理・根拠', '条件不足・複数解釈', '説明・表記', 'その他'];
const SEVERITY = [['重大', '答えが誤り・問題が成立しない'], ['中', '答えや判断の根拠が条件から言い切れない・論理の飛躍'], ['軽微', '数値の丸め・表現・前提の書き漏れ']];
const LINK = [['confirmed', '確認済み'], ['needs-fix', '要修正'], ['weak', '関連性が低い'], ['auto', '自動推定のまま']];
const LINK_NOTE = { confirmed: 'この問題で実際に問われている概念', 'needs-fix': '結びつき自体は近いが概念の選び方が違う', weak: '語が出てくるだけで、この問題の中心ではない', auto: '判断しない' };

const clearedOk = (r) => !!r.approved && ((!!r.source && !!r.originality && allCompared(r)) || !!r.license);
function count() {
  if (!B) return;
  const n = B.items.filter(it => D[it.id] && Object.keys(D[it.id]).some(k => !['at', 'ms', 'wall'].includes(k))).length;
  $('#count').textContent = `${n} / ${B.items.length}問を確認`;
}

async function load(path) {
  const r = await fetch('../../' + path.replace(/^\/+/, ''));
  if (!r.ok) { $('#item').innerHTML = `<p class="err">${esc(path)} を読めません（${r.status}）</p>`; return; }
  B = await r.json();
  cur = 0;
  history.replaceState(null, '', '?b=' + encodeURIComponent(path));
  drawList(); draw(); count();
}

function drawList() {
  $('#list').innerHTML = B.items.map((it, i) => {
    const d = D[it.id] || {};
    const r = d.rights || {};
    const mark = r.outcome === 'needs-rewrite' ? '✎' : r.outcome === 'rejected' ? '✗' : clearedOk(r) ? '✓' : RCHECKS.some(([k]) => r[k]) ? '…' : '';
    return `<button class="${i === cur ? 'on' : ''}" data-i="${i}"><b>${mark || '○'}</b> ${esc(it.id)}<small>${esc(it.topic)}</small></button>`;
  }).join('');
  $('#list').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { cur = +b.dataset.i; drawList(); draw(); }));
}

function radios(name, opts, val, notes = {}) {
  return opts.map(([v, label]) => `<label class="r"><input type="radio" name="${esc(name)}" value="${esc(v)}" ${val === v ? 'checked' : ''}> ${esc(label)}${notes[v] ? `<small>${esc(notes[v])}</small>` : ''}</label>`).join('');
}

// 確認にかかった時間：その問題を表示していて、タブが見えている間だけ数える（tools/review_stats.py が集計）
//   操作（マウス・キー・スクロール）が IDLE 以上ないあいだは離席とみなして数えない
const IDLE = 2 * 60000;
let shownId = null, shownAt = 0, lastInput = Date.now();
function tick() {
  const now = Date.now();
  const end = Math.min(now, lastInput + IDLE);
  // ms：操作のあった時間（離席を除く）、wall：表示していた時間（別の窓で元の資料を読んでいた時間も含む。1回最大30分）
  if (shownId && shownAt && !document.hidden) {
    const d0 = D[shownId] || (D[shownId] = { at: 0 });
    if (end > shownAt) d0.ms = (d0.ms || 0) + Math.min(end - shownAt, 10 * 60000);
    d0.wall = (d0.wall || 0) + Math.min(now - shownAt, 30 * 60000);
    save();
  }
  shownAt = document.hidden ? 0 : now;
}
for (const ev of ['mousemove', 'mousedown', 'keydown', 'wheel', 'touchstart', 'scroll']) {
  window.addEventListener(ev, () => { const now = Date.now(); if (now - lastInput > IDLE) { tick(); shownAt = now; } lastInput = now; }, { passive: true, capture: true });
}
document.addEventListener('visibilitychange', tick);
window.addEventListener('beforeunload', tick);
function draw() {
  const it = B.items[cur];
  if (!it) return;
  if (shownId !== it.id) { tick(); shownId = it.id; shownAt = Date.now(); }
  const d = D[it.id] || (D[it.id] = { at: 0 });
  const r = it.rights || {};
  const conceptName = (id) => (B.allConcepts.find(c => c.id === id) || {}).name || id;
  $('#item').innerHTML = `
    <div class="head"><h2>${esc(it.id)}</h2><span>${esc(it.unitName)}・難易度 ${it.level}・${esc(it.status)}</span>
      <span class="nav"><button id="prev" ${cur ? '' : 'disabled'}>← 前</button><button id="next" ${cur + 1 < B.items.length ? '' : 'disabled'}>次 →</button></span></div>
    <p class="topic">${esc(it.topic)}</p>
    ${it.publishBlock ? `<p class="warn">いまは公開できない理由：${esc(it.publishBlock)}</p>` : ''}
    <div class="cols">
      <div class="prob">
        <h3>問題</h3><div class="tex">${it.statement}</div>
        <h3>答え</h3><div class="tex">${it.answer}</div>
        <details><summary>解説</summary><div class="tex">${it.solution}</div></details>
        ${it.idea ? `<p class="idea"><b>核となる考え方</b> ${esc(it.idea)}</p>` : ''}
      </div>
      <div class="form">
        <fieldset><legend>1. 出典・権利</legend>
          <p>参考元（手元だけ）：<b>${esc(it.source || '（なし）')}</b></p>
          <p class="muted">種類：${esc(r.sourceKind)}・作り方：${esc(B.origins[r.origin] || r.origin)}${r.relation === 'variant' ? '（難関類題）' : ''}・いまの状態：${esc(B.reviews[(r.review || {}).status] || '')}</p>
          <p class="muted">元の問題を手元で開き、文面・数値（表やグラフの値）・図・実験設定の組み立てを写していないかを確かめてください。考え方や生物学の事実が同じなのは問題ありません。</p>
          ${RCHECKS.map(([k, label, note]) => `<label class="r"><input type="checkbox" data-rc="${k}" ${(d.rights || {})[k] ? 'checked' : ''} ${k === 'originality' && !allCompared(d.rights || {}) ? 'disabled' : ''}> <b>${esc(label)}</b><small>${esc(note)}</small></label>
            ${k === 'originality' ? `<div class="cmp">元の問題と比べて、写していないことを確かめた部分：${COMPARE.map(([c, cl]) => `<label><input type="checkbox" data-cmp="${c}" ${((d.rights || {}).compared || {})[c] ? 'checked' : ''}> ${esc(cl)}</label>`).join('')}<small>（この問題に無い部分は「無いことを確かめた」として付ける）</small></div>` : ''}`).join('')}
          <p class="verdict-line">${clearedOk(d.rights || {}) ? '✓ 確認済みとして記録されます（公開の条件を満たす）' : '記録だけ残り、公開の状態は変わりません（公開の承認＋「出典の特定と独自性の確認」または「利用許諾」が要る）'}</p>
          ${radios('outcome', OUTCOME, (d.rights || {}).outcome || '')}
          <label class="r unsure"><input type="checkbox" id="unsure" ${d.unsure ? 'checked' : ''}> 判断に迷った（基準を見直すための記録）</label>
          <textarea id="rnote" placeholder="メモ（例：表の数値が元の問題と同じ／迷った理由）">${esc((d.rights || {}).note || '')}</textarea>
        </fieldset>
        <fieldset><legend>2. 内容の正しさ（生物学・答え・解説）</legend>
          ${radios('content', CONTENT, (d.content || {}).status)}
          <div class="finds">${((d.content || {}).findings || []).map((x, i) => `<div class="find" data-fi="${i}">
            <input data-f="part" value="${esc(x.part || '')}" placeholder="該当箇所（例：(2) 答え／解説 (3)／問題文の表）">
            <select data-f="kind">${KINDS.map(k => `<option ${x.kind === k ? 'selected' : ''}>${esc(k)}</option>`).join('')}</select>
            <select data-f="severity">${SEVERITY.map(([k, n]) => `<option value="${k}" ${x.severity === k ? 'selected' : ''} title="${esc(n)}">${k}</option>`).join('')}</select>
            <input data-f="basis" value="${esc(x.basis || '')}" placeholder="根拠（例：表 2 では 4.35 は 52〜54 の間）" class="wide">
            <label><input type="checkbox" data-f="fix" ${x.fix !== false ? 'checked' : ''}> 修正が必要</label>
            <button data-rmf="${i}" title="この指摘を消す">×</button></div>`).join('')}</div>
          <button id="addf" type="button">＋ 指摘を足す</button>
          <small class="muted">重大＝答えが誤り・問題が成立しない／中＝根拠が条件から言い切れない・論理の飛躍／軽微＝丸め・表現・前提の書き漏れ</small>
          <textarea id="cnote" placeholder="全体のメモ・保留の理由（例：【正確性】(4) の時期が文献と合うか確かめられない）">${esc((d.content || {}).note || '')}</textarea>
        </fieldset>
        <fieldset><legend>3. 概念との結びつき</legend>
          ${it.concepts.map(c => `<div class="link"><b>${esc(c.name)}</b> <small class="muted">${esc(c.id)}・点数 ${c.score}・いま ${esc(c.status)}</small>
            <div>${radios('c:' + c.id, LINK, (d.concepts || {})[c.id] || c.status, LINK_NOTE)}</div></div>`).join('')}
          <p class="muted">足す概念（この問題で問われているのに無いもの）</p>
          <div class="cands">${it.candidates.map(c => `<label class="r"><input type="checkbox" data-add="${esc(c.id)}" ${(d.add || []).includes(c.id) ? 'checked' : ''}> ${esc(c.name)} <small>${c.score}</small></label>`).join('')}</div>
          <input id="addq" list="allc" placeholder="ほかの概念を名前で探して足す">
          <datalist id="allc">${B.allConcepts.map(c => `<option value="${esc(c.name)}">`).join('')}</datalist>
          <p class="added">${(d.add || []).filter(x => !it.candidates.some(c => c.id === x)).map(x => `<span>${esc(conceptName(x))} <button data-rm="${esc(x)}">×</button></span>`).join('')}</p>
        </fieldset>
        ${it.remedyFor.length ? `<fieldset><legend>4. 誤解を確かめる問題として</legend>
          ${it.remedyFor.map(m => `<div class="link"><b>✗ ${esc(m.wrong)}</b><small>→ ${esc(m.right)}</small>
            <div>${radios('m:' + m.id, LINK, (d.remedy || {})[m.id] || m.status, { confirmed: 'この誤解を確かめるのに適している', weak: 'この誤解とはあまり関係ない', 'needs-fix': '関係はあるが補強問題としては不十分', auto: '判断しない' })}</div></div>`).join('')}
        </fieldset>` : ''}
      </div>
    </div>`;
  if (window.renderMathInElement) renderMathInElement($('#item'), { delimiters: [{ left: '$$', right: '$$', display: true }, { left: '\\[', right: '\\]', display: true }, { left: '$', right: '$', display: false }], throwOnError: false });
  const set = () => { d.at = Date.now(); save(); drawList(); };
  $('#item').querySelectorAll('input[type=radio]').forEach(x => x.addEventListener('change', () => {
    const [kind, id] = x.name.includes(':') ? x.name.split(':') : [x.name, null];
    if (kind === 'outcome') d.rights = { ...(d.rights || {}), outcome: x.value || undefined };
    if (kind === 'content') d.content = { ...(d.content || {}), status: x.value };
    if (kind === 'c') (d.concepts = d.concepts || {})[id] = x.value;
    if (kind === 'm') (d.remedy = d.remedy || {})[id] = x.value;
    set();
  }));
  $('#item').querySelectorAll('[data-cmp]').forEach(x => x.addEventListener('change', () => {
    const r = { ...(d.rights || {}) };
    r.compared = { ...(r.compared || {}), [x.dataset.cmp]: x.checked };
    if (!allCompared(r)) r.originality = false;
    d.rights = r;
    set(); draw();
  }));
  $('#unsure').addEventListener('change', (ev) => { d.unsure = ev.target.checked; set(); });
  $('#item').querySelectorAll('[data-rc]').forEach(x => x.addEventListener('change', () => {
    d.rights = { ...(d.rights || {}), [x.dataset.rc]: x.checked };
    set(); draw();
  }));
  $('#rnote').addEventListener('change', (ev) => { d.rights = { ...(d.rights || {}), note: ev.target.value }; set(); });
  $('#cnote').addEventListener('change', (ev) => { d.content = { ...(d.content || {}), note: ev.target.value }; set(); });
  const finds = () => ((d.content = d.content || {}).findings = d.content.findings || []);
  $('#addf').addEventListener('click', () => { finds().push({ part: '', kind: KINDS[0], severity: '中', basis: '', fix: true }); set(); draw(); });
  $('#item').querySelectorAll('.find [data-f]').forEach(x => x.addEventListener('change', () => {
    const f0 = finds()[+x.closest('.find').dataset.fi];
    f0[x.dataset.f] = x.type === 'checkbox' ? x.checked : x.value;
    set();
  }));
  $('#item').querySelectorAll('[data-rmf]').forEach(x => x.addEventListener('click', () => { finds().splice(+x.dataset.rmf, 1); set(); draw(); }));
  $('#item').querySelectorAll('[data-add]').forEach(x => x.addEventListener('change', () => {
    d.add = (d.add || []).filter(y => y !== x.dataset.add);
    if (x.checked) d.add.push(x.dataset.add);
    set();
  }));
  $('#addq').addEventListener('change', (ev) => {
    const c = B.allConcepts.find(c2 => c2.name === ev.target.value);
    if (c && !it.concepts.some(x => x.id === c.id)) { d.add = [...new Set([...(d.add || []), c.id])]; set(); draw(); }
  });
  $('#item').querySelectorAll('[data-rm]').forEach(x => x.addEventListener('click', () => { d.add = (d.add || []).filter(y => y !== x.dataset.rm); set(); draw(); }));
  $('#prev').addEventListener('click', () => { cur--; drawList(); draw(); });
  $('#next').addEventListener('click', () => { cur++; drawList(); draw(); });
}

$('#load').addEventListener('click', () => load($('#bundle').value.trim()));
$('#who').value = localStorage.getItem(KEY + '.who') || '';
$('#who').addEventListener('change', (ev) => localStorage.setItem(KEY + '.who', ev.target.value.trim()));
$('#export').addEventListener('click', () => {
  tick();
  const who = $('#who').value.trim();
  if (!who) { alert('「確認した人」を入れてください（記録に残ります）'); return; }
  const out = { schema: 'flora.review-decisions/1', by: who, date: new Date().toISOString().slice(0, 10),
    decisions: Object.fromEntries(Object.entries(D).filter(([, v]) => Object.keys(v).some(k => !['at', 'ms', 'wall'].includes(k))).map(([k, v]) => { const { at, ...rest } = v; return [k, rest]; })) };
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' }));
  a.download = `review-${out.date}-${who}.json`;
  a.click();
});
const q = new URLSearchParams(location.search).get('b');
if (q) { $('#bundle').value = q; load(q); }
