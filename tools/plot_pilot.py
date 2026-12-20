#!/usr/bin/env python3
"""データからのグラフを、決めた問題に1問ずつ付ける（封印 → 点検 → 記録 → 反映 → 検証）。docs/plot-json-design.md §6

  python3 tools/plot_pilot.py seal ID...      封印：対象・基準のコミット・変更前の sha256 を manifest.json に書く（あとから変えない）
  python3 tools/plot_pilot.py fill ID         下書きの plot.json の points を表・式から埋める
  python3 tools/plot_pilot.py check ID        下書きを検査する（tools/plot_lib.py。problem.json は変えない）
  python3 tools/plot_pilot.py apply ID        点検の記録（audit/ID.json）がそろっていれば problem.json に反映する
  python3 tools/plot_pilot.py verify          反映した問題について、受け入れの条件を確かめる
  python3 tools/plot_pilot.py revise-start ID 理由   反映ずみの図の alt・caption を直す準備（旧い記録は上書きしない）
  python3 tools/plot_pilot.py revise-apply ID        直した下書きと再点検の記録（audit/ID.revN.json）を反映する
  python3 tools/plot_pilot.py human-start ID 確認の記録 [追記…]   人による図の確認を反映する準備（確認の記録の sha256 を封印）
  python3 tools/plot_pilot.py human-apply ID                      quality.checks.figures を "auto" から "human" にする

人による図の確認（human-start・human-apply）で変えるのは quality.checks.figures と provenance.revisions の1行だけ。
quality.checks.human（問題全体の内容の確認）は変えない。

直すとき：旧い下書きは drafts/ID/figure.rev(N-1).json に写し、旧い audit・record はそのまま残す。
新しい点検は audit/ID.revN.json、反映の記録は records/ID.revN.json、準備の記録は revisions/ID.revN.json。
直せるのは図の alt と caption だけ（グラフの JSON・役割・ID は変えない）。provenance.revisions に1行足す。

下書き：reviews/plot-pilot/drafts/<ID>/figure.json（figures[] に足す項目）と plot.json（グラフ）
点検：reviews/plot-pilot/audit/<ID>.json（点検の項目ごとの判断と根拠。AI による）
反映の記録：reviews/plot-pilot/records/<ID>.json
problem.json で変えるのは、figures[] への追加・本解の先頭の figure ブロック・provenance.revisions・quality.checks.figures だけ。
"""
import copy
import hashlib
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import plot_lib as PL  # noqa: E402

DIR = ROOT / 'reviews' / 'plot-pilot'
MODEL = 'Claude（claude-opus-5-5）'
CHECKLIST = [
    ('values', 'グラフの値は問題文の表（と問題文の式）だけから作られ、検査を通った'),
    ('meaning', 'グラフにする意味がある（問題の要点が形・比較として見える。表のままで十分ではない）'),
    ('axes', '軸の量の名前・単位・範囲が問題文と合い、点がすべて範囲の中にある'),
    ('join', '測定点を線で結んでいない（結ぶなら joinNote に根拠がある）。式の系列は問題文の式で、外挿していない'),
    ('facts', 'alt・caption・note・系列名は表から直接読み取れる事実だけで、曲線の形の名前やしくみの解釈を含まない'),
    ('answer', '答えの手がかりになる図なので role は answer（答え合わせまで出さない）'),
    ('derived', '解説で求める値（問題文にない値）を使った線を描いていない'),
    ('distinct', '系列は印の形か線の種類で区別でき、色だけに頼らない'),
]
ALLOWED = ['figures（1つ追加）', 'solutions[0].blocks（先頭に figure ブロックを1つ追加）', 'provenance.revisions（1行追加）', 'quality.checks.figures（"auto"）']


def sha(b):
    return hashlib.sha256(b).hexdigest()


def git(*a):
    return subprocess.run(['git', *a], cwd=ROOT, capture_output=True, check=True).stdout


def problem_path(pid):
    return ROOT / 'content' / 'problems' / pid.split('-')[0] / pid / 'problem.json'


def read_json(p):
    return json.loads(Path(p).read_text())


def write_json(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n')


def manifest():
    m = DIR / 'manifest.json'
    if not m.exists():
        sys.exit('先に seal してください')
    want = (DIR / 'manifest.sha256').read_text().split()[0]
    if sha(m.read_bytes()) != want:
        sys.exit('manifest.json が封印のあとで変わっています（manifest.sha256 と合わない）')
    return read_json(m)


def item(m, pid):
    for it in m['items']:
        if it['id'] == pid:
            return it
    sys.exit(f'{pid} は封印した対象ではありません')


def cmd_seal(ids):
    if (DIR / 'manifest.json').exists():
        sys.exit('すでに封印しています（manifest.json は変えない）')
    head = git('rev-parse', 'HEAD').decode().strip()
    items = []
    for pid in ids:
        pp = problem_path(pid)
        rel = str(pp.relative_to(ROOT))
        committed = git('show', f'{head}:{rel}')
        if committed != pp.read_bytes():
            sys.exit(f'{pid}：作業ツリーの problem.json が基準のコミットと違います。封印の前にそろえてください')
        items.append({'id': pid, 'file': rel, 'sha256_before': sha(committed),
                      'figure': {'id': 'a-plot1', 'src': 'a-plot1.json', 'role': 'answer', 'kind': 'graph', 'format': 'plot-json'}})
    m = {'what': 'データからのグラフ（plot-json）を1問ずつ付ける（最初の段階）', 'date': date.today().isoformat(), 'by': MODEL,
         'base_commit': head, 'design': 'docs/plot-json-design.md', 'items': items, 'allowed_changes': ALLOWED,
         'unchanged': ['id', 'answer（採点を含む）', 'statement', '解説の文章', 'rights', 'quality.checks.human', 'quality.checks.ai', '学習記録の形式'],
         'checklist': [{'key': k, 'text': t} for k, t in CHECKLIST],
         'note': 'コミットは結果を見てから判断するため、変更前の状態は base_commit（git にある）と sha256_before で保証する'}
    write_json(DIR / 'manifest.json', m)
    (DIR / 'manifest.sha256').write_text(sha((DIR / 'manifest.json').read_bytes()) + '  manifest.json\n')
    print(f'封印しました：{len(items)} 問、基準のコミット {head[:7]}')


def draft(pid):
    d = DIR / 'drafts' / pid
    return d, read_json(d / 'figure.json'), d / 'plot.json'


def cmd_fill(pid):
    item(manifest(), pid)
    d, fig, pj = draft(pid)
    spec = PL.fill_points(read_json(pj), read_json(problem_path(pid)))
    write_json(pj, spec)
    print(f'{pid}：points を埋めました（{", ".join(f"{s["id"]} {len(s["points"])}点" for s in spec["series"])}）')


def check_draft(pid):
    d, fig, pj = draft(pid)
    p = read_json(problem_path(pid))
    return PL.check_plot(pj, p, fig)


def cmd_check(pid):
    item(manifest(), pid)
    errs, warns = check_draft(pid)
    for m in errs:
        print('✗', m)
    for m in warns:
        print('△', m)
    print(f'{pid}：エラー {len(errs)} 件、警告 {len(warns)} 件')
    return 1 if errs else 0


def cmd_apply(pid):
    m = manifest()
    it = item(m, pid)
    rec_path = DIR / 'records' / f'{pid}.json'
    if rec_path.exists():
        sys.exit(f'{pid} はすでに反映しています')
    # 1問ずつ：前の問題の反映が終わるまで次に進まない（封印の順）
    order = [x['id'] for x in m['items']]
    for prev in order[:order.index(pid)]:
        if not (DIR / 'records' / f'{prev}.json').exists():
            sys.exit(f'先に {prev} を反映してください（1問ずつ、封印の順）')
    pp = problem_path(pid)
    before = pp.read_bytes()
    if sha(before) != it['sha256_before']:
        sys.exit(f'{pid}：problem.json が封印のときと違います')
    errs, warns = check_draft(pid)
    if errs:
        sys.exit(f'{pid}：下書きの検査にエラーがあります：{errs[0]}')
    audit_path = DIR / 'audit' / f'{pid}.json'
    if not audit_path.exists():
        sys.exit(f'{pid}：点検の記録 {audit_path.relative_to(ROOT)} がありません')
    audit = read_json(audit_path)
    keys = {k for k, _ in CHECKLIST}
    got = {c['key']: c for c in audit['checks']}
    if set(got) != keys or not all(c['ok'] is True and c.get('why') for c in got.values()):
        sys.exit(f'{pid}：点検の項目がそろっていないか、満たしていない項目があります')
    if audit.get('draft_sha256') != sha((DIR / 'drafts' / pid / 'plot.json').read_bytes()):
        sys.exit(f'{pid}：点検の記録の draft_sha256 が、いまの下書きの plot.json と合いません（点検したものと違う）')
    if warns and not audit.get('warnings_reviewed'):
        sys.exit(f'{pid}：警告があります。点検の記録で扱いを書いてください：{warns}')
    d, fig, pj = draft(pid)
    if {k: fig[k] for k in it['figure']} != it['figure']:
        sys.exit(f'{pid}：図の ID・ファイル・役割が封印のときと違います')
    p = read_json(pp)
    if any(f['id'] == fig['id'] for f in p['figures']):
        sys.exit(f'{pid}：図 {fig["id"]} はすでにあります')
    new = copy.deepcopy(p)
    new['figures'].append(fig)
    new['solutions'][0]['blocks'].insert(0, {'type': 'figure', 'ref': fig['id']})
    new.setdefault('provenance', {}).setdefault('revisions', []).append({
        'date': date.today().isoformat(), 'by': MODEL,
        'note': f'データからのグラフ {fig["id"]}（plot-json、問題文の表{"・式" if any(s["source"]["kind"] == "formula" for s in read_json(pj)["series"]) else ""}の値）を解説の先頭に追加。値は tools/plot_lib.py で照合。点検 reviews/plot-pilot/audit/{pid}.json'})
    new['quality']['checks']['figures'] = 'auto'
    (pp.parent / fig['src']).write_text(pj.read_text())
    pp.write_text(json.dumps(new, ensure_ascii=False, indent=1) + '\n')
    # 書式（インデント）が元と同じか：変更前のファイルを同じ書き方で書き直すと一致すること
    if json.dumps(p, ensure_ascii=False, indent=1) + '\n' != before.decode():
        pp.write_bytes(before)
        (pp.parent / fig['src']).unlink()
        sys.exit(f'{pid}：problem.json の書式が想定と違うため、元に戻しました')
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'validate_content.py')], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0 or '警告 0件' not in r.stdout:
        pp.write_bytes(before)
        (pp.parent / fig['src']).unlink()
        sys.exit(f'{pid}：反映後の検査が通らないので元に戻しました\n{r.stdout[-800:]}')
    write_json(rec_path, {'id': pid, 'date': date.today().isoformat(), 'by': MODEL,
                          'sha256_before': it['sha256_before'], 'sha256_after': sha(pp.read_bytes()),
                          'plot_sha256': sha((pp.parent / fig['src']).read_bytes()),
                          'audit': str(audit_path.relative_to(ROOT)), 'audit_sha256': sha(audit_path.read_bytes()),
                          'validate': r.stdout.strip().splitlines()[-1], 'warnings': warns})
    print(f'{pid}：反映しました（{r.stdout.strip().splitlines()[-1]}）')


def chain(pid):
    """反映の記録を順に：records/ID.json, records/ID.rev2.json, …"""
    out = []
    p = DIR / 'records' / f'{pid}.json'
    n = 1
    while p.exists():
        out.append((n, p))
        n += 1
        p = DIR / 'records' / f'{pid}.rev{n}.json'
    return out


def cmd_revise_start(pid, reason):
    m = manifest()
    item(m, pid)
    ch = chain(pid)
    if not ch:
        sys.exit(f'{pid} はまだ反映していません')
    n = ch[-1][0] + 1
    start = DIR / 'revisions' / f'{pid}.rev{n}.json'
    if start.exists():
        sys.exit(f'{start.relative_to(ROOT)} がすでにあります')
    last = read_json(ch[-1][1])
    pp = problem_path(pid)
    if sha(pp.read_bytes()) != last['sha256_after']:
        sys.exit(f'{pid}：problem.json が最後の反映の記録と違います')
    d = DIR / 'drafts' / pid
    old_fig = d / f'figure.rev{n - 1}.json'
    if old_fig.exists():
        sys.exit(f'{old_fig.relative_to(ROOT)} がすでにあります')
    old_fig.write_bytes((d / 'figure.json').read_bytes())
    prev_audit = DIR / last['audit'].split('reviews/plot-pilot/', 1)[1]
    write_json(start, {'id': pid, 'revision': n, 'date': date.today().isoformat(), 'by': MODEL, 'reason': reason,
                       'previous_record': str(ch[-1][1].relative_to(ROOT)), 'previous_record_sha256': sha(ch[-1][1].read_bytes()),
                       'previous_audit': last['audit'], 'previous_audit_sha256': sha(prev_audit.read_bytes()),
                       'previous_figure_draft': str(old_fig.relative_to(ROOT)), 'previous_figure_draft_sha256': sha(old_fig.read_bytes()),
                       'problem_sha256_at_start': last['sha256_after'], 'editable': ['alt', 'caption']})
    print(f'{pid}：第{n}版の準備をしました。drafts/{pid}/figure.json を直し、audit/{pid}.rev{n}.json に点検を書いてください')


def cmd_revise_apply(pid):
    m = manifest()
    it = item(m, pid)
    ch = chain(pid)
    n = ch[-1][0] + 1
    start_p = DIR / 'revisions' / f'{pid}.rev{n}.json'
    if not start_p.exists():
        sys.exit(f'先に revise-start してください（{start_p.relative_to(ROOT)} がない）')
    start = read_json(start_p)
    last = read_json(ch[-1][1])
    pp = problem_path(pid)
    before = pp.read_bytes()
    if sha(before) != start['problem_sha256_at_start'] or sha(before) != last['sha256_after']:
        sys.exit(f'{pid}：problem.json が準備のときと違います')
    if sha(ch[-1][1].read_bytes()) != start['previous_record_sha256']:
        sys.exit(f'{pid}：旧い反映の記録が準備のあとで変わっています')
    d, fig, pj = draft(pid)
    src = pp.parent / it['figure']['src']
    if sha(pj.read_bytes()) != sha(src.read_bytes()):
        sys.exit(f'{pid}：グラフの JSON は直せません（下書きの plot.json と反映ずみの {it["figure"]["src"]} が違う）')
    p = read_json(pp)
    cur = next(f for f in p['figures'] if f['id'] == it['figure']['id'])
    changed = sorted(k for k in set(cur) | set(fig) if cur.get(k) != fig.get(k))
    if not changed:
        sys.exit(f'{pid}：直したところがありません')
    if not set(changed) <= set(start['editable']):
        sys.exit(f'{pid}：直せるのは {start["editable"]} だけです（{changed}）')
    errs, warns = check_draft(pid)
    if errs:
        sys.exit(f'{pid}：下書きの検査にエラーがあります：{errs[0]}')
    audit_path = DIR / 'audit' / f'{pid}.rev{n}.json'
    if not audit_path.exists():
        sys.exit(f'{pid}：点検の記録 {audit_path.relative_to(ROOT)} がありません')
    audit = read_json(audit_path)
    got = {c['key']: c for c in audit['checks']}
    if set(got) != {k for k, _ in CHECKLIST} or not all(c['ok'] is True and c.get('why') for c in got.values()):
        sys.exit(f'{pid}：点検の項目がそろっていないか、満たしていない項目があります')
    if audit.get('draft_sha256') != sha(pj.read_bytes()) or audit.get('figure_sha256') != sha((d / 'figure.json').read_bytes()):
        sys.exit(f'{pid}：点検の記録の draft_sha256・figure_sha256 が、いまの下書きと合いません')
    if warns and not audit.get('warnings_reviewed'):
        sys.exit(f'{pid}：警告があります：{warns}')
    new = copy.deepcopy(p)
    new['figures'] = [fig if f['id'] == fig['id'] else f for f in new['figures']]
    new['provenance']['revisions'].append({
        'date': date.today().isoformat(), 'by': MODEL,
        'note': f'図 {fig["id"]} の {"・".join(changed)} を修正（{start["reason"]}）。グラフの値は変えていない。点検 reviews/plot-pilot/audit/{pid}.rev{n}.json'})
    pp.write_text(json.dumps(new, ensure_ascii=False, indent=1) + '\n')
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'validate_content.py')], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0 or '警告 0件' not in r.stdout:
        pp.write_bytes(before)
        sys.exit(f'{pid}：反映後の検査が通らないので元に戻しました\n{r.stdout[-800:]}')
    write_json(DIR / 'records' / f'{pid}.rev{n}.json', {
        'id': pid, 'revision': n, 'date': date.today().isoformat(), 'by': MODEL, 'reason': start['reason'],
        'previous_record': start['previous_record'], 'previous_record_sha256': start['previous_record_sha256'],
        'start': str(start_p.relative_to(ROOT)), 'start_sha256': sha(start_p.read_bytes()),
        'changed': [f'figures[{fig["id"]}].{k}' for k in changed] + ['provenance.revisions（1行追加）'],
        'sha256_before': sha(before), 'sha256_after': sha(pp.read_bytes()),
        'plot_sha256': sha(src.read_bytes()), 'figure_sha256': sha((d / 'figure.json').read_bytes()),
        'audit': str(audit_path.relative_to(ROOT)), 'audit_sha256': sha(audit_path.read_bytes()),
        'validate': r.stdout.strip().splitlines()[-1], 'warnings': warns})
    print(f'{pid}：第{n}版を反映しました（{"・".join(changed)}。{r.stdout.strip().splitlines()[-1]}）')


def human_review_ok(pid, review_path, prob_sha):
    """確認の記録で、この問題の4項目がすべて「問題なし」で、対象の sha256 が一致するか。理由の文字列（空なら合格）"""
    rv = read_json(review_path)
    if not rv.get('complete') or rv.get('counts', {}).get('unchecked'):
        return '確認の記録が完了していない'
    pr = next((x for x in rv['problems'] if x['id'] == pid), None)
    if not pr:
        return '確認の記録にこの問題がない'
    bad = [k for k, c in pr['checks'].items() if c['state'] != 'ok']
    if bad:
        return f'「問題なし」でない項目がある：{bad}'
    if pr['sha256']['problem'] != prob_sha:
        return '確認したときの problem.json と、いまの problem.json が違う'
    return ''


def cmd_human_start(pid, review, addenda):
    m = manifest()
    it = item(m, pid)
    ch = chain(pid)
    if not ch:
        sys.exit(f'{pid} はまだ反映していません')
    n = ch[-1][0] + 1
    start = DIR / 'revisions' / f'{pid}.rev{n}.json'
    if start.exists():
        sys.exit(f'{start.relative_to(ROOT)} がすでにあります')
    last = read_json(ch[-1][1])
    pp = problem_path(pid)
    cur = pp.read_bytes()
    if sha(cur) != last['sha256_after']:
        sys.exit(f'{pid}：problem.json が最後の反映の記録と違います')
    if json.loads(cur)['quality']['checks'].get('figures') != 'auto':
        sys.exit(f'{pid}：quality.checks.figures が "auto" ではありません')
    rp = ROOT / review
    why = human_review_ok(pid, rp, sha(cur))
    if why:
        sys.exit(f'{pid}：{why}')
    write_json(start, {'id': pid, 'revision': n, 'kind': 'human-figures', 'date': date.today().isoformat(), 'by': MODEL,
                       'reason': '人による図の確認（4項目すべて「問題なし」）を quality.checks.figures に反映する',
                       'review': review, 'review_sha256': sha(rp.read_bytes()),
                       'addenda': [{'path': a, 'sha256': sha((ROOT / a).read_bytes())} for a in addenda],
                       'previous_record': str(ch[-1][1].relative_to(ROOT)), 'previous_record_sha256': sha(ch[-1][1].read_bytes()),
                       'problem_sha256_at_start': last['sha256_after'], 'change': 'quality.checks.figures: "auto" → "human"'})
    print(f'{pid}：第{n}版（人による図の確認の反映）の準備をしました')


def cmd_human_apply(pid):
    m = manifest()
    item(m, pid)
    ch = chain(pid)
    n = ch[-1][0] + 1
    start_p = DIR / 'revisions' / f'{pid}.rev{n}.json'
    if not start_p.exists():
        sys.exit(f'先に human-start してください（{start_p.relative_to(ROOT)} がない）')
    start = read_json(start_p)
    if start.get('kind') != 'human-figures':
        sys.exit(f'{start_p.relative_to(ROOT)} は人による図の確認の準備ではありません')
    last = read_json(ch[-1][1])
    pp = problem_path(pid)
    before = pp.read_bytes()
    if sha(before) != start['problem_sha256_at_start'] or sha(before) != last['sha256_after']:
        sys.exit(f'{pid}：problem.json が準備のときと違います')
    if sha(ch[-1][1].read_bytes()) != start['previous_record_sha256']:
        sys.exit(f'{pid}：旧い反映の記録が準備のあとで変わっています')
    rp = ROOT / start['review']
    if sha(rp.read_bytes()) != start['review_sha256'] or any(sha((ROOT / a['path']).read_bytes()) != a['sha256'] for a in start['addenda']):
        sys.exit(f'{pid}：確認の記録が準備のあとで変わっています')
    why = human_review_ok(pid, rp, sha(before))
    if why:
        sys.exit(f'{pid}：{why}')
    p = read_json(pp)
    new = copy.deepcopy(p)
    new['quality']['checks']['figures'] = 'human'
    new['provenance']['revisions'].append({
        'date': date.today().isoformat(), 'by': MODEL,
        'note': f'人による図の確認（{start["review"]}、4項目すべて「問題なし」）を受けて quality.checks.figures を "human" に。quality.checks.human（問題全体の内容の確認）は変えていない'})
    pp.write_text(json.dumps(new, ensure_ascii=False, indent=1) + '\n')
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'validate_content.py')], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0 or '警告 0件' not in r.stdout:
        pp.write_bytes(before)
        sys.exit(f'{pid}：反映後の検査が通らないので元に戻しました\n{r.stdout[-800:]}')
    src = pp.parent / 'a-plot1.json'
    write_json(DIR / 'records' / f'{pid}.rev{n}.json', {
        'id': pid, 'revision': n, 'kind': 'human-figures', 'date': date.today().isoformat(), 'by': MODEL, 'reason': start['reason'],
        'previous_record': start['previous_record'], 'previous_record_sha256': start['previous_record_sha256'],
        'start': str(start_p.relative_to(ROOT)), 'start_sha256': sha(start_p.read_bytes()),
        'review': start['review'], 'review_sha256': start['review_sha256'],
        'changed': ['quality.checks.figures（"auto" → "human"）', 'provenance.revisions（1行追加）'],
        'sha256_before': sha(before), 'sha256_after': sha(pp.read_bytes()), 'plot_sha256': sha(src.read_bytes()),
        'audit': last['audit'], 'audit_sha256': last['audit_sha256'],
        'validate': r.stdout.strip().splitlines()[-1]})
    print(f'{pid}：第{n}版を反映しました（quality.checks.figures = "human"。{r.stdout.strip().splitlines()[-1]}）')


def strip_allowed(p, fig_id, nrev=1):
    q = copy.deepcopy(p)
    q['figures'] = [f for f in q['figures'] if f['id'] != fig_id]
    bl = q['solutions'][0]['blocks']
    if bl and bl[0] == {'type': 'figure', 'ref': fig_id}:
        bl.pop(0)
    revs = q.get('provenance', {}).get('revisions')
    for _ in range(nrev):
        if revs:
            revs.pop()
    if revs is not None and not revs:
        del q['provenance']['revisions']
    q['quality']['checks'].pop('figures', None)
    return q


def cmd_verify():
    m = manifest()
    ok = True

    def say(cond, msg):
        nonlocal ok
        print(('✓ ' if cond else '✗ ') + msg)
        ok = ok and cond
    applied = [it for it in m['items'] if (DIR / 'records' / f'{it["id"]}.json').exists()]
    say(len(applied) > 0, f'反映した問題：{len(applied)}／{len(m["items"])}')
    for it in applied:
        pid = it['id']
        ch = chain(pid)
        recs = [read_json(p) for _, p in ch]
        rec, last = recs[0], recs[-1]
        before = git('show', f'{m["base_commit"]}:{it["file"]}')
        say(sha(before) == it['sha256_before'] == rec['sha256_before'], f'{pid}：変更前の状態を git から復元でき、sha256 が封印と一致')
        for k in range(1, len(recs)):
            r, prev_p = recs[k], ch[k - 1][1]
            say(r['sha256_before'] == recs[k - 1]['sha256_after'], f'{pid}：第{k + 1}版の変更前が第{k}版の変更後と一致')
            say(sha(prev_p.read_bytes()) == r['previous_record_sha256'], f'{pid}：第{k}版の反映の記録は上書きされていない')
            if r.get('kind') == 'human-figures':
                st = ROOT / r['start']
                sd = read_json(st)
                say(sha(st.read_bytes()) == r['start_sha256'], f'{pid}：第{k + 1}版（人による図の確認）の準備の記録が変わっていない')
                rp = ROOT / r['review']
                say(sha(rp.read_bytes()) == r['review_sha256'] and all(sha((ROOT / a['path']).read_bytes()) == a['sha256'] for a in sd['addenda']),
                    f'{pid}：人による確認の記録（と追記）が反映のときから変わっていない')
                say(human_review_ok(pid, rp, r['sha256_before']) == '', f'{pid}：確認の記録で4項目すべて「問題なし」、確認した problem.json が第{k}版の変更後と一致')
                continue
            st = DIR / r['start'].split('reviews/plot-pilot/', 1)[1]
            sd = read_json(st)
            say(sha(st.read_bytes()) == r['start_sha256'], f'{pid}：第{k + 1}版の準備の記録が変わっていない')
            pa = ROOT / sd['previous_audit']
            say(sha(pa.read_bytes()) == sd['previous_audit_sha256'], f'{pid}：第{k}版の点検の記録は上書きされていない')
            pf = ROOT / sd['previous_figure_draft']
            say(sha(pf.read_bytes()) == sd['previous_figure_draft_sha256'], f'{pid}：第{k}版の図の下書きが残っている')
            old_f, new_f = read_json(pf), read_json(DIR / 'drafts' / pid / 'figure.json')
            diff = sorted(x for x in set(old_f) | set(new_f) if old_f.get(x) != new_f.get(x))
            say(diff and set(diff) <= {'alt', 'caption'}, f'{pid}：第{k + 1}版で変えたのは図の {"・".join(diff)} だけ')
            say(sha((DIR / 'drafts' / pid / 'figure.json').read_bytes()) == r['figure_sha256'] or k < len(recs) - 1, f'{pid}：第{k + 1}版の図の下書きが記録と一致')
        cur = problem_path(pid).read_bytes()
        say(sha(cur) == last['sha256_after'], f'{pid}：いまの problem.json が最後の反映の記録（第{len(recs)}版）と一致')
        p0, p1 = json.loads(before), json.loads(cur)
        fig = it['figure']['id']
        q0 = copy.deepcopy(p0)
        q0['quality']['checks'].pop('figures', None)
        say(strip_allowed(p1, fig, len(recs)) == q0, f'{pid}：許した4か所以外は変わっていない（provenance.revisions は {len(recs)} 行追加）')
        for k in ('id', 'answer', 'statement', 'rights'):
            say(p0[k] == p1[k], f'{pid}：{k} は変わっていない')
        say(p0['quality']['checks'].get('human') == p1['quality']['checks'].get('human'), f'{pid}：quality.checks.human は変わっていない')
        want_fig = 'human' if any(r.get('kind') == 'human-figures' for r in recs) else 'auto'
        say(p1['quality']['checks'].get('figures') == want_fig, f'{pid}：quality.checks.figures は "{want_fig}"')
        say(p0['quality']['checks'].get('ai') == p1['quality']['checks'].get('ai'), f'{pid}：quality.checks.ai は変わっていない')
        t0 = [b for b in p0['solutions'][0]['blocks']]
        t1 = [b for b in p1['solutions'][0]['blocks'] if b.get('type') != 'figure' or b.get('ref') != fig]
        say(t0 == t1 and p0['solutions'][1:] == p1['solutions'][1:], f'{pid}：解説の文章は変わっていない')
        src = problem_path(pid).parent / it['figure']['src']
        say(src.exists() and all(sha(src.read_bytes()) == r['plot_sha256'] for r in recs), f'{pid}：グラフの JSON が記録と一致（版を通して変わっていない）')
        f1 = next(f for f in p1['figures'] if f['id'] == fig)
        say(f1 == read_json(DIR / 'drafts' / pid / 'figure.json'), f'{pid}：問題の図の項目が最新の下書きと一致')
        errs, warns = PL.check_plot(src, p1, f1)
        say(not errs and not warns, f'{pid}：グラフの検査（表・式との一致・表示の精度・軸）エラー {len(errs)}・警告 {len(warns)}')
        for (n, _), r in zip(ch, recs):
            a = ROOT / r['audit']
            say(sha(a.read_bytes()) == r['audit_sha256'], f'{pid}：第{n}版の点検の記録が反映のときから変わっていない')
    # 封印していない問題には figures の plot-json がない
    others = []
    for pp in (ROOT / 'content' / 'problems').glob('*/*/problem.json'):
        p = read_json(pp)
        if any(f['format'] == 'plot-json' for f in p['figures']) and p['id'] not in {x['id'] for x in applied}:
            others.append(p['id'])
    say(not others, f'封印した問題のほかに plot-json を持つ問題はない {others}')
    print('受け入れの条件をすべて満たしました' if ok else '満たしていない条件があります')
    return 0 if ok else 1


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    c, rest = argv[0], argv[1:]
    if c == 'seal':
        return cmd_seal(rest)
    if c == 'fill':
        return cmd_fill(rest[0])
    if c == 'check':
        return cmd_check(rest[0])
    if c == 'apply':
        return cmd_apply(rest[0])
    if c == 'verify':
        return cmd_verify()
    if c == 'revise-start':
        return cmd_revise_start(rest[0], ' '.join(rest[1:]) or sys.exit('理由を書いてください'))
    if c == 'revise-apply':
        return cmd_revise_apply(rest[0])
    if c == 'human-start':
        return cmd_human_start(rest[0], rest[1], rest[2:])
    if c == 'human-apply':
        return cmd_human_apply(rest[0])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]) or 0)
