#!/usr/bin/env python3
"""図がなくて公開できなかった問題（quality.status が draft）に、図を足して公開する。

  python3 tools/add_figures.py apply <下書き.json> …   下書きの図と本文を problem.json に反映する（まだ公開しない）
  python3 tools/add_figures.py release <問題ID> …      反映して確かめた問題を公開する（確認中の台帳に足す）
  python3 tools/add_figures.py status                  進み具合

下書き（private/figs/drafts/<ID>.json。公開しない）：
  {"id": "...",
   "figures": [{"id": "q-fig", "role": "question", "kind": "graph", "alt": "…", "caption": "…"(任意), "width": 420(任意)}],
   "statement": {"blocks": [... {"type": "figure", "ref": "q-fig", "placement": "block"} ...]},
   "note": "どんな図を作ったか（図が要らないときは figures を [] にして、なぜ要らないか）",
   ── ここから任意 ──
   "answer": {...}, "solutions": [...], "idea": {...}, "topic": "...", "minutes": 10, "format": [...],
   "concepts": [...], "tags": [...], "misconceptions": [...], "laws": [...],
   "fixed": "図に合わせて本文・答え・解説を直したときの説明",
   "changed": "類似の点検で C（似すぎ）だった問題を作り直したときの説明（参考元の名前は書かない）"}
図のファイルは private/figs/svg/<ID>/<図ID>.svg に置く（tools/figlib.py で書く）。

反映すると：図を問題のフォルダに写す／provenance.revisions に図の作成の記録を足す／
rights.review を「確認中（provisional）」にして、類似の点検の結果と図の作成を note に書き足す／
quality.checks.figures を 'auto'（AI が描いた図）にする。C の問題は作り直しの記録（tools/rewrite_similar.py と同じ）も足す。
公開（quality.status を published にし、content/rights/provisional.json に足す）は release でする。
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import rewrite_similar as RS  # noqa: E402

TODAY = '2026-12-31'
BY = 'Claude（claude-opus-5-5）・図がなくて公開できなかった問題の図の作成（人の確認なし）'
OPTIONAL = ('answer', 'solutions', 'idea', 'topic', 'minutes', 'format', 'concepts', 'tags', 'misconceptions', 'laws')
JNAME = {'A': 'A 問題なし', 'B': 'B 要注意', 'C': 'C 似すぎ'}
DRAFTS = ROOT / 'private' / 'figs'


def text_of(blocks):
    return [b for b in blocks if b.get('type') != 'figure']


def refs(blocks):
    out = []
    for b in blocks:
        if b.get('type') == 'figure':
            out.append(b['ref'])
        for it in b.get('items', []):
            out += it.get('figures', [])
    return out


def apply(files):
    J = RS.judgments()
    for f in files:
        dr = json.loads(Path(f).read_text())
        pid = dr['id']
        path = RS.find(pid)
        d = json.loads(path.read_text())
        if d['quality']['status'] == 'published' and not any(r.get('by') == BY for r in d['provenance'].get('revisions', [])):
            raise SystemExit(f'{pid}: すでに公開中の問題')
        j = J.get(pid)
        if j not in JNAME:
            raise SystemExit(f'{pid}: 類似の点検の結果がない')
        bad = [k for k in dr if k not in OPTIONAL + ('id', 'figures', 'statement', 'note', 'fixed', 'changed')]
        if bad:
            raise SystemExit(f'{pid}: 変えてはいけない項目がある：{bad}')
        if not dr.get('note') or 'figures' not in dr:
            raise SystemExit(f'{pid}: 図（figures。要らないときは []）か、どんな図か・なぜ要らないか（note）がない')
        if j == 'C' and not dr.get('changed'):
            raise SystemExit(f'{pid}: 類似の点検で C の問題は作り直す（changed に何を変えたかを書く）')
        if j != 'C':
            if dr.get('changed'):
                raise SystemExit(f'{pid}: C でない問題に changed がある（直しは fixed に書く）')
            touched = [k for k in OPTIONAL if k in dr and dr[k] != d.get(k)]
            if (touched or text_of(dr['statement']['blocks']) != text_of(d['statement']['blocks'])) and not dr.get('fixed'):
                raise SystemExit(f'{pid}: 本文や答えを変えたのに、説明（fixed）がない：{touched or ["statement"]}')
        q_refs = refs(dr['statement']['blocks'])
        s_refs = [r for s in dr.get('solutions', d['solutions']) for r in refs(s['blocks'])]
        figs = []
        for fg in dr['figures']:
            fid = fg['id']
            src = DRAFTS / 'svg' / pid / f'{fid}.svg'
            if not src.exists():
                raise SystemExit(f'{pid}: 図のファイル {src.relative_to(ROOT)} がない')
            if fid not in q_refs + s_refs:
                raise SystemExit(f'{pid}: 図 {fid} が本文・解説のどこからも参照されていない')
            shutil.copyfile(src, path.parent / f'{fid}.svg')
            e = {k: fg[k] for k in ('id', 'role', 'kind', 'alt', 'caption', 'width') if k in fg}
            e['format'] = 'svg'
            e['src'] = f'{fid}.svg'
            figs.append(e)
        keep = {x.name for x in path.parent.iterdir()} - {'problem.json'} - {e['src'] for e in figs}
        for name in keep:   # 前に反映した図で、今回使わないもの
            if name.endswith('.svg'):
                (path.parent / name).unlink()
        d['figures'] = figs
        d['statement'] = dr['statement']
        for k in OPTIONAL:
            if k in dr:
                d[k] = dr[k]
        revs = d['provenance'].setdefault('revisions', [])
        if j == 'C':
            note = '元の問題に似すぎていた（類似の点検で C）ため、題材・設定・数値・設問の流れを変えて作り直した：' + dr['changed']
            revs[:] = [r for r in revs if r.get('by') != RS.BY] + [{'date': TODAY, 'by': RS.BY, 'note': note}]
        if figs:
            note = '図を作った（問題文と数値から AI が描いた。元の問題の図は見ていない）：' + dr['note']
        else:
            note = '図がなくても解けることを確かめた：' + dr['note']
        note += f'。{dr["fixed"]}' if dr.get('fixed') else ''
        revs[:] = [r for r in revs if r.get('by') != BY] + [{'date': TODAY, 'by': BY, 'note': note}]
        rv = d['rights'].setdefault('review', {})
        rv['status'] = 'provisional'
        base = rv.get('note', '').split('。2026-12-31')[0]
        rv['note'] = base + f'。2026-12-31 元の問題との類似の AI 点検（2026-12-30）：{JNAME[j]}'
        if j == 'C':
            rv['note'] += '。2026-12-31 作り直した（似すぎだった構成・題材・数値を変えた。人の確認なし）'
        rv['note'] += ('。2026-12-31 図を作って公開（図は AI が問題文から描いた。人の確認なし）' if figs
                       else '。2026-12-31 図がなくても解けることを確かめて公開（人の確認なし）')
        d['quality']['checks']['figures'] = 'auto'   # AI が描いた図（人の確認は human）
        d['quality']['checks'].pop('ai', None)
        RS.write(path, d)
        print('反映', pid, j)


def release(ids):
    p = ROOT / 'content' / 'rights' / 'provisional.json'
    P = json.loads(p.read_text())
    have = set(P['ids'])
    done = []
    for pid in ids:
        path = RS.find(pid)
        d = json.loads(path.read_text())
        if not any(r.get('by') == BY for r in d['provenance'].get('revisions', [])):
            raise SystemExit(f'{pid}: 図の作成の記録がない')
        d['quality']['status'] = 'published'
        RS.write(path, d)
        if pid not in have:
            P['ids'].append(pid)
        done.append(pid)
    P['ids'].sort()
    tag = '2026-12-31 利用者の判断：図がなくて公開していなかった問題も、図を作ったら類似の点検の結果（A・B は公開、C は作り直して公開）に従って確認中として公開する。図を作った問題だけをこの台帳に足した。'
    if tag not in P['decision']:
        P['decision'] += '\n' + tag
    p.write_text(json.dumps(P, ensure_ascii=False, indent=1) + '\n')
    print(f'公開した {len(done)}問（確認中の台帳 {len(P["ids"])}問）')


def status():
    n = {'draft': 0, 'applied': 0, 'released': 0}
    for f in sorted((ROOT / 'content' / 'problems').glob('*/*/problem.json')):
        d = json.loads(f.read_text())
        mine = any(r.get('by') == BY for r in d['provenance'].get('revisions', []))
        if d['quality']['status'] != 'published':
            n['applied' if mine else 'draft'] += 1
        elif mine:
            n['released'] += 1
    print(f'図待ち {n["draft"]}問・図を反映して未公開 {n["applied"]}問・公開 {n["released"]}問')


if __name__ == '__main__':
    cmd, *args = sys.argv[1:] or ['status']
    {'apply': apply, 'release': release, 'status': lambda a: status()}[cmd](args)
