"""問題の出典・権利（problem.json の rights）と、公開してよいかの判定

公開の条件（docs/rights.md と同じ。ビルドはこの関数だけで判定する）：
  1. 確認の結果が「書き直しが必要」「使わない」なら公開しない
  2. 問題文・図・解説・選択肢のどれかの出典が「不明」なら公開しない
  3. 自作（original）なら公開できる
  4. 引用・改変・使用許諾（quoted・adapted・licensed）は、許諾（permission）が granted のときだけ
  5. 着想を得て新しく書いた（inspired）ものは、人が元の問題と照らして「確認済み（cleared）」にしたときだけ。
     確認済みには、review.checks の4項目のうち「公開の承認（approved）」に加えて、
       ・出典を特定した（source）かつ 独自性を確認した（originality）、または
       ・利用許諾を得た（license。permission: granted）
     が要る（出典を確かめただけ・許諾を得ただけでは公開しない。cleared_ok() で検査する）。
     ただし 2026-12 の時点で公開していた問題は、台帳 content/rights/provisional.json に載っていれば「確認中（provisional）」
     のまま公開を続ける（利用者の判断。新しい問題には使えない）
  6. ただし content/rights/withheld.json に載っている問題は、確認済み（cleared）になるまで公開しない
     （2026-12-12 の判断：市販問題集から着想を得た 554問を公開対象から外す。問題データ・ID・学習記録は残す）
参考元の具体的な名前（問題集名・年度・問題番号）は公開リポジトリに置かず、private/sources.json（git に入れない）に置く。
"""
ORIGINS = ('original', 'inspired', 'adapted', 'quoted', 'licensed', 'unknown')
SOURCE_KINDS = ('none', 'entrance-exam', 'olympiad', 'commercial-workbook', 'textbook', 'other')
PERMISSIONS = ('not-needed', 'granted', 'requested', 'unknown', 'denied')
MODIFICATIONS = ('allowed', 'not-allowed', 'unknown', 'not-applicable')
REVIEW = ('unreviewed', 'provisional', 'cleared', 'needs-rewrite', 'rejected')
COMPONENTS = ('statement', 'figures', 'solution', 'choices')

ORIGIN_NAME = {'original': '自作', 'inspired': '着想を得て新しく作成', 'adapted': '改変', 'quoted': '引用・転載', 'licensed': '使用許諾', 'unknown': '不明'}
REVIEW_NAME = {'unreviewed': '未確認', 'provisional': '確認中（公開継続）', 'cleared': '確認済み', 'needs-rewrite': '書き直しが必要', 'rejected': '使わない'}


def component_origins(r):
    comp = r.get('components') or {}
    return {k: comp.get(k, r['origin']) for k in COMPONENTS}


def publish_block(p, provisional, withheld=frozenset()):
    """公開できない理由（日本語）。公開できるなら None。withheld で外したものは WITHHELD で始まる"""
    r = p.get('rights')
    if not r:
        return '出典・権利（rights）が書かれていない'
    rv = (r.get('review') or {}).get('status', 'unreviewed')
    if rv in ('needs-rewrite', 'rejected'):
        return f'確認の結果が「{REVIEW_NAME[rv]}」'
    used = [k for k in COMPONENTS if k != 'figures' or p.get('figures')]
    unknown = [k for k in used if component_origins(r)[k] == 'unknown']
    if unknown:
        return f'出典が不明な部分がある（{"・".join(unknown)}）'
    origins = {component_origins(r)[k] for k in used}
    if origins & {'quoted', 'adapted', 'licensed'} and r.get('permission') != 'granted':
        return '引用・改変・使用許諾の部分があるのに、許諾（permission）が granted でない'
    if 'inspired' in origins:
        if rv == 'cleared':
            return None if cleared_ok(r) else '確認済み（cleared）なのに、公開の承認と（出典の特定・独自性の確認、または利用許諾）がそろっていない'
        if rv == 'provisional':
            if p['id'] in withheld:
                return WITHHELD + '（content/rights/withheld.json）'
            return None if p['id'] in provisional else '「確認中（provisional）」は 2026-12 の台帳にある問題だけに使える'
        return '既存の問題から着想を得た問題は、人が元の問題と照らして確認済み（cleared）にするまで公開しない'
    return None


WITHHELD = '権利の確認ができるまで公開対象から外した問題'


COMPARE = ('statement', 'numbers', 'figures', 'choices', 'setup')   # 独自性の確認で比べる部分


def cleared_ok(r):
    """確認済み（cleared）にしてよいか：公開の承認 ＋（出典の特定と独自性の確認、または利用許諾）。
    独自性の確認は、問題文・数値・図表・選択肢・設定のすべてを元の問題と比べた記録（review.compared）があるときだけ数える"""
    rv = r.get('review') or {}
    c = rv.get('checks') or {}
    cmp = rv.get('compared') or {}
    lic = bool(c.get('license')) and r.get('permission') == 'granted'
    orig = bool(c.get('originality')) and all(cmp.get(k) for k in COMPARE)
    return bool(c.get('approved')) and ((bool(c.get('source')) and orig) or lic)


def is_withheld_block(why):
    return bool(why) and why.startswith(WITHHELD)


def is_provisional(p, provisional):
    r = p.get('rights') or {}
    return (r.get('review') or {}).get('status') == 'provisional' and p['id'] in provisional


def classify_source(raw):
    """問題管理表の「参考元」の文字列 → sourceKind（名前そのものは公開しない）"""
    s = str(raw or '')
    if not s.strip():
        return 'none'
    if 'オリンピック' in s:
        return 'olympiad'
    if '年度' in s and '大' in s and '問題集' not in s:
        return 'entrance-exam'
    if '教科書' in s or '図説' in s or '図録' in s:
        return 'textbook'
    if '問題集' in s or '演習' in s or '問題' in s:
        return 'commercial-workbook'
    return 'other'
