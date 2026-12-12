#!/usr/bin/env python3
"""確認の束の問題 ID が、AI の事前点検の台帳（reviews/ai-check-ledger.json）と完全に一致するかを確かめる

    python3 tools/check_bundle_ids.py reports/review/provisional.json [--ledger reviews/ai-check-ledger.json] [--check 0]

数・重複の有無・集合の一致を調べ、一致しなければ終了コード 1。AI の点検記録そのものは開かない。
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    bundle = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    ledger = json.loads(Path(argv[argv.index('--ledger') + 1] if '--ledger' in argv else ROOT / 'reviews' / 'ai-check-ledger.json').read_text(encoding='utf-8'))
    chk = ledger['checks'][int(argv[argv.index('--check') + 1]) if '--check' in argv else -1]
    ids = [it['id'] for it in bundle['items']]
    dup = [k for k, v in Counter(ids).items() if v > 1]
    ldup = [k for k, v in Counter(chk['ids']).items() if v > 1]
    missing = sorted(set(chk['ids']) - set(ids))
    extra = sorted(set(ids) - set(chk['ids']))
    print(f'束 {len(ids)}問（重複 {len(dup)}）／台帳 {len(chk["ids"])}問（重複 {len(ldup)}）')
    if dup:
        print('  束の重複：', ' '.join(dup))
    if missing:
        print('  台帳にあって束に無い：', ' '.join(missing))
    if extra:
        print('  束にあって台帳に無い：', ' '.join(extra))
    ok = not dup and not ldup and not missing and not extra and len(ids) == len(chk['ids'])
    print('一致しました（順番も同じ）' if ok and ids == chk['ids'] else '一致しました（集合は同じ・順番は違う）' if ok else '一致しません。確認を始めないでください')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
