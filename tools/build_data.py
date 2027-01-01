#!/usr/bin/env python3
"""正規データ（content/）→ アプリ用データ（data/）

    python3 tools/build_data.py [content フォルダ] [data フォルダ]

書き出すもの
  data/index.json        一覧（単元・問題の要約）。format = "flora.data/1"
  data/f-<単元ID>.json    本文（問題文・答え・解説の HTML と、図の情報）
  data/knowledge.json    概念・法則・誤概念
  data/learn.json        学ぶ（用語カード・図のラベル・アニメーション・因果関係・系統樹）。図の SVG は data/diagrams/
  data/search.json       検索用の索引
  data/collections.json  問題セット
  （content/choices.json：選択式の選択肢。tools/make_choices.mjs が作る。入力用の答えが合う問題だけ本文の ch に入れる）

頻出度（index の v。1=低・2=中・3=高。2 は書かない）：problem.json の value があればそれ、なければ自動判定
  （問題のタグ・確かめる概念が、問題集の中で何問に出てくるか。多いものほど入試で繰り返し問われる考え方とみなす。
   上位 30% を高、下位 25% を低）。
  data/assets/<問題ID>/  図のファイル（名前に中身のハッシュを付ける＝内容が変わればキャッシュも変わる）

本文の HTML では、図は <figure class="pfig" data-fig="図ID"></figure> の空の枠として置き、
アプリが表示するときに figs の情報で中身を入れる（解答用の図は答え合わせまで入れない）。
quality.status が "published" 以外の問題は出さない。
"""
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_lib import CONTENT, ROOT, load_bio, load_knowledge, load_problems, read  # noqa: E402
from kmap_lib import build_kmap  # noqa: E402
import rights_lib as RL  # noqa: E402
from biolib import propagate  # noqa: E402
from latex_html import WARN, render  # noqa: E402
import tags as TG  # noqa: E402

FORMAT = 'flora.data/1'
LEVELS = {0: '基礎', 1: '標準', 2: '入試基礎', 3: '入試標準', 4: '入試発展', 5: '生物探究'}   # Lemma と同じ6段階（数学探究 → 生物探究）


def esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def blocks_html(blocks, ctx):
    out = []
    for b in blocks:
        t = b['type']
        if t == 'text':
            out.append(render(b['tex'], ctx))
        elif t == 'figure':
            pl = b.get('placement', 'block')
            out.append(f'<figure class="pfig pl-{pl}" data-fig="{esc(b["ref"])}"></figure>')
        elif t == 'parts':
            items = []
            for it in b['items']:
                figs = ''.join(f'<figure class="pfig" data-fig="{esc(r)}"></figure>' for r in it.get('figures', []))
                items.append(f'<li value="{esc(re.sub(r"[^0-9]", "", it["id"]) or 1)}"><span class="lb">({esc(it["id"])})</span>'
                             f'{render(it["tex"], ctx)}{figs}</li>')
            out.append('<ol>' + ''.join(items) + '</ol>')
    return '<br class="p">'.join(x for x in out if x)


def answer_html(parts, ctx):
    if len(parts) == 1 and parts[0]['id'] == 'main':
        return render(parts[0]['tex'], ctx)
    sep = '　' if all(len(plain(p['tex'])) <= 24 for p in parts) else '<br class="p">'   # 長い答え（論述）は小問ごとに改行
    return sep.join(f'({p["id"]}) {render(p["tex"], ctx)}' for p in parts)


def grading_spec(parts):
    """小問ごとの入力用の答えを、js/answer.js の書式（1行1小問）にまとめる"""
    lines = []
    for p in parts:
        if 'grading' not in p:
            continue
        lines.append(p['grading'] if p['id'] == 'main' else f'({p["id"]}) {p["grading"]}')
    return '\n'.join(lines) if lines else None


def asset_name(path):
    h = hashlib.sha256(path.read_bytes()).hexdigest()[:8]
    return f'{path.stem}-{h}{path.suffix}'


def plain(tex):
    """検索用の平文：数式と命令を除く"""
    t = re.sub(r'\$[^$]*\$|\\\[.*?\\\]', ' ', str(tex or ''), flags=re.S)
    t = re.sub(r'\\[a-zA-Z]+', ' ', t)
    return re.sub(r'[{}\\&]', ' ', t)


def data_version(content, problem_dirs):
    h = hashlib.sha256()
    files = [content / n for n in ('taxonomy.json', 'laws.json', 'misconceptions.json', 'tags.json', 'choices.json', 'revisions.json')] \
        + sorted((content / 'knowledge').rglob('*.json')) + sorted((content / 'rights').glob('*.json'))
    files += sorted((content / 'bio').rglob('*.*'))
    files += sorted((content / 'collections').glob('*.json')) if (content / 'collections').exists() else []
    for d in problem_dirs:
        files += sorted(p for p in d.iterdir() if p.is_file() and not p.name.endswith('.fig.json'))
    for p in files:
        if p.exists():
            h.update(str(p.relative_to(content)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:12]


def auto_values(probs, cmap, provisional=frozenset(), withheld=frozenset()):
    """頻出度の自動判定：{問題ID: 1|2|3}"""
    from collections import Counter
    pub = [p for _, p in probs if p['quality']['status'] == 'published' and not RL.publish_block(p, provisional, withheld)]
    keys = {p['id']: {('t', TG.to_canonical(t, cmap)) for t in p.get('tags', [])} | {('c', c) for c in p['concepts']} for p in pub}
    freq = Counter(k for ks in keys.values() for k in ks)
    score = {pid: max((freq[k] for k in ks), default=0) for pid, ks in keys.items()}
    order = sorted(score.values())
    if not order:
        return {}
    hi = order[int(len(order) * 0.70)]
    lo = order[int(len(order) * 0.25)]
    return {pid: 3 if sc >= hi and sc > lo else 1 if sc < lo or sc == 0 else 2 for pid, sc in score.items()}


def build(content=CONTENT, out=ROOT / 'data'):
    content, out = Path(content), Path(out)
    K = load_knowledge(content)
    tax = K['taxonomy']
    probs = load_problems(content)
    version = data_version(content, [d for d, _ in probs])
    field_name = {f['key']: f['name'] for f in tax['fields']}
    field_order = {f['key']: f['order'] for f in tax['fields']}
    units = sorted(tax['units'], key=lambda u: (field_order[u['field']], u['order']))
    tagdict = TG.load(content)
    cmap = TG.canonical_map(tagdict) if tagdict else {}
    concept_name = {c['id']: c['name'] for c in K['concepts']}
    law_name = {x['id']: x['name'] for x in K['laws']}
    unknown = set()
    values = auto_values(probs, cmap, K['provisional'], K['withheld'])
    # 内容の版の台帳（tools/check_revisions.py。docs/content-revisions.md）：本質的に作り直した問題に、
    # 版 ep と作り直した時刻 rs（ミリ秒）を付ける。アプリは版より前の学習記録を旧版として残し、習熟・復習・統計に使わない
    rpath = content / 'revisions.json'
    revs = json.loads(rpath.read_text(encoding='utf-8')).get('problems', {}) if rpath.exists() else {}
    cpath = content / 'choices.json'
    choices = read(cpath) if cpath.exists() else {}

    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob('f-*.json'):
        old.unlink()
    if (out / 'assets').exists():
        shutil.rmtree(out / 'assets')

    index, bodies, search, hidden = [], {}, [], 0
    for d, p in probs:
        if p['quality']['status'] != 'published' or RL.publish_block(p, K['provisional'], K['withheld']):
            hidden += 1
            continue
        ctx = {'id': p['id'], 'unknown': unknown}
        e = {'id': p['id'], 'f': p['unit'], 'lv': p['level'], 'fm': p['format']}
        if p.get('minutes'):
            e['t'] = p['minutes']
        if p.get('topic'):
            e['th'] = p['topic']
        if p.get('course'):
            e['co'] = p['course']
        tg = list(dict.fromkeys(TG.to_canonical(t, cmap) for t in p.get('tags', [])))
        if tg:
            e['tg'] = tg
        # 概念との結びつき：関連性が低い・要修正と人が判断したものは使わない。cv は人が確認したもの（それ以外は自動推定の候補）
        cst = p.get('conceptStatus', {})
        cs = [c for c in p['concepts'] if cst.get(c) not in ('weak', 'needs-fix')]
        if cs:
            e['c'] = cs
        cv = [c for c in cs if cst.get(c) == 'confirmed']
        if cv:
            e['cv'] = cv
        if p['misconceptions']:
            e['m'] = p['misconceptions']
        if p['laws']:
            e['l'] = p['laws']
        if p.get('learn'):
            e['ln'] = p['learn']['page'] + ('/' + p['learn']['key'] if p['learn'].get('key') else '')
        if p['quality'].get('verified'):
            e['ok'] = 1
        # 内容の確認の状態（出典・権利とは別。公開の判定には使わない）：h＝人が確認済み、a＝AI が点検済み
        if p['quality']['checks'].get('human'):
            e['qc'] = 'h'
        elif p['quality']['checks'].get('ai'):
            e['qc'] = 'a'
        rv = revs.get(p['id'])
        if rv and rv.get('epoch', 1) > 1:
            e['ep'] = rv['epoch']
            e['rs'] = int(datetime.fromisoformat(rv['since'].replace('Z', '+00:00')).timestamp() * 1000)
        if RL.is_provisional(p, K['provisional']):
            e['rv'] = 'p'   # 出典の確認中（既存の問題から着想を得た問題。元の問題との類似を人がまだ確かめていない）
        v = p.get('value') or values.get(p['id'], 2)
        if v != 2:
            e['v'] = v
        # 図：ファイルを data/assets/<ID>/ に写し、本文からは ID で引く
        figs = {}
        for fg in p['figures']:
            info = {k: fg[k] for k in ('role', 'kind', 'format', 'alt') if k in fg}
            if fg.get('caption'):
                info['cap'] = render(fg['caption'], ctx)
            if fg.get('width'):
                info['w'] = fg['width']
            if fg.get('src'):
                src = d / fg['src']
                name = asset_name(src)
                dst = out / 'assets' / p['id'] / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                info['src'] = f'data/assets/{p["id"]}/{name}'
            figs[fg['id']] = info
        sol = p['solutions'][0]
        b = {'q': blocks_html(p['statement']['blocks'], ctx),
             'a': answer_html(p['answer']['parts'], ctx),
             's': blocks_html(sol['blocks'], ctx),
             'k': render(p['idea']['tex'], ctx) if p.get('idea') else ''}
        alts = [s for s in p['solutions'][1:]]
        if alts:
            b['alt'] = [{'id': s['id'], 'kind': s['kind'], 'html': blocks_html(s['blocks'], ctx)} for s in alts]
        if figs:
            b['figs'] = figs
        spec = grading_spec(p['answer']['parts'])
        if spec:
            b['in'] = spec
            e['in'] = 1
            ch = choices.get(p['id'])
            if ch and ch['spec'] == spec and any(ch['f']):
                b['ch'] = ch['f']
                e['ch'] = 1
                if ch.get('mc'):
                    b['cm'] = ch['mc']   # 誤概念から作った誤答：{ 欄: { 値: 誤概念ID } }
        wrong = {pt['id']: pt['wrong'] for pt in p['answer']['parts'] if pt.get('wrong')}
        if wrong:
            b['wrong'] = wrong
        if p.get('learn'):
            b['ln'] = p['learn']
        if p.get('choices'):
            b['choices'] = [{**c, 'html': render(c['tex'], ctx)} for c in p['choices']]
        if p['laws']:
            b['laws'] = p['laws']
        index.append(e)
        bodies.setdefault(p['unit'], {'_meta': {'dataVersion': version}})[p['id']] = b
        words = [p.get('topic', ''), field_name[p['field']]] + tg + [concept_name.get(c, '') for c in p['concepts']] \
            + [law_name.get(x, '') for x in p['laws']]
        text = ' '.join(blocks_html_text(p['statement']['blocks']))
        search.append([p['id'], TG.norm(plain(' '.join(words)) + ' ' + plain(text))])

    fields = [{'key': u['key'], 'subject': field_name[u['field']], 'fieldKey': u['field'], 'name': u['name']}
              for u in units]
    idx = {'format': FORMAT, 'dataVersion': version, 'generated': read(content / 'meta.json')['generated'],
           'source': 'content/', 'count': len(index), 'levels': LEVELS,
           'subjects': [f['name'] for f in sorted(tax['fields'], key=lambda f: f['order'])],
           'fields': fields, 'problems': index}
    dump(out / 'index.json', idx)
    pub_ids = {e['id'] for e in index}
    for key, b in bodies.items():
        dump(out / f'f-{key}.json', b)
    # 問題を解くときの登録簿（概念は名前と単元だけ。詳しい内容は知識の地図 data/kmap/ に）
    knowledge = {'dataVersion': version,
                 'concepts': [{'id': c['id'], 'name': c['name'], 'unit': c['unit'], 'field': c['field']} for c in K['concepts']],
                 'laws': [law_html(x, unknown) for x in K['laws']],
                 # 補強問題は公開中のものだけ。rs：人が確認した補強問題（それ以外は自動推定の候補）
                 'misconceptions': [{**{k: v for k, v in m.items() if k != 'remedyStatus'},
                                     'remedy': [x for x in m['remedy'] if x in pub_ids and m.get('remedyStatus', {}).get(x) not in ('weak', 'needs-fix')],
                                     'rs': [x for x in m['remedy'] if m.get('remedyStatus', {}).get(x) == 'confirmed']} for m in K['misconceptions']]}
    dump(out / 'knowledge.json', knowledge)
    z = build_learn(content, out, version)
    kidx, kdet, term_links = build_kmap(K['concepts'], K['laws'], K['misconceptions'], index, tax['units'], z)
    z['terms'] = [{**t, **({'c': term_links[t['id']]} if t['id'] in term_links else {})} for t in z['terms']]
    # 用語カードから知識の地図へ移るときの表示名（概念の名前は知識の地図が正本。ここは表示用の写し）
    z['conceptNames'] = {c['id']: c['name'] for c in K['concepts'] if any(c['id'] in v for v in term_links.values())}
    dump(out / 'learn.json', z)
    if (out / 'kmap').exists():
        shutil.rmtree(out / 'kmap')
    (out / 'kmap').mkdir()
    rel_names = {'prerequisite': ['前提', 'これを前提とする'], 'part_of': ['一部である', '構成要素'], 'is_a': ['一種である', '種類'],
                 'located_in': ['ある場所', 'ここにあるもの'], 'performs': ['働き', 'この働きを担うもの'], 'causes': ['引き起こす', '原因'],
                 'regulates': ['調節する', '調節するもの'], 'activates': ['促す', '促すもの'], 'inhibits': ['抑える', '抑えるもの'],
                 'produces': ['つくる', 'つくるもの'], 'transports': ['運ぶ', '運ぶもの'], 'contrasts_with': ['比べる', '比べる'],
                 'related_to': ['関連', '関連']}
    dump(out / 'kmap' / 'index.json', {'dataVersion': version, 'relations': rel_names,
                                      'stages': {'basic': '生物基礎', 'bio': '生物', 'adv': '発展'},
                                      'kinds': {'topic': '単元の要', 'structure': '構造', 'molecule': '分子', 'process': '過程・しくみ',
                                                'function': '働き', 'principle': '法則・原理', 'method': '実験・手法',
                                                'phenomenon': '現象', 'organism': '生物'},
                                      'concepts': kidx})
    for f, cs in kdet.items():
        dump(out / 'kmap' / f'{f}.json', {'dataVersion': version, 'field': f, 'concepts': cs})
    dump(out / 'search.json', {'dataVersion': version, 'items': search})
    ids = {e['id'] for e in index}
    cols = []
    for f in sorted((content / 'collections').glob('*.json')) if (content / 'collections').exists() else []:
        c = read(f)
        if c.get('visibility', 'public') == 'private':
            continue
        items = [it for it in c['items'] if it['id'] in ids]
        if items:
            cols.append({k: v for k, v in {**c, 'items': items}.items() if k != 'schema'})
    cols.sort(key=lambda c: (c.get('order', 10 ** 6), c['id']))
    dump(out / 'collections.json', {'dataVersion': version, 'collections': cols})
    return {'count': len(index), 'fields': len(fields), 'hidden': hidden, 'auto': sum(1 for e in index if e.get('in')),
            'figures': sum(len(b.get('figs', {})) for v in bodies.values() for k, b in v.items() if k != '_meta'),
            'dataVersion': version, 'unknown': sorted(unknown), 'warn': list(WARN)}


def build_learn(content, out, version):
    """学ぶのデータ（content/bio/*.json）を1つにまとめる。図の SVG は data/diagrams/ に写す（名前に中身のハッシュ）"""
    B = load_bio(content)
    z = {'dataVersion': version}
    if (out / 'diagrams').exists():
        shutil.rmtree(out / 'diagrams')
    (out / 'diagrams').mkdir(parents=True)
    dgs = []
    for d in B['diagrams']['diagrams']:
        src = Path(content) / 'bio' / 'diagrams' / d['src']
        name = asset_name(src)
        shutil.copyfile(src, out / 'diagrams' / name)
        dgs.append({**d, 'src': f'data/diagrams/{name}'})
    z['diagrams'] = dgs
    z['anims'] = B['anims']['anims']
    nets = []
    for n in B['causal']['nets']:
        sc = []
        for x in n['scenarios']:
            r, _ = propagate(n, x['start'], x['dir'])
            sc.append({**x, 'ans': {k: r[k] for k in x['ask']}})
        nets.append({**n, 'scenarios': sc})
    z['causal'] = nets
    z['tree'] = {k: v for k, v in B['tree'].items() if k != 'schema'}
    # 用語：どの図・アニメーションに出てくるか
    terms = []
    for t in B['terms']['terms']:
        w = t['term']
        dg = [d['id'] for d in dgs if any(w == p['label'] or w in p.get('alt', []) for p in d['pins'])]
        an = [a['id'] for a in z['anims'] if any(w in st['name'] or w in st['text'] for st in a['stages'])]
        if len(w) < 2 or len(an) > 4:  # 「核」「細胞」のような語はどこにでも出てくるので結びつけない
            an = []
        terms.append({**t, **({'dg': dg} if dg else {}), **({'an': an} if an else {})})
    z['terms'] = terms
    return z


def law_html(x, unknown):
    """法則：式・条件・根拠・導出の手順を HTML に（数式はアプリの KaTeX が描く）"""
    ctx = {'id': x['id'], 'unknown': unknown}
    out = {**x, 'html': f'${x["tex"]}$', 'condHtml': render(x['conditions'], ctx)}
    if x.get('basis'):
        out['basisHtml'] = render(x['basis'], ctx)
    if x.get('derivation'):
        out['steps'] = [render(st['tex'], ctx) for st in x['derivation']]
    return out


def blocks_html_text(blocks):
    for b in blocks:
        if b['type'] == 'text':
            yield b['tex']
        elif b['type'] == 'parts':
            for it in b['items']:
                yield it['tex']


def dump(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def main():
    args = sys.argv[1:]
    r = build(args[0] if args else CONTENT, args[1] if len(args) > 1 else ROOT / 'data')
    print(f"{r['count']}問を書き出しました（{r['fields']}単元、図 {r['figures']}枚、入力して採点できる問題 {r['auto']}問、"
          f"非公開 {r['hidden']}問、dataVersion {r['dataVersion']}）")
    if r['unknown']:
        print('文章中の未対応命令（名前だけ表示）:', ', '.join(r['unknown']))
    for w in r['warn'][:50]:
        print('  注意', w)


if __name__ == '__main__':
    main()
