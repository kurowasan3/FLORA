# 学習記録を失わない仕組み（v0.2）

Lemma v0.23〜v0.27 と同じ仕組み（`js/store.js`・`js/sync.js`・`supabase/guard.sql`）を、FLORA の記録の形に合わせて使っています。

## 端末の中（js/store.js）

| キー | 中身 | 同期 |
| --- | --- | --- |
| `flora.v1` | 学習記録の本体（v0.1 から同じキー） | する（ログイン時） |
| `flora.snap.v1` | 自動の控え（最大2件。移行・読み込み・全消去の前に残す） | しない |
| `flora.v1.broken.<時刻>` | 読めなかった記録の退避 | しない |
| `flora.session.v1` | 中断した演習（「前回の続き」） | しない |
| `flora.auth` | ログイン情報 | — |

- 読めない記録は上書きせずに退避し、新しい記録で始める（起動時に帯で知らせる）
- 保存に失敗したら前の記録のまま（1回だけ知らせる）。容量不足のときは古い控えから捨てて本体を優先する
- 別のタブが先に保存していたら、上書きせずに合わせてから保存する
- 新しい版のアプリの記録（schema が大きい）は書き換えない

### 記録の形（schema 5）

`log`（解答の記録。件数の上限なし）・`pstat`（問題ごとの復習状態）・`problems`・`cstat`（用語カード）・`lrec`（学ぶの最高得点）・`misc`（誤概念）・`explains`（メモ）・`bookmarks`（`{on, t}`。外したときも `on:false` で残す）・`streak`・`settings`・`practice`・`learnPrefs`、
消した印 `resetAt`（同期する）・`localResetAt`（この端末だけ）。

v0.1 の記録は schema 1（「読み込む」を使った記録は 4）。v0.2 は 5 まで順に移行する（ブックマークを足すだけ。記録は変えない）。schema 2・3 は使っていない。
**schema を 5 より上げて形を変えるときは、保存先のキー（`flora.v1`）も変える**（古い版のアプリが新しい記録を読まないように）。

## 端末どうし・サーバーとの合わせ方（mergeState）

- 解答の記録：和集合（同じ問題・同じ時刻は1つ）
- 復習状態：新しい方。ただし2台で別々に復習していたら、解答の記録から計算し直して両方を反映する（Lemma v0.26 と同じ）
- 用語カード：カードごとに新しい方／学ぶの記録：最高得点・回数は大きい方／誤概念：回数は多い方・状態は新しい方
- ブックマーク：問題ごとに最後に付け外しした方／設定：最後に変えた方
- `resetAt` より前の記録は、印の古い側（まだ消したことを知らない端末・サーバー）から持ち込まない

## バックアップ

設定の「書き出す」は `{ format: 'flora-backup', version: 1, app, schema, createdAt, counts, hash, state }`。読み込むときは形・確認用の値（FNV-1a）・件数・値の範囲を確かめ、「今の記録と合わせる」か「置き換える」を選ぶ。v0.1 で書き出したファイル（記録そのもの）も読める。
点検だけなら設定の「記録の点検」で見られる。

## サーバー側の制限（supabase/guard.sql）

`schema.sql` のあとに SQL Editor で実行する（何度実行してもよい。表と既存の記録は変えない）。関数は `flora_private` に置く（Lemma の `lemma_private` とは別）。
表 `flora_state` への書き込みで、解答の記録・復習状態・用語カード・ブックマーク・メモが消える／古くなる書き込み、schema を下げる書き込み、同じ時刻のままの書き換えを断る（LM001〜LM009）。減ってよいのは `resetAt` を進めた明示的な消去・置き換えだけ。
適用の確認：`select flora_private.guard_version();` → `flora-0.2.0`。
アプリは断られたら自動の同期を止め、理由を設定画面に出す（端末の記録はそのまま）。

検査：`tests/store.test.mjs`・`tests/store_edge.test.mjs`・`tests/sync.test.mjs`・`tests/server_guard.test.mjs`（PGlite が必要：`npm install --no-save --no-package-lock @electric-sql/pglite`）。
