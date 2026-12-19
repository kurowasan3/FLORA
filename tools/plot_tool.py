#!/usr/bin/env python3
"""データからのグラフ（plot-json）の補助。
  python3 tools/plot_tool.py fill <グラフの JSON> <problem.json>   source から points を埋めて書き戻す
  python3 tools/plot_tool.py check <グラフの JSON> <problem.json> <図ID>   検査だけ（validate_content.py と同じ）
  python3 tools/plot_tool.py tables <problem.json>                 問題文の表を、番号・行・列つきで表示する
points を埋めても、検査（tools/plot_lib.py の check_spec）は表・式から独立に照合し直す。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plot_lib as PL  # noqa: E402


def main(argv):
    if len(argv) >= 3 and argv[0] == 'fill':
        sp, pp = Path(argv[1]), Path(argv[2])
        spec = PL.fill_points(json.loads(sp.read_text()), json.loads(pp.read_text()))
        sp.write_text(json.dumps(spec, ensure_ascii=False, indent=1) + '\n')
        print(f'{sp}：points を埋めました（{", ".join(f"{s["id"]} {len(s["points"])}点" for s in spec["series"])}）')
        return 0
    if len(argv) >= 4 and argv[0] == 'check':
        p = json.loads(Path(argv[2]).read_text())
        fig = next(f for f in p['figures'] if f['id'] == argv[3])
        errs, warns = PL.check_plot(Path(argv[1]), p, fig)
        for m in errs:
            print('✗', m)
        for m in warns:
            print('△', m)
        print('エラー', len(errs), '件、警告', len(warns), '件')
        return 1 if errs else 0
    if len(argv) >= 2 and argv[0] == 'tables':
        p = json.loads(Path(argv[1]).read_text())
        for i, (grid, why) in enumerate(PL.statement_tables(p)):
            print(f'表 {i}' + (f'：対象外（{why}）' if grid is None else ''))
            for r, row in enumerate(grid or []):
                print(f'  行 {r}: ' + ' | '.join(f'[{j}]{c}' for j, c in enumerate(row)))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
