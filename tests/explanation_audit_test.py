#!/usr/bin/env python3
"""tools/explanation_audit.py の規則の確認（問題データは読むだけで、変更しないこと）"""
import hashlib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import explanation_audit as E  # noqa: E402

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def prob(q, s, fmt=('choice',), grading='', ans='', figs=(), level=1, parts=None):
    blocks = [{'type': 'text', 'tex': q}]
    if parts:
        blocks.append({'type': 'parts', 'items': [{'id': str(i + 1), 'tex': t} for i, t in enumerate(parts)]})
    return {'id': 'T-1', 'unit': 'CEL-01', 'field': 'CEL', 'level': level, 'format': list(fmt),
            'statement': {'blocks': blocks},
            'answer': {'parts': [{'id': 'main', 'tex': ans, 'grading': grading}]},
            'solutions': [{'id': 'main', 'kind': 'main', 'blocks': [{'type': 'text', 'tex': s}]}],
            'figures': list(figs), 'rights': {'origin': 'original'}, 'concepts': [], 'laws': []}


# 選ぶ{…} の誤りの選択肢に解説が触れているか
p = prob('例を選べ。', 'フィンチは適応放散、腕と胸びれは相同器官。',
         grading='選ぶ{ガラパゴス諸島のフィンチ|フクロモモンガとモモンガ|ヒトの腕とクジラの胸びれ|ウマの指の数}=2')
r = E.analyse(p)
check(r['wrong_opts'] == 3 and r['wrong_covered'] == 2, f'選ぶ：誤りの選択肢 3・触れた 2 のはず（{r["wrong_opts"]}, {r["wrong_covered"]}）')
check(not r['wrong_analysis'], '2/3 は 0.75 未満なので誤答の分析ありにしない')

# ア〜エの記号の選択肢
p = prob('次から選べ。\nア　A である　イ　B である　ウ　C である　エ　D である', 'ア：誤り。イ：正しい。ウは C ではない。エ：D ではない。', ans='イ')
r = E.analyse(p)
check(r['wrong_opts'] == 3 and r['wrong_covered'] == 3 and r['wrong_analysis'], f'記号の選択肢：3/3 のはず（{r["wrong_opts"]}, {r["wrong_covered"]}）')

# 図への言及：合図・クロマトグラフィー・図示は図の参照ではない。（図）は参照
for q, want in [('合図は光である。', False), ('ペーパークロマトグラフィーで分けた。', False), ('図示しない部分', False),
                ('炭素の対応を示す（図）。', True), ('図 1 のように', True)]:
    r = E.analyse(prob(q, 'x', fmt=('qa',)))
    check(r['q_mentions_fig'] == want, f'図への言及の判定：{q} → {want} のはず')
r = E.analyse(prob('図 1 のように', 'x', fmt=('qa',)))
check(r['fig_missing'] and r['fig_missing_explicit'], '図 1 を参照して図が無ければ「図が無い（明示）」')
r = E.analyse(prob('図 1 のように', 'x', fmt=('qa',), figs=[{'id': 'q-fig', 'role': 'question', 'kind': 'diagram', 'format': 'svg'}]))
check(not r['fig_missing'], '図があれば「図が無い」にしない')
# 本文に TeX の表があれば「表 1」は満たされている
r = E.analyse(prob('表 1 に示す。\\[\\begin{array}{c|c} a & 1\\end{array}\\]', 'x', fmt=('qa',)))
check(not r['fig_missing'], '本文に表があれば表の参照で「図が無い」にしない')

# 読む文字数は TeX の命令を数えない
check(len(E.plain('\\textbf{(1)} $\\ce{CO2}$ が出る')) == len('(1)CO2が出る'), '読む文字数の数え方')

# 実データで動き、content/ を変えない
before = {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in (ROOT / 'content').rglob('*.json')}
if (ROOT / 'data' / 'index.json').exists():
    rows = [E.analyse(p) for p in E.load_published()]
    S = E.summarize(rows)
    check(S['n'] == len(rows) and S['n'] > 0, '公開中の問題を集計できる')
after = {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in (ROOT / 'content').rglob('*.json')}
check(before == after, 'content/ が変わってはいけない')

if fails:
    print('\n'.join('✗ ' + f for f in fails))
    sys.exit(1)
print('✓ explanation_audit：規則と読み取り専用を確認')
