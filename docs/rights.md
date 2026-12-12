# 出典・権利の管理（v0.4）

問題を公開してよいかは、内容の正しさとは別に**出典・権利**で決める。判定は `tools/rights_lib.py` の `publish_block()` だけで行い、検査（`validate_content.py`）とビルド（`build_data.py`）が同じ関数を使う。

## problem.json の `rights`

| 項目 | 値 | 意味 |
| --- | --- | --- |
| `origin` | `original` 自作／`inspired` 既存の問題から着想を得て新しく作成／`adapted` 改変／`quoted` 引用・転載／`licensed` 使用許諾／`unknown` 不明 | 問題全体の作り方 |
| `components` | `{statement, figures, solution, choices}` → origin | 部分ごとに違うときだけ書く（書かない部分は `origin` と同じ） |
| `sourceKind` | `none`・`entrance-exam`・`olympiad`・`commercial-workbook`・`textbook`・`other` | 参考元の**種類**だけ。名前は書かない |
| `relation` | `based-on`（元の問題をもとに）／`variant`（難関類題） | 着想を得た問題のとき |
| `permission` | `not-needed`・`granted`・`requested`・`unknown`・`denied` | 権利者の許諾 |
| `modification` | `allowed`・`not-allowed`・`unknown`・`not-applicable` | 改変してよいか |
| `license` `credit` | 文字列 | 使用許諾の条件・表示する出典（必要なとき） |
| `review` | `{status, by, date, note, checks}` | 人による確認。status は下の表、checks は4つの確認（下） |

| review.status | 意味 |
| --- | --- |
| `unreviewed` | 未確認 |
| `provisional` | 確認中のまま公開を続ける（2026-12 の台帳にある問題だけ） |
| `cleared` | 確認済み：下の条件がそろった |
| `needs-rewrite` | 書き直しが必要 |
| `rejected` | 使わない |

### 4つの確認（`review.checks`）

出典を確かめたことと、公開してよいことは別なので、次の4つを別々に記録する。

| 項目 | 意味 |
| --- | --- |
| `source` 出典の特定 | 参考元の問題を手元で開き、この問題と照らした |
| `originality` 独自性の確認 | 問題文・数値（表やグラフの値）・図表・選択肢・実験設定の組み立てを写していない（考え方・生物学の事実が同じなのは問題ない）。**5つの部分をそれぞれ元の問題と比べた記録（`review.compared`：statement・numbers・figures・choices・setup）がそろったときだけ数える** |
| `license` 利用許諾 | 権利者から、この使い方（公開・改変・有料での提供を含む）の許諾を得た。`permission: granted` と対応し、条件は note・`license` に |
| `approved` 公開の承認 | 運営者として公開してよいと判断した |

**確認済み（cleared）＝ 公開の承認 ＋（出典の特定 かつ 独自性の確認、または 利用許諾）**。`tools/rights_lib.py` の `cleared_ok()` で検査し、`cleared` なのに足りないとエラーになる。足りないうちは記録だけ残り、公開の状態は変わらない。

参考元の具体的な名前（問題集名・年度・問題番号）は**公開リポジトリに置かない**。`private/sources.json`（`.gitignore` 済み）に問題 ID ごとに置き、確認の画面だけが読む。

## 公開の条件

1. 確認の結果が「書き直しが必要」「使わない」なら公開しない
2. 使っている部分（問題文・図・解説・選択肢）のどれかの出典が `unknown` なら公開しない
3. `original` は公開できる
4. `quoted`・`adapted`・`licensed` を含むなら、`permission: granted` のときだけ
5. `inspired` を含むなら、`review.status: cleared` のときだけ。例外として、`content/rights/provisional.json` にある問題は `provisional` のまま公開を続ける
6. ただし `content/rights/withheld.json` にある問題は、`cleared` になるまで公開しない（`provisional` でも外す）

`quality.status: published` なのに条件を満たさない問題は、検査でエラーになる（ビルドも出さない）。6. で外した問題だけは、問題データ（`quality.status` を含む）を変えずに台帳で外しているので、エラーにしない。

## 2026-12 の判断（利用者の決定）

問題管理表から取り込んだ 1580問は、すべて大学入試の過去問・生物学オリンピック予選・市販の問題集を参考元として AI が作成したもので、元の問題との類似は未確認だった。

- 公開中だった **1345問**：人が確認するまで「確認中（provisional）」として公開を続ける。画面に「出典の確認中」の印を出し、利用規約に説明と連絡先を書いた。一覧は `content/rights/provisional.json`。**この台帳に問題を足してはいけない**（検査が 2026-12-12 より後に作った問題を拒む）
- 非公開だった **235問**（図の SVG 待ち）：`unreviewed`。SVG を入れても、確認済みにするまで公開されない
- FLORA の学ぶのデータから作った **293問**：`original`

| 参考元の種類 | 公開中（確認中） | 非公開 |
| --- | --- | --- |
| 市販問題集 | 554 | 141 |
| 大学入試 | 537 | 70 |
| 生物学オリンピック | 254 | 24 |

## 2026-12-12 の判断の変更（利用者の決定）

収益化を考え、**市販問題集から着想を得た 554問を公開対象から外した**（`content/rights/withheld.json`）。

- 問題 ID・問題文・答え・解説・`problem.json` は**変えていない**。外したのは台帳だけ
- 学習記録（解答・復習・ブックマーク・メモ・誤概念）は端末とアカウントにそのまま残る。外した問題は出題・検索・復習・定着度・知識の地図の対象にならないだけで、記録の保存・同期では消えない（`tests/e2e_phase2.mjs` で確かめている）
- 再公開：4つの確認で「確認済み」の条件がそろうと、台帳に載ったままでも公開される。出典を確かめただけ、または許諾を得ただけでは公開しない。「書き直しが必要」にしたものは独自の問題に置き換える
- 大学入試由来 537問・生物学オリンピック由来 254問は「確認中」として公開を続ける。これも権利の確認が済んだことを意味しないので、印は出し続ける。恒久的な状態ではない

| | 変更前 | 変更後 |
| --- | --- | --- |
| 公開 | 1638 | 1084 |
| 　自作 | 293 | 293 |
| 　大学入試由来（確認中） | 537 | 537 |
| 　オリンピック由来（確認中） | 254 | 254 |
| 　市販問題集由来（確認中） | 554 | 0 |
| 非公開 | 235 | 789（図待ち 235・外した 554） |

確認の束：`python3 tools/review_bundle.py --filter withheld`（外した問題）、`--filter provisional`（公開中の確認中。外した問題は含まない）。

## 確認中の 791問の確認の順番

`tools/review_bundle.py` は既定で、元の問題に依拠しやすい特徴の多い順に並べる（**確認の順番を決める目安で、権利の判断ではない**）：数値の表 3・数値が多い 2・図 2・元の問題をもとにした（難関類題でない）2・長い問題文 1・実験／計算の形式 1。同じ点数の中では単元を順に回す。

| 点数 | 9 | 8 | 7 | 6 | 5 | 4 | 3 以下 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 問題数 | 187 | 5 | 233 | 100 | 14 | 195 | 57 |

最初の 50問は点数 9（表と多くの数値があり、元の問題をもとにした実験・計算の問題）から、26単元・入試由来 41問・オリンピック由来 9問になる。

## 新しく問題を取り込むとき

`tools/import_items.py` は、新しい問題を `quality.status: review`・`rights.review: unreviewed` で取り込む（公開しない）。参考元は `private/sources.json` に足す。取り込み直すときは、すでにある問題の `rights`・`conceptStatus`・公開状態・概念を引き継ぐ（人の確認を消さない）。
確認は [review.md](review.md) の手順で行う。
