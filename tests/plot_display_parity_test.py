#!/usr/bin/env python3
"""「表で見る」の表示の規則が、描画側（js/problem/plot.js の tableHTML）と検査側（tools/plot_lib.py の display_rows）で
同じであることを確かめる。同じグラフを両方に渡し、表のセルの文字列を1つずつ比べる。"""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import plot_lib as PL  # noqa: E402

JS = r"""
import fs from 'fs';
import { tableHTML } from '%s';
const specs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = specs.map(sp => {
  const html = tableHTML(sp, '');
  return [...html.matchAll(/<tr><th scope="row">([^<]*)<\/th>(.*?)<\/tr>/g)]
    .map(m => [m[1], ...[...m[2].matchAll(/<td>([^<]*)<\/td>/g)].map(x => x[1])]);
});
process.stdout.write(JSON.stringify(out));
""" % (ROOT / 'js' / 'problem' / 'plot.js').as_uri()


def spec(series):
    return {'schema': 'flora-plot/1', 'schematic': False,
            'x': {'label': 'x', 'unit': 'u', 'scale': 'linear', 'min': -1e9, 'max': 1e9},
            'y': {'label': 'y', 'unit': 'u', 'scale': 'linear', 'min': -1e9, 'max': 1e9},
            'series': [{'id': f's{i}', 'label': f'系列{i}', 'mark': 'circle', 'line': 'none', 'source': {'kind': 'table'}, 'points': pts}
                       for i, pts in enumerate(series)]}


cases = [
    spec([[[1, 4], [2, 14], [5, 50], [10, 80]]]),                                  # 整数
    spec([[[0, -2.0], [0.5, -1.4], [1, 0.0], [2, 8.5]]]),                         # 負数・小数・末尾の 0
    spec([[[0, 0.5], [1, 0.25], [2, 1.0], [3, 2.1]]]),                            # 異なる小数桁
    spec([[[2.5, -82], [5, -73], [140, 0]], [[2.5, 1.25], [10, 3]]]),             # 系列で x が違う（—）
    spec([[[0.001, 1e-3], [1e5, 123456.789], [-3, -0.0001]]]),                    # 小さい数・大きい数
    spec([[[1, 0.1 + 0.2], [2, 1 / 3], [3, 2.675]]]),                             # 2進数の丸め誤差が出やすい数
]
rnd = random.Random(20261219)
for _ in range(60):
    n = rnd.randint(1, 4)
    xs = sorted(rnd.sample([round(v * 0.5, 1) for v in range(-20, 60)], 6))
    ser = []
    for _ in range(n):
        d = rnd.choice([0, 1, 2, 3])
        pts = [[x, round(rnd.uniform(-500, 500), d)] for x in xs if rnd.random() < 0.85]
        ser.append(pts or [[xs[0], 0]])
    cases.append(spec(ser))

with tempfile.TemporaryDirectory() as t:
    sp, js = Path(t) / 'specs.json', Path(t) / 'run.mjs'
    sp.write_text(json.dumps(cases))
    js.write_text(JS)
    r = subprocess.run(['node', str(js), str(sp)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr)
        sys.exit(1)
    js_rows = json.loads(r.stdout)

fails = []
for i, (c, jr) in enumerate(zip(cases, js_rows)):
    _, pr = PL.display_rows(c)
    if pr != jr:
        fails.append(f'例 {i}：plot.js {jr[:3]} と plot_lib {pr[:3]} が違う')
if fails:
    print('\n'.join('✗ ' + f for f in fails[:10]))
    sys.exit(1)
print(f'✓ 「表で見る」の表示：描画側と検査側の文字列が {len(cases)} 例すべてで一致（整数・小数・負数・末尾の 0・桁の混在・欠けた値・丸め誤差）')
