#!/usr/bin/env python3
"""出典・権利の判定（tools/rights_lib.py）と、人の確認の反映（tools/apply_review.py）のテスト。content/ の写しで行う

    python3 tests/review_test.py
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import rights_lib as RL  # noqa: E402
from apply_review import apply  # noqa: E402
from content_lib import load_provisional  # noqa: E402

fail = passed = 0


def ok(cond, msg):
    global fail, passed
    if cond:
        passed += 1
    else:
        fail += 1
        print('FAIL', msg)


# ---------- 公開の条件
base = {'id': 'X-1', 'figures': []}
orig = {**base, 'rights': {'origin': 'original', 'sourceKind': 'none', 'permission': 'not-needed', 'modification': 'not-applicable', 'review': {'status': 'unreviewed'}}}
ok(RL.publish_block(orig, set()) is None, '自作は公開できる')
insp = {**base, 'rights': {'origin': 'inspired', 'sourceKind': 'entrance-exam', 'permission': 'unknown', 'modification': 'unknown', 'review': {'status': 'unreviewed'}}}
ok(RL.publish_block(insp, set()) is not None, '着想を得た問題は未確認なら公開しない')
prov = {**insp, 'rights': {**insp['rights'], 'review': {'status': 'provisional'}}}
ok(RL.publish_block(prov, {'X-1'}) is None, '台帳にある問題は確認中でも公開を続ける')
ok(RL.publish_block(prov, set()) is not None, '台帳に無い問題は確認中にできない')
full = {'source': True, 'originality': True, 'approved': True}
CMP = {k: True for k in RL.COMPARE}
clr = {**insp, 'rights': {**insp['rights'], 'review': {'status': 'cleared', 'checks': full, 'compared': CMP}}}
ok(RL.publish_block({**insp, 'rights': {**insp['rights'], 'review': {'status': 'cleared', 'checks': full, 'compared': {**CMP, 'numbers': False}}}}, set()) is not None,
   '数値を比べた記録が無ければ、独自性の確認として数えない')
ok(RL.publish_block(clr, set()) is None, '確認済み（出典の特定・独自性・公開の承認）なら公開できる')
for k, why in (('approved', '公開の承認'), ('source', '出典の特定'), ('originality', '独自性の確認')):
    part = {**insp, 'rights': {**insp['rights'], 'review': {'status': 'cleared', 'checks': {**full, k: False}, 'compared': CMP}}}
    ok(RL.publish_block(part, set()) is not None, f'{why}が無ければ、確認済みと書いてあっても公開しない')
lic = {**insp, 'rights': {**insp['rights'], 'permission': 'granted', 'review': {'status': 'cleared', 'checks': {'license': True, 'approved': True}}}}
ok(RL.publish_block(lic, set()) is None, '利用許諾＋公開の承認なら公開できる')
ok(RL.publish_block({**lic, 'rights': {**lic['rights'], 'permission': 'requested'}}, set()) is not None, '許諾の印があっても permission が granted でなければ公開しない')
ok(RL.publish_block({**orig, 'rights': {**orig['rights'], 'review': {'status': 'needs-rewrite'}}}, set()) is not None, '書き直しが必要なら自作でも公開しない')
quoted = {**base, 'rights': {'origin': 'quoted', 'sourceKind': 'textbook', 'permission': 'requested', 'modification': 'unknown', 'review': {'status': 'cleared'}}}
ok(RL.publish_block(quoted, set()) is not None, '引用は許諾が granted でなければ公開しない')
ok(RL.publish_block({**quoted, 'rights': {**quoted['rights'], 'permission': 'granted'}}, set()) is None, '許諾があれば引用も公開できる')
figu = {**orig, 'figures': [{'id': 'f'}], 'rights': {**orig['rights'], 'components': {'figures': 'unknown'}}}
ok(RL.publish_block(figu, set()) is not None, '図の出典が不明なら公開しない')
ok(RL.publish_block({**figu, 'figures': []}, set()) is None, '図が無ければ図の出典は問わない')
ok(RL.publish_block({'id': 'X'}, set()) is not None, 'rights が無ければ公開しない')
ok(RL.is_withheld_block(RL.publish_block(prov, {'X-1'}, {'X-1'})), '公開対象から外した台帳の問題は、確認中でも公開しない')
ok(RL.publish_block(clr, set(), {'X-1'}) is None, '外した問題も、人が確認済みにすれば再公開できる')
ok(not RL.is_withheld_block(RL.publish_block(insp, set(), {'X-1'})), '未確認は「外した」ではなく未確認として扱う')
ok(RL.classify_source('〇〇大 生物 2023年度 第3問') == 'entrance-exam', '参考元の種類：入試')
ok(RL.classify_source('生物の問題集 問題12') == 'commercial-workbook', '参考元の種類：市販問題集')
ok(RL.classify_source('生物学オリンピック予選 問1') == 'olympiad', '参考元の種類：オリンピック')
ok(RL.classify_source('') == 'none', '参考元なし')

# ---------- 概念の自動推定：最長一致
import link_concepts as LC  # noqa: E402
V = {'フィードバック': {'hormone-feedback'}, 'フィードバック阻害': {'allosteric-feedback'}, '拡散': {'diffusion-osmosis'}, '促進拡散': {'passive-transport'}}
ok(not LC.hits('最終産物によるフィードバック阻害', 'フィードバック', 'hormone-feedback', V), '別の概念の長い語の一部は数えない')
ok(LC.hits('負のフィードバックとフィードバック阻害', 'フィードバック', 'hormone-feedback', {**V, '負のフィードバック': {'hormone-feedback'}}), '同じ概念の長い語の一部なら数える')
ok(LC.hits('促進拡散と単純な拡散', '拡散', 'diffusion-osmosis', V), '単独で出てくれば数える')

# ---------- 反映（content/ の写しで）
tmp = Path(tempfile.mkdtemp())
try:
    c = tmp / 'content'
    shutil.copytree(ROOT / 'content', c)
    prov_ids = sorted(load_provisional(c))
    a, b, c3, c4 = prov_ids[0], prov_ids[1], prov_ids[2], prov_ids[3]
    files = {f.parent.name: f for f in c.glob('problems/*/*/problem.json')}
    pa = json.loads(files[a].read_text(encoding='utf-8'))
    cid = pa['concepts'][-1]
    unpub = next((k for k, f in files.items() if json.loads(f.read_text(encoding='utf-8'))['rights']['review']['status'] == 'unreviewed'
                  and json.loads(f.read_text(encoding='utf-8'))['rights']['origin'] == 'inspired'), None)
    if unpub is None:
        # 未確認の問題がなくなったので、写しの中で 1 問を「台帳に無い・未確認・非公開」にして確かめる
        unpub = prov_ids[-1]
        pj = json.loads(files[unpub].read_text(encoding='utf-8'))
        pj['rights']['review']['status'] = 'unreviewed'
        pj['quality']['status'] = 'draft'
        files[unpub].write_text(json.dumps(pj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        lp = c / 'rights' / 'provisional.json'
        L = json.loads(lp.read_text(encoding='utf-8'))
        L['ids'] = [x for x in L['ids'] if x != unpub]
        lp.write_text(json.dumps(L, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    M = json.loads((c / 'misconceptions.json').read_text(encoding='utf-8'))
    mc = M['misconceptions'][0]
    rp = mc['remedy'][0]
    dec = {'schema': 'flora.review-decisions/1', 'by': 'テスト', 'date': '2026-12-12', 'decisions': {
        a: {'rights': {'source': True, 'originality': True, 'approved': True, 'compared': {k: True for k in RL.COMPARE}, 'note': '数値・文面とも独自'}, 'content': {'status': 'ok'},
            'concepts': {cid: 'weak'}, 'add': ['denaturation']},
        b: {'rights': {'source': True, 'outcome': 'needs-rewrite', 'note': '表の値が同じ'}},
        unpub: {'rights': {'outcome': 'provisional'}},
        c3: {'rights': {'source': True, 'originality': True, 'compared': {k: True for k in RL.COMPARE}}},
        c4: {'rights': {'source': True, 'originality': True, 'approved': True, 'compared': {'statement': True}}},
        rp: {'remedy': {mc['id']: 'confirmed'}, 'content': {'status': 'fix', 'note': '(1) の答えを直す'}},
    }}
    log, warn = apply(dec, c)
    pa = json.loads(files[a].read_text(encoding='utf-8'))
    ok(pa['rights']['review'] == {'status': 'cleared', 'by': 'テスト', 'date': '2026-12-12', 'note': '数値・文面とも独自',
                                  'checks': {'source': True, 'originality': True, 'approved': True}, 'compared': {k: True for k in RL.COMPARE}},
       '出典の確認を4項目別々に、比べた部分とともに記録する（誰が・いつ）')
    p4 = json.loads(files[c4].read_text(encoding='utf-8'))
    ok(p4['rights']['review']['status'] == 'provisional' and p4['rights']['review']['checks']['originality'] is False
       and any('比べていない部分' in w for w in warn), '比べていない部分があれば独自性の確認を付けず、公開の状態を変えない')
    p3 = json.loads(files[c3].read_text(encoding='utf-8'))
    ok(p3['rights']['review']['status'] == 'provisional' and p3['rights']['review']['checks'] == {'source': True, 'originality': True}
       and any('公開の承認' in x for x in log), '公開の承認が無ければ、記録だけ残して状態は変えない')
    ok(pa['rights']['permission'] == 'not-needed', '確認済みの着想問題は permission を not-needed に')
    ok(pa['quality']['checks']['human'] is True, '内容の確認（正しい）')
    ok(pa['conceptStatus'][cid] == 'weak' and pa['conceptStatus']['denaturation'] == 'confirmed' and 'denaturation' in pa['concepts'], '概念の結びつきの状態と、足した概念')
    pb = json.loads(files[b].read_text(encoding='utf-8'))
    ok(pb['quality']['status'] == 'hidden' and pb['rights']['review']['status'] == 'needs-rewrite', '書き直しが必要 → 非公開')
    pu = json.loads(files[unpub].read_text(encoding='utf-8'))
    ok(pu['rights']['review']['status'] == 'unreviewed' and any('台帳に無い' in w for w in warn), '台帳に無い問題は保留にできない')
    M2 = json.loads((c / 'misconceptions.json').read_text(encoding='utf-8'))
    ok(M2['misconceptions'][0]['remedyStatus'][rp] == 'confirmed', '補強問題の確認')
    pr = json.loads(files[rp].read_text(encoding='utf-8'))
    ok(pr['quality']['status'] == 'review' and '(1) の答えを直す' in pr['quality']['note'], '内容を直す必要がある → 確認待ちに戻してメモを残す')
    # 反映した content/ が検査とビルドを通る
    import subprocess
    r = subprocess.run([sys.executable, '-c', f'''
import sys; sys.path.insert(0, {str(ROOT / "tools")!r})
import content_lib as CL, validate_content as VC
from pathlib import Path
c = Path({str(c)!r})
K = CL.load_knowledge(c)
R = VC.Report(); seen = {{}}
for d, p in CL.load_problems(c):
    VC.check_problem(d, p, K, R, seen)
VC.check_knowledge(K, set(seen), R)
print("\\n".join(R.errors[:5])); sys.exit(1 if R.errors else 0)
'''], capture_output=True, text=True)
    ok(r.returncode == 0, f'反映後の content/ が検査を通る {r.stdout[-400:]}{r.stderr[-400:]}')
    import build_data as BD
    BD.build(c, tmp / 'data')
    idx = json.loads((tmp / 'data' / 'index.json').read_text(encoding='utf-8'))
    ids = {e['id']: e for e in idx['problems']}
    ok(a in ids and 'rv' not in ids[a], '確認済みの問題は「確認中」の印が外れる')
    ok(b not in ids, '書き直しが必要な問題は出さない')
    ok(cid not in ids[a].get('c', []) and 'denaturation' in ids[a].get('cv', []), '関連性が低い結びつきは使わず、確認済みは cv に')
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f'review: {passed} 件成功、{fail} 件失敗')
sys.exit(1 if fail else 0)
