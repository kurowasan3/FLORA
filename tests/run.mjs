// FLORA の検査をまとめて実行する（GitHub Actions でも同じものを実行）
//   node tests/run.mjs          データと単体テスト
//   node tests/run.mjs --e2e    ブラウザでの通し操作も（Playwright が必要）
// どれか1つでも失敗したら終了コード 1。
import { spawnSync } from 'child_process';
import fs from 'fs';
import os from 'os';
import path from 'path';
import { fileURLToPath } from 'url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const py = process.env.PYTHON || 'python3';
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'flora-'));

const steps = [
  ['正規データの Schema（問題・出典と権利・概念・法則・誤概念・問題セット）', py, ['tools/check_schema.py']],
  ['正規データの整合（ID の台帳・図の参照と漏れ・SVG の安全性・反応式のつり合い・学ぶのデータ・因果の答え・参照・単位）', py, ['tools/validate_content.py']],
  ['content/ から data/ を作り直すと同じになる', py, ['-c', `
import filecmp, sys
from pathlib import Path
sys.path.insert(0, 'tools')
import build_data as BD
t = Path(${JSON.stringify(path.join(tmp, 'data'))})
BD.build('content', t)
def files(d):
    return sorted(str(p.relative_to(d)) for p in Path(d).rglob('*') if p.is_file())
a, b = files('data'), files(t)
ok = a == b
if not ok:
    print('ファイルの違い：', sorted(set(a) ^ set(b))[:10])
for f in a:
    if f in b and not filecmp.cmp(Path('data') / f, t / f, shallow=False):
        print('中身が違う：', f); ok = False
if not ok:
    print('→ python3 tools/build_data.py を実行して data/ を作り直してください')
sys.exit(0 if ok else 1)`]],
  ['入力用の答え（読める・正解を入れると正解になる）', 'node', ['tools/check_answers.mjs', 'data']],
  ['すべての数式を KaTeX で描画できる', 'node', ['tools/check_katex.cjs']],
  ['自動採点の回帰テスト', 'node', ['tests/answer.test.mjs']],
  ['catalog.js・anim.js の単体テスト（共通ビュー・図・概念・学ぶのデータ・アニメーション・因果の計算・出題形式・検索・問題セット）', 'node', ['tests/catalog.test.mjs']],
  ['知識の地図（習得状況・前提のたどり方の計算、data/kmap/ の参照・つながり・問題との対応）', 'node', ['tests/kmap.test.mjs']],
  ['誤概念の検出と補強（js/misc_model.js）・補強問題と選択肢の整合', 'node', ['tests/misc.test.mjs']],
  ['出典・権利の公開の条件と、人の確認の反映（content/ の写しで）', py, ['tests/review_test.py']],
  ['AI 点検の運用（準備・封印・反映・要人の確認・出典を変えない）', py, ['tests/ai_audit_test.py']],
  ['解説・図表の監査（規則・読み取り専用）', py, ['tests/explanation_audit_test.py']],
  ['データからのグラフ（plot-json）の検証：表・式との一致・軸・上限', py, ['tests/plot_validate_test.py']],
  ['データからのグラフの描画（js/problem/plot.js）', 'node', ['tests/plot.test.mjs']],
  ['「表で見る」の表示の規則が描画側と検査側で同じ', py, ['tests/plot_display_parity_test.py']],
  ['グラフを付けた問題の受け入れの条件（封印との一致・許した4か所以外は変わらない・出典と人の確認は変わらない）', py, ['tools/plot_pilot.py', 'verify']],
  ['選択式の選択肢（content/choices.json）が入力用の答えと合っている', 'node', ['tools/make_choices.mjs', 'content', '--check']],
  ['同期の単体テスト（記録の合わせ方・にせ Supabase との通信）', 'node', ['tests/sync.test.mjs']],
  ['学習記録の保存・点検・バックアップ・移行（store.js）の単体テスト', 'node', ['tests/store.test.mjs']],
  ['学習記録の保全の境界条件（新しい schema・バックアップ形式・保存先の障害・複数タブ・移行の再試行）', 'node', ['tests/store_edge.test.mjs']],
  ['サーバー側の書き込み制限（supabase/guard.sql を PostgreSQL＝PGlite で）', 'node', ['tests/server_guard.test.mjs']],
  ['配信用の dist/（必要なファイルだけ・CSP・配信してはいけないものが無い）', py, ['tools/build_dist.py', path.join(tmp, 'dist')]],
  ['すべての JS モジュールを読み込める（構文エラーがない）', 'node', ['tests/syntax.test.mjs']],
];
if (process.argv.includes('--e2e')) steps.push(['ブラウザでの通し操作', 'node', ['tests/e2e.mjs']], ['今日の学習・解答の形式・ブックマーク・バックアップ（v0.2）', 'node', ['tests/e2e_modes.mjs']], ['知識の地図（PC・スマートフォン、ライト・ダーク、オフライン、問題・用語カードからの移動）', 'node', ['tests/e2e_kmap.mjs']], ['出典の確認中の印・誤概念の検出と補強問題・確認の画面（v0.4）', 'node', ['tests/e2e_phase2.mjs']], ['データからのグラフ・別解と補足（PC・スマートフォン、ライト・ダーク、オフライン）', 'node', ['tests/e2e_plot.mjs']]);

let failed = 0;
for (const [name, cmd, args] of steps) {
  const t0 = Date.now();
  const r = spawnSync(cmd, args, { cwd: root, encoding: 'utf8' });
  const ok = r.status === 0;
  const out = ((r.stdout || '') + (r.stderr || '')).split('\n')
    .filter(l => l.trim() && !/No character metrics|UserWarning|warn\(msg\)/.test(l));
  console.log(`${ok ? '✓' : '✗'} ${name}（${((Date.now() - t0) / 1000).toFixed(1)}秒）`);
  if (!ok) {
    failed++;
    console.log(out.slice(-25).map(l => '    ' + l).join('\n') || `    ${r.error || '終了コード ' + r.status}`);
  }
}
fs.rmSync(tmp, { recursive: true, force: true });
console.log(failed ? `\n${failed} 件失敗しました` : '\nすべて通りました');
process.exitCode = failed ? 1 : 0;
