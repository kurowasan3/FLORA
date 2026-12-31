#!/usr/bin/env python3
"""元の問題に似すぎていた（類似の点検で C）問題を、作り直した内容に置き換える。

  python3 tools/rewrite_similar.py apply <下書き.json> …     下書きを problem.json に反映する
  python3 tools/rewrite_similar.py release <問題ID> …         作り直して確かめた問題を、公開対象から外す台帳から外す
  python3 tools/rewrite_similar.py status                     作り直しの進み具合

下書き（private/rewrite/drafts/<ID>.json。公開しない）は、置き換える部分だけを書く：
  {"id": "...", "topic": "...", "minutes": 12, "format": [...], "statement": {...}, "answer": {...},
   "solutions": [...], "idea": {...}, "concepts": [...], "tags": [...], "misconceptions": [...], "laws": [...],
   "changed": "元の問題から何を変えたか（参考元の名前は書かない）"}
変えないもの：問題 ID・単元・分野・科目・難易度・出典の種類（rights の origin・sourceKind など）・学習記録。
反映すると、provenance.revisions に作り直しの記録を足し、rights.review.note に書き足す。
前の内容に対する AI の点検の記録（quality.checks.ai）は、内容が変わったので外す。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TODAY = '2026-12-31'
BY = 'Claude（claude-opus-5-5）・元の問題との類似の点検で C（似すぎ）だった類題の作り直し（人の確認なし）'
KEYS = ('topic', 'minutes', 'format', 'statement', 'answer', 'solutions', 'idea', 'concepts', 'tags', 'misconceptions', 'laws')
FIXED = ('id', 'schema', 'field', 'unit', 'course', 'level', 'examStyle', 'rights', 'quality', 'provenance', 'figures', 'learn')


def find(pid):
    hits = list((ROOT / 'content' / 'problems').glob(f'*/{pid}/problem.json'))
    if len(hits) != 1:
        raise SystemExit(f'{pid}: problem.json が見つからない')
    return hits[0]


def write(path, d):
    path.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n')


def judgments():
    return json.loads((ROOT / 'reviews' / 'similarity-2026-12' / 'flora.json').read_text())['results']


def apply(files):
    J = judgments()
    for f in files:
        dr = json.loads(Path(f).read_text())
        pid = dr['id']
        if J.get(pid) != 'C':
            raise SystemExit(f'{pid}: 類似の点検で C ではない（{J.get(pid)}）')
        bad = [k for k in dr if k not in KEYS + ('id', 'changed')]
        if bad:
            raise SystemExit(f'{pid}: 変えてはいけない項目がある：{bad}')
        if not dr.get('changed'):
            raise SystemExit(f'{pid}: 何を変えたか（changed）がない')
        path = find(pid)
        d = json.loads(path.read_text())
        before = {k: d.get(k) for k in FIXED}
        for k in KEYS:
            if k in dr:
                d[k] = dr[k]
        if 'figures' in d and d['figures'] and 'statement' in dr:
            raise SystemExit(f'{pid}: 図のある問題は、図も合わせて作り直す必要がある')
        revs = d['provenance'].setdefault('revisions', [])
        note = '元の問題に似すぎていた（類似の点検で C）ため、題材・設定・数値・設問の流れを変えて作り直した：' + dr['changed']
        if not any(r.get('by') == BY for r in revs):
            revs.append({'date': TODAY, 'by': BY, 'note': note})
        else:
            for r in revs:
                if r.get('by') == BY:
                    r.update({'date': TODAY, 'note': note})
        rv = d['rights'].setdefault('review', {})
        tag = f'。{TODAY} 作り直した（似すぎだった構成・題材・数値を変えた。人の確認なし）'
        if tag.strip('。') not in rv.get('note', ''):
            rv['note'] = rv.get('note', '') + tag
        d['quality']['checks'].pop('ai', None)
        after = {k: d.get(k) for k in FIXED if k not in ('rights', 'quality', 'provenance')}
        assert all(before[k] == after[k] for k in after), pid
        write(path, d)
        print('反映', pid)


def release(ids):
    J = judgments()
    p = ROOT / 'content' / 'rights' / 'withheld.json'
    W = json.loads(p.read_text())
    done = set()
    for pid in ids:
        d = json.loads(find(pid).read_text())
        ok = J.get(pid) == 'C' and any(r.get('by') == BY for r in d['provenance'].get('revisions', []))
        if not ok:
            raise SystemExit(f'{pid}: 作り直しの記録がない')
        done.add(pid)
    W['ids'] = [x for x in W['ids'] if x not in done]
    p.write_text(json.dumps(W, ensure_ascii=False, indent=1) + '\n')
    print(f'台帳から外した {len(done)}問（台帳に残り {len(W["ids"])}問）')


def status():
    J = judgments()
    W = set(json.loads((ROOT / 'content' / 'rights' / 'withheld.json').read_text())['ids'])
    redone = released = 0
    for pid, j in J.items():
        if j != 'C':
            continue
        d = json.loads(find(pid).read_text())
        if d['quality']['status'] != 'published':
            continue
        r = any(x.get('by') == BY for x in d['provenance'].get('revisions', []))
        redone += r
        released += r and pid not in W
    print(f'作り直した {redone}問・公開した {released}問・台帳に残る {len(W)}問')


if __name__ == '__main__':
    cmd, *args = sys.argv[1:] or ['status']
    {'apply': apply, 'release': release, 'status': lambda a: status()}[cmd](args)
