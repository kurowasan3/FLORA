#!/usr/bin/env python3
"""移行（v0.3・2026-12）：content/concepts.json（37の単元の要の概念）→ content/knowledge/concepts/<分野>.json

    python3 tools/migrations/m2026_12_knowledge.py <下書きフォルダ>

  ・既存の概念 ID（37個）は変えない。名前・前提（requires → prerequisite の関係）は下書きの内容で上書きし、
    下書きに無い前提は関係として足す（失わない）。
  ・concepts.json の laws（概念 → 法則）は laws.json の concepts（法則 → 概念）と重なるので、
    laws.json の側に寄せて（足りない向きを補って）から消す。以後、概念と法則のつながりは laws.json だけが持つ。
  ・下書き（1概念1ブロックのテキスト。書式は下書きの先頭のコメント）を JSON にする。以後は JSON が正規データ。
  ・最後に content/concepts.json を消す。2回目以降は何もしない（content/concepts.json が無ければ終わる）。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
C = ROOT / 'content'
KINDS = {'topic', 'structure', 'molecule', 'process', 'function', 'principle', 'method', 'phenomenon', 'organism'}
STAGES = {'basic', 'bio', 'adv'}
RELS = {'prerequisite', 'part_of', 'located_in', 'performs', 'causes', 'regulates', 'transports', 'produces',
        'inhibits', 'activates', 'contrasts_with', 'related_to', 'is_a'}


def parse(text, src):
    out = []
    for block in re.split(r'\n\s*\n', text):
        lines = [l for l in block.strip().split('\n') if l.strip() and not l.startswith('#')]
        if not lines:
            continue
        head = [x.strip() for x in lines[0].split('|')]
        if len(head) != 7:
            raise SystemExit(f'{src}: 1行目の項目が7つではありません：{lines[0]}')
        cid, name, aliases, unit, kind, stage, imp = head
        assert re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', cid), cid
        assert kind in KINDS and stage in STAGES and imp in ('1', '2', '3'), lines[0]
        c = {'id': cid, 'name': name, 'aliases': [a.strip() for a in aliases.split(';') if a.strip()],
             'unit': unit, 'kind': kind, 'stage': stage, 'importance': int(imp), 'def': '', 'detail': '', 'exam': '',
             'relations': [], 'learn': []}
        for l in lines[1:]:
            tag, _, body = l.partition(' ')
            body = body.strip()
            if tag == 'D':
                c['def'] = body
            elif tag == 'X':
                c['detail'] = body
            elif tag == 'E':
                c['exam'] = body
            elif tag == 'R':
                for r in body.split():
                    t, _, to = r.partition(':')
                    assert t in RELS, (cid, r)
                    c['relations'].append({'type': t, 'to': to})
            elif tag == 'L':
                c['learn'] = body.split()
            else:
                raise SystemExit(f'{src} {cid}：知らない行 {l}')
        for k in ('exam', 'detail'):
            if not c[k]:
                del c[k]
        if not c['learn']:
            del c['learn']
        out.append(c)
    return out


def main(argv):
    old_p = C / 'concepts.json'
    if not old_p.exists():
        print('移行済みです（content/concepts.json がありません）')
        return 0
    if not argv:
        print(__doc__)
        return 1
    draft = Path(argv[0])
    old = {c['id']: c for c in json.loads(old_p.read_text(encoding='utf-8'))['concepts']}
    tax = json.loads((C / 'taxonomy.json').read_text(encoding='utf-8'))
    units = {u['key']: u for u in tax['units']}
    by_field = {}
    for f in sorted(draft.glob('*.txt')):
        for c in parse(f.read_text(encoding='utf-8'), f.name):
            assert c['unit'] in units, (c['id'], c['unit'])
            by_field.setdefault(units[c['unit']]['field'], []).append(c)
    allc = {c['id']: c for cs in by_field.values() for c in cs}
    # 既存の 37 概念：すべて下書きにあること。前提は関係に残す
    missing = [k for k in old if k not in allc]
    if missing:
        raise SystemExit(f'下書きに既存の概念がありません：{missing}')
    for k, o in old.items():
        c = allc[k]
        have = {r['to'] for r in c['relations'] if r['type'] == 'prerequisite'}
        for r in o['requires']:
            if r not in have:
                c['relations'].append({'type': 'prerequisite', 'to': r})
    # 法則とのつながりを laws.json に寄せる
    lp = C / 'laws.json'
    laws = json.loads(lp.read_text(encoding='utf-8'))
    lid = {x['id']: x for x in laws['laws']}
    for k, o in old.items():
        for x in o['laws']:
            if k not in lid[x]['concepts']:
                lid[x]['concepts'].append(k)
    lp.write_text(json.dumps(laws, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    # 書き出し
    kd = C / 'knowledge' / 'concepts'
    kd.mkdir(parents=True, exist_ok=True)
    for field, cs in by_field.items():
        cs.sort(key=lambda c: (c['unit'], c['kind'] != 'topic'))
        (kd / f'{field}.json').write_text(json.dumps({'schema': 'flora.knowledge/1', 'field': field, 'concepts': cs},
                                                     ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    old_p.unlink()
    print(f'概念 {len(allc)}（既存 {len(old)}・新規 {len(allc) - len(old)}）を content/knowledge/concepts/ に書きました')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
