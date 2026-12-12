"""正規データ（content/）を読む共通処理。build_data.py・validate_content.py・check_schema.py が使う。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / 'content'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def problem_dirs(content=CONTENT):
    """content/problems/<分野>/<問題ID>/problem.json のフォルダ一覧（並びは分野・ID 順）"""
    return sorted(p.parent for p in (Path(content) / 'problems').glob('*/*/problem.json'))


def load_problems(content=CONTENT):
    """[(フォルダ, 問題)]"""
    return [(d, read(d / 'problem.json')) for d in problem_dirs(content)]


KNOWLEDGE_DIR = Path('knowledge') / 'concepts'


def load_concepts(content=CONTENT):
    """知識の地図の概念（content/knowledge/concepts/<分野>.json を分野順に連結）。
    互換のため field（単元の分野）と requires（prerequisite の関係の相手）を足して返す（ファイルには書かない）"""
    c = Path(content)
    tax = read(c / 'taxonomy.json')
    field_of = {u['key']: u['field'] for u in tax['units']}
    order = {f['key']: i for i, f in enumerate(tax.get('fields', []))}
    files = sorted((c / KNOWLEDGE_DIR).glob('*.json'), key=lambda f: (order.get(f.stem, 99), f.stem))
    out = []
    for f in files:
        for x in read(f)['concepts']:
            out.append({**x, 'field': field_of.get(x['unit'], x['unit'][:3]),
                        'requires': [r['to'] for r in x.get('relations', []) if r['type'] == 'prerequisite']})
    return out


def load_provisional(content=CONTENT):
    """確認中として公開を続ける問題の台帳（content/rights/provisional.json。rights_lib.py を参照）"""
    p = Path(content) / 'rights' / 'provisional.json'
    return set(read(p)['ids']) if p.exists() else set()


def load_withheld(content=CONTENT):
    """権利の確認ができるまで公開対象から外した問題の台帳（content/rights/withheld.json）"""
    p = Path(content) / 'rights' / 'withheld.json'
    return set(read(p)['ids']) if p.exists() else set()


def load_knowledge(content=CONTENT):
    c = Path(content)
    return {
        'taxonomy': read(c / 'taxonomy.json'),
        'concepts': load_concepts(content),
        'laws': read(c / 'laws.json')['laws'],
        'misconceptions': read(c / 'misconceptions.json')['misconceptions'],
        'provisional': load_provisional(c),
        'withheld': load_withheld(c),
    }


_bio = {}
BIO_FILES = ('terms', 'diagrams', 'anims', 'causal', 'tree')


def load_bio(content=CONTENT):
    """学ぶのデータ content/bio/*.json → {terms, diagrams, anims, causal, tree}"""
    key = str(content)
    if key not in _bio:
        c = Path(content) / 'bio'
        _bio[key] = {n: read(c / f'{n}.json') for n in BIO_FILES}
    return _bio[key]


def figure_refs(blocks):
    """ブロック列が参照している図 ID（小問の figures も含む）"""
    out = []
    for b in blocks:
        if b['type'] == 'figure':
            out.append(b['ref'])
        elif b['type'] == 'parts':
            for it in b['items']:
                out += it.get('figures', [])
    return out


def part_ids(blocks):
    return [it['id'] for b in blocks if b['type'] == 'parts' for it in b['items']]
