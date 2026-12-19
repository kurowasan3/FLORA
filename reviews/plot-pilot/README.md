# reviews/plot-pilot：データからのグラフを6問に付けた記録

**いまの状態は第2版です。** 最終の報告は [report.rev2.md](report.rev2.md) です。

| 版 | 内容 | 報告 |
|---|---|---|
| 第1版 | 6問にグラフを付けた（封印 → 点検 → 反映） | [report.rev1.md](report.rev1.md)（旧い記録。中身は第1版のときのまま） |
| 第2版（いま） | CEL-ENZ-027・HOM-GLU-016 の alt を直した。表示の精度の検査を足した | [report.rev2.md](report.rev2.md) |

**人による確認はしていません。** 点検はすべて AI（Claude、claude-opus-5-5）が行いました。`quality.checks.human` は変えていません。人に確認してほしいことは [human-check.md](human-check.md) にあります。

## ファイル

| 場所 | 中身 | 版 |
|---|---|---|
| `manifest.json`・`manifest.sha256` | 封印（対象の6問・基準のコミット `5d61bb9`・変更前の sha256） | 第1版から変えていない |
| `drafts/<ID>/plot.json`・`figure.json` | グラフの JSON と、問題の `figures[]` に足した項目の下書き（`figure.json` はいまの版） | — |
| `drafts/<ID>/figure.rev1.json` | 第2版で直す前の図の下書き | 第1版 |
| `audit/<ID>.json` | 点検の記録 | 第1版 |
| `audit/<ID>.rev2.json` | 直したあとの点検の記録 | 第2版 |
| `records/<ID>.json` | 反映の記録 | 第1版 |
| `records/<ID>.rev2.json` | 第2版の反映の記録（第1版の記録の sha256 を持つ） | 第2版 |
| `revisions/<ID>.rev2.json` | 第2版の準備の記録（理由・旧い記録の sha256） | 第2版 |
| `snapshots/2026-12-19-before-rev2/` | 第2版の作業の前の記録一式の写しと `SHA256SUMS` | 第1版の写し |
| `human-check.md` | 人による画面の確認が必要なこと | — |

確かめるには、`python3 tools/plot_pilot.py verify` を実行します。版のつながり、旧い記録が上書きされていないこと、許した4か所以外が変わっていないことを確かめます。

ファイルの名前の版は、記録の内容の版です。コミットの順序を、作業の時刻の順序の証明として扱わないでください。
