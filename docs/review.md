# 人による確認（v0.4）

自動の検査（Schema・答えの採点・反応式・因果の計算など）では、**出典の類似・生物学の内容の正しさ・概念との結びつきの適否**は保証できない。これらは人が確認し、その結果を content/ に記録する。

## 手順

1. 確認する問題の束を作る（参考元の名前を含むので `reports/`＝git に入れない場所に書く）

   ```
   python3 tools/review_bundle.py --filter provisional --unit CEL-04 --limit 50
   ```
   `--filter`：`provisional`（確認中として公開中）・`withheld`（権利の確認ができるまで外した問題）・`unreviewed`（未確認）・`draft`（非公開）・`all`

2. 確認の画面を開く（配信はしない。手元で）

   ```
   python3 -m http.server 8000
   # http://localhost:8000/tools/review/?b=reports/review/provisional-CEL-04.json
   ```

3. 1問ずつ記録する（途中経過はブラウザに保存される）
   - **出典・権利**：4つを別々にチェックする（[rights.md](rights.md)）：出典を特定した／独自性を確認した（文面・数値・図表・選択肢・設定の組み立てを写していない）／利用許諾を得た／公開を承認する。
     「公開の承認」＋（「出典の特定」と「独自性の確認」、または「利用許諾」）がそろうと確認済み。そろわなければ記録だけ残る。
     あわせて、書き直しが必要／使わない／保留 を選べる
   - **内容の正しさ**：生物学・答え・解説 → 正しい／直す必要がある（直す点をメモ）
   - **概念との結びつき**：確認済み（この問題で実際に問われている）／要修正（近いが選び方が違う）／関連性が低い（語が出てくるだけ）／自動推定のまま。足りない概念は候補か名前で足す
   - **補強問題**（誤概念の補強問題になっている問題だけ）：適している／不十分／関係ない

4. 「確認の結果を書き出す」で JSON を保存し、反映する

   ```
   python3 tools/apply_review.py review-2026-12-20-名前.json --dry-run   # 何が変わるかを見る
   python3 tools/apply_review.py review-2026-12-20-名前.json
   python3 tools/validate_content.py && python3 tools/build_data.py
   ```

## 反映の決まり

| 記録 | content/ の変化 |
| --- | --- |
| 出典：4つの確認 | `rights.review.checks` に記録。利用許諾は `permission: granted`。条件がそろえば `cleared`（独自性の確認によるものは `permission: not-needed`）、確認待ち（`review`）の問題は公開する（図待ちの `draft` はそのまま）。そろわなければ状態は変えない |
| 出典：書き直しが必要・使わない | 公開中なら非公開（`hidden`）にする |
| 出典：保留 | `provisional`（2026-12 の台帳の問題だけ。ほかは未確認のまま） |
| 内容：正しい | `quality.checks.human = true` |
| 内容：直す必要がある | `checks.human = false`、`quality.note` に直す点、公開中なら確認待ち（`review`）に戻す |
| 概念 | `conceptStatus`（書かれていない概念は自動推定）。足した概念は確認済み |
| 補強問題 | `misconceptions.json` の `remedyStatus` |

誰が・いつ確認したかが `rights.review.by/date`・`quality.note` に残る。問題 ID は変えない。

## 自動推定と人の確認の区別

- 概念との結びつき（`tools/link_concepts.py`）・補強問題の選定は、**自動推定の候補**として扱う。知識の地図には「人が確認済み n問／自動推定の候補 m問」と出す
- 「関連性が低い」「要修正」にした結びつきは、知識の地図・習得の目安に使わない
- 自動で付け直しても、人が状態を付けた結びつきは消えない
