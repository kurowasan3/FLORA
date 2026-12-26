#!/usr/bin/env python3
"""AI による問題の内容の点検を、50 問ずつ記録を残して進める（docs/ai-audit.md）

    python3 tools/ai_audit.py prepare <バッチ番号> [--size 50]   … 対象を選び、点検前の状態を封印する（manifest.json）
    python3 tools/ai_audit.py seal <バッチ番号>                    … 点検の記録（findings.json）を検査し、sha256 を manifest に書く
    python3 tools/ai_audit.py apply <バッチ番号> [--dry-run]       … findings.json で「修正する」とした修正案だけを反映する（applied.json）
    python3 tools/ai_audit.py verify <バッチ番号>                  … 受入の条件（復元・封印・提案と反映の区別・出典と公開の状態）を確かめる
    python3 tools/ai_audit.py report <バッチ番号>                  … 集計

記録は reviews/ai-audit/batch-NN/ に置き、段階ごとに git にコミットする（点検前 → 記録の封印 → 反映）。
  manifest.json … 対象 ID・選び方・日時・モデル・点検の指示文・修正前の各 problem.json の sha256・その時点の git のコミット
  findings.json … 指摘（問題・該当箇所・種類・重大度・根拠・確信度・確かめ方・判断・修正案）。封印後は変えない
  applied.json  … 実際に反映した修正（指摘ごと）と、反映しなかった指摘の理由
判断（decision）：
  fix         … 修正する。修正案（replace：[[前, 後], …]、選択式の誤答の除外 choices_exclude：[{field, value}]、
                または図の修正 figure_replace：[{file, replace：[[前, 後], …]}]）を必ず書く。
                重大のものは、別の確かめ方（verification）を書いたときだけ
  hold        … 要人の確認（原典が要る・複数の解釈が成り立つ・確信度が低い）。問題は変えない
  no-change   … 指摘として残すが、直さない（表現の好みなど）
内容の点検は出典・権利（rights）と公開の判定に関係しない。apply は rights と quality.status を変えない。
"""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from content_lib import CONTENT, ROOT, load_knowledge, load_problems  # noqa: E402
import rights_lib as RL  # noqa: E402

JST = timezone(timedelta(hours=9))
DIR = ROOT / 'reviews' / 'ai-audit'
MODEL = 'Claude（claude-opus-5-6）'
INSTRUCTION = """各問題の problem.json（問題文・小問・答え・解説・核となる考え方）を読み、次を確かめる。
1. 問題文の生物学的な正しさ（事実・用語・実験の設定）
2. 正答が正しく、条件から一意に決まるか
3. 解説の論理が答えと一致し、飛躍がないか
4. 表・数値・単位と答えの整合（計算はすべて追い、主な値はプログラムで検算する）
5. 問題として成立するか（条件不足・複数の解釈）
出典・権利・独自性（元の問題との比較）は判断しない。
指摘ごとに、該当箇所・種類（計算・数値／生物学の事実／論理・根拠／条件不足・複数解釈／説明・表記／その他）・
重大度（重大＝答えが誤り・問題が成立しない／中＝根拠が条件から言い切れない・論理の飛躍／軽微＝丸め・表現・前提の書き漏れ）・
根拠・確信度（高＝計算や論理で確かめた／中＝条件の読み方に依存／低＝記憶に頼り原典を確認していない）・確かめ方を記録する。
判断：fix（修正案を書く。重大は別の確かめ方を書いたときだけ）／hold（要人の確認：原典が要る・複数の解釈・確信度が低い）／no-change。
確信度が低い指摘は fix にしない。"""
KINDS = ('計算・数値', '生物学の事実', '論理・根拠', '条件不足・複数解釈', '説明・表記', 'その他')
SEV = ('重大', '中', '軽微')
CONF = ('高', '中', '低')
DEC = ('fix', 'hold', 'no-change')


def bdir(n):
    return DIR / f'batch-{int(n):02d}'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_head():
    return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def git_dirty_content():
    return subprocess.run(['git', 'status', '--porcelain', '--', 'content/'], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def write(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def files_by_id():
    return {f.parent.name: f for f in CONTENT.glob('problems/*/*/problem.json')}


def prepare(n, size):
    if git_dirty_content():
        raise SystemExit('content/ にコミットしていない変更があります。点検前の状態を固定できないので中止します')
    if (bdir(n) / 'manifest.json').exists():
        raise SystemExit(f'バッチ {n} はもう準備されています')
    K = load_knowledge()
    probs = [p for _, p in load_problems() if p['quality']['status'] == 'published' and not RL.publish_block(p, K['provisional'], K['withheld'])]
    todo = [p for p in probs if not p['quality']['checks'].get('ai')]
    # 選び方：単元を順に回し、単元の中は ID の順（偏りなく、同じ手順で再現できる）
    by_unit = {}
    for p in sorted(todo, key=lambda p: p['id']):
        by_unit.setdefault(p['unit'], []).append(p)
    pick, i = [], 0
    while len(pick) < size and any(by_unit.values()):
        for u in sorted(by_unit):
            if by_unit[u] and len(pick) < size:
                pick.append(by_unit[u].pop(0))
        i += 1
    F = files_by_id()
    m = {
        'schema': 'flora.ai-audit-manifest/1', 'batch': int(n),
        'created': datetime.now(JST).isoformat(timespec='seconds'),
        'model': MODEL, 'instruction': INSTRUCTION,
        'selection': '公開中で、まだ AI の点検をしていない問題から、単元を順に回して ID の順に選んだ',
        'remaining_before': len(todo),
        'git_commit': git_head(),
        'ids': [p['id'] for p in pick],
        'before_sha256': {p['id']: sha(F[p['id']]) for p in pick},
    }
    write(bdir(n) / 'manifest.json', m)
    print(f'バッチ {n}：{len(pick)}問を選び、点検前の状態を {bdir(n).relative_to(ROOT)}/manifest.json に記録しました（残り {len(todo)}問から）')
    print('次に：git add reviews && git commit（点検前の封印）')


def check_findings(n):
    m = read(bdir(n) / 'manifest.json')
    fd = read(bdir(n) / 'findings.json')
    errs = []
    ids = set(m['ids'])
    if set(fd['checked']) != ids:
        errs.append('checked が manifest の ids と一致しない')
    for i, x in enumerate(fd['findings']):
        w = f'指摘 {i + 1}（{x.get("id")}）'
        if x.get('id') not in ids:
            errs.append(f'{w}：対象外の問題')
        for k, allowed in (('kind', KINDS), ('severity', SEV), ('confidence', CONF), ('decision', DEC)):
            if x.get(k) not in allowed:
                errs.append(f'{w}：{k} が {allowed} のどれでもない')
        for k in ('part', 'summary', 'basis', 'method'):
            if not x.get(k):
                errs.append(f'{w}：{k} が空')
        if x.get('decision') == 'fix':
            if not x.get('replace') and not x.get('choices_exclude') and not x.get('figure_replace'):
                errs.append(f'{w}：fix なのに修正案（replace・choices_exclude・figure_replace のどれか）がない')
            if x.get('confidence') == '低':
                errs.append(f'{w}：確信度が低いのに fix')
            if x.get('severity') == '重大' and not x.get('verification'):
                errs.append(f'{w}：重大の fix には別の確かめ方（verification）が要る')
    return m, fd, errs


def seal(n):
    m, fd, errs = check_findings(n)
    if errs:
        print('\n'.join('  ✗ ' + e for e in errs))
        raise SystemExit('点検の記録に不備があります')
    for pid, h in m['before_sha256'].items():
        if sha(files_by_id()[pid]) != h:
            raise SystemExit(f'{pid} が点検前から変わっています。封印できません')
    m['findings_sha256'] = sha(bdir(n) / 'findings.json')
    m['findings_sealed'] = datetime.now(JST).isoformat(timespec='seconds')
    write(bdir(n) / 'manifest.json', m)
    print(f'点検の記録を封印しました（sha256 {m["findings_sha256"][:16]}…）。次に：git add reviews && git commit')


def walk(o, a, b, cnt):
    if isinstance(o, dict):
        return {k: walk(v, a, b, cnt) for k, v in o.items()}
    if isinstance(o, list):
        return [walk(v, a, b, cnt) for v in o]
    if isinstance(o, str) and a in o:
        cnt[0] += o.count(a)
        return o.replace(a, b)
    return o


def apply(n, dry=False):
    m, fd, errs = check_findings(n)
    if errs or 'findings_sha256' not in m:
        raise SystemExit('封印していない、または不備のある記録は反映できません')
    if sha(bdir(n) / 'findings.json') != m['findings_sha256']:
        raise SystemExit('findings.json が封印のあとで変わっています。反映を中止します')
    F = files_by_id()
    date = datetime.now(JST).strftime('%Y-%m-%d')
    rec = f'reviews/ai-audit/batch-{int(n):02d}/findings.json'
    applied, skipped, figs = [], [], {}   # figs：直したあとの図（すべての置きかえが通ってから書く）
    by_id = {}
    for i, x in enumerate(fd['findings']):
        by_id.setdefault(x['id'], []).append((i + 1, x))
    for pid in m['ids']:
        p = json.loads(F[pid].read_text(encoding='utf-8'))
        before_rights, before_status = json.dumps(p.get('rights'), sort_keys=True), p['quality']['status']
        fs = by_id.get(pid, [])
        for k, x in fs:
            if x['decision'] != 'fix':
                skipped.append({'finding': k, 'id': pid, 'decision': x['decision'], 'why': x.get('decision_note', '')})
                continue
            for ce in x.get('choices_exclude') or []:
                ex_path = CONTENT / 'choices_exclude.json'
                ex = read(ex_path) if ex_path.exists() else {'schema': 'flora.choices-exclude/1', 'exclude': {}}
                lst = ex['exclude'].setdefault(pid, [])
                item = {**ce, 'why': f'AI の点検 バッチ {int(n)} 指摘 {k}：{x["summary"]}'}
                if not any(y.get('value') == ce['value'] and y.get('field') == ce.get('field') for y in lst):
                    lst.append(item)
                if not dry:
                    write(ex_path, ex)
            for a, b in x.get('replace') or []:
                cnt = [0]
                p = walk(p, a, b, cnt)
                if cnt[0] != 1:
                    raise SystemExit(f'指摘 {k}（{pid}）：置きかえる文字列が {cnt[0]} か所にあります（ちょうど 1 か所のはず）：{a[:40]}')
            for fr in x.get('figure_replace') or []:
                svg = F[pid].parent / Path(fr['file']).name
                if svg.name not in [g.get('src') for g in p.get('figures') or []]:
                    raise SystemExit(f'指摘 {k}（{pid}）：{svg.name} はこの問題の図ではありません')
                s = figs.get(svg) or svg.read_text(encoding='utf-8')
                for a, b in fr['replace']:
                    if s.count(a) != 1:
                        raise SystemExit(f'指摘 {k}（{pid}）：図の置きかえる文字列が {s.count(a)} か所にあります（ちょうど 1 か所のはず）：{a[:40]}')
                    s = s.replace(a, b)
                figs[svg] = s
            p['provenance'].setdefault('revisions', []).append({'date': date, 'by': f'{MODEL}・AI の点検 バッチ {int(n)} 指摘 {k}（人の確認なし）', 'note': x['summary']})
            applied.append({'finding': k, 'id': pid, 'replace': x.get('replace') or [], 'choices_exclude': x.get('choices_exclude') or [], **({'figure_replace': x['figure_replace']} if x.get('figure_replace') else {})})
        holds = [x for _, x in fs if x['decision'] == 'hold']
        fixes = [x for _, x in fs if x['decision'] == 'fix']
        result = '指摘あり・要人の確認' if holds else '指摘あり・修正済み' if fixes else '指摘なし'
        p['quality']['checks']['ai'] = {'date': date, 'scope': '正確性（問題文・正答・解説・数値の整合・成立性）', 'record': rec, 'result': result}
        assert json.dumps(p.get('rights'), sort_keys=True) == before_rights and p['quality']['status'] == before_status, '出典・権利と公開の状態は変えない'
        if not dry:
            F[pid].write_text(json.dumps(p, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    if not dry:
        for svg, s in figs.items():
            svg.write_text(s, encoding='utf-8')
    out = {'schema': 'flora.ai-audit-applied/1', 'batch': int(n), 'date': date, 'findings_sha256': m['findings_sha256'],
           'applied': applied, 'not_applied': skipped,
           'after_sha256': {} if dry else {pid: sha(F[pid]) for pid in m['ids']}}
    if figs and not dry:
        out['figures_after_sha256'] = {str(g.relative_to(ROOT)): sha(g) for g in figs}
    if not dry:
        write(bdir(n) / 'applied.json', out)
    print(f'{"（試し）" if dry else ""}修正を反映：{len(applied)}件、反映しない指摘：{len(skipped)}件（要人の確認 {sum(1 for s in skipped if s["decision"] == "hold")}）')
    if any(a['choices_exclude'] for a in applied):
        print('選択肢の除外を足したので：node tools/make_choices.mjs を実行する')
    print('次に：python3 tools/validate_content.py && python3 tools/build_data.py && node tests/run.mjs、そのあと git commit')


def verify(n):
    """受入の条件を確かめる：点検前の復元・記録の封印・提案と反映の区別・出典と公開の状態が変わっていないこと・反映後の一致"""
    m = read(bdir(n) / 'manifest.json')
    fd = read(bdir(n) / 'findings.json')
    ap = read(bdir(n) / 'applied.json') if (bdir(n) / 'applied.json').exists() else None
    F = files_by_id()
    ok = True

    def say(cond, msg):
        nonlocal ok
        ok = ok and cond
        print(('  ✓ ' if cond else '  ✗ ') + msg)
    rel = {pid: str(F[pid].relative_to(ROOT)) for pid in m['ids']}
    restored = 0
    for pid in m['ids']:
        blob = subprocess.run(['git', 'show', f'{m["git_commit"]}:{rel[pid]}'], cwd=ROOT, capture_output=True).stdout
        restored += hashlib.sha256(blob).hexdigest() == m['before_sha256'][pid]
    say(restored == len(m['ids']), f'点検前のデータを git から復元でき、sha256 が一致する（{restored}/{len(m["ids"])}）')
    say(sha(bdir(n) / 'findings.json') == m.get('findings_sha256'), '点検の記録が封印のときから変わっていない')
    if ap:
        say(ap['findings_sha256'] == m['findings_sha256'], '反映は封印した記録にもとづく')
        fixes = {i + 1 for i, x in enumerate(fd['findings']) if x['decision'] == 'fix'}
        say({a['finding'] for a in ap['applied']} == fixes, '反映したのは「修正する」とした指摘だけ（提案と反映を区別）')
        # 反映した時点の内容と比べる。あとの別の作業で直すことはあるので、いまの内容との違いは「参考」として出す
        after = {**{rel[pid]: h for pid, h in ap['after_sha256'].items()}, **ap.get('figures_after_sha256', {})}
        added = subprocess.run(['git', 'log', '--diff-filter=A', '--format=%H', '--', str((bdir(n) / 'applied.json').relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True).stdout.split()

        def at_apply(path):
            if not added:
                return (ROOT / path).read_bytes()   # まだコミットしていない
            return subprocess.run(['git', 'show', f'{added[-1]}:{path}'], cwd=ROOT, capture_output=True).stdout
        say(all(hashlib.sha256(at_apply(q)).hexdigest() == h for q, h in after.items()), '反映した時点の内容が、反映後の sha256 と一致する')
        later = [q for q, h in after.items() if sha(ROOT / q) != h]
        if later:
            print(f'  － 参考：反映のあと、別の作業で変わったファイル {len(later)}件：' + '、'.join(Path(q).parent.name for q in later))
        changed_rights = 0
        for pid in m['ids']:
            blob = subprocess.run(['git', 'show', f'{m["git_commit"]}:{rel[pid]}'], cwd=ROOT, capture_output=True).stdout
            old = json.loads(blob)
            new = json.loads(F[pid].read_text(encoding='utf-8'))
            changed_rights += json.dumps(old.get('rights'), sort_keys=True) != json.dumps(new.get('rights'), sort_keys=True) or old['quality']['status'] != new['quality']['status']
        say(changed_rights == 0, '出典・権利と公開の状態が変わっていない')
        holds = [x['id'] for x in fd['findings'] if x['decision'] == 'hold']
        kept = all(json.loads(F[pid].read_text(encoding='utf-8'))['quality']['checks']['ai']['result'] == '指摘あり・要人の確認' for pid in holds)
        say(kept, f'要人の確認の状態を問題に残している（{len(holds)}件）')
    return ok


def report(n):
    m = read(bdir(n) / 'manifest.json')
    fd = read(bdir(n) / 'findings.json')
    ap = read(bdir(n) / 'applied.json') if (bdir(n) / 'applied.json').exists() else None
    f = fd['findings']
    probs = {x['id'] for x in f}
    s = {
        '点検した問題': len(m['ids']), '指摘のあった問題': len(probs), '指摘': len(f),
        **{f'重大度：{k}': sum(1 for x in f if x['severity'] == k) for k in SEV},
        '修正した指摘': sum(1 for x in f if x['decision'] == 'fix'),
        '修正した問題': len({x['id'] for x in f if x['decision'] == 'fix'}),
        '要人の確認（保留）の指摘': sum(1 for x in f if x['decision'] == 'hold'),
        '要人の確認の問題': len({x['id'] for x in f if x['decision'] == 'hold'}),
        '直さない指摘': sum(1 for x in f if x['decision'] == 'no-change'),
        '反映済み': bool(ap), 'テスト': (ap or {}).get('tests', '未記録'),
    }
    for k, v in s.items():
        print(f'  {k}：{v}')
    return s


def main(argv):
    if len(argv) < 2 or argv[0] not in ('prepare', 'seal', 'apply', 'report', 'verify'):
        print(__doc__)
        return 0
    cmd, n = argv[0], argv[1]
    if cmd == 'prepare':
        prepare(n, int(argv[argv.index('--size') + 1]) if '--size' in argv else 50)
    elif cmd == 'seal':
        seal(n)
    elif cmd == 'apply':
        apply(n, '--dry-run' in argv)
    elif cmd == 'verify':
        return 0 if verify(n) else 1
    else:
        report(n)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
