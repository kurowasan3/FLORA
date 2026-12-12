#!/usr/bin/env python3
"""2026-12：すべての問題に出典・権利（rights）を書く（1回だけ実行した移行）

    python3 tools/migrations/m2026_12_rights.py <FLORA問題管理表.xlsx>

  ・問題管理表から取り込んだ問題：参考元から sourceKind（入試過去問・オリンピック・市販問題集…）を決め、
    origin は inspired（着想を得て AI が新しく書いた）、permission は unknown。
    「難関類題」は relation: variant、それ以外は relation: based-on。
    公開中だった問題は review: provisional（確認中として公開を継続。利用者の判断 2026-12-12）、非公開は unreviewed。
  ・FLORA の学ぶのデータから作った問題：origin original・permission not-needed。
  ・参考元の文字列は private/sources.json（git に入れない）へ。公開リポジトリには sourceKind だけを書く。
  ・公開を続ける問題の一覧を content/rights/provisional.json に書く（この台帳に無い問題は provisional にできない）。
問題 ID・本文は変えない。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from content_lib import CONTENT, ROOT  # noqa: E402
from rights_lib import classify_source  # noqa: E402

DATE = '2026-12-12'


def main(xlsx):
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    rows = list(wb['問題一覧'].iter_rows(values_only=True))
    col = {h: i for i, h in enumerate(rows[0]) if h}
    src = {str(r[col['ID']]).strip(): str(r[col['参考元（非公開）']] or '').strip() for r in rows[1:] if r[col['ID']]}
    ledger, provisional, n = {}, [], 0
    for f in sorted(CONTENT.glob('problems/*/*/problem.json')):
        p = json.loads(f.read_text(encoding='utf-8'))
        if 'rights' in p:
            continue
        imported = '問題管理表から取り込み' in p['provenance'].get('method', '')
        if imported:
            raw = src.get(p['id'], '')
            kind = classify_source(raw)
            rv = 'provisional' if p['quality']['status'] == 'published' else 'unreviewed'
            r = {'origin': 'inspired' if kind != 'none' else 'unknown', 'sourceKind': kind,
                 'relation': 'variant' if '難関類題' in raw else 'based-on',
                 'permission': 'unknown', 'modification': 'unknown',
                 'components': {'choices': 'original'},
                 'review': {'status': rv, 'date': DATE,
                            'note': '問題管理表の参考元から着想を得て AI が作成。元の問題との類似（文面・数値・図・設定）は未確認'}}
            if raw:
                ledger[p['id']] = raw
            if rv == 'provisional':
                provisional.append(p['id'])
        else:
            r = {'origin': 'original', 'sourceKind': 'none', 'permission': 'not-needed', 'modification': 'not-applicable',
                 'review': {'status': 'unreviewed', 'date': DATE, 'note': 'FLORA の学ぶのデータをもとに作成（外部の問題を参照していない）'}}
        # provenance の直後に置く（キーの順を保つ）
        out = {}
        for k, v in p.items():
            out[k] = v
            if k == 'provenance':
                out['rights'] = r
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        n += 1
    (CONTENT / 'rights').mkdir(exist_ok=True)
    (CONTENT / 'rights' / 'provisional.json').write_text(json.dumps({
        'schema': 'flora.rights-provisional/1', 'decided': DATE,
        'decision': '2026-12 の時点で公開していた、既存の問題から着想を得た問題は、人が確認するまで「確認中」として公開を続ける（利用者の判断）。'
                    'この台帳に問題を足してはいけない。確認が済んだら review を cleared か needs-rewrite に変える。',
        'ids': sorted(provisional)}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (ROOT / 'private').mkdir(exist_ok=True)
    (ROOT / 'private' / 'sources.json').write_text(json.dumps({'note': '問題ごとの参考元（公開しない。git に入れない）', 'sources': ledger},
                                                              ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{n}問に rights を書きました（確認中として公開継続 {len(provisional)}問、参考元の台帳 {len(ledger)}件）')


if __name__ == '__main__':
    main(sys.argv[1])
