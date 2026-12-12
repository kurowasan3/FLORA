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

const RIGHTS = [
  ['cleared', '確認済み：元の問題と照らし、文面・数値・図・設定の組み立てを写していない'],
  ['needs-rewrite', '書き直しが必要：元の問題に似すぎている部分がある'],
  ['rejected', '使わない'],
  ['provisional', '保留（確認中のまま）'],
];
const CONTENT = [['ok', '正しい'], ['fix', '直す必要がある']];
const LINK = [['confirmed', '確認済み'], ['needs-fix', '要修正'], ['weak', '関連性が低い'], ['auto', '自動推定のまま']];
const LINK_NOTE = { confirmed: 'この問題で実際に問われている概念', 'needs-fix': '結びつき自体は近いが概念の選び方が違う', weak: '語が出てくるだけで、この問題の中心ではない', auto: '判断しない' };

function count() {
  if (!B) return;
  const n = B.items.filter(it => D[it.id] && Object.keys(D[it.id]).length > 1).length;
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
    const mark = d.rights ? ({ cleared: '✓', 'needs-rewrite': '✎', rejected: '✗', provisional: '…' }[d.rights.status] || '') : '';
    return `<button class="${i === cur ? 'on' : ''}" data-i="${i}"><b>${mark || '○'}</b> ${esc(it.id)}<small>${esc(it.topic)}</small></button>`;
  }).join('');
  $('#list').querySelectorAll('button').forEach(b => b.addEventListener('click', () => { cur = +b.dataset.i; drawList(); draw(); }));
}

function radios(name, opts, val, notes = {}) {
  return opts.map(([v, label]) => `<label class="r"><input type="radio" name="${esc(name)}" value="${esc(v)}" ${val === v ? 'checked' : ''}> ${esc(label)}${notes[v] ? `<small>${esc(notes[v])}</small>` : ''}</label>`).join('');
}

function draw() {
  const it = B.items[cur];
  if (!it) return;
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
          ${radios('rights', RIGHTS, (d.rights || {}).status)}
          <textarea id="rnote" placeholder="メモ（例：表の数値が元の問題と同じ）">${esc((d.rights || {}).note || '')}</textarea>
        </fieldset>
        <fieldset><legend>2. 内容の正しさ（生物学・答え・解説）</legend>
          ${radios('content', CONTENT, (d.content || {}).status)}
          <textarea id="cnote" placeholder="直す点（例：(2) の答えは「減る」が正しい）">${esc((d.content || {}).note || '')}</textarea>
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
    if (kind === 'rights') d.rights = { ...(d.rights || {}), status: x.value };
    if (kind === 'content') d.content = { ...(d.content || {}), status: x.value };
    if (kind === 'c') (d.concepts = d.concepts || {})[id] = x.value;
    if (kind === 'm') (d.remedy = d.remedy || {})[id] = x.value;
    set();
  }));
  $('#rnote').addEventListener('change', (ev) => { d.rights = { ...(d.rights || {}), note: ev.target.value }; set(); });
  $('#cnote').addEventListener('change', (ev) => { d.content = { ...(d.content || {}), note: ev.target.value }; set(); });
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
  const who = $('#who').value.trim();
  if (!who) { alert('「確認した人」を入れてください（記録に残ります）'); return; }
  const out = { schema: 'flora.review-decisions/1', by: who, date: new Date().toISOString().slice(0, 10),
    decisions: Object.fromEntries(Object.entries(D).filter(([, v]) => Object.keys(v).length > 1).map(([k, v]) => { const { at, ...rest } = v; return [k, rest]; })) };
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], { type: 'application/json' }));
  a.download = `review-${out.date}-${who}.json`;
  a.click();
});
const q = new URLSearchParams(location.search).get('b');
if (q) { $('#bundle').value = q; load(q); }
