#!/usr/bin/env python3
"""確認の結果（tools/review/ で書き出した JSON）から、確認の手間と結果の割合を集計する

    python3 tools/review_stats.py review-2026-12-20-名前.json [ほかの結果…] [--rest 791]

出すもの：確認した問題数、1問あたりの時間（中央値・平均。画面を表示していた時間）、
  内容の修正が要る割合、公開できない（書き直し・使わない）割合、確認済み（公開の条件を満たした）割合、
  確認の途中（条件がそろわない）割合、判断に迷った割合、概念の結びつきを変えた割合、
  残り（--rest、既定は確認中として公開中の問題数）を同じ手間で確認したときの見込み時間。
数は記録から数えたもので、少ない数の割合は大きくぶれる（確認した数をあわせて出す）。
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_lib import load_provisional, load_withheld  # noqa: E402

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
    r = [d.get('rights') or {} for d in rows]
    pct = lambda k: round(100 * k / n, 1)   # noqa: E731
    out = {
        'n': n,
        'minutes_median': round(statistics.median(mins), 1) if mins else None,
        'minutes_mean': round(statistics.mean(mins), 1) if mins else None,
        'timed': len(mins),
        'content_fix_pct': pct(sum(1 for d in rows if (d.get('content') or {}).get('status') == 'fix')),
        'unpublishable_pct': pct(sum(1 for x in r if x.get('outcome') in ('needs-rewrite', 'rejected'))),
        'cleared_pct': pct(sum(1 for x in r if x.get('outcome') not in ('needs-rewrite', 'rejected') and cleared(x))),
        'partial_pct': pct(sum(1 for x in r if x.get('outcome') not in ('needs-rewrite', 'rejected') and not cleared(x) and any(x.get(k) for k in CHECKS))),
        'unsure_pct': pct(sum(1 for d in rows if d.get('unsure'))),
        'concept_changed_pct': pct(sum(1 for d in rows if d.get('add') or any(v in ('needs-fix', 'weak') for v in (d.get('concepts') or {}).values()))),
    }
    return out


def main(argv):
    files = [a for a in argv if not a.startswith('--') and not (argv.index(a) > 0 and argv[argv.index(a) - 1] == '--rest')]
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
        print(f'  1問あたり 中央値 {s["minutes_median"]}分・平均 {s["minutes_mean"]}分')
    print(f'  内容の修正が要る {s["content_fix_pct"]}%／公開できない（書き直し・使わない）{s["unpublishable_pct"]}%')
    print(f'  確認済み（公開の条件を満たした）{s["cleared_pct"]}%／確認の途中 {s["partial_pct"]}%')
    print(f'  判断に迷った {s["unsure_pct"]}%／概念の結びつきを変えた {s["concept_changed_pct"]}%')
    if s['minutes_mean']:
        h = rest * s['minutes_mean'] / 60
        print(f'  残り {rest}問を同じ手間で確認すると 約 {h:.0f} 時間（1日2時間なら 約 {h / 2:.0f} 日）')
    if s['n'] < 30:
        print('  ※ 確認した数が少ないので、割合は大きくぶれます')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
