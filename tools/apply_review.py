#!/usr/bin/env python3
"""確認の画面（tools/review/）で書き出した結果を content/ に反映する

    python3 tools/apply_review.py <review-YYYY-MM-DD-名前.json> [--dry-run]

反映のしかた（docs/review.md）：
  出典・権利   4つの確認を別々に記録する：rights.review.checks = {source: 出典の特定, originality: 独自性の確認,
               license: 利用許諾（permission: granted に）, approved: 公開の承認}、あわせて by・date・note。
               「公開の承認」＋（「出典の特定」と「独自性の確認」、または「利用許諾」）がそろったときだけ確認済み（cleared）にする
               （tools/rights_lib.py の cleared_ok）。そろわなければ、記録だけ残して公開の状態は変えない。
               確認済みで、独自性の確認により許諾が要らないと判断したものは permission を not-needed にする。
               確認待ち（quality.status: review）の問題は、確認済みになると公開する（図が無い draft はそのまま）。
               書き直しが必要・使わない にした公開中の問題は非公開（hidden）にする。
               「保留（provisional）」は 2026-12 の台帳（content/rights/provisional.json）にある問題だけ。
  内容         正しい → quality.checks.human = true。直す必要がある → checks.human = false、公開中なら確認待ち（review）に戻し、
               quality.note に直す点（指摘ごとの該当箇所・種類・重大度・根拠）を残す。判断を保留 → checks.human = false、理由を quality.note に。
  概念         conceptStatus（確認済み・要修正・関連性が低い。「自動推定のまま」は消す）。足す概念は確認済みとして concepts に足す。
  補強問題     content/misconceptions.json の remedyStatus。
問題 ID は変えない。反映のあと python3 tools/validate_content.py と tools/build_data.py を実行する。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_lib import CONTENT, load_concepts, load_provisional  # noqa: E402
import rights_lib as RL  # noqa: E402

CHECKS = ('source', 'originality', 'license', 'approved')
LINKS = ('confirmed', 'needs-fix', 'weak', 'auto')


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def apply(dec, content=CONTENT, dry=False):
    by, date = dec['by'], dec['date']
    concepts = {c['id'] for c in load_concepts(content)}
    provisional = load_provisional(content)
    files = {f.parent.name: f for f in Path(content).glob('problems/*/*/problem.json')}
    mpath = Path(content) / 'misconceptions.json'
    M = json.loads(mpath.read_text(encoding='utf-8'))
    mby = {m['id']: m for m in M['misconceptions']}
    log, warn = [], []
    for pid, d in dec['decisions'].items():
        f = files.get(pid)
        if not f:
            warn.append(f'{pid}：問題がありません')
            continue
        p = json.loads(f.read_text(encoding='utf-8'))
        q = p['quality']
        r = d.get('rights') or {}
        if r:
            rr = p['rights']
            cur = (rr.get('review') or {})
            checks = {**(cur.get('checks') or {}), **{k: bool(r[k]) for k in CHECKS if k in r}}
            compared = {**(cur.get('compared') or {}), **{k: bool(v) for k, v in (r.get('compared') or {}).items() if k in RL.COMPARE}}
            if checks.get('originality') and not all(compared.get(k) for k in RL.COMPARE):
                checks['originality'] = False
                warn.append(f'{pid}：比べていない部分があるので「独自性の確認」は付けません')
            if checks.get('license'):
                rr['permission'] = 'granted'
            out = r.get('outcome')
            rr['review'] = {'status': cur.get('status', 'unreviewed'), 'by': by, 'date': date,
                            **({'note': r['note']} if r.get('note') else {}), 'checks': {k: checks[k] for k in CHECKS if k in checks},
                            **({'compared': {k: compared[k] for k in RL.COMPARE if k in compared}} if compared else {})}
            if out in ('needs-rewrite', 'rejected'):
                rr['review']['status'] = out
                if q['status'] == 'published':
                    q['status'] = 'hidden'
                    log.append(f'{pid}：{out} → 非公開')
            elif RL.cleared_ok(rr):
                rr['review']['status'] = 'cleared'
                if rr['origin'] == 'inspired' and checks.get('originality') and rr.get('permission') != 'granted':
                    rr['permission'] = 'not-needed'   # 表現を写していないと人が判断したため
                if q['status'] == 'review':
                    q['status'] = 'published'
                log.append(f'{pid}：出典・権利の確認済み・公開を承認' + (' → 公開' if q['status'] == 'published' else '（図待ちなどで非公開のまま）'))
            else:
                st = 'provisional' if (out == 'provisional' or cur.get('status') == 'provisional') else 'unreviewed'
                if st == 'provisional' and pid not in provisional:
                    warn.append(f'{pid}：台帳に無い問題は保留（provisional）にできません。未確認のままにします')
                    st = 'unreviewed'
                rr['review']['status'] = st
                missing = [n for k, n in (('approved', '公開の承認'), ('source', '出典の特定'), ('originality', '独自性の確認')) if not checks.get(k)]
                if missing and any(checks.get(k) for k in CHECKS):
                    log.append(f'{pid}：確認の途中（足りないもの：{"・".join(missing)}）。公開の状態は変えない')
        c = d.get('content') or {}
        if c.get('status') == 'ok':
            q['checks']['human'] = True
            q.pop('note', None)
        elif c.get('status') == 'hold':
            q['checks']['human'] = False
            q['note'] = f'{date} {by}：内容の判断を保留（{c.get("note") or "理由なし"}）'
        elif c.get('status') == 'fix':
            q['checks']['human'] = False
            fs = '；'.join(f'{x.get("part") or "?"}［{x.get("kind", "")}・{x.get("severity", "")}］{x.get("basis", "")}' for x in c.get('findings') or [] if x.get('fix', True))
            q['note'] = f'{date} {by}：{"／".join(t for t in (fs, c.get("note")) if t) or "内容を直す必要がある"}'
            if q['status'] == 'published':
                q['status'] = 'review'
                log.append(f'{pid}：内容を直す必要がある → 確認待ち（非公開）')
        cst = p.get('conceptStatus', {})
        for cid, st in (d.get('concepts') or {}).items():
            if cid not in p['concepts'] or st not in LINKS:
                continue
            if st == 'auto':
                cst.pop(cid, None)
            else:
                cst[cid] = st
        for cid in d.get('add') or []:
            if cid not in concepts:
                warn.append(f'{pid}：概念 {cid} が知識の地図にありません')
                continue
            if cid not in p['concepts']:
                p['concepts'].append(cid)
            cst[cid] = 'confirmed'
        if cst:
            p['conceptStatus'] = dict(sorted(cst.items()))
        else:
            p.pop('conceptStatus', None)
        for mid, st in (d.get('remedy') or {}).items():
            m = mby.get(mid)
            if not m or pid not in m['remedy'] or st not in LINKS:
                continue
            rs = m.setdefault('remedyStatus', {})
            if st == 'auto':
                rs.pop(pid, None)
            else:
                rs[pid] = st
            if not rs:
                m.pop('remedyStatus', None)
        if not dry:
            write(f, p)
    if not dry:
        write(mpath, M)
    return log, warn


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    dec = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    if dec.get('schema') != 'flora.review-decisions/1' or not dec.get('by'):
        raise SystemExit('確認の画面で書き出したファイル（schema: flora.review-decisions/1、by あり）ではありません')
    log, warn = apply(dec, dry='--dry-run' in argv)
    print(f'{len(dec["decisions"])}問の確認を{"反映します（試し）" if "--dry-run" in argv else "反映しました"}（{dec["by"]}・{dec["date"]}）')
    for x in log:
        print('  ', x)
    for x in warn:
        print('  ！', x)
    print('次に：python3 tools/validate_content.py && python3 tools/build_data.py')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
