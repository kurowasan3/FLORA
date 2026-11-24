#!/usr/bin/env python3
"""問題管理表（Excel）の「問題一覧」から、1問1フォルダの item.json を作る（import_items.py の入力）

    python3 tools/sheet_to_items.py FLORA問題管理表.xlsx <出力フォルダ> [--figs <SVG のあるフォルダ>]

  ・記入例の行（メモが「記入例」で始まる）と、ID の無い行は飛ばす。
  ・問題図・解答図の列（<ID>/problem.svg など）は、--figs のフォルダに同じ相対パスの SVG があればコピーする。
    無ければパスだけ item.json に書く（import_items.py が非公開にする）。
"""
import json
import shutil
import sys
from pathlib import Path

COLS = {'ID': 'id', '分野': 'field', '単元・テーマ': 'theme', '難易度': 'difficulty', '想定時間(分)': 'time_min',
        '問題文（LaTeX）': 'problem', '答え': 'answer', '解答・解説': 'solution', '核となるアイデア': 'core',
        'タグ': 'tags', '出題形式': 'format', '問題図': 'problem_fig', '解答図': 'solution_fig', '頻出度': 'frequency'}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    import openpyxl
    wb = openpyxl.load_workbook(argv[0], read_only=True, data_only=True)
    rows = list(wb['問題一覧'].iter_rows(values_only=True))
    col = {h: i for i, h in enumerate(rows[0]) if h}
    out = Path(argv[1])
    figs = Path(argv[argv.index('--figs') + 1]) if '--figs' in argv else None
    n = 0
    for r in rows[1:]:
        pid = r[col['ID']]
        if not pid or str(r[col.get('メモ', 0)] or '').startswith('記入例'):
            continue
        pid = str(pid).strip()
        it = {}
        for h, k in COLS.items():
            if h in col and r[col[h]] not in (None, ''):
                v = r[col[h]]
                it[k] = v.strip() if isinstance(v, str) else v
        d = out / pid
        d.mkdir(parents=True, exist_ok=True)
        for k in ('problem_fig', 'solution_fig'):
            if it.get(k):
                rel = Path(it[k])
                name = rel.name
                if figs and (figs / rel).exists():
                    shutil.copy(figs / rel, d / name)
                it[k] = name
        (d / 'item.json').write_text(json.dumps(it, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        n += 1
    print(f'{n}問の item.json を {out} に書きました')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
