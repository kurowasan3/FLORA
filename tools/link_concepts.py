#!/usr/bin/env python3
"""問題と知識の地図の概念を結びつける（problem.json の concepts を作り直す）

    python3 tools/link_concepts.py            … 変更点を数えて表示するだけ（書き込まない）
    python3 tools/link_concepts.py --write    … problem.json の concepts を書き換える
    python3 tools/link_concepts.py --show ID  … 1問の点数の内訳を表示する

決まった手順（AI ではない）：
  ・概念の名前と別名（content/knowledge/concepts/）が、問題の「単元・テーマ」「タグ」「核となる考え方」「問題文」「答え・解説」に
    出てくるかを調べ、出てきた場所の重み（テーマ・タグ 4、核となる考え方 2、問題文 1、答え・解説 0.5）を足して点数にする。
  ・問題と同じ単元の概念は 2倍、同じ分野は 1倍、ほかの分野は 0.6倍（複合問題も拾う）。
  ・1文字の別名は使わない。2文字の別名は重みを半分にする（「受容体」と「受容器」の取り違えなどを減らす）。
  ・最長一致：別の概念のより長い語の一部として出てくる語は数えない（「フィードバック阻害」の中の「フィードバック」など）。
  ・別の分野の細かい概念は、点数 4.5 以上のときだけ付ける（同じ分野は 3 以上）。
  ・先頭は必ず問題の単元の要の概念（topic）。続けて点数 3 以上の概念を高い順に最大4つ。
  ・単元の要の概念（topic）どうしは、ほかの単元の要の概念も点数が 6 以上なら含める（複合問題）。
  ・手で作った問題（provenance.method が「問題管理表から取り込み」でないもの）は、もとの概念を残し、見つかった概念を足す。
  ・人が確認した結びつき（conceptStatus に書かれた概念：確認済み・要修正・関連性が低い）は消さない（自動で付け直しても残る）。
    自動で付けた結びつきは「自動推定」の候補であって、正しいと確かめたものではない（docs/knowledge-map.md）。

    python3 tools/link_concepts.py --write --only ID1,ID2  … 指定の問題だけ（取り込みのとき）
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_lib import CONTENT, load_concepts, load_problems  # noqa: E402

W = {'topic': 4, 'tags': 4, 'idea': 2, 'statement': 1, 'answer': 0.5}


def texts(p):
    def blocks(bs):
        out = []
        for b in bs:
            if b['type'] == 'text':
                out.append(b['tex'])
            elif b['type'] == 'parts':
                out += [it['tex'] for it in b['items']]
        return ' '.join(out)
    ans = ' '.join(pt.get('tex', '') for pt in p['answer']['parts']) + ' ' + ' '.join(blocks(s['blocks']) for s in p.get('solutions', []))
    return {'topic': p.get('topic', ''), 'tags': ' '.join(p.get('tags', [])), 'idea': (p.get('idea') or {}).get('tex', ''),
            'statement': blocks(p['statement']['blocks']), 'answer': ans}


def norm(s):
    s = re.sub(r'\$[^$]*\$', ' ', s)
    s = re.sub(r'\\[a-zA-Z]+', ' ', s)
    return s.replace('ー', 'ー')


def words_of(c):
    base = re.sub(r'（.*?）', '', c['name']).strip()
    ws = {base, c['name']} | set(c['aliases'])
    out = []
    for w in ws:
        w = w.strip()
        if len(w) <= 1:
            continue
        out.append((w, 0.5 if len(w) == 2 else 1.0))
    return out


_VOCAB = {}


def vocab(concepts):
    """すべての概念の語 → その語を持つ概念 ID（最長一致に使う）"""
    key = id(concepts)
    if key not in _VOCAB:
        v = {}
        for c in concepts:
            for w, _ in words_of(c):
                v.setdefault(w, set()).add(c['id'])
        _VOCAB[key] = v
    return _VOCAB[key]


def hits(text, w, owner, V):
    """語 w が text に、別の概念のより長い語の一部としてではなく出てくるか（最長一致）。
    例：「フィードバック阻害」の中の「フィードバック」、「促進拡散」の中の「拡散」は数えない"""
    i = text.find(w)
    while i >= 0:
        covered = False
        for lw, owners in V.items():
            if len(lw) <= len(w) or w not in lw or owner in owners:
                continue
            k = lw.find(w)
            while k >= 0:
                st = i - k
                if st >= 0 and text.startswith(lw, st):
                    covered = True
                    break
                k = lw.find(w, k + 1)
            if covered:
                break
        if not covered:
            return True
        i = text.find(w, i + 1)
    return False


def score(p, concepts, unit_field):
    T = {k: norm(v) for k, v in texts(p).items()}
    V = vocab(concepts)
    res = {}
    for c in concepts:
        sc, why = 0.0, []
        for w, ww in words_of(c):
            for k, wt in W.items():
                if w in T[k] and hits(T[k], w, c['id'], V):
                    sc += wt * ww
                    why.append(f'{k}:{w}')
        if not sc:
            continue
        mul = 2.0 if c['unit'] == p['unit'] else 1.0 if unit_field[c['unit']] == p['field'] else 0.6
        res[c['id']] = (sc * mul, why)
    return res


def link(p, concepts, by_id, hub_of, unit_field, manual):
    sc = score(p, concepts, unit_field)
    hub = hub_of[p['unit']]
    picked = [hub]
    ranked = sorted(sc.items(), key=lambda kv: -kv[1][0])
    for cid, (s, _) in ranked:
        if cid in picked:
            continue
        c = by_id[cid]
        if c['kind'] == 'topic':
            if s >= 6:
                picked.append(cid)
        elif s >= (4.5 if unit_field[c['unit']] != p['field'] else 3):   # 別の分野の細かい概念は、より確かなときだけ
            picked.append(cid)
        if len(picked) >= 5:
            break
    if manual:
        for c in p['concepts']:
            if c not in picked and c in by_id:
                picked.insert(1, c)
        picked = picked[:6]
    return picked, sc


def main(argv):
    concepts = load_concepts()
    by_id = {c['id']: c for c in concepts}
    tax = json.loads((CONTENT / 'taxonomy.json').read_text(encoding='utf-8'))
    unit_field = {u['key']: u['field'] for u in tax['units']}
    hub_of = {}
    for c in concepts:
        if c['kind'] == 'topic':
            hub_of.setdefault(c['unit'], c['id'])
    missing = [u for u in unit_field if u not in hub_of]
    if missing:
        raise SystemExit(f'単元の要の概念（kind: topic）が無い単元：{missing}')
    probs = load_problems()
    if '--show' in argv:
        pid = argv[argv.index('--show') + 1]
        for d, p in probs:
            if p['id'] == pid:
                manual = '問題管理表から取り込み' not in p['provenance']['method']
                picked, sc = link(p, concepts, by_id, hub_of, unit_field, manual)
                print(p['id'], p['topic'])
                print('今:', p['concepts'])
                print('新:', picked)
                for cid, (s, why) in sorted(sc.items(), key=lambda kv: -kv[1][0])[:12]:
                    print(f'  {s:5.1f} {cid}  {" ".join(why[:6])}')
        return 0
    changed = 0
    sizes = {}
    only = set(argv[argv.index('--only') + 1].split(',')) if '--only' in argv else None
    for d, p in probs:
        if only is not None and p['id'] not in only:
            continue
        manual = '問題管理表から取り込み' not in p['provenance']['method']
        picked, _ = link(p, concepts, by_id, hub_of, unit_field, manual)
        human = [c for c in p['concepts'] if c in p.get('conceptStatus', {})]
        picked = human + [c for c in picked if c not in human]
        sizes[len(picked)] = sizes.get(len(picked), 0) + 1
        if picked != p['concepts']:
            changed += 1
            if '--write' in argv:
                p['concepts'] = picked
                (d / 'problem.json').write_text(json.dumps(p, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(probs)}問のうち {changed}問の concepts が変わります{"（書き込みました）" if "--write" in argv else ""}。概念の数ごとの問題数：{dict(sorted(sizes.items()))}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
