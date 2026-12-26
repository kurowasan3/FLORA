"""知識の地図のデータを作る（build_data.py から呼ぶ）

  data/kmap/index.json      … 全概念の一覧（検索・単元ごとの表示・習得状況の計算に使う。軽い）
  data/kmap/<分野>.json     … 分野ごとの概念の詳細（定義・説明・関係（両向き）・関連する問題・用語カード・図・アニメーション・
                               因果・系統樹・法則・誤概念）。開いた分野だけ読む

つながりの決め方（どれも content/ から決まった手順で計算し、ファイルには書かない＝二重に定義しない）：
  ・関係の逆向き（「これを前提とする概念」「構成要素」など）は、各概念の relations を反転して作る
  ・問題 … problem.json の concepts（公開している問題だけ）
  ・用語カード … 用語（括弧を除く）が概念の名前・別名と一致するもの
  ・図 … 図のピンの名前が概念の名前・別名と一致する図、と概念の learn に書いた図
  ・アニメーション・因果・系統樹 … 概念の learn に書いたもの、と段階名・節点名が名前・別名（3文字以上）と一致するもの
  ・法則 … laws.json の concepts、誤概念 … misconceptions.json の concepts
"""
import re

REL_ORDER = ['prerequisite', 'part_of', 'is_a', 'located_in', 'performs', 'causes', 'regulates', 'activates', 'inhibits',
             'produces', 'transports', 'contrasts_with', 'related_to']
SYMMETRIC = {'contrasts_with', 'related_to'}


def base_name(name):
    return re.sub(r'（.*?）', '', name).strip()


def names_of(c):
    return {c['name'], base_name(c['name'])} | set(c['aliases'])


def term_word(t):
    return re.sub(r'（.*?）|\(.*?\)', '', t['term']).strip()


def clean_label(s):
    return re.sub(r'\s+', '', str(s or ''))


def build_kmap(concepts, laws, miscs, index_entries, units, learn):
    """→ (index, {分野: 詳細}, {用語ID: [概念ID]})"""
    by_id = {c['id']: c for c in concepts}
    # 逆向きの関係
    incoming = {c['id']: [] for c in concepts}
    for c in concepts:
        for r in c['relations']:
            if r['to'] in incoming:
                incoming[r['to']].append({'type': r['type'], 'from': c['id'], **({'note': r['note']} if r.get('note') else {})})
    # 問題（公開分）
    probs = {c['id']: [] for c in concepts}
    confirmed = {c['id']: [] for c in concepts}   # 人が確認した結びつき（e['cv']）。それ以外は自動推定の候補
    for e in index_entries:
        for cid in e.get('c', []):
            if cid in probs:
                probs[cid].append(e['id'])
        for cid in e.get('cv', []):
            if cid in confirmed:
                confirmed[cid].append(e['id'])
    # 用語カード：完全一致
    word_to_concept = {}
    for c in concepts:
        for n in names_of(c):
            word_to_concept.setdefault(n, c['id'])
    term_links, terms_of = {}, {c['id']: [] for c in concepts}
    for t in learn['terms']:
        cid = word_to_concept.get(term_word(t)) or word_to_concept.get(t['term'])
        if cid:
            term_links[t['id']] = [cid]
            terms_of[cid].append(t['id'])
    # 学ぶのページ
    learn_of = {}
    for c in concepts:
        ls = list(c.get('learn', []))
        ns = {n for n in names_of(c) if len(n) >= 2}
        for d in learn['diagrams']:
            if any(p['label'] in ns or any(a in ns for a in p.get('alt', [])) for p in d['pins']) and f'labels/{d["id"]}' not in ls:
                ls.append(f'labels/{d["id"]}')
        long_ns = {n for n in ns if len(n) >= 3}
        for a in learn['anims']:
            if any(any(n in st['name'] for n in long_ns) for st in a['stages']) and f'anim/{a["id"]}' not in ls:
                ls.append(f'anim/{a["id"]}')
        for net in learn['causal']:
            if any(any(n in clean_label(x.get('label') or x.get('name')) for n in long_ns) for x in net['nodes']) and f'causal/{net["id"]}' not in ls:
                ls.append(f'causal/{net["id"]}')
        learn_of[c['id']] = ls
    laws_of = {c['id']: [x['id'] for x in laws if c['id'] in x['concepts']] for c in concepts}
    misc_of = {c['id']: [m['id'] for m in miscs if c['id'] in m['concepts']] for c in concepts}

    unit_field = {u['key']: u['field'] for u in units}
    index = []
    detail = {}
    for c in concepts:
        f = unit_field[c['unit']]
        index.append({'id': c['id'], 'n': c['name'], 'a': c['aliases'], 'u': c['unit'], 'k': c['kind'], 's': c['stage'],
                      'i': c['importance'],
                      # 前提と上位（part_of・is_a）だけは一覧にも入れる（未習得の前提・単元の図をすぐ描けるように）
                      'pre': [r['to'] for r in c['relations'] if r['type'] == 'prerequisite'],
                      'up': [r['to'] for r in c['relations'] if r['type'] in ('part_of', 'is_a')],
                      'np': len(probs[c['id']]), 'ts': terms_of[c['id']]})
        rel = sorted(c['relations'], key=lambda r: REL_ORDER.index(r['type']))
        inc = sorted(incoming[c['id']], key=lambda r: REL_ORDER.index(r['type']))
        detail.setdefault(f, []).append({
            'id': c['id'], 'name': c['name'], 'aliases': c['aliases'], 'unit': c['unit'], 'kind': c['kind'],
            'stage': c['stage'], 'importance': c['importance'], 'def': c['def'],
            **({'detail': c['detail']} if c.get('detail') else {}), **({'exam': c['exam']} if c.get('exam') else {}),
            'out': rel, 'in': inc, 'problems': probs[c['id']], 'confirmed': confirmed[c['id']], 'terms': terms_of[c['id']],
            'learn': learn_of[c['id']], 'laws': laws_of[c['id']], 'misconceptions': misc_of[c['id']],
        })
    return index, detail, term_links
