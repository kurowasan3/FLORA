// データからのグラフ（plot-json）を SVG の文字列にする。依存なし。
//   値の正しさ（問題文の表・式との一致、軸の範囲）は tools/plot_lib.py がビルド前に検査する。
//   ここは JSON の points をそのまま描くだけで、表の読み取りも式の計算もしない（docs/plot-json-design.md）。
//   DOM を使わない純粋な関数なので、Node でも単体テストできる（tests/plot.test.mjs）。
export const FILE_VERSION = '0.5.0';

// viewBox の大きさ。スマートフォンの幅（約 340px）でほぼ等倍になり、文字が小さくなりすぎない
export const W = 360, H0 = 236;
const M = { l: 50, r: 14, t: 12, b: 42 };
const LEG_ROW = 18;   // 凡例（グラフの下）の1行の高さ
const MAX_TICKS = 6;

const escText = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const fin = (v, d = 0) => (Number.isFinite(v) ? v : d);

// 数値を、余計な桁（0.30000000000000004 など）なしで書く
export function fmt(v, step = 0) {
  if (!Number.isFinite(v)) return '';
  const dec = step > 0 ? decimals(step) : 0;
  const s = v.toFixed(Math.min(6, dec));
  return /^-0(\.0*)?$/.test(s) ? s.slice(1) : s.replace('-', '−');
}

// 小数点以下の桁数（2.5 → 1、0.25 → 2、10 → 0）
export function decimals(v) {
  const t = String(+(+v).toPrecision(10));
  if (/e-/.test(t)) return Math.min(6, +t.split('e-')[1]);
  return t.includes('.') ? t.split('.')[1].length : 0;
}

// 線形の目盛り：1・2・2.5・5 × 10^k の間隔で、多くても max 本
export function niceTicks(min, max, max_ = MAX_TICKS) {
  if (!(Number.isFinite(min) && Number.isFinite(max)) || !(min < max)) return { ticks: [fin(min)], step: 0 };
  const span = max - min;
  let best = null;
  for (let k = Math.floor(Math.log10(span)) - 2; k <= Math.floor(Math.log10(span)) + 1; k++) {
    for (const m of [1, 2, 2.5, 5]) {
      const step = m * 10 ** k;
      const first = Math.ceil(min / step - 1e-9) * step;
      const n = Math.floor((max - first) / step + 1e-9) + 1;
      if (n >= 2 && n <= max_ && (!best || n > best.n)) best = { step, first, n };
    }
  }
  if (!best) return { ticks: [min, max], step: span };
  const ticks = [];
  for (let i = 0; i < best.n; i++) ticks.push(+(best.first + i * best.step).toPrecision(12));
  return { ticks, step: best.step };
}

// 対数の目盛り：10 のべき。少なければ 2・5 倍を足す。多くても max 本
export function logTicks(min, max, max_ = MAX_TICKS) {
  if (!(min > 0 && max > min)) return [];
  const out = [];
  for (const mults of [[1, 2, 5], [1, 3], [1]]) {
    out.length = 0;
    for (let k = Math.floor(Math.log10(min)); k <= Math.ceil(Math.log10(max)); k++) {
      for (const m of mults) {
        const v = +(m * 10 ** k).toPrecision(12);
        if (v >= min * (1 - 1e-9) && v <= max * (1 + 1e-9)) out.push(v);
      }
    }
    if (out.length <= max_) break;
  }
  return out.length > max_ ? out.filter((_, i) => i % Math.ceil(out.length / max_) === 0) : out.slice();
}

// 軸の値 → 画面の座標
export function makeScale(axis, from, to) {
  const lg = axis.scale === 'log10';
  const f = (v) => (lg ? Math.log10(Math.max(v, 1e-300)) : v);
  const a = f(axis.min), b = f(axis.max);
  const span = b - a || 1;
  return (v) => fin(from + (f(v) - a) / span * (to - from), from);
}

const DASH = { solid: '', dashed: '6 4', dotted: '1.5 3.5', none: '' };

function markSVG(kind, x, y, cls) {
  const r = 4.2;
  x = x.toFixed(1); y = y.toFixed(1);
  if (kind === 'circle') return `<circle class="${cls}" cx="${x}" cy="${y}" r="${r}"/>`;
  if (kind === 'square') return `<rect class="${cls}" x="${(x - r).toFixed(1)}" y="${(y - r).toFixed(1)}" width="${2 * r}" height="${2 * r}"/>`;
  if (kind === 'triangle') return `<path class="${cls}" d="M${x} ${(y - r - 1).toFixed(1)}L${(+x + r + 0.6).toFixed(1)} ${(+y + r - 0.6).toFixed(1)}L${(x - r - 0.6).toFixed(1)} ${(+y + r - 0.6).toFixed(1)}Z"/>`;
  if (kind === 'diamond') return `<path class="${cls}" d="M${x} ${(y - r - 1).toFixed(1)}L${(+x + r + 1).toFixed(1)} ${y}L${x} ${(+y + r + 1).toFixed(1)}L${(x - r - 1).toFixed(1)} ${y}Z"/>`;
  return '';
}

// 凡例の並べ方：印・線の見本と系列の名前を、グラフの下に左から詰め、幅を超えたら次の行へ
const textW = (t) => [...String(t)].reduce((a, c) => a + (c.charCodeAt(0) > 0xff ? 12.5 : 7), 0);
export function legendLayout(series, left = M.l, right = W - M.r) {
  const out = [];
  let x = left, row = 0;
  for (const s of series) {
    const w = 26 + textW(s.label) + 14;
    if (x > left && x + w > right) { row++; x = left; }
    out.push({ x, row });
    x += w;
  }
  return { items: out, rows: series.length ? row + 1 : 0 };
}

const axisTitle = (ax) => `${ax.label}（${ax.unit}）`;

// グラフの SVG（文字列）
export function plotSVG(spec) {
  const leg = legendLayout(spec.series);
  const H = H0 + leg.rows * LEG_ROW;
  const x0 = M.l, x1 = W - M.r, y0 = H0 - M.b, y1 = M.t;
  const sx = makeScale(spec.x, x0, x1), sy = makeScale(spec.y, y0, y1);
  const sch = !!spec.schematic;
  const out = [`<svg class="plot" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" font-size="12">`];
  // 目盛りと格子
  const ticks = (ax) => (ax.scale === 'log10' ? { ticks: logTicks(ax.min, ax.max), step: 0 } : niceTicks(ax.min, ax.max));
  const tx = ticks(spec.x), ty = ticks(spec.y);
  const lab = (ax, v, step) => escText(ax.scale === 'log10' ? fmt(v, v < 1 ? v : 1) : fmt(v, step));
  for (const v of tx.ticks) {
    const X = sx(v).toFixed(1);
    out.push(`<line class="grid" x1="${X}" y1="${y0}" x2="${X}" y2="${y1}"/>`);
    if (!sch) out.push(`<text class="tick" x="${X}" y="${y0 + 15}" text-anchor="middle">${lab(spec.x, v, tx.step)}</text>`);
  }
  for (const v of ty.ticks) {
    const Y = sy(v).toFixed(1);
    out.push(`<line class="grid" x1="${x0}" y1="${Y}" x2="${x1}" y2="${Y}"/>`);
    if (!sch) out.push(`<text class="tick" x="${x0 - 5}" y="${(+Y + 4).toFixed(1)}" text-anchor="end">${lab(spec.y, v, ty.step)}</text>`);
  }
  out.push(`<path class="axis" d="M${x0} ${y1}V${y0}H${x1}"/>`);
  // 軸の名前が長いときは、軸の長さに収まるまで文字を小さくする（9 まで）
  const fitFs = (t, len) => Math.max(9, Math.min(13, 13 * len / Math.max(1, textW(t) * 13 / 12.5)));
  const xt = axisTitle(spec.x), yt = axisTitle(spec.y);
  out.push(`<text class="atitle" x="${((x0 + x1) / 2).toFixed(1)}" y="${y0 + 33}" text-anchor="middle" font-size="${fitFs(xt, x1 - x0).toFixed(1)}">${escText(xt)}</text>`);
  out.push(`<text class="atitle" transform="translate(12 ${((y0 + y1) / 2).toFixed(1)}) rotate(-90)" text-anchor="middle" font-size="${fitFs(yt, y0 - y1 + 10).toFixed(1)}">${escText(yt)}</text>`);
  // 参照の線
  for (const r of spec.refs || []) {
    if (r.axis === 'y') {
      const Y = sy(r.value).toFixed(1);
      out.push(`<line class="ref" x1="${x0}" y1="${Y}" x2="${x1}" y2="${Y}"/>`);
      if (r.label) out.push(`<text class="reflabel" x="${x0 + 4}" y="${(+Y - 4).toFixed(1)}">${escText(r.label)}</text>`);
    } else {
      const X = sx(r.value).toFixed(1);
      out.push(`<line class="ref" x1="${X}" y1="${y0}" x2="${X}" y2="${y1}"/>`);
      if (r.label) out.push(`<text class="reflabel" x="${(+X + 3).toFixed(1)}" y="${y1 + 11}">${escText(r.label)}</text>`);
    }
  }
  // 系列
  spec.series.forEach((s, i) => {
    const cls = `s${i % 4}`;
    const pts = s.points.map(([a, b]) => [sx(a), sy(b)]);
    out.push(`<g class="series ${cls}" data-series="${escText(s.id)}">`);
    if (s.line !== 'none' && pts.length > 1) {
      out.push(`<polyline class="ln" points="${pts.map(p => p.map(v => v.toFixed(1)).join(',')).join(' ')}"${DASH[s.line] ? ` stroke-dasharray="${DASH[s.line]}"` : ''}/>`);
    }
    if (s.mark !== 'none') for (const [X, Y] of pts) out.push(markSVG(s.mark, X, Y, 'mk'));
    out.push('</g>');
  });
  // 凡例（グラフの下。印・線の見本と名前）
  spec.series.forEach((s, i) => {
    const { x, row } = leg.items[i];
    const y = H0 + row * LEG_ROW + 2;
    const key = (s.line !== 'none' ? `<line class="ln" x1="${x}" y1="${y}" x2="${x + 20}" y2="${y}"${DASH[s.line] ? ` stroke-dasharray="${DASH[s.line]}"` : ''}/>` : '')
      + (s.mark !== 'none' ? markSVG(s.mark, x + 10, y, 'mk') : '');
    out.push(`<g class="series s${i % 4} key">${key}<text class="slabel" x="${x + 26}" y="${y + 4.5}">${escText(s.label)}</text></g>`);
  });
  if (sch) out.push(`<text class="tick" x="${x1}" y="${y1 + 11}" text-anchor="end">模式図</text>`);
  out.push('</svg>');
  return out.join('');
}

// 「表で見る」の行：表の系列の x をすべて合わせて小さい順。その x にない系列は null
export function tableRows(spec) {
  const tab = spec.series.filter(s => s.source?.kind !== 'formula');
  const xs = [...new Set(tab.flatMap(s => s.points.map(p => p[0])))].sort((a, b) => a - b);
  return { series: tab, rows: xs.map(x => [x, ...tab.map(s => { const p = s.points.find(q => q[0] === x); return p ? p[1] : null; })]) };
}

const num = (v, dec = null) => (v === null || v === undefined ? '—' : (dec === null ? String(v) : v.toFixed(dec)).replace('-', '−'));

// 「表で見る」の HTML（系列名・軸名・単位つき）
export function tableHTML(spec, caption = '') {
  const { series, rows } = tableRows(spec);
  const head = `<tr><th scope="col" rowspan="2">${escText(axisTitle(spec.x))}</th><th scope="colgroup" colspan="${series.length}">${escText(axisTitle(spec.y))}</th></tr>`
    + `<tr>${series.map(s => `<th scope="col">${escText(s.label)}</th>`).join('')}</tr>`;
  // 縦の列ごとに小数点以下の桁をそろえる（問題文の表の 2.0 が JSON では 2 になるため。値そのものは変えない）
  const dec = series.map((_, k) => Math.max(0, ...rows.map(r => (r[k + 1] === null ? 0 : decimals(r[k + 1])))));
  const body = rows.map(r => `<tr><th scope="row">${num(r[0])}</th>${r.slice(1).map((v, k) => `<td>${num(v, dec[k])}</td>`).join('')}</tr>`).join('');
  const formulas = spec.series.filter(s => s.source?.kind === 'formula')
    .map(s => `<p class="plot-formula">式：${escText(s.formulaLabel || s.label)}（${escText(spec.x.label)} ${num(s.source.x.from)}〜${num(s.source.x.to)} ${escText(spec.x.unit)}）</p>`).join('');
  const note = spec.note ? `<p class="plot-note">${escText(spec.note)}</p>` : '';
  return `${series.length ? `<table class="plot-table">${caption ? `<caption>${escText(caption)}</caption>` : ''}<thead>${head}</thead><tbody>${body}</tbody></table>` : ''}${formulas}${note}`;
}
