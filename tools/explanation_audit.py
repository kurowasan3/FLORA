#!/usr/bin/env python3
"""公開中の問題の解説・図表を集計する（読み取り専用。問題データは変更しない）。

  python3 tools/explanation_audit.py                 # 集計を表示
  python3 tools/explanation_audit.py --csv out.csv   # 1問1行の結果を書き出す
  python3 tools/explanation_audit.py --json out.json # 集計を JSON で書き出す

指標の多くは文字列の規則による「目安」で、品質の判定ではない。
規則の当たり外れは、人（または AI）が読んで付けた見本と比べて確かめる（--sample で見本の候補を出す）。
対象は data/index.json に載っている問題（＝公開中）。先に tools/build_data.py を実行しておくこと。
"""
import argparse, collections, csv, json, re, statistics, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / 'content'

LEVEL_NAME = ['基礎', '標準', '入試基礎', '入試標準', '入試発展', '生物探究']

# ---------------------------------------------------------------- 文字列の規則（目安）
# 解説から TeX の命令を除いた「読む文字」の数
def plain(tex):
    t = re.sub(r'\\ce\{([^{}]*)\}', r'\1', tex)
    t = re.sub(r'\\(textbf|boldsymbol|mathrm|text|emph)\{([^{}]*)\}', r'\2', t)
    t = re.sub(r'\\[a-zA-Z]+', '', t)
    t = re.sub(r'[{}$\\^_&]', '', t)
    return re.sub(r'\s+', '', t)

RE_REASON = re.compile(r'ので|から[、，,。．]|ため[、，,。．に]|よって|したがって|なぜなら|ことから|このため|そのため|のは.{0,20}だから|結果[、，]')
RE_EXP_Q = re.compile(r'実験|対照|処理し|処理した|条件で|培養|測定し|調べた')
RE_GRAPH_Q = re.compile(r'グラフ|縦軸|横軸|曲線|図\s*\d?\s*に示|表\s*\d|次の表|下の表|右の表|結果を示')
RE_FIG_REF = re.compile(r'図\s*\d|図[のにでをはがへ（(、，]|下図|右図|左図|上図|次の図|（図）|\(図\)|グラフ|表\s*\d|次の表|下の表|右の表|模式図')
RE_FIG_REF_IGNORE = re.compile(r'合図|グラフィー|心電図|設計図|図示|意図|地図|図[をに]かけ|図[をに]描|図[をに]書|図[をに]示せ|図[をに]かいて')

FOCUS = {  # 重点分野：(分野名, 単元, 規則)。単元が None なら全単元を文字列で探す
    '代謝': [
        ('酵素反応', ['CEL-04'], None),
        ('呼吸', ['MET-02'], None),
        ('光合成', ['MET-03'], None),
        ('ATP合成', None, r'ATP\s*合成|電子伝達|化学浸透|プロトン|H\^?\+?\s*の濃度勾配'),
        ('反応速度と環境条件', ['CEL-04', 'MET-02', 'MET-03'], r'反応速度|温度|pH|基質濃度|光の強さ|CO_?2\s*濃度|限定要因|光飽和|光補償'),
    ],
    '遺伝情報': [
        ('DNA複製', ['GEN-01'], None),
        ('転写・翻訳', ['GEN-03'], None),
        ('遺伝子発現調節', ['GEN-04'], None),
        ('遺伝子組換え', ['GEN-05'], r'組換え|ベクター|プラスミド|制限酵素|リガーゼ|形質転換'),
        ('PCR・塩基配列解析', None, r'PCR|電気泳動|塩基配列を(決定|解析|調べ)|サンガー|ジデオキシ|プライマー'),
    ],
    '発生': [
        ('減数分裂', None, r'減数分裂'),
        ('受精', ['DEV-01'], None),
        ('胚発生', ['DEV-02'], None),
        ('誘導', ['DEV-03'], r'誘導|形成体|オーガナイザー'),
        ('発生における遺伝子発現', None, r'ホメオ|Hox|ビコイド|ナノス|母性効果|母性因子|分節遺伝子|ギャップ遺伝子|ペアルール|ABC\s*モデル'),
    ],
    '体内環境・神経': [
        ('血糖濃度調節', None, r'血糖'),
        ('免疫', ['HOM-05'], None),
        ('腎臓', None, r'腎臓|ネフロン|原尿|再吸収|イヌリン|糸球体'),
        ('神経', ['RES-02'], None),
        ('筋収縮', ['RES-03'], None),
    ],
    '植物': [
        ('光合成', ['MET-03'], None),
        ('蒸散', None, r'蒸散|気孔'),
        ('植物ホルモン', ['PLA-01'], None),
        ('光屈性', None, r'屈性|屈曲'),
        ('光周性', None, r'光周|花芽|フロリゲン|限界暗期|短日|長日'),
    ],
    '生態・進化': [
        ('個体群', None, r'個体群|密度効果|成長曲線|標識再捕獲|区画法'),
        ('生存曲線', None, r'生存曲線|生命表'),
        ('種間関係', None, r'種間競争|競争|捕食|被食|相利|共生|寄生|ニッチ|生態的地位|すみわけ|食いわけ'),
        ('物質生産', None, r'純生産|総生産|生産構造|物質生産|現存量|成長量'),
        ('物質循環', None, r'窒素循環|炭素循環|物質循環|窒素固定|硝化|脱窒'),
        ('集団遺伝', None, r'ハーディ|遺伝子頻度|対立遺伝子の頻度|遺伝子プール|遺伝的浮動|びん首'),
        ('系統樹', None, r'系統樹|分子系統|分岐'),
    ],
}


def blocks_text(blocks):
    out = []
    for b in blocks:
        if b['type'] == 'text':
            out.append(b['tex'])
        elif b['type'] == 'parts':
            out += [it['tex'] for it in b['items']]
    return '\n'.join(out)


def fig_refs(blocks):
    refs = []
    for b in blocks:
        if b['type'] == 'figure':
            refs.append(b['ref'])
        elif b['type'] == 'parts':
            for it in b['items']:
                refs += it.get('figures', [])
    return refs


def mentions_figure(text):
    t = RE_FIG_REF_IGNORE.sub('', text)
    return bool(RE_FIG_REF.search(t))


RE_SELECT = re.compile(r'選ぶ\{([^{}]*)\}=([0-9,]+)')
RE_LABEL = re.compile(r'(?:^|\n|\\\\|　|\s)([ア-コ])[　 ]')


def _tokens(opt):
    opt = re.sub(r'[（(][^）)]*[）)]', '', opt)
    return [t for t in re.split(r'[のがをとはにでへもや、，。．\s]+', opt) if len(t) >= 3]


def wrong_options(p, q, s):
    """(誤りの選択肢の数, そのうち解説が触れている数)。選択肢がわからなければ (0, 0)"""
    total = covered = 0
    for pt in p['answer']['parts']:
        for m in RE_SELECT.finditer(pt.get('grading', '')):
            opts = m.group(1).split('|')
            ok = {int(x) for x in m.group(2).split(',') if x}
            for i, o in enumerate(opts, 1):
                if i in ok:
                    continue
                total += 1
                if any(t in s for t in _tokens(o)):
                    covered += 1
    if total:
        return total, covered
    labels = []
    for x in RE_LABEL.findall(q):
        if x not in labels:
            labels.append(x)
    if len(labels) < 3:
        return 0, 0
    ans = ' '.join(pt.get('tex', '') for pt in p['answer']['parts'])
    right = set(re.findall(r'[ア-コ]', ans))
    for x in labels:
        if x in right:
            continue
        total += 1
        if re.search(x + r'\s*[：:は　 ，,、）)…→]|[（(]' + x + r'[）)]', s):
            covered += 1
    return total, covered


RE_NUM = re.compile(r'^-?\d+(\.\d+)?$')


def num_series(q):
    """本文の TeX の表に、数値の並び（見出しの行か列が数値4つ以上で、値も数値4つ以上）があるか。グラフにできる候補"""
    def cell(c):
        return re.sub(r'\\[a-zA-Z]+|[{}$~]|\\,', '', c).strip()
    for m in re.finditer(r'\\begin\{array\}\{[^}]*\}(.*?)\\end\{array\}', q, re.S):
        grid = [[cell(c) for c in l.replace('\\hline', '').split('&')] for l in re.split(r'\\\\', m.group(1)) if l.strip()]
        if not grid:
            continue
        w = len(grid[0])
        cols = list(zip(*[g for g in grid if len(g) == w]))
        head_row = sum(1 for c in grid[0][1:] if RE_NUM.match(c)) >= 4
        head_col = bool(cols) and sum(1 for c in cols[0][1:] if RE_NUM.match(c)) >= 4
        val_row = any(sum(1 for c in g[1:] if RE_NUM.match(c)) >= 4 for g in grid[1:])
        val_col = any(sum(1 for c in col[1:] if RE_NUM.match(c)) >= 4 for col in cols[1:])
        if (head_row and val_row) or (head_col and val_col):
            return True
    return False


def origin_of(p):
    r = p.get('rights') or {}
    if r.get('origin') == 'original':
        return '自作'
    return {'entrance-exam': '入試由来', 'olympiad': 'オリンピック由来', 'commercial-workbook': '問題集由来'}.get(r.get('sourceKind'), 'その他')


def analyse(p):
    q = blocks_text(p['statement']['blocks'])
    sols = p['solutions']
    main = sols[0]
    s = blocks_text(main['blocks'])
    s_all = '\n'.join(blocks_text(x['blocks']) for x in sols)
    ps = plain(s)
    fm = set(p['format'])
    nparts = sum(len(b['items']) for b in p['statement']['blocks'] if b['type'] == 'parts') or 1
    figs = p.get('figures', [])
    q_refs, s_refs = fig_refs(p['statement']['blocks']), [r for x in sols for r in fig_refs(x['blocks'])]
    r = {
        'id': p['id'], 'unit': p['unit'], 'field': p['field'], 'level': p['level'],
        'origin': origin_of(p), 'format': '+'.join(p['format']), 'parts': nparts,
        'sol_chars': len(ps),
        'sol_chars_per_part': round(len(ps) / nparts),
        'sol_blocks': sum(len(x['blocks']) for x in sols),
        'sol_kinds': '+'.join(x['kind'] for x in sols),
        'has_alt': any(x['kind'] == 'alt' for x in sols),
        'has_note': any(x['kind'] == 'note' for x in sols),
        'has_idea': bool(p.get('idea')),
        'has_learn': bool(p.get('learn')),
        'n_concepts': len(p.get('concepts') or []),
        'n_laws': len(p.get('laws') or []),
        'n_misc': len(p.get('misconceptions') or []),
        'fig_q': sum(1 for f in figs if f['role'] in ('question', 'both')),
        'fig_a': sum(1 for f in figs if f['role'] in ('answer', 'both')),
        'fig_in_solution': bool(s_refs),
        'graph_fig': any(f['kind'] in ('graph', 'table') or f['format'] == 'plot-json' for f in figs),
        'q_mentions_fig': mentions_figure(q),
        's_mentions_fig': mentions_figure(s_all),
        'reason': bool(RE_REASON.search(s)),
    }
    # 問題文が図・グラフに触れているのに図が無い（表は本文の中に TeX の表で書かれていることが多いので、表の言及は本文に表が無いときだけ数える）
    has_table = bool(re.search(r'\\begin\{(array|tabular)', q))
    q_noref = q if not has_table else re.sub(r'表\s*\d?|次の表|下の表|右の表', '', q)
    r['q_mentions_fig'] = mentions_figure(q_noref)
    r['fig_missing'] = r['q_mentions_fig'] and not r['fig_q']
    # そのうち「図」をはっきり指している（図がないと解けない可能性が高い）もの
    r['fig_missing_explicit'] = r['fig_missing'] and bool(re.search(r'（図）|\(図\)|図\s*\d|下図|右図|左図|上図|次の図|図[のにでは]', RE_FIG_REF_IGNORE.sub('', q_noref)))
    r['sol_fig_unbacked'] = r['s_mentions_fig'] and not figs         # 解説が図に触れているのに図が無い
    # 誤答の分析：選択肢がわかる問題で、誤りの選択肢のうち解説が触れているものの割合
    wo, wc = wrong_options(p, q, s_all)
    r['wrong_opts'], r['wrong_covered'] = wo, wc
    r['needs_wrong'] = wo > 0
    r['wrong_analysis'] = wo > 0 and wc / wo >= 0.75
    # 実験条件・対照
    r['needs_exp'] = 'experiment' in fm and bool(RE_EXP_Q.search(q))
    # グラフ・表の読み取り
    r['num_series'] = num_series(q)
    r['needs_graph'] = bool(RE_GRAPH_Q.search(RE_FIG_REF_IGNORE.sub('', q)))
    # しくみの説明・実験条件の説明・グラフの読み取りの説明があるかは、文字列の規則では判定できなかった
    # （見本 36問との照合で見逃しが多い。docs/explanation-audit.md）。対象の問題数だけを数え、中身は読んで判定する
    # 解説が薄い：小問1つあたりの文字数が少ない（難易度ごとの基準。目安）
    thin_at = [40, 60, 80, 100, 120, 120][p['level']]
    r['thin'] = r['sol_chars_per_part'] < thin_at
    # 概念・法則との接続（公開データで出る「確かめる概念」は確認済み・自動の結びつきのうち弱いもの以外）
    r['connected'] = r['n_concepts'] > 0 or r['n_laws'] > 0
    r['q_text'] = q
    r['s_text'] = s
    r['topic'] = p.get('topic', '')
    r['tags'] = ' '.join(p.get('tags') or [])
    return r


def load_published():
    idx = json.loads((ROOT / 'data' / 'index.json').read_text())
    ids = {e['id'] for e in idx['problems']}
    out = []
    for f in sorted(CONTENT.glob('problems/*/*/problem.json')):
        p = json.loads(f.read_text())
        if p['id'] in ids:
            out.append(p)
    missing = ids - {p['id'] for p in out}
    if missing:
        sys.exit(f'data/index.json にあって content/ に無い問題：{sorted(missing)[:5]}')
    return out


def focus_members(rows):
    res = {}
    for area, subs in FOCUS.items():
        for name, units, rx in subs:
            pat = re.compile(rx) if rx else None
            mem = []
            for r in rows:
                in_unit = units is None or r['unit'] in units
                if not in_unit:
                    continue
                if pat and not pat.search(r['q_text'] + r['topic'] + r['tags']):
                    continue
                mem.append(r)
            res[(area, name)] = mem
    return res


def rate(rows, key, base=None):
    base_rows = [r for r in rows if (r[base] if base else True)]
    if not base_rows:
        return None, 0
    return sum(1 for r in base_rows if r[key]) / len(base_rows), len(base_rows)


def summarize(rows):
    def med(xs):
        return round(statistics.median(xs)) if xs else 0
    S = {'n': len(rows)}
    S['sol_present'] = sum(1 for r in rows if r['sol_chars'] > 0)
    S['sol_chars_median'] = med([r['sol_chars'] for r in rows])
    S['sol_chars_q'] = [round(x) for x in statistics.quantiles([r['sol_chars'] for r in rows], n=4)]
    for k in ['has_alt', 'has_note', 'has_idea', 'has_learn', 'fig_in_solution', 'graph_fig', 'fig_missing', 'fig_missing_explicit', 'sol_fig_unbacked',
              'reason', 'thin', 'connected']:
        S[k] = sum(1 for r in rows if r[k])
    S['with_fig'] = sum(1 for r in rows if r['fig_q'] or r['fig_a'])
    S['sol_blocks_1'] = sum(1 for r in rows if r['sol_blocks'] == 1)
    S['needs_wrong'] = sum(1 for r in rows if r['needs_wrong'])
    S['wrong_analysis'] = sum(1 for r in rows if r['wrong_analysis'])
    S['needs_exp'] = sum(1 for r in rows if r['needs_exp'])
    S['needs_graph'] = sum(1 for r in rows if r['needs_graph'])
    S['num_series'] = sum(1 for r in rows if r['num_series'])
    S['by_level'] = {}
    for lv in range(6):
        rr = [r for r in rows if r['level'] == lv]
        if rr:
            S['by_level'][LEVEL_NAME[lv]] = {'n': len(rr), 'median_chars': med([r['sol_chars'] for r in rr]),
                                            'median_per_part': med([r['sol_chars_per_part'] for r in rr]),
                                            'median_parts': med([r['parts'] for r in rr]),
                                            'thin': sum(1 for r in rr if r['thin'])}
    S['by_origin'] = {}
    for o in sorted({r['origin'] for r in rows}):
        rr = [r for r in rows if r['origin'] == o]
        S['by_origin'][o] = {'n': len(rr), 'median_chars': med([r['sol_chars'] for r in rr]),
                             'idea': sum(1 for r in rr if r['has_idea']), 'thin': sum(1 for r in rr if r['thin']),
                             'fig_missing': sum(1 for r in rr if r['fig_missing'])}
    S['by_unit'] = {}
    for u in sorted({r['unit'] for r in rows}):
        rr = [r for r in rows if r['unit'] == u]
        def pct(need, got):
            b = [r for r in rr if r[need]] if need else rr
            return (sum(1 for r in b if r[got]), len(b))
        S['by_unit'][u] = {'n': len(rr), 'median_chars': med([r['sol_chars'] for r in rr]),
                           'thin': sum(1 for r in rr if r['thin']),
                           'with_fig': sum(1 for r in rr if r['fig_q'] or r['fig_a']),
                           'fig_missing': sum(1 for r in rr if r['fig_missing']),
                           'needs_graph': sum(1 for r in rr if r['needs_graph']),
                           'needs_exp': sum(1 for r in rr if r['needs_exp']),
                           'num_series': sum(1 for r in rr if r['num_series']),
                           'wrong': pct('needs_wrong', 'wrong_analysis'),
                           'own': sum(1 for r in rr if r['origin'] == '自作'),
                           'levels': dict(collections.Counter(LEVEL_NAME[r['level']] for r in rr))}
    S['focus'] = {}
    for (area, name), mem in focus_members(rows).items():
        S['focus'][f'{area}/{name}'] = {
            'n': len(mem), 'median_chars': med([r['sol_chars'] for r in mem]),
            'with_fig': sum(1 for r in mem if r['fig_q'] or r['fig_a']),
            'fig_missing': sum(1 for r in mem if r['fig_missing']),
            'needs_graph': sum(1 for r in mem if r['needs_graph']),
            'needs_exp': sum(1 for r in mem if r['needs_exp']),
            'num_series': sum(1 for r in mem if r['num_series']),
            'own': sum(1 for r in mem if r['origin'] == '自作'),
            'thin': sum(1 for r in mem if r['thin']),
            'levels': dict(collections.Counter(LEVEL_NAME[r['level']] for r in mem)),
        }
    return S


CSV_COLS = ['id', 'unit', 'level', 'origin', 'format', 'parts', 'sol_chars', 'sol_chars_per_part', 'sol_blocks', 'sol_kinds',
            'has_idea', 'has_learn', 'n_concepts', 'n_laws', 'n_misc', 'wrong_opts', 'wrong_covered', 'fig_q', 'fig_a', 'graph_fig', 'q_mentions_fig', 'fig_missing', 'fig_missing_explicit',
            'sol_fig_unbacked', 'reason', 'needs_wrong', 'wrong_analysis',
            'needs_exp', 'needs_graph', 'num_series', 'thin', 'connected']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--csv')
    ap.add_argument('--json')
    ap.add_argument('--sample', type=int, help='単元ごとに N 問ずつ、見本の候補を ID 順の決まった位置から出す')
    a = ap.parse_args()
    rows = [analyse(p) for p in load_published()]
    if a.sample:
        for u in sorted({r['unit'] for r in rows}):
            rr = sorted([r for r in rows if r['unit'] == u], key=lambda r: r['id'])
            step = max(1, len(rr) // a.sample)
            for r in rr[::step][:a.sample]:
                print(r['id'])
        return
    S = summarize(rows)
    if a.csv:
        with open(a.csv, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(CSV_COLS)
            for r in rows:
                w.writerow([int(r[c]) if isinstance(r[c], bool) else r[c] for c in CSV_COLS])
    if a.json:
        Path(a.json).write_text(json.dumps(S, ensure_ascii=False, indent=1))
    if not a.csv and not a.json:
        print(json.dumps(S, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
