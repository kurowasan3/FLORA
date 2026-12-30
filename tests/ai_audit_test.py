#!/usr/bin/env python3
"""AI 点検の運用ツール（tools/ai_audit.py）のテスト。content/ の写しで、準備・封印・反映を通す

    python3 tests/ai_audit_test.py
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import ai_audit as A  # noqa: E402
import content_lib as CL  # noqa: E402

fail = passed = 0


def ok(cond, msg):
    global fail, passed
    if cond:
        passed += 1
    else:
        fail += 1
        print('FAIL', msg)


tmp = Path(tempfile.mkdtemp())
try:
    c = tmp / 'content'
    shutil.copytree(ROOT / 'content', c)
    # ツールの置き場所を写しに向ける（git は使わない）
    A.CONTENT, A.DIR, A.ROOT = c, tmp / 'reviews' / 'ai-audit', tmp
    CL.CONTENT = c
    A.load_problems = lambda: CL.load_problems(c)
    A.load_knowledge = lambda: CL.load_knowledge(c)
    A.git_head = lambda: 'TEST'
    A.git_dirty_content = lambda: ''
    # 公開中の問題がすべて点検済みでも試せるように、写しの 8 問だけを未点検に戻す（元の content/ は変えない）
    back = [(x, p) for x, p in CL.load_problems(c) if p['quality']['status'] == 'published' and p['quality']['checks'].get('ai')][:8]
    for _, p in back:
        q = json.loads(A.files_by_id()[p['id']].read_text(encoding='utf-8'))
        q['quality']['checks'].pop('ai')
        A.files_by_id()[p['id']].write_text(json.dumps(q, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    A.prepare(99, 4)
    m = A.read(A.bdir(99) / 'manifest.json')
    ok(len(m['ids']) == 4 and len(set(m['ids'])) == 4, '対象を選ぶ（重複なし）')
    ok(all(len(h) == 64 for h in m['before_sha256'].values()) and m['instruction'] and m['model'], '点検前の sha256・指示文・モデルを記録')
    F = A.files_by_id()
    a, b, d, e = m['ids']
    pa = json.loads(F[a].read_text(encoding='utf-8'))
    word = pa['statement']['blocks'][0]['tex']
    fd = {'schema': 'flora.ai-audit-findings/1', 'batch': 99, 'checked': m['ids'], 'findings': [
        {'id': a, 'part': '問題文', 'kind': '説明・表記', 'severity': '軽微', 'summary': 's', 'basis': 'b', 'confidence': '高', 'method': 'm',
         'decision': 'fix', 'replace': [[word, word + '［直した］']]},
        {'id': b, 'part': '答え', 'kind': '生物学の事実', 'severity': '重大', 'summary': '原典が要る', 'basis': 'b', 'confidence': '低', 'method': 'm',
         'decision': 'hold', 'decision_note': '原典を確かめられない'},
        {'id': d, 'part': '解説', 'kind': 'その他', 'severity': '軽微', 'summary': '好み', 'basis': 'b', 'confidence': '中', 'method': 'm', 'decision': 'no-change'},
    ]}
    # 不備のある記録は封印できない
    bad = json.loads(json.dumps(fd))
    bad['findings'][1]['decision'] = 'fix'
    bad['findings'][1]['replace'] = [['x', 'y']]
    A.write(A.bdir(99) / 'findings.json', bad)
    errs = A.check_findings(99)[2]
    ok(any('確信度が低いのに fix' in x for x in errs) and any('重大の fix には別の確かめ方' in x for x in errs), '確信度の低い fix・確かめ方のない重大な fix を拒む')
    A.write(A.bdir(99) / 'findings.json', fd)
    A.seal(99)
    m = A.read(A.bdir(99) / 'manifest.json')
    ok(m.get('findings_sha256') == A.sha(A.bdir(99) / 'findings.json'), '点検の記録を封印する')
    # 封印のあとで記録を変えると反映できない
    raw = (A.bdir(99) / 'findings.json').read_text(encoding='utf-8')
    (A.bdir(99) / 'findings.json').write_text(raw + ' ', encoding='utf-8')
    try:
        A.apply(99)
        ok(False, '封印のあとで変えた記録は反映しない')
    except SystemExit:
        ok(True, '封印のあとで変えた記録は反映しない')
    (A.bdir(99) / 'findings.json').write_text(raw, encoding='utf-8')
    rights_before = {pid: json.dumps(json.loads(F[pid].read_text(encoding='utf-8'))['rights'], sort_keys=True) for pid in m['ids']}
    A.apply(99)
    P = {pid: json.loads(F[pid].read_text(encoding='utf-8')) for pid in m['ids']}
    ok(P[a]['statement']['blocks'][0]['tex'].startswith(word + '［直した］') and P[a]['provenance']['revisions'][-1]['note'] == 's', '「修正する」の指摘だけを反映し、修正の記録を残す')
    ok(P[a]['quality']['checks']['ai']['result'] == '指摘あり・修正済み', '修正した問題の点検の状態')
    ok(P[b]['quality']['checks']['ai']['result'] == '指摘あり・要人の確認'
       and all('バッチ 99' not in r['by'] for r in P[b]['provenance'].get('revisions', [])), '要人の確認の問題は直さず、状態を残す')
    ok(all('バッチ 99' not in r['by'] for r in P[d]['provenance'].get('revisions', [])), '「直さない」の指摘は反映しない')
    ok(P[e]['quality']['checks']['ai']['result'] == '指摘なし', '指摘の無い問題も点検済みとして記録')
    ok(all(json.dumps(P[pid]['rights'], sort_keys=True) == rights_before[pid] for pid in m['ids']), '出典・権利は変えない')
    ap = A.read(A.bdir(99) / 'applied.json')
    ok([x['finding'] for x in ap['applied']] == [1] and sorted(x['decision'] for x in ap['not_applied']) == ['hold', 'no-change'], '提案と反映を区別して記録')
    # 次のバッチは点検済みの問題を選ばない
    A.prepare(100, 4)
    nxt = A.read(A.bdir(100) / 'manifest.json')['ids']
    ok(len(nxt) == 4 and not set(nxt) & set(m['ids']), '次のバッチは点検済みの問題を選ばない')
    # 図の修正（figure_replace）：この問題の図だけを、ちょうど 1 か所のときに直し、反映後の sha256 を残す
    pf = F['HOM-BLD-002']
    q = json.loads(pf.read_text(encoding='utf-8'))
    q['quality']['checks'].pop('ai', None)
    pf.write_text(json.dumps(q, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    A.load_problems = lambda: [(x, p) for x, p in CL.load_problems(c) if p['id'] == 'HOM-BLD-002']
    svg = pf.parent / 'q-fig.svg'
    before = svg.read_text(encoding='utf-8')
    for n, old, good in ((101, '<circle', False), (102, '</svg>', True)):
        A.prepare(n, 1)
        A.write(A.bdir(n) / 'findings.json', {'schema': 'flora.ai-audit-findings/1', 'batch': n, 'checked': ['HOM-BLD-002'], 'findings': [
            {'id': 'HOM-BLD-002', 'part': '図', 'kind': 'その他', 'severity': '軽微', 'summary': 's', 'basis': 'b', 'confidence': '高', 'method': 'm',
             'decision': 'fix', 'figure_replace': [{'file': 'q-fig.svg', 'replace': [[old, '<!--直した-->' + old]]}]}]})
        A.seal(n)
        try:
            A.apply(n)
            done = True
        except SystemExit:
            done = False
        now = svg.read_text(encoding='utf-8')
        ok(done == good and (now.count('直した') == 1 if good else now == before), '図の修正を反映する' if good else '置きかえる場所が 1 か所に決まらない図の修正は反映しない')
    ok(list(A.read(A.bdir(102) / 'applied.json')['figures_after_sha256'].values()) == [A.sha(svg)], '直した図の sha256 を残す')
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f'ai_audit: {passed} 件成功、{fail} 件失敗')
sys.exit(1 if fail else 0)
