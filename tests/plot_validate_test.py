#!/usr/bin/env python3
"""データからのグラフ（plot-json）の検証（tools/plot_lib.py）。正しい例は通り、まちがいは必ずエラーになること"""
import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import plot_lib as PL  # noqa: E402

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


TABLE = r"""次の表は測定の結果である．膜電位は $E = 58\log_{10}(x/140)$ で表される．室温は $20$ ℃．
\[\begin{array}{c|ccccc}
\text{濃度（mM）} & 1 & 2 & 5 & 10 & 20\\ \hline
\text{対照} & 4 & 14 & 50 & 80 & 94\\
\text{阻害剤} & 1.0 & -4.5 & 20.0 & 50.0 & 80.0
\end{array}\]
\[\begin{array}{c|cc}
\multicolumn{3}{c}{x}\\
a & 1 & 2
\end{array}\]
\[\begin{array}{c|cccc}
t & 0 & 1 & 2 & 3\\
\text{値} & 1 & 2\,000 & 3 & 4
\end{array}\]"""
PROBLEM = {'id': 'T-1', 'statement': {'blocks': [{'type': 'text', 'tex': TABLE},
                                                  {'type': 'parts', 'items': [{'id': '1', 'tex': '140 と 2.5 を使う'}]}]}}
FIG = {'id': 'a-plot1', 'role': 'answer', 'kind': 'graph', 'format': 'plot-json', 'src': 'a-plot1.json',
       'alt': '横軸は濃度（mM）、縦軸は速度（相対値）。対照は濃度 1 から 20 mM で 4 から 94 に増え、阻害剤は 1 から 80。',
       'caption': '問題文の表の値（測定点）'}

GOOD = {
    'schema': 'flora-plot/1', 'schematic': False,
    'x': {'label': '濃度', 'unit': 'mM', 'scale': 'linear', 'min': 0, 'max': 25},
    'y': {'label': '速度', 'unit': '相対値', 'scale': 'linear', 'min': -10, 'max': 100},
    'series': [
        {'id': 'ctrl', 'label': '対照', 'mark': 'circle', 'line': 'none',
         'source': {'kind': 'table', 'table': 0, 'x': {'row': 0, 'from': 1, 'to': 5}, 'y': {'row': 1, 'from': 1, 'to': 5}},
         'points': [[1, 4], [2, 14], [5, 50], [10, 80], [20, 94]]},
        {'id': 'inh', 'label': '阻害剤', 'mark': 'square', 'line': 'none',
         'source': {'kind': 'table', 'table': 0, 'x': {'row': 0, 'from': 1, 'to': 5}, 'y': {'row': 2, 'from': 1, 'to': 5}},
         'points': [[1, 1], [2, -4.5], [5, 20], [10, 50], [20, 80]]},
    ],
    'refs': [{'axis': 'y', 'value': 20}],
    'note': '測定点のみ。点と点の間の値は測られていない',
}
FORMULA = {
    'id': 'ek', 'label': 'E', 'mark': 'none', 'line': 'dashed', 'join': 'formula', 'formulaLabel': 'E = 58 log10(x/140)',
    'source': {'kind': 'formula', 'expr': '58*log10(x/140)', 'x': {'from': 1, 'to': 20, 'n': 20, 'spacing': 'log'}},
    'points': [],
}


def run(spec, problem=PROBLEM, fig=FIG):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / 'a-plot1.json'
        f.write_text(json.dumps(spec, ensure_ascii=False))
        return PL.check_plot(f, problem, fig)


def bad(mut, msg, needle=None):
    s = copy.deepcopy(GOOD)
    mut(s)
    errs, _ = run(s)
    check(errs, f'エラーにならない：{msg}')
    if errs and needle:
        check(any(needle in e for e in errs), f'{msg}：エラーの文に「{needle}」がない（{errs[:2]}）')


# --- 正しい例
errs, warns = run(GOOD)
check(not errs and not warns, f'正しい表の例が通らない：{errs} {warns}')

g = copy.deepcopy(GOOD)
f = copy.deepcopy(FORMULA)
f['points'] = PL.formula_points(f['source'])[0]
g['series'].append(f)
g['y']['min'] = -130
errs, warns = run(g)
check(not errs, f'正しい式の例が通らない：{errs}')

# fill_points は表・式から points を作る
s = copy.deepcopy(g)
for x in s['series']:
    x['points'] = []
PL.fill_points(s, PROBLEM)
check(s['series'][0]['points'] == GOOD['series'][0]['points'] and s['series'][1]['points'][1] == [2, -4.5], 'fill_points の値')

# --- 表：0 始まり・両端を含む
check(PL.table_cells(PL.statement_tables(PROBLEM), {'table': 0, 'x': {'row': 0, 'from': 1, 'to': 3}}, 'x') == [1, 2, 5],
      'from・to は 0 始まりで両端を含む')
check(PL.table_cells(PL.statement_tables(PROBLEM), {'table': 0, 'x': {'col': 2, 'from': 1, 'to': 2}}, 'x') == [14, -4.5],
      '列の指定（col）も 0 始まりで両端を含む')

# --- 表の値のまちがい
bad(lambda s: s['series'][0]['points'][2].__setitem__(1, 51), '値を1つずらす', '一致しません')
bad(lambda s: s['series'][0]['points'].pop(), '点を1つ抜く', 'points が')
bad(lambda s: s['series'][0]['points'].reverse(), '順序を入れかえる', '一致しません')
bad(lambda s: s['series'][0]['source'].__setitem__('table', 1), '\\multicolumn のある表', '対象外')
bad(lambda s: s['series'][0]['source']['y'].__setitem__('row', 9), '範囲外の行', '行 9')
bad(lambda s: s['series'][0]['source']['y'].__setitem__('to', 6), '範囲外の列', '列 6')
bad(lambda s: s['series'][0]['source']['y'].__setitem__('from', 0), '数値でないセル（見出し）を指す', '数値として読めません')
bad(lambda s: s['series'][0]['source'].__setitem__('table', 7), '存在しない表', '表 7')


def thousands(s):   # 「2\,000」は数値として読まない
    s['series'][0]['source'] = {'kind': 'table', 'table': 2, 'x': {'row': 0, 'from': 1, 'to': 4}, 'y': {'row': 1, 'from': 1, 'to': 4}}
    s['series'][0]['points'] = [[0, 1], [1, 2000], [2, 3], [3, 4]]


bad(thousands, '桁区切りのあるセル', '数値として読めません')
bad(lambda s: s['series'][0]['source']['x'].__setitem__('from', 6), 'from > to', 'from')

# --- 軸
bad(lambda s: s['x'].__setitem__('max', 0), 'min < max でない', 'min < max')
bad(lambda s: s['x'].__setitem__('max', 15), '点が軸の範囲の外', '範囲')
bad(lambda s: s['refs'].__setitem__(0, {'axis': 'y', 'value': 200}), '参照の線が軸の範囲の外', '参照の線')
bad(lambda s: s['refs'].__setitem__(0, {'axis': 'y', 'value': 33}), '参照の線の値が問題文にない', '問題文にありません')


def logaxis(s):
    s['y']['scale'] = 'log10'
    s['y']['min'] = 0


bad(logaxis, '対数の軸の min が 0', '対数')

# --- 系列
bad(lambda s: s['series'][1].__setitem__('mark', 'circle'), '印も線も同じ系列', '色だけで区別しない')
bad(lambda s: s['series'].extend(copy.deepcopy(s['series'][:2]) + copy.deepcopy(s['series'][:1])), '5本以上の系列')
bad(lambda s: s['series'][0].__setitem__('line', 'solid'), '表の系列を join なしで線で結ぶ')
bad(lambda s: s['series'][0].__setitem__('join', 'measured') or s['series'][0].__setitem__('line', 'solid'),
    'join: measured なのに joinNote がない')
bad(lambda s: s['series'][0].__setitem__('joinNote', '連続的に変化する量の測定だから'), 'join なしで joinNote を書く')
s = copy.deepcopy(GOOD)
s['series'][0].update(join='measured', line='solid', joinNote='時間とともに連続的に変化する量の測定だから')
check(not run(s)[0], f'join: measured と joinNote があれば通る：{run(s)[0]}')


# --- 式
def with_formula(expr=None, **xr):
    def m(s):
        f = copy.deepcopy(FORMULA)
        if expr:
            f['source']['expr'] = expr
        f['source']['x'].update(xr)
        try:
            f['points'] = PL.formula_points(f['source'])[0]
        except PL.PlotError:
            f['points'] = [[1, 0], [2, 0]]
        s['series'].append(f)
        s['y']['min'] = -1e6
        s['y']['max'] = 1e6
    return m


bad(with_formula('57*log10(x/140)'), '問題文にない定数を使う式', '問題文にありません')
bad(with_formula(to=25), '表の範囲を超える式（外挿）', '外挿')
bad(with_formula('__import__("os")'), '許していない関数', '使えない')
bad(with_formula('x.real'), '属性', '使えない')
bad(with_formula('x**x'), '変数の指数', '指数')
bad(with_formula('x**5'), '大きすぎる指数', '指数')
bad(with_formula('140**4*140**4*58'), '途中の値が大きすぎる', '1e+12')
bad(with_formula('+'.join(['x'] * 40)), '節が多すぎる・深すぎる式')
bad(with_formula('(' * 14 + 'x' + ')' * 14 + '*' + '*'.join(['x'] * 14)), '深すぎる・複雑な式')
bad(with_formula('log10(x-2)'), '定義域の外（log10 の引数が 0 以下）', 'log10')
bad(with_formula('1/(x-1)'), '0 で割る', '0 で割')
bad(with_formula('58*' + 'x' * 300), '長すぎる式（スキーマ）')
try:
    PL.compile_expr('x+' * 120 + 'x')
    check(False, '長すぎる式が compile_expr で止まらない')
except PL.PlotError as e:
    check('長すぎ' in str(e), f'長すぎる式の文：{e}')
bad(with_formula(n=500), '点が多すぎる')


def drift(s):
    with_formula()(s)
    s['series'][-1]['points'][3][1] += 0.5


bad(drift, '式の点を1つずらす', '一致しません')


def formula_with_note(s):
    with_formula()(s)
    s['series'][-1]['joinNote'] = 'これは式なので結んでよいはず'


bad(formula_with_note, '式の系列に joinNote')


def balanced(k):
    return 'x' if k == 0 else f'({balanced(k - 1)}+{balanced(k - 1)})'


for expr, word in [(balanced(5), '複雑'), ('(' * 13 + 'x' + ')' * 13 + '+' + '+'.join(['1'] * 2), None)]:
    try:
        PL.compile_expr(expr)
        check(word is None, f'節の上限で止まらない：{expr[:30]}')
    except PL.PlotError as e:
        check(word is None or word in str(e), f'節の上限の文：{e}')
s = copy.deepcopy(GOOD)
s['series'] = s['series'][:1]
s['y']['max'] = 1000
for k, ln in enumerate(['solid', 'dashed', 'dotted']):
    fs = {'id': f'f{k}', 'label': f'式{k}', 'mark': 'none', 'line': ln, 'join': 'formula', 'formulaLabel': 'f',
          'source': {'kind': 'formula', 'expr': balanced(4) + '+' + balanced(3), 'x': {'from': 1, 'to': 20, 'n': 200, 'spacing': 'linear'}}}
    fs['points'] = PL.formula_points(fs['source'])[0]
    s['series'].append(fs)
errs, _ = run(s)
check(any('計算量' in e for e in errs), f'式の計算量の合計の上限で止まらない：{errs[:2]}')

# --- 式の formulaLabel と expr の定数、対数間隔
bad(lambda s: (with_formula()(s), s['series'][-1].__setitem__('formulaLabel', 'E = 57 log10(x/140)')), 'formulaLabel と expr の定数が違う', 'formulaLabel')
bad(lambda s: (with_formula()(s), s['series'][-1].__setitem__('formulaLabel', 'E = log10(x/140)')), 'formulaLabel に定数 58 がない', 'formulaLabel')


def lin_as_log(s):
    with_formula()(s)
    src = dict(s['series'][-1]['source'], x=dict(s['series'][-1]['source']['x'], spacing='linear'))
    s['series'][-1]['points'] = PL.formula_points(src)[0]   # 線形の間隔で作った点を spacing: log として出す


bad(lin_as_log, '対数間隔と書いて線形間隔の点', '一致しません')
xs = [p[0] for p in PL.formula_points({'expr': 'x', 'x': {'from': 1, 'to': 100, 'n': 3, 'spacing': 'log'}})[0]]
check(xs == [1, 10, 100], f'対数間隔の点 {xs}')

# --- alt・caption・note の役割
for mut, msg, needle in [
    (lambda fg, sp: fg.__setitem__('alt', '短い説明'), 'alt が短い', 'alt が短すぎ'),
    (lambda fg, sp: fg.__setitem__('alt', fg['alt'].replace('速度', '値')), 'alt に y 軸の名前がない', 'y 軸の名前'),
    (lambda fg, sp: fg.__setitem__('caption', 'グラフ'), 'caption に出どころがない', 'caption'),
    (lambda fg, sp: fg.pop('caption'), 'caption がない', 'caption'),
    (lambda fg, sp: sp.__setitem__('note', '問題文の表の値（測定点）'), 'note が caption と同じ', 'note'),
]:
    fg, sp = dict(FIG), copy.deepcopy(GOOD)
    mut(fg, sp)
    errs, _ = run(sp, fig=fg)
    check(any(needle in e for e in errs), f'{msg}：エラーにならない {errs[:2]}')

# --- 「表で見る」の表示の精度（問題文の表のセルの文字列と同じになること）
DISP = r"""\[\begin{array}{c|cccc}
t & 0 & 0.5 & 1 & 2\\
\text{整数} & 4 & -14 & 50 & 120\\
\text{小数} & -2.0 & -1.4 & 0.0 & 8.5\\
\text{末尾0} & 0.50 & 0.25 & 1.00 & 2.10\\
\text{混在} & 1 & 2.5 & 3 & 4\\
\text{末尾0のみ} & 0.5 & 0.50 & 1.5 & 2.5
\end{array}\]
\[\begin{array}{c|ccc}
t & 1.0 & 2.0 & 3.0\\
v & 1 & 2 & 3
\end{array}\]"""
DPROB = {'id': 'T-2', 'statement': {'blocks': [{'type': 'text', 'tex': DISP}]}}


def dspec(rows, table=0, xrow=0, to=4):
    sp = {'schema': 'flora-plot/1', 'schematic': False,
          'x': {'label': 't', 'unit': '秒', 'scale': 'linear', 'min': 0, 'max': 3},
          'y': {'label': 'v', 'unit': '相対値', 'scale': 'linear', 'min': -20, 'max': 130},
          'series': [{'id': f's{r}', 'label': f'系列{r}', 'mark': m, 'line': 'none',
                      'source': {'kind': 'table', 'table': table, 'x': {'row': xrow, 'from': 1, 'to': to}, 'y': {'row': r, 'from': 1, 'to': to}},
                      'points': []} for r, m in zip(rows, ['circle', 'square', 'triangle', 'diamond'])]}
    return PL.fill_points(sp, DPROB)


for rows, want, msg in [
    ([1, 2], [], '整数・負数・小数（末尾の 0 を含む -2.0・0.0）の列は元の表記のまま'),
    ([3], [], '末尾の 0 がそろった列（0.50・1.00・2.10）は元の表記のまま'),
    ([4], ['「1」', '「3」', '「4」'], '整数と小数が混ざった列（1 と 2.5）はエラー'),
    ([5], ['「0.50」'], '同じ列で 0.5 と 0.50 が混ざるとエラー'),
]:
    errs = PL.check_display(dspec(rows), DPROB)
    if want:
        check(errs and all(any(w in e for e in errs) for w in want), f'{msg}：{errs}')
    else:
        check(not errs, f'{msg}：{errs}')
# 横軸：0.5 はそのまま、1.0・2.0 は「1」「2」になってしまうのでエラー
errs = PL.check_display(dspec([1]), DPROB)
check(not errs, f'横軸 0・0.5・1・2 は元の表記のまま：{errs}')
errs = PL.check_display(dspec([1], table=1, to=3), DPROB)
check(any('横軸' in e and '「1.0」' in e for e in errs), f'横軸の 1.0 は「1」に変わるのでエラー：{errs}')
# 系列によって x が違うとき、その x にない系列のセルは「—」（表示の行は x の和集合）
sp = dspec([1, 2])
sp['series'][1]['points'] = sp['series'][1]['points'][:2]
sp['series'][1]['source']['y']['to'] = 2
sp['series'][1]['source']['x']['to'] = 2
_, rows = PL.display_rows(sp)
check([r[2] for r in rows] == ['−2.0', '−1.4', '—', '—'], f'ない値は —：{rows}')
check(not PL.check_display(sp, DPROB), 'x が違う系列があっても、元の表記と一致')
# check_spec からも同じエラーが出る（ビルドを止める）
sp = dspec([4])
errs, _ = run(sp, problem=DPROB, fig=dict(FIG, alt='横軸は t（秒）、縦軸は v（相対値）。混在の列の値は 1・2.5・3・4 である。'))
check(any('表示の精度' in e for e in errs), f'check_plot でも表示の精度の不一致がエラー：{errs[:2]}')

# --- 解釈の語は警告
s = copy.deepcopy(GOOD)
fig = dict(FIG, alt=FIG['alt'] + 'S字形を示すことから、アロステリック酵素である。')
errs, warns = run(s, fig=fig)
check(not errs and warns, '解釈の語は警告になる')

# --- 大きすぎるファイル
s = copy.deepcopy(GOOD)
s['note'] = 'x' * 150
s['series'][0]['label'] = '対照'
big = copy.deepcopy(s)
big['pad'] = 'x' * 30000
errs, _ = run(big)
check(errs and '大きすぎ' in errs[0], 'JSON が 20 KB を超えるとエラー')

if fails:
    print('\n'.join('✗ ' + f for f in fails))
    sys.exit(1)
print('✓ plot-json の検証：正しい例は通り、まちがい（表・軸・系列・式・上限）はすべてエラー')
