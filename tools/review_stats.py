#!/usr/bin/env python3
"""確認の結果（tools/review/ で書き出した JSON）から、確認の手間と結果の割合を集計する

    python3 tools/review_stats.py review-2026-12-20-名前.json [ほかの結果…] [--rest 791] [--csv 出力.csv] [--findings-csv 指摘.csv]

出すもの：確認した問題数、1問あたりの時間（中央値・平均。画面を表示していた時間）、
  内容の修正が要る割合、公開できない（書き直し・使わない）割合、確認済み（公開の条件を満たした）割合、
  確認の途中（条件がそろわない）割合、判断に迷った割合、概念の結びつきを変えた割合、
  残り（--rest、既定は確認中として公開中の問題数）を同じ手間で確認したときの見込み時間。
あわせて、単元別・参考元の種類別（入試・オリンピック…）の内容修正率・公開不可率・迷った割合を出す。
--csv で1問1行の記録（ID・単元・参考元の種類・確認の点数・時間・各確認・結果）を書き出す。
時間は確認の画面が自動で記録したもの2種類：操作のあった時間（2分以上操作が無い間は数えない）と、表示していた時間
（別の窓で元の資料を読んでいた時間も含む）。前者は下限、後者は上限に近い参考値で、実際の確認時間は直接測っていない。見込みは両者の中央値の幅で出す。
数は記録から数えたもので、少ない数の割合は大きくぶれる（確認した数をあわせて出す）。
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_lib import load_problems, load_provisional, load_withheld  # noqa: E402

CHECKS = ('source', 'originality', 'license', 'approved')
COMPARE = ('statement', 'numbers', 'figures', 'choices', 'setup')


def cleared(r):
    orig = r.get('originality') and all((r.get('compared') or {}).get(k) for k in COMPARE)
    return bool(r.get('approved')) and ((bool(r.get('source')) and bool(orig)) or bool(r.get('license')))


def stats(decs):
    rows = [d for dec in decs for d in dec['decisions'].values()]
    n = len(rows)
    if not n:
        return {'n': 0}
    mins = [d['ms'] / 60000 for d in rows if d.get('ms')]
    walls = [d['wall'] / 60000 for d in rows if d.get('wall')]
    r = [d.get('rights') or {} for d in rows]
    pct = lambda k: round(100 * k / n, 1)   # noqa: E731
    out = {
        'n': n,
        'minutes_median': round(statistics.median(mins), 1) if mins else None,
        'minutes_mean': round(statistics.mean(mins), 1) if mins else None,
        'timed': len(mins),
        'wall_median': round(statistics.median(walls), 1) if walls else None,
        'wall_mean': round(statistics.mean(walls), 1) if walls else None,
        'content_fix_pct': pct(sum(1 for d in rows if (d.get('content') or {}).get('status') == 'fix')),
        'content_hold_pct': pct(sum(1 for d in rows if (d.get('content') or {}).get('status') == 'hold')),
        'findings': sum(len((d.get('content') or {}).get('findings') or []) for d in rows),
        'findings_by_severity': {k: sum(1 for d in rows for x in (d.get('content') or {}).get('findings') or [] if x.get('severity') == k) for k in ('重大', '中', '軽微')},
        'unpublishable_pct': pct(sum(1 for x in r if x.get('outcome') in ('needs-rewrite', 'rejected'))),
        'cleared_pct': pct(sum(1 for x in r if x.get('outcome') not in ('needs-rewrite', 'rejected') and cleared(x))),
        'partial_pct': pct(sum(1 for x in r if x.get('outcome') not in ('needs-rewrite', 'rejected') and not cleared(x) and any(x.get(k) for k in CHECKS))),
        'unsure_pct': pct(sum(1 for d in rows if d.get('unsure'))),
        'concept_changed_pct': pct(sum(1 for d in rows if d.get('add') or any(v in ('needs-fix', 'weak') for v in (d.get('concepts') or {}).values()))),
    }
    return out


def breakdown(decs, meta, key):
    """key（unit・source）ごとの 件数・内容修正率・公開不可率・迷った割合"""
    groups = {}
    for dec in decs:
        for pid, d in dec['decisions'].items():
            g = meta.get(pid, {}).get(key, '?')
            x = groups.setdefault(g, [0, 0, 0, 0])
            x[0] += 1
            x[1] += (d.get('content') or {}).get('status') == 'fix'
            x[2] += (d.get('rights') or {}).get('outcome') in ('needs-rewrite', 'rejected')
            x[3] += bool(d.get('unsure'))
    return {g: {'n': x[0], 'fix': round(100 * x[1] / x[0]), 'unpub': round(100 * x[2] / x[0]), 'unsure': round(100 * x[3] / x[0])}
            for g, x in sorted(groups.items(), key=lambda kv: -kv[1][0])}


def write_csv(path, decs, meta):
    import csv
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['ID', '単元', '参考元の種類', '確認の点数', '分（操作）', '分（表示）', '内容の判定', '内容の指摘数', '最も重い指摘', *CHECKS, *[f'比較:{k}' for k in COMPARE], '結果', '内容', '迷った', '確認した人', '日付', 'メモ'])
        for dec in decs:
            for pid, d in dec['decisions'].items():
                r, m = d.get('rights') or {}, meta.get(pid, {})
                w.writerow([pid, m.get('unit', ''), m.get('source', ''), m.get('risk', ''), round(d.get('ms', 0) / 60000, 1), round(d.get('wall', 0) / 60000, 1),
                            (d.get('content') or {}).get('status', ''), len((d.get('content') or {}).get('findings') or []),
                            next((k for k in ('重大', '中', '軽微') if any(x.get('severity') == k for x in (d.get('content') or {}).get('findings') or [])), ''),
                            *[int(bool(r.get(k))) for k in CHECKS], *[int(bool((r.get('compared') or {}).get(k))) for k in COMPARE],
                            r.get('outcome') or ('確認済み' if cleared(r) else '途中' if any(r.get(k) for k in CHECKS) else ''),
                            (d.get('content') or {}).get('status', ''), int(bool(d.get('unsure'))), dec.get('by', ''), dec.get('date', ''),
                            ' / '.join(x for x in ((r.get('note') or ''), ((d.get('content') or {}).get('note') or '')) if x)])


def write_findings_csv(path, decs, meta):
    """内容の指摘を1件1行で（AI の事前点検との突き合わせに使う。docs/ai-check-comparison.md）"""
    import csv
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['ID', '単元', '参考元の種類', '内容の判定', '指摘の番号', '該当箇所', '種類', '重大度', '根拠', '修正が必要', '全体のメモ・保留の理由', '確認した人', '日付'])
        for dec in decs:
            for pid, d in dec['decisions'].items():
                c, m = d.get('content') or {}, meta.get(pid, {})
                fs = c.get('findings') or [{}]
                for i, x in enumerate(fs, 1):
                    w.writerow([pid, m.get('unit', ''), m.get('source', ''), c.get('status', ''), i if x else '', x.get('part', ''), x.get('kind', ''),
                                x.get('severity', ''), x.get('basis', ''), ('1' if x.get('fix', True) else '0') if x else '', c.get('note', ''), dec.get('by', ''), dec.get('date', '')])


def main(argv):
    skip = {argv[i + 1] for i, a in enumerate(argv) if a in ('--rest', '--csv', '--findings-csv') and i + 1 < len(argv)}
    files = [a for a in argv if not a.startswith('--') and a not in skip]
    if not files:
        print(__doc__)
        return 0
    decs = [json.loads(Path(f).read_text(encoding='utf-8')) for f in files]
    rest = int(argv[argv.index('--rest') + 1]) if '--rest' in argv else len(load_provisional() - load_withheld())
    s = stats(decs)
    if not s['n']:
        print('確認した問題がありません')
        return 0
    print(f'確認した問題 {s["n"]}問（時間の記録あり {s["timed"]}問）')
    if s['minutes_median'] is not None:
        print(f'  1問あたり（操作のあった時間）中央値 {s["minutes_median"]}分・平均 {s["minutes_mean"]}分')
    if s['wall_median'] is not None:
        print(f'  1問あたり（表示していた時間。別の窓で資料を読んだ時間を含む）中央値 {s["wall_median"]}分・平均 {s["wall_mean"]}分')
    print(f'  内容の修正が要る {s["content_fix_pct"]}%／内容の判断を保留 {s["content_hold_pct"]}%／公開できない（書き直し・使わない）{s["unpublishable_pct"]}%')
    print(f'  内容の指摘 {s["findings"]}件（重大 {s["findings_by_severity"]["重大"]}・中 {s["findings_by_severity"]["中"]}・軽微 {s["findings_by_severity"]["軽微"]}）')
    print(f'  確認済み（公開の条件を満たした）{s["cleared_pct"]}%／確認の途中 {s["partial_pct"]}%')
    print(f'  判断に迷った {s["unsure_pct"]}%／概念の結びつきを変えた {s["concept_changed_pct"]}%')
    lo, hi = s['minutes_median'], s['wall_median'] or s['minutes_median']
    if lo:
        a, b = rest * lo / 60, rest * max(lo, hi) / 60
        rng = f'約 {a:.0f}' + (f'〜{b:.0f}' if round(b) > round(a) else '')
        print(f'  残り {rest}問を同じ手間（中央値）で確認すると {rng} 時間（1日2時間なら {a / 2:.0f}' + (f'〜{b / 2:.0f}' if round(b / 2) > round(a / 2) else '') + ' 日）')
    from review_bundle import risk
    from content_lib import load_knowledge
    unit_name = {u['key']: u['name'] for u in load_knowledge()['taxonomy']['units']}
    kind = {'entrance-exam': '大学入試', 'olympiad': '生物学オリンピック', 'commercial-workbook': '市販問題集', 'textbook': '教科書・図説', 'other': 'その他', 'none': '自作'}
    meta = {p['id']: {'unit': unit_name.get(p['unit'], p['unit']), 'source': kind.get((p.get('rights') or {}).get('sourceKind', ''), ''),
                      'risk': risk(p, p.get('rights'))[0]} for _, p in load_problems()}
    for key, title in (('source', '参考元の種類別'), ('unit', '単元別')):
        print(f'  {title}（件数・内容修正・公開不可・迷った）：')
        for g, x in breakdown(decs, meta, key).items():
            print(f'    {g}：{x["n"]}問・{x["fix"]}%・{x["unpub"]}%・{x["unsure"]}%')
    if '--csv' in argv:
        write_csv(argv[argv.index('--csv') + 1], decs, meta)
        print(f'  1問1行の記録：{argv[argv.index("--csv") + 1]}')
    if '--findings-csv' in argv:
        write_findings_csv(argv[argv.index('--findings-csv') + 1], decs, meta)
        print(f'  内容の指摘（1件1行）：{argv[argv.index("--findings-csv") + 1]}')
    if s['n'] < 30:
        print('  ※ 確認した数が少ないので、割合は大きくぶれます')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
