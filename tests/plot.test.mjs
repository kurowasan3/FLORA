// js/problem/plot.js の単体テスト（DOM を使わない純粋な関数）
//   node tests/plot.test.mjs
import { decimals, niceTicks, logTicks, makeScale, plotSVG, tableRows, tableHTML, legendLayout, fmt, W, H0 } from '../js/problem/plot.js';

let fail = 0, pass = 0;
const ok = (c, m) => { if (c) pass++; else { fail++; console.log('FAIL', m); } };

// 目盛り
{
  const t = niceTicks(0, 40);
  ok(t.ticks.length >= 2 && t.ticks.length <= 6, `線形の目盛りは 2〜6 本 ${t.ticks}`);
  ok(t.ticks[0] >= 0 && t.ticks.at(-1) <= 40, '目盛りは範囲の中');
  ok(niceTicks(-2, 8).ticks.includes(0), '0 をまたぐ範囲では 0 に目盛り');
  ok(niceTicks(-110, 10).ticks.every(Number.isFinite), '負の範囲でも有限');
  ok(niceTicks(0, 0.001).ticks.length >= 2 && niceTicks(0, 0.001).ticks.every(Number.isFinite), '小さい範囲');
  ok(niceTicks(5, 5).ticks.length === 1, '範囲の幅が 0 でも壊れない');
  const lt = logTicks(2.5, 140);
  ok(lt.length >= 2 && lt.length <= 6 && lt.every(v => v >= 2.5 && v <= 140), `対数の目盛り ${lt}`);
  ok(logTicks(1, 1e6).length <= 6, '対数の目盛りも 6 本まで');
  ok(logTicks(0, 10).length === 0, '対数で min が 0 なら目盛りなし（検査で止まる値）');
  ok(fmt(7.5, 2.5) === '7.5' && fmt(2.5, 2.5) === '2.5' && fmt(10, 2.5) === '10.0', `目盛りの間隔 2.5 では小数1桁 ${fmt(7.5, 2.5)}`);
  ok(decimals(2.5) === 1 && decimals(0.25) === 2 && decimals(10) === 0 && decimals(0.0001) === 4, '小数点以下の桁数');
  ok(fmt(0.30000000000000004, 0.1) === '0.3' && fmt(-73, 10) === '−73' && fmt(-0.0, 1) === '0', `数の書き方 ${fmt(0.30000000000000004, 0.1)} ${fmt(-73, 10)}`);
}

// 座標の変換
{
  const s = makeScale({ scale: 'linear', min: 0, max: 40 }, 58, 376);
  ok(s(0) === 58 && s(40) === 376 && Math.abs(s(20) - 217) < 1e-9, '線形の座標');
  const l = makeScale({ scale: 'log10', min: 1, max: 100 }, 0, 200);
  ok(Math.abs(l(10) - 100) < 1e-9, '対数の座標');
  ok(Number.isFinite(makeScale({ scale: 'linear', min: 3, max: 3 }, 0, 100)(3)), '範囲の幅 0 でも NaN にしない');
  ok(Number.isFinite(l(0)), '対数の軸に 0 が来ても NaN にしない');
}

// 凡例：幅を超えたら次の行へ。行の中で重ならない
{
  const L = legendLayout([{ label: '対照' }, { label: 'CTP を加えた' }, { label: 'ATP を加えた' }, { label: 'とても長い系列の名前です' }]);
  ok(L.rows >= 2, `凡例は折り返す（${L.rows} 行）`);
  const byRow = {};
  L.items.forEach((it, i) => (byRow[it.row] ||= []).push({ ...it, i }));
  ok(Object.values(byRow).every(r => r.every((it, k) => k === 0 || it.x > r[k - 1].x)), '同じ行の中で左から順に並ぶ');
  ok(legendLayout([]).rows === 0, '系列がなければ凡例の行は 0');
}

const SPEC = {
  schema: 'flora-plot/1', schematic: false,
  x: { label: '基質濃度', unit: 'mM', scale: 'linear', min: 0, max: 40 },
  y: { label: '反応速度', unit: '相対値', scale: 'linear', min: 0, max: 100 },
  series: [
    { id: 'a', label: '対照', mark: 'circle', line: 'none', source: { kind: 'table' }, points: [[1, 4], [2, 14], [5, 50], [10, 80], [20, 94], [40, 98]] },
    { id: 'b', label: 'CTP <を加えた>', mark: 'square', line: 'none', source: { kind: 'table' }, points: [[1, 1], [2, 4], [5, 20], [40, 94]] },
    { id: 'c', label: '式', mark: 'none', line: 'dashed', source: { kind: 'formula', x: { from: 1, to: 40 } }, formulaLabel: 'v = x', points: [[1, 1], [20, 20], [40, 40]] },
  ],
  refs: [{ axis: 'y', value: 0 }],
  note: '測定点のみ',
};

// 描画
{
  const svg = plotSVG(SPEC);
  ok(svg.startsWith('<svg') && new RegExp(`viewBox="0 0 ${W} (\\d+)"`).test(svg) && +svg.match(/viewBox="0 0 \d+ (\d+)"/)[1] > H0, 'SVG の枠（凡例の分だけ高い）');
  ok(!/NaN|Infinity|undefined/.test(svg), 'NaN・Infinity・undefined を出さない');
  const n = (re) => (svg.match(re) || []).length;
  ok(n(/<circle class="mk"/g) === 6 + 1, '円の印の数 = 対照の点の数 + 凡例 1');
  ok(n(/<rect class="mk"/g) === 4 + 1, '四角の印の数 = CTP の点の数 + 凡例 1');
  ok(n(/<polyline/g) === 1 && svg.includes('stroke-dasharray="6 4"'), '線は式の系列だけ（破線）');
  ok(svg.includes('基質濃度（mM）') && svg.includes('反応速度（相対値）'), '軸の名前と単位');
  ok(svg.includes('CTP &lt;を加えた&gt;') && !svg.includes('<を加えた>'), '系列の名前を escape する');
  ok(svg.includes('class="ref"'), '参照の線');
  ok(!svg.includes('<script') && !/ on[a-z]+=/.test(svg), 'script・イベント属性を出さない');
  const bad = plotSVG({ ...SPEC, x: { ...SPEC.x, min: 5, max: 5 } });
  ok(!/NaN|Infinity/.test(bad), '範囲の幅 0 でも NaN を出さない');
  const one = plotSVG({ ...SPEC, series: [{ ...SPEC.series[0], points: [[10, 50]] }] });
  ok(!/NaN|Infinity/.test(one), '点が 1 つでも描ける');
  const lg = plotSVG({ ...SPEC, x: { label: 'K', unit: 'mmol/L', scale: 'log10', min: 2, max: 200 } });
  ok(!/NaN|Infinity/.test(lg) && lg.includes('>10<') && lg.includes('>100<'), '対数の軸の目盛り');
  const sch = plotSVG({ ...SPEC, schematic: true });
  ok(sch.includes('模式図') && (sch.match(/class="tick"/g) || []).length === 1, '模式図では目盛りの数値を描かない');
}

// 表で見る
{
  const { series, rows } = tableRows(SPEC);
  ok(series.length === 2, '式の系列は表に展開しない');
  ok(JSON.stringify(rows.map(r => r[0])) === JSON.stringify([1, 2, 5, 10, 20, 40]), 'x を合わせて小さい順');
  ok(rows.find(r => r[0] === 10)[2] === null, 'その x にない系列は空');
  const html = tableHTML(SPEC, '問題文の表の値');
  ok(html.includes('<caption>問題文の表の値</caption>'), '表の見出し（図の caption）');
  ok(html.includes('<th scope="col" rowspan="2">基質濃度（mM）</th>') && html.includes('<th scope="colgroup" colspan="2">反応速度（相対値）</th>') && html.includes('<th scope="col">対照</th>') && html.includes('CTP &lt;を加えた&gt;</th>'), '系列名・軸名・単位');
  ok(html.includes('<td>—</td>'), '値のないセルは —');
  ok(html.includes('式：v = x') && html.includes('基質濃度 1〜40 mM'), '式の系列は式と範囲を書く');
  ok(html.includes('測定点のみ'), '注記');
  const neg = tableHTML({ ...SPEC, series: [{ ...SPEC.series[0], points: [[1, -73]] }] });
  ok(neg.includes('−73'), '負の数は − で書く');
  const d1 = tableHTML({ ...SPEC, series: [{ ...SPEC.series[0], points: [[0, -2], [1, 0], [2, 5.6]] }] });
  ok(d1.includes('<td>−2.0</td>') && d1.includes('<td>0.0</td>') && d1.includes('<td>5.6</td>'), '列ごとに小数点以下の桁をそろえる');
}

console.log(fail ? `plot.js：${fail} 件失敗（${pass} 件成功）` : `✓ plot.js：${pass} 件すべて成功`);
process.exit(fail ? 1 : 0);
