#!/usr/bin/env python3
"""人による確認のための束（reports/review/*.json）を作る。確認の画面は tools/review/index.html

    python3 tools/review_bundle.py [--filter provisional|withheld|unreviewed|draft|all] [--unit CEL-04] [--limit 50]
                                   [--order risk|id] [--out reports/review/<名前>.json]

並べ方（--order、既定は risk）：
  risk … 元の問題に依拠しやすい特徴の多い順（同じ点数の中では単元を順に回す）（確認の優先順位を決めるための目安。権利の判断そのものではない）
         数値の表・データ（array・tabular・多数の数値）、図、元の問題をもとにした（based-on。難関類題より近い）、長い問題文、
         実験・データを読む形式（experiment・calc）。どの特徴で点が付いたかを束に書く
  id   … 問題 ID の順

束に入るもの（1問ごと）：問題文・答え・解説（HTML）、出典・権利（rights）と参考元（private/sources.json。手元だけ）、
概念の結びつきとその状態、ほかの概念の候補（tools/link_concepts.py の点数）、補強問題になっている誤概念。
束は reports/（git に入れない）に書く：参考元の名前を含むため。
確認の結果は画面から JSON で書き出し、tools/apply_review.py で content/ に反映する（docs/review.md）。
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_lib import CONTENT, ROOT, load_knowledge, load_problems  # noqa: E402
from build_data import answer_html, blocks_html  # noqa: E402
import link_concepts as LC  # noqa: E402
import rights_lib as RL  # noqa: E402


def arg(argv, k, default=None):
    return argv[argv.index(k) + 1] if k in argv else default


def risk(p, r):
    """元の問題に依拠しやすい特徴（確認の順番を決める目安）→ (点数, 理由)"""
    st = ' '.join(b.get('tex', '') + ' '.join(it.get('tex', '') for it in b.get('items', [])) for b in p['statement']['blocks'])
    sc, why = 0, []
    if re.search(r'\\begin\{(array|tabular)\}', st):
        sc += 3; why.append('数値の表')
    nums = len(re.findall(r'\d+(?:\.\d+)?', st))
    if nums >= 12:
        sc += 2; why.append(f'数値が多い（{nums}）')
    if p['figures']:
        sc += 2; why.append('図')
    if (r or {}).get('relation') == 'based-on':
        sc += 2; why.append('元の問題をもとに作成')
    if len(st) >= 400:
        sc += 1; why.append('長い問題文')
    if set(p['format']) & {'experiment', 'calc'}:
        sc += 1; why.append('実験・計算')
    return sc, why


def main(argv):
    flt = arg(argv, '--filter', 'provisional')
    unit = arg(argv, '--unit')
    limit = int(arg(argv, '--limit', '50'))
    K = load_knowledge()
    concepts = K['concepts']
    by_id = {c['id']: c for c in concepts}
    tax = K['taxonomy']
    unit_field = {u['key']: u['field'] for u in tax['units']}
    unit_name = {u['key']: u['name'] for u in tax['units']}
    hub_of = {}
    for c in concepts:
        if c['kind'] == 'topic':
            hub_of.setdefault(c['unit'], c['id'])
    src_path = ROOT / 'private' / 'sources.json'
    sources = json.loads(src_path.read_text(encoding='utf-8'))['sources'] if src_path.exists() else {}
    remedy_of = {}
    for m in K['misconceptions']:
        for pid in m['remedy']:
            remedy_of.setdefault(pid, []).append({'id': m['id'], 'wrong': m['wrong'], 'right': m['right'],
                                                  'status': m.get('remedyStatus', {}).get(pid, 'auto')})
    items = []
    probs = load_problems()
    if arg(argv, '--order', 'risk') == 'risk':
        # 同じ点数の中では単元を順に回す（最初の束が1つの単元に偏らないように）
        sc = {p['id']: risk(p, p.get('rights'))[0] for _, p in probs}
        seen = {}
        rank = {}
        for _, p in sorted(probs, key=lambda dp: (-sc[dp[1]['id']], dp[1]['id'])):
            k = (sc[p['id']], p['unit'])
            rank[p['id']] = seen.get(k, 0)
            seen[k] = rank[p['id']] + 1
        probs = sorted(probs, key=lambda dp: (-sc[dp[1]['id']], rank[dp[1]['id']], dp[1]['unit']))
    for d, p in probs:
        rv = (p.get('rights') or {}).get('review', {}).get('status', 'unreviewed')
        if flt == 'provisional' and rv != 'provisional':
            continue
        if flt == 'unreviewed' and rv != 'unreviewed':
            continue
        if flt == 'withheld' and p['id'] not in K['withheld']:
            continue
        if flt == 'provisional' and p['id'] in K['withheld']:
            continue
        if flt == 'draft' and p['quality']['status'] == 'published':
            continue
        if unit and p['unit'] != unit:
            continue
        ctx = {'id': p['id'], 'unknown': set()}
        sc = LC.score(p, concepts, unit_field)
        cst = p.get('conceptStatus', {})
        cands = [{'id': cid, 'name': by_id[cid]['name'], 'score': round(s, 1)}
                 for cid, (s, _) in sorted(sc.items(), key=lambda kv: -kv[1][0]) if cid not in p['concepts']][:8]
        items.append({
            'id': p['id'], 'unit': p['unit'], 'unitName': unit_name[p['unit']], 'level': p['level'], 'topic': p.get('topic', ''),
            'status': p['quality']['status'], 'human': bool(p['quality']['checks'].get('human')),
            'statement': blocks_html(p['statement']['blocks'], ctx),
            'answer': answer_html(p['answer']['parts'], ctx),
            'solution': '<br class="p">'.join(blocks_html(s['blocks'], ctx) for s in p['solutions']),
            'idea': (p.get('idea') or {}).get('tex', ''),
            'rights': p.get('rights'), 'source': sources.get(p['id'], ''),
            'publishBlock': RL.publish_block(p, K['provisional'], K['withheld']),
            'risk': dict(zip(('score', 'why'), risk(p, p.get('rights')))),
            'concepts': [{'id': c, 'name': by_id[c]['name'], 'status': cst.get(c, 'auto'),
                          'score': round(sc.get(c, (0,))[0], 1)} for c in p['concepts'] if c in by_id],
            'candidates': cands,
            'remedyFor': remedy_of.get(p['id'], []),
        })
        if len(items) >= limit:
            break
    out = Path(arg(argv, '--out', str(ROOT / 'reports' / 'review' / f'{flt}{"-" + unit if unit else ""}.json')))
    out.parent.mkdir(parents=True, exist_ok=True)
    bundle = {'schema': 'flora.review-bundle/1', 'filter': flt, 'unit': unit,
              'allConcepts': [{'id': c['id'], 'name': c['name'], 'unit': c['unit']} for c in concepts],
              'origins': RL.ORIGIN_NAME, 'reviews': RL.REVIEW_NAME, 'items': items}
    out.write_text(json.dumps(bundle, ensure_ascii=False) + '\n', encoding='utf-8')
    rel = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f'{len(items)}問の確認用の束を書きました：{rel}')
    print(f'  確認の画面：python3 -m http.server 8000 を実行して http://localhost:8000/tools/review/?b={rel}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
