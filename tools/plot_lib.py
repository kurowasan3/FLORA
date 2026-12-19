"""データからのグラフ（plot-json）の検証。設計は docs/plot-json-design.md。

描画（js/problem/plot.js）は JSON の points をそのまま描くだけで、値の正しさはここで確かめる。
  ・表の系列：points が、問題文の TeX の表の指定したセルと1つずつ一致する
  ・式の系列：points が、許した演算だけの式を計算し直した値と一致し、式の定数が問題文にある
  ・軸：min < max、すべての点と参照線が範囲の中
解析できない表・セル・式は推測で補わず、エラーにする。
"""
import ast
import json
import math
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

SCHEMA_FILE = Path(__file__).resolve().parent / 'schema' / 'plot.schema.json'
MAX_BYTES = 20_000

# 式の上限（docs/plot-json-design.md §3）
EXPR_MAX_LEN = 200
EXPR_MAX_NODES = 60
EXPR_MAX_DEPTH = 12
POW_MAX_EXP = 4
CONST_MAX = 1e6
VALUE_MAX = 1e12
WORK_MAX = 20_000
FREE_CONSTS = {Decimal(0), Decimal(1), Decimal(2), Decimal(10)}
FUNCS = {'log10': math.log10, 'ln': math.log, 'exp': math.exp, 'sqrt': math.sqrt}

# alt・caption・note・label に書かない解釈の語（警告。最終の判断は点検の記録で行う）
INTERPRETIVE = ['S字', 'Ｓ字', '双曲線', 'シグモイド', 'アロステリック', '示す', '示唆', 'ことから', 'ためである', '証明',
                '明らか', '中間体', '律速']

RE_NUM_CELL = re.compile(r'^-?\d+(\.\d+)?$')
RE_ARRAY = re.compile(r'\\begin\{array\}\{[^{}]*\}(.*?)\\end\{array\}', re.S)
RE_UNSUPPORTED = re.compile(r'\\multicolumn|\\multirow|\\cline|\\begin\{')


class PlotError(Exception):
    pass


# ---------------------------------------------------------------- 問題文
def statement_texts(problem):
    out = []
    for b in problem['statement']['blocks']:
        if b['type'] == 'text':
            out.append(b['tex'])
        elif b['type'] == 'parts':
            out += [it['tex'] for it in b['items']]
    return out


def statement_numbers(problem):
    """問題文（小問を含む）に出てくる数値の集合"""
    nums = set()
    for t in statement_texts(problem):
        for m in re.finditer(r'\d+(?:\.\d+)?', t):
            nums.add(Decimal(m.group(0)))
    return nums


def _cell(c):
    c = c.strip()
    while True:
        prev = c
        if len(c) >= 2 and c[0] == '$' and c[-1] == '$':
            c = c[1:-1].strip()
        if len(c) >= 2 and c[0] == '{' and c[-1] == '}':
            c = c[1:-1].strip()
        if c == prev:
            return c


def statement_tables(problem):
    """問題文の text ブロックの array を現れた順に。解析できない表は (None, 理由)"""
    out = []
    for b in problem['statement']['blocks']:
        if b['type'] != 'text':
            continue
        for m in RE_ARRAY.finditer(b['tex']):
            body = m.group(1)
            if RE_UNSUPPORTED.search(body):
                out.append((None, '\\multicolumn・\\multirow・\\cline・入れ子の環境のある表は対象外'))
                continue
            rows = []
            for r in body.split('\\\\'):
                r = r.replace('\\hline', '').strip()
                if r:
                    rows.append([_cell(c) for c in r.split('&')])
            out.append((rows, None))
    return out


def parse_num(cell):
    return Decimal(cell) if RE_NUM_CELL.match(cell) else None


def table_cells(tables, src, which):
    """source の x か y が指すセルの値（Decimal の並び）。行・列は 0 始まり、from・to は両端を含む"""
    ti = src['table']
    if ti >= len(tables):
        raise PlotError(f'{which}：表 {ti} がありません（問題文の表は {len(tables)} 個）')
    grid, why = tables[ti]
    if grid is None:
        raise PlotError(f'{which}：表 {ti} は解析の対象外です（{why}）')
    c = src[which]
    a, b = c['from'], c['to']
    if a > b:
        raise PlotError(f'{which}：from {a} が to {b} より大きい')
    if 'row' in c:
        r = c['row']
        if r >= len(grid):
            raise PlotError(f'{which}：表 {ti} に行 {r} がありません（行は 0〜{len(grid) - 1}）')
        if b >= len(grid[r]):
            raise PlotError(f'{which}：表 {ti} の行 {r} に列 {b} がありません（列は 0〜{len(grid[r]) - 1}）')
        cells = [((r, j), grid[r][j]) for j in range(a, b + 1)]
    else:
        col = c['col']
        if b >= len(grid):
            raise PlotError(f'{which}：表 {ti} に行 {b} がありません')
        cells = []
        for i in range(a, b + 1):
            if col >= len(grid[i]):
                raise PlotError(f'{which}：表 {ti} の行 {i} に列 {col} がありません（行の長さがそろっていない）')
            cells.append(((i, col), grid[i][col]))
    vals = []
    for (i, j), t in cells:
        v = parse_num(t)
        if v is None:
            raise PlotError(f'{which}：表 {ti} の行 {i}・列 {j} 「{t[:30]}」は数値として読めません（推測で補いません）')
        vals.append(v)
    return vals


# ---------------------------------------------------------------- 「表で見る」の表示（js/problem/plot.js の tableRows・tableHTML と同じ規則）
# 規則（docs/plot-json-design.md §2.3）：
#   ・行：表の系列の x をすべて合わせ、数値の小さい順。その x にない系列のセルは「—」
#   ・x の列：JavaScript の String(数値) のまま（桁をそろえない）
#   ・y の列：系列ごとに、その列の値の小数点以下の桁数の最大にそろえる（toFixed）
#   ・負の数は「−」（U+2212）で書く
# JSON の数値からは「2.0」と「2」の区別などを復元できないので、表示が問題文の表のセルの文字列と
# 1つでも違えばエラーにする（check_display）。
def js_string(v):
    """JavaScript の String(数値) と同じ文字列（1e-6 ≤ |v| < 1e21 と 0 の範囲だけ）"""
    v = float(v)
    if v == 0:
        return '0'
    if not (1e-6 <= abs(v) < 1e21):
        raise PlotError(f'表示できない大きさの数 {v}')
    if v == int(v):
        return str(int(v))
    d = Decimal(repr(v))
    return format(d, 'f')


def js_decimals(v):
    """plot.js の decimals：String(+v.toPrecision(10)) の小数点以下の桁数。
    JS の String が指数表記（e-）になる小さい数だけ 6 までに抑える（plot.js と同じ）"""
    w = float(f'{float(v):.10g}')
    if w != 0 and abs(w) < 1e-6:
        return 6
    t = js_string(w)
    return len(t.split('.')[1]) if '.' in t else 0


def js_to_fixed(v, dec):
    q = Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-dec), rounding='ROUND_HALF_UP')
    return format(q, 'f')


def display_rows(spec):
    """「表で見る」の行（文字列）。[[x の文字列, y の文字列 または '—', …], …]"""
    tab = [s for s in spec['series'] if s['source']['kind'] != 'formula']
    xs = sorted({p[0] for s in tab for p in s['points']})
    cols = []
    for s in tab:
        m = {}
        for x, y in s['points']:
            m.setdefault(x, y)
        cols.append(m)
    dec = [max([js_decimals(m[x]) for x in xs if x in m] or [0]) for m in cols]
    out = []
    for x in xs:
        row = [js_string(x).replace('-', '−', 1)]
        for k, m in enumerate(cols):
            row.append('—' if x not in m else js_to_fixed(m[x], dec[k]).replace('-', '−', 1))
        out.append(row)
    return tab, out


def table_cell_strings(tables, src, which):
    ti = src['table']
    grid = tables[ti][0]
    c = src[which]
    if 'row' in c:
        return [grid[c['row']][j] for j in range(c['from'], c['to'] + 1)]
    return [grid[i][c['col']] for i in range(c['from'], c['to'] + 1)]


def check_display(spec, problem):
    """「表で見る」の文字列が、問題文の表のセルの文字列と一致するか。不一致の説明の並び"""
    tables = statement_tables(problem)
    tab, rows = display_rows(spec)
    shown = {}
    for r in rows:
        shown[r[0]] = r
    errs = []
    for k, s in enumerate(tab):
        src = s['source']
        try:
            xs, ys = table_cell_strings(tables, src, 'x'), table_cell_strings(tables, src, 'y')
        except (IndexError, TypeError):
            continue   # セルの位置のエラーは check_spec が出す
        seen = set()
        for (px, py), ox, oy in zip(s['points'], xs, ys):
            if px in seen:
                errs.append(f'系列 {s["id"]}：x = {ox} が2回あります（「表で見る」では1つしか出せない）')
                continue
            seen.add(px)
            r = shown.get(js_string(px).replace('-', '−', 1))
            dx, dy = r[0].replace('−', '-'), r[k + 1].replace('−', '-')
            if dx != ox:
                errs.append(f'系列 {s["id"]}：横軸の値が問題文では「{ox}」、「表で見る」では「{dx}」になります')
            if dy != oy:
                errs.append(f'系列 {s["id"]}：x = {ox} の値が問題文では「{oy}」、「表で見る」では「{dy}」になります（表示の精度が変わる）')
    return errs


# ---------------------------------------------------------------- 式
def compile_expr(expr):
    if len(expr) > EXPR_MAX_LEN:
        raise PlotError(f'式が長すぎます（{len(expr)} 字、上限 {EXPR_MAX_LEN}）')
    try:
        tree = ast.parse(expr, mode='eval')
    except SyntaxError as e:
        raise PlotError(f'式を読めません：{e.msg}')
    nodes = 0
    consts = []

    def walk(n, depth):
        nonlocal nodes
        nodes += 1
        if nodes > EXPR_MAX_NODES:
            raise PlotError(f'式が複雑すぎます（節が {EXPR_MAX_NODES} を超える）')
        if depth > EXPR_MAX_DEPTH:
            raise PlotError(f'式の入れ子が深すぎます（上限 {EXPR_MAX_DEPTH}）')
        if isinstance(n, ast.Expression):
            return walk(n.body, depth + 1)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            if isinstance(n.op, ast.Pow):
                e = n.right
                sign = 1
                if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
                    e, sign = e.operand, -1
                if not (isinstance(e, ast.Constant) and type(e.value) in (int, float)) or abs(e.value) > POW_MAX_EXP:
                    raise PlotError(f'** の指数は絶対値 {POW_MAX_EXP} 以下の数値の定数だけです')
            walk(n.left, depth + 1)
            walk(n.right, depth + 1)
            return
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return walk(n.operand, depth + 1)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            if not math.isfinite(n.value) or abs(n.value) > CONST_MAX:
                raise PlotError(f'定数 {n.value} が大きすぎます（上限 {CONST_MAX:g}）')
            consts.append(Decimal(repr(n.value)))
            return
        if isinstance(n, ast.Name) and n.id == 'x':
            return
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and len(n.args) == 1 and not n.keywords:
            return walk(n.args[0], depth + 1)
        raise PlotError(f'式に使えないもの：{ast.dump(n)[:60]}（使えるのは数値・x・+ - * / **・log10・ln・exp・sqrt）')

    walk(tree, 0)
    return tree, nodes, consts


def eval_expr(tree, x):
    def ev(n):
        if isinstance(n, ast.Expression):
            v = ev(n.body)
        elif isinstance(n, ast.Constant):
            v = float(n.value)
        elif isinstance(n, ast.Name):
            v = x
        elif isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            v = -v if isinstance(n.op, ast.USub) else v
        elif isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add):
                v = a + b
            elif isinstance(n.op, ast.Sub):
                v = a - b
            elif isinstance(n.op, ast.Mult):
                v = a * b
            elif isinstance(n.op, ast.Div):
                if b == 0:
                    raise PlotError(f'x={x:g} で 0 で割っています')
                v = a / b
            else:
                if a == 0 and b < 0:
                    raise PlotError(f'x={x:g} で 0 の負のべきになります')
                if a < 0 and b != int(b):
                    raise PlotError(f'x={x:g} で負の数の非整数べきになります')
                v = a ** b
        elif isinstance(n, ast.Call):
            a = ev(n.args[0])
            f = n.func.id
            if f in ('log10', 'ln') and a <= 0:
                raise PlotError(f'x={x:g} で {f} の引数が 0 以下になります')
            if f == 'sqrt' and a < 0:
                raise PlotError(f'x={x:g} で sqrt の引数が負になります')
            if f == 'exp' and a > 27:   # e^27 ≈ 5e11
                raise PlotError(f'x={x:g} で exp の値が大きすぎます')
            v = FUNCS[f](a)
        else:
            raise PlotError('式に使えないものがあります')
        if isinstance(v, complex) or not math.isfinite(v) or abs(v) > VALUE_MAX:
            raise PlotError(f'x={x:g} で途中の値が有限でないか、絶対値が {VALUE_MAX:g} を超えます')
        return v
    return ev(tree)


def sample_x(xr):
    a, b, n = xr['from'], xr['to'], xr['n']
    if not (math.isfinite(a) and math.isfinite(b)) or not a < b:
        raise PlotError(f'式の x の範囲が正しくありません（from {a}・to {b}）')
    if not 2 <= n <= 200:
        raise PlotError(f'点の数 n={n} は 2〜200')
    if xr['spacing'] == 'log':
        if a <= 0:
            raise PlotError('spacing が log なら from は正の数')
        la, lb = math.log10(a), math.log10(b)
        xs = [10 ** (la + (lb - la) * i / (n - 1)) for i in range(n)]
        xs[0], xs[-1] = a, b
        return xs
    return [a + (b - a) * i / (n - 1) for i in range(n)]


def formula_points(src):
    tree, nodes, _ = compile_expr(src['expr'])
    xs = sample_x(src['x'])
    if nodes * len(xs) > WORK_MAX:
        raise PlotError(f'計算量が多すぎます（節 {nodes} × 点 {len(xs)}、上限 {WORK_MAX}）')
    return [[round(x, 4), round(eval_expr(tree, x), 4)] for x in xs], nodes * len(xs)


def close(a, b):
    return abs(a - b) <= max(1e-6 * abs(b), 0.5e-4 + 1e-9)


# ---------------------------------------------------------------- まとめて検査
def load_schema():
    return json.loads(SCHEMA_FILE.read_text())


def check_plot(spec_path, problem, fig):
    """(errors, warnings)。spec_path は plot-json のファイル"""
    errs, warns = [], []
    raw = Path(spec_path).read_bytes()
    if len(raw) > MAX_BYTES:
        errs.append(f'{fig["src"]} が大きすぎます（{len(raw)} バイト、上限 {MAX_BYTES}）')
        return errs, warns
    try:
        spec = json.loads(raw)
    except json.JSONDecodeError as e:
        return [f'{fig["src"]} を JSON として読めません：{e}'], warns
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        return ['plot-json の検査には jsonschema が必要です（pip3 install jsonschema）'], warns
    se = list(Draft202012Validator(load_schema()).iter_errors(spec))
    if se:
        return [f'{fig["src"]} がスキーマに合いません：{"/".join(map(str, e.path))} {e.message[:120]}' for e in se[:5]], warns
    return check_spec(spec, problem, fig, errs, warns)


def check_spec(spec, problem, fig, errs=None, warns=None):
    errs = [] if errs is None else errs
    warns = [] if warns is None else warns
    name = fig.get('src', fig.get('id', '?'))
    if fig.get('kind') != 'graph':
        errs.append(f'{name}：plot-json の図の kind は graph にしてください')
    if spec['schematic']:
        errs.append(f'{name}：模式図（schematic: true）はこの段階では使えません')
    # 軸
    for k in ('x', 'y'):
        ax = spec[k]
        lo, hi = ax['min'], ax['max']
        if not (math.isfinite(lo) and math.isfinite(hi)) or not lo < hi:
            errs.append(f'{name}：{k} 軸の範囲が min < max になっていません（{lo}, {hi}）')
        if ax['scale'] == 'log10' and lo <= 0:
            errs.append(f'{name}：{k} 軸は対数なので min は正の数にしてください')
    ids = [s['id'] for s in spec['series']]
    if len(set(ids)) != len(ids):
        errs.append(f'{name}：系列の id が重複しています')
    for i, a in enumerate(spec['series']):
        for b in spec['series'][i + 1:]:
            if a['mark'] == b['mark'] and a['line'] == b['line']:
                errs.append(f'{name}：系列 {a["id"]} と {b["id"]} の印と線が同じです（色だけで区別しない）')
    # 計算の前に、式の計算量の合計を見積もる（過大な計算を始めない）
    work = 0
    for s in spec['series']:
        if s['source']['kind'] == 'formula':
            try:
                work += compile_expr(s['source']['expr'])[1] * s['source']['x']['n']
            except PlotError:
                pass   # 式そのもののエラーは下で系列ごとに出す
    if work > WORK_MAX:
        errs.append(f'{name}：式の計算量の合計が上限 {WORK_MAX} を超えます（節×点 = {work}）。計算しません')
        return errs, warns
    nums = statement_numbers(problem)
    tables = statement_tables(problem)
    table_x = []
    for s in spec['series']:
        src = s['source']
        where = f'{name} の系列 {s["id"]}'
        try:
            if src['kind'] == 'table':
                xs, ys = table_cells(tables, src, 'x'), table_cells(tables, src, 'y')
                if len(xs) != len(ys):
                    raise PlotError(f'x のセル {len(xs)} 個と y のセル {len(ys)} 個の数が違います')
                if len(s['points']) != len(xs):
                    raise PlotError(f'points が {len(s["points"])} 点ですが、表のセルは {len(xs)} 組です')
                for k, ((px, py), vx, vy) in enumerate(zip(s['points'], xs, ys)):
                    if Decimal(repr(px)) != vx or Decimal(repr(py)) != vy:
                        raise PlotError(f'{k} 番目の点 ({px}, {py}) が表の値 ({vx}, {vy}) と一致しません')
                table_x += [float(v) for v in xs]
            else:
                _, _, consts = compile_expr(src['expr'])
                missing = [str(c) for c in consts if c.normalize() not in {n.normalize() for n in nums} and c not in FREE_CONSTS]
                if missing:
                    raise PlotError(f'式の定数 {", ".join(missing)} が問題文にありません（問題文の式と数値だけを使う）')
                pts, _ = formula_points(src)
                if len(pts) != len(s['points']):
                    raise PlotError(f'points が {len(s["points"])} 点ですが、式からは {len(pts)} 点です')
                for k, ((px, py), (cx, cy)) in enumerate(zip(s['points'], pts)):
                    if not (close(px, cx) and close(py, cy)):
                        raise PlotError(f'{k} 番目の点 ({px}, {py}) が式の値 ({cx}, {cy}) と一致しません')
        except PlotError as e:
            errs.append(f'{where}：{e}')
            continue
        except (InvalidOperation, ValueError, OverflowError) as e:
            errs.append(f'{where}：{e}')
            continue
        for px, py in s['points']:
            for k, v in (('x', px), ('y', py)):
                ax = spec[k]
                if not ax['min'] <= v <= ax['max']:
                    errs.append(f'{where}：点 ({px}, {py}) の {k} が軸の範囲 {ax["min"]}〜{ax["max"]} の外です')
                    break
                if ax['scale'] == 'log10' and v <= 0:
                    errs.append(f'{where}：対数の {k} 軸に 0 以下の値 {v} があります')
                    break
    # 「表で見る」の表示が問題文の表の文字列と同じか（表示の精度）
    if not errs:
        try:
            for m in check_display(spec, problem):
                errs.append(f'{name}：{m}')
        except PlotError as e:
            errs.append(f'{name}：{e}')
    # 外挿しない：式の x の範囲は表の系列の x の範囲の中
    if table_x:
        lo, hi = min(table_x), max(table_x)
        for s in spec['series']:
            if s['source']['kind'] == 'formula':
                xr = s['source']['x']
                if xr['from'] < lo - 1e-12 or xr['to'] > hi + 1e-12:
                    errs.append(f'{name} の系列 {s["id"]}：式の x の範囲 {xr["from"]}〜{xr["to"]} が測定の範囲 {lo:g}〜{hi:g} を超えています（外挿しない）')
    for r in spec.get('refs', []):
        ax = spec[r['axis']]
        if not ax['min'] <= r['value'] <= ax['max']:
            errs.append(f'{name}：参照の線 {r["axis"]}={r["value"]} が軸の範囲の外です')
        if r['value'] != 0 and Decimal(repr(r['value'])).normalize() not in {n.normalize() for n in nums}:
            errs.append(f'{name}：参照の線の値 {r["value"]} が問題文にありません')
    # 式の系列：人が読む式（formulaLabel）と計算する式（expr）の定数が同じか
    for s in spec['series']:
        if s['source']['kind'] != 'formula':
            continue
        try:
            ce = {c.normalize() for c in compile_expr(s['source']['expr'])[2] if c not in FREE_CONSTS}
        except PlotError:
            continue
        cl = {Decimal(m).normalize() for m in re.findall(r'(?<![\d.])\d+(?:\.\d+)?', s.get('formulaLabel', ''))}
        cl = {c for c in cl if c not in FREE_CONSTS}
        if ce != cl:
            errs.append(f'{name} の系列 {s["id"]}：formulaLabel の数値 {sorted(map(str, cl))} と expr の定数 {sorted(map(str, ce))} が一致しません')
    # alt・caption・note の役割（docs/plot-json-design.md §6.2）
    alt, cap, note = fig.get('alt', ''), fig.get('caption', ''), spec.get('note', '')
    if len(alt) < 40:
        errs.append(f'{name}：alt が短すぎます（{len(alt)} 字）。軸・値・大小を文章で書いてください')
    for k in ('x', 'y'):
        if spec[k]['label'] not in alt:
            errs.append(f'{name}：alt に {k} 軸の名前「{spec[k]["label"]}」がありません')
    if not cap or len(cap) > 60 or '問題文' not in cap:
        errs.append(f'{name}：caption は値の出どころ（「問題文の…」）を 60 字以内で書いてください')
    if note and (note == cap or note in alt):
        errs.append(f'{name}：note が caption・alt と同じです（note は描き方の注意だけ）')
    # 長い軸の名前は文字が小さくなる（警告。docs/plot-json-design.md §6.2）
    for k, lim in (('x', 26), ('y', 18)):
        t = f'{spec[k]["label"]}（{spec[k]["unit"]}）'
        if len(t) > lim:
            warns.append(f'{name}：{k} 軸の名前「{t}」が {len(t)} 字あり、表示で文字が小さくなります（{lim} 字以内に）')
    # 解釈の語（警告）
    texts = [('alt', fig.get('alt', '')), ('caption', fig.get('caption', '')), ('note', spec.get('note', ''))] + \
            [(f'系列 {s["id"]} の label', s['label']) for s in spec['series']]
    for where, t in texts:
        hit = [w for w in INTERPRETIVE if w in t]
        if hit:
            warns.append(f'{name} の {where} に解釈の語 {"・".join(hit)} があります（事実だけを書く。docs/plot-json-design.md §6.1）')
    return errs, warns


def fill_points(spec, problem):
    """source から points を作る（plot_tool.py fill 用。検査は check_spec が独立に行う）"""
    tables = statement_tables(problem)
    for s in spec['series']:
        src = s['source']
        if src['kind'] == 'table':
            xs, ys = table_cells(tables, src, 'x'), table_cells(tables, src, 'y')
            s['points'] = [[_num(a), _num(b)] for a, b in zip(xs, ys)]
        else:
            s['points'] = formula_points(src)[0]
    return spec


def _num(d):
    return int(d) if d == d.to_integral_value() and '.' not in str(d) else float(d)
