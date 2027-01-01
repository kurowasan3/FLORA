# FLORA 高校生物

<img src="icons/icon-192.png" width="96" alt="FLORA のアイコン：葉の葉脈が DNA の二重らせんになっている">

図のラベル・用語カード・アニメーション・因果関係・系統樹と問題演習で、しくみから理解する高校生物アプリ（試作版 v0.4）。
**v0.4 で、問題の出典・権利の管理、誤概念と補強問題、概念との結びつきの確かさ（自動推定と人の確認の区別）、人による確認の手順を加えました（[docs/rights.md](docs/rights.md)・[docs/misconceptions.md](docs/misconceptions.md)・[docs/review.md](docs/review.md)）。**
**v0.3 で、概念どうしのつながりを表す「知識の地図」を中心に、問題・用語カード・図・アニメーションを概念で結びました（[docs/knowledge-map.md](docs/knowledge-map.md)）。** v0.2 で記録の保存・同期・ホーム・演習の流れを [Lemma](https://github.com/kurowasan3/lemma)（v0.27）と同じ仕組みにしています。
[CELESTIA](https://github.com/kurowasan3/CELESTIA)（高校物理）・[ALCHEMIA](https://github.com/kurowasan3/ALCHEMIA)（高校化学）と同じ仕組み（復習・自動採点・同期・オフライン・問題管理表からの取り込み）で、シミュレーションの代わりに「学ぶ」の5つの機能を持っています。
iPhone・iPad・PC のブラウザで動き、ホーム画面に追加するとアプリとして使えます（PWA）。

## いまできること

- **今日の学習（Lemma と同じ）**：ホームの一番上に、今日解いた数／目標、中断した演習の「前回の続き」、復習待ちを先に新しい問題で埋める「今日の演習を始める」（データが十分な苦手な単元から最大2問）。各問題に出題の理由が付く。解答後は「類題を1問追加」で同じ単元・近い難易度の問題を次に差し込める。自信なしで正解した問題は早めに復習に出す。初めて開いたときは「まず8問解いてみる」
- **解答の形式を選べる**：設定 →「解答の形式」で **記述式**（用語・数値を入力して自動採点）・**選択式**（用語・数値・比の欄も4択。やり直しなし）・**自己採点** を切り替え。記録には形式も残る（選択式の正解は、復習の間隔を「確実」でも少し短めにする）。選択肢は `tools/make_choices.mjs` が決まった手順で作る（124問・160欄）
- **頻出度**（高・中・低）：難易度とは別に、入試で繰り返し問われる知識・考え方を扱う問題ほど高い（問題のタグ・概念が問題集の中で何問に出てくるかで自動判定。`value` で上書き可）。演習では未着手のうち頻出度の高い問題を優先して出す
- **ブックマーク**：問題画面の ☆ で付け外し。ホームの「★ ブックマーク」から混ぜて出題。検索は「未着手・間違えた・復習待ち・ブックマーク」で絞り込み、「関連度・頻出度・やさしい・難しい」で並べ替え
- **定着度**：得意・苦手は1つの単元で5問から（10問までは暫定）。直近2週間の完答率の伸び
- **学習記録を失わない仕組み（Lemma v0.23〜v0.27 と同じ）**：読めない記録は退避・保存に失敗したら前の記録のまま・別のタブとは合わせてから保存・移行や消去の前に自動の控え・バックアップの検証（確認用の値）・記録の点検。ログイン時に端末とアカウントの両方に記録があれば合わせるかを聞く、ログアウト時に端末の記録を消せる、「記録をすべて消す」がログイン中も効く（消した印 `resetAt`）。サーバー側でも記録が減る書き込みを断る（`supabase/guard.sql`）。詳しくは [docs/data-integrity.md](docs/data-integrity.md)
- **作り直した問題の学習記録を混ぜない（Lemma v0.70.14 と同じ）**：同じ ID のまま問題を本質的に作り直したとき（台帳 `content/revisions.json`・`tools/check_revisions.py`）、作り直す前に解いた記録は消さずに旧版の記録として残し、正答率・復習・知識の地図・推薦には使わない。問題を開くと注記が出る。問題文・答え・図を変えて台帳に記録しないと CI が失敗する（[docs/content-revisions.md](docs/content-revisions.md)）
- **画面と解説の形は Lemma（v0.70）と同じ**：上の題名バー「FLORA」、PC（992px 以上）では左の縦メニュー（演習中は1列）、iPad 以上ではホームの単元を2列。演習の上の段は「×・進み具合・n/N・⋯」（ブックマーク・頻出度・採点方式・時間は ⋯ の中。「出典の確認中」は見える1行に出す）、自信の3択と答え合わせは下に固定するバー。答え合わせの後は「答 → 解法のカギ → 解説（小問ごとの枠・最後に「答」の枠。js/solution.js）→ 振り返り」の順。色は FLORA の緑のまま
- **ホーム画面アプリのはね返り止め（Lemma v0.70.9・v0.70.10 と同じ）**：iPhone のホーム画面アプリで、ページの端を引っぱっても上のバーとタブが動かない
- **配信は検査が通ったあとだけ（Lemma v0.70.11 と同じ。設定の切り替えが必要）**：CI が `dist/`（アプリ本体と data/ だけ）を作り、CSP つきで動くことを確かめてから GitHub Pages に置く（`.github/workflows/ci.yml` の pages。Settings → Pages の Source を GitHub Actions にし、変数 `PAGES_FROM_ACTIONS=1` を登録すると動く）

- **知識の地図（v0.3）**：高校生物の概念 189個と、その関係 348本（前提・一部である・ある場所・はたらき・引き起こす・調節・比べる など）。単元ごとの図（前提の順）、概念を中心にした図、前提を遡る・発展へ進む、関連する問題（単元をまたぐ）・用語カード・図・アニメーション・法則・誤概念へのリンク。問題と用語カードの記録から概念ごとに「未学習 ○・学習中 △・要復習 !・習得 ✓」を出す（判定の規則と限界は [docs/knowledge-map.md](docs/knowledge-map.md)）。問題の解説の「確かめる概念」、用語カードからも開ける
- **出典・権利（v0.4）**：問題ごとに作り方（自作・着想を得て作成・引用…）・参考元の種類・許諾・人の確認を記録し、条件を満たす問題だけを公開する。既存の問題から着想を得た問題は、AI が元の問題と照らした類似の点検（2026-12-30）で問題なし・要注意だったものを「出典の確認中」の印を付けて公開し、似すぎだった 349問は作り直してから公開した。図がなくて公開していなかった 235問は AI が図を描いて公開した（利用者の判断、2026-12-31。作り直しも図も AI で、人の確認はまだ）。新しい問題は確認済みになってから公開。参考元の名前は公開リポジトリに置かない
- **誤概念と補強問題（v0.4）**：選択式で誤解から生まれる誤答を選んだとき・誤解に結びついた問題を解けなかったときに知らせ、確かめる問題を次に追加できる。補強問題を1回完答しただけでは解消とせず、時間を空けた再確認を重ねて「解消の可能性が高い」まで段階を分ける（[docs/misconceptions.md](docs/misconceptions.md)）
- **人による確認（v0.4）**：手元の確認の画面（`tools/review/`）で出典・内容・概念との結びつき・補強問題を1問ずつ記録し、`tools/apply_review.py` で反映（[docs/review.md](docs/review.md)）
- **学ぶ（5つの機能）**：解いた問題の「学ぶで確かめる」から、その内容のページが開く
  - **図へのラベル付け（17枚・123か所）**：動物細胞・植物細胞・ミトコンドリア・葉緑体・心臓・ネフロン・ニューロン・眼・耳・サルコメア・胚のう・葉の断面・DNA・脳・原腸胚・生体膜・花。「見る」「名前を答える」「位置を答える」の3通り。図はテーマ（ライト・ダーク）に合わせて塗り分ける
  - **用語・概念カード（1910語・36単元）**：用語 → 意味、意味 → 用語の両方向。「もう一度・あいまい・覚えた・かんたん」で、次に出す日を間隔反復（問題の復習と同じモデル）で決める。用語が出てくる図・アニメーションへのリンクつき。下のタブの「カード」からも開ける
  - **生命現象のアニメーション（11本）**：体細胞分裂・減数分裂（乗換え）・DNA の複製・転写と翻訳・活動電位・シナプスでの伝達・筋収縮・電子伝達系と ATP 合成・光合成・獲得免疫・カエルの発生。段階ごとに再生・一時停止・コマ送り・速さ変更。分裂は DNA 量、活動電位は膜電位のグラフが一緒に動く。「順に並べる」で段階の順番のクイズ
  - **因果関係の学習（13のしくみ・33問の予測）**：血糖濃度・体温・チロキシン・体液の浸透圧・ラクトースオペロン・種子の発芽・頂芽優勢・光周性・富栄養化・キーストーン種・HIV・電子伝達系・自然選択。「○○が増えたら何が増え、何が減る？」を予想して答え合わせすると、変化が伝わる矢印が順に光る。「つながりをたどる」で原因と結果を確認
  - **系統・分類・進化**：系統樹4つ（3ドメイン・動物・植物・脊椎動物）で形質がどの枝で獲得されたかを見る・当てる／地質時代の年表と「古い順に並べる」／集団遺伝（遺伝的浮動・自然選択のシミュレーションとハーディ・ワインベルグの比）／分類の階級
  - **法則・原理（14件）**：メンデルの法則・ハーディ・ワインベルグの法則・標識再捕獲法・伝導速度など（導出は1段ずつ開く）
- **8つの出題形式で入力して自動採点**：ホームの「形式ごとに演習」から選べる
  - 一問一答（語句。ひらがな・カタカナ・全角半角の違いを吸収）／正誤・選択（1つ・すべて）／順序・過程（タップして並べかえ）／因果関係（量ごとに「増える・減る・変わらない」）／図の名称（学ぶの図に ア・イ・ウ… の印）／計算（有効数字・比・分数）／実験考察／論述（自己採点）
- **問題 1896問（すべて公開）**：全36単元・基礎〜生物探究（基礎 68・標準 427・入試基礎 96・入試標準 723・入試発展 479・生物探究 103）。うち 1580問は FLORA問題管理表から取り込み（出典の確認中）。このうち 349問は元の問題に似すぎていたので作り直したもの、235問は図がなくて公開していなかったので図を作ったもの（2026-12-31、どちらも AI による作業で人の確認はまだ）。詳しくは docs/rights.md。難易度は Lemma と同じ 0=基礎・1=標準・2=入試基礎・3=入試標準・4=入試発展・5=生物探究 の6段階
- **全分野からランダム／形式ごと／単元ごと／復習／検索／問題セット（3つ）**、自信度、定着度、ライト・ダーク、アカウントと同期、オフライン（CELESTIA・ALCHEMIA と同じ）
- マスコット：ミツバチの「メンデ」（名前はメンデルから。メンデルは修道院でミツバチも飼っていた）

## データの正しさを守る仕組み

学ぶのデータと問題は、次の検査を通らないとビルドが失敗します（`node tests/run.mjs`）。

- **因果の予測の答え**：答えは手で書かず、ネットワークの矢印の符号から計算する（いちばん短い経路の符号の積）。経路によって増減が食い違うもの・始点からたどれないものを聞いているとエラー。Python（`tools/biolib.py`）と JS（`js/learn.js`）の計算が一致するかも確かめる
- **図のピン**：図の外にないか、ピンどうしが近すぎて押せなくないか、ラベルが重複していないか。SVG の安全性（script・外部参照なし）
- **アニメーション**：段階の数が説明文（`content/bio/anims.json`）と描画プログラム（`js/anim.js`）で一致するか、すべての段階を NaN なしで描けるか
- **系統樹・年表**：1つの形質が1つの枝に決まるか、地質時代がつながっているか、できごとが時代の中で古い順か
- **反応式のつり合い**：問題文・解説の `\ce{…}` の反応式（呼吸・光合成・発酵など）で原子の数がつり合っているか
- **答えの整合**：すべての「入力用の答え」が読め、正解を入れると正解になるか

## フォルダ

```
content/                 正規データ（マスター。ここを編集する）
  taxonomy.json          分野 9（細胞と分子・代謝・遺伝情報・発生・体内環境・動物の反応と行動・植物の環境応答・生態と環境・進化と系統）・単元 36
  knowledge/concepts/<分野>.json  知識の地図（概念・関係。docs/knowledge-map.md）
  rights/provisional.json  確認中として公開を続ける問題の台帳（2026-12。足せない）
  rights/withheld.json     権利の確認ができるまで公開対象から外した問題の台帳
  laws.json  misconceptions.json  tags.json  collections/
private/sources.json     参考元の名前（git に入れない）
  bio/                   学ぶのデータ
    terms.json           用語カード（ID・用語・単元・意味）
    diagrams.json        図へのラベル付け（ピンの位置・名前・説明）。図は diagrams/*.svg
    anims.json           アニメーションの段階の名前と説明（描画は js/anim.js）
    causal.json          因果のネットワーク（ノード・符号つきの矢印・予測の問題）
    tree.json            系統樹・地質時代・分類の階級
  problems/<分野>/<問題ID>/problem.json
data/                    アプリ用（生成物。tools/build_data.py が作る。手で編集しない）
js/                      アプリ（app.js・kmap.js（知識の地図）・kmap_model.js（その計算）・learn.js（学ぶ）・anim.js（アニメーション）・catalog.js・answer.js（採点）・parser.js・sync.js …）
tools/                   変換・検査（rights_lib.py：公開の条件／review_bundle.py・review/・apply_review.py：人による確認／link_concepts.py：問題と概念の結びつけ／kmap_lib.py：知識の地図の組み立て／biolib.py：因果の計算・系統樹／chemlib.py：反応式／import_items.py：問題管理表の取り込み）
tests/                   検査（node tests/run.mjs）
docs/data-spec.md        データ仕様
docs/knowledge-map.md    知識の地図の設計・習得状況の規則
docs/audit-2026-12.md    現状監査（v0.3 の前）
docs/rights.md           出典・権利と公開の条件
docs/misconceptions.md   誤概念と補強問題
docs/review.md           人による確認の手順
supabase/schema.sql      同期用の表（Supabase の SQL Editor で1回実行）
```

## 問題を追加・修正する

```sh
pip3 install jsonschema
python3 tools/build_data.py          # content/ → data/
node tests/run.mjs                   # 検査（全部 ✓ になればOK。--e2e でブラウザの通し操作も）
python3 tools/validate_content.py --write-golden   # 新しい問題ID を台帳に足す（問題を足したとき）
```

- `content/problems/<分野>/<新しい問題ID>/problem.json` を既存の問題をまねて作る（形と「入力用の答え」の書式は [docs/data-spec.md](docs/data-spec.md)）
- 問題ID は変えない・消さない。出さない問題は `quality.status` を `hidden` に
- 解いたあとに学ぶを開かせたいときは `"learn": {"page": "causal", "key": "glucose"}` のように書く
- 図の名称の問題は、学ぶの図（`content/bio/diagrams/*.svg`）の `<svg>` に `class="dg"` を付けてピンを足したものを使うと、テーマに合わせて塗られる

## 学ぶのデータを足す

- **用語**：`content/bio/terms.json` に `{id, term, unit, def}` を足す（id は `t` ＋ 3桁の続き番号。一度使った id は変えない＝カードの記録が id で残るため）
- **図**：`content/bio/diagrams/<ID>.svg` を描き、`diagrams.json` にピン `{x, y, label, note?, alt?, to?}` を書く（`to` は離れた位置を指す引き出し線）。塗りは `css/style.css` の「図（ラベル付け）」のクラス（`fcell`・`fn` など）を使う
- **因果のネットワーク**：`causal.json` にノード（`col` 列・`row` 行で配置）・矢印（`sign` は 1 か −1、フィードバックは `fb: true`）・予測の問題（`start` を `dir` だけ変えたとき `ask` のノードがどうなるか）を書く。答えは自動で計算される
- **アニメーション**：`js/anim.js` に描画（`{n: 段階の数, draw(s, u)}`）を書いて `ANIMS` に登録し、`anims.json` に段階の名前と説明を書く

## 問題管理表からの取り込み（入試標準〜生物探究）

CELESTIA・ALCHEMIA と同じ形式（1問1フォルダの `item.json`・`problem.svg`・`solution.svg`）で作った問題を取り込める。
管理表（Excel）だけのときは、先に `python3 tools/sheet_to_items.py FLORA問題管理表.xlsx <フォルダ> [--figs <SVG のフォルダ>]` で item.json のフォルダを作る。

```
python3 tools/import_items.py <content フォルダ> --sheet FLORA問題管理表.xlsx --verify <verify フォルダ>
python3 tools/build_data.py && python3 tools/validate_content.py --write-golden && node tests/run.mjs --e2e
```

- 問題ID は item.json の id をそのまま使う（同じ ID は上書き）。単元は単元名で決まる（`taxonomy.json` の名前。「遺伝」「呼吸」「ホルモン」などの略し方は `ALIASES` で吸収）
- 難易度 1〜5 → 基礎・標準・入試標準・入試発展・生物探究。頻出度（任意）は item.json の `frequency`（1〜3 か 低・中・高）。科目（生物基礎／生物）は単元から自動で決まる（item.json の `course` で上書き可）
- item.json に `"format": "causal,written"` のように書くと、その出題形式に入る（qa・choice・order・causal・label・calc・experiment・written。無ければ論述）
- 入力採点はしない（自己採点）。自動採点にしたい小問は、取り込んだあと `answer.parts[].grading` を書き足し、`node tools/make_choices.mjs` で選択肢も作る
- 問題 ID の分野の3文字は CEL・MET・GEN・DEV・HOM・RES・PLA・ECO・EVO

## アカウントと同期（Supabase）

- Supabase プロジェクトは **Lemma・CELESTIA・ALCHEMIA と共通**（`js/config.js` の値も同じ）。記録は別の表 `flora_state`
- 準備：`supabase/schema.sql` を SQL Editor で1回実行（表を1つ足すだけ）。続けて `supabase/guard.sql`（サーバー側の書き込み制限。何度実行してもよい）
- 用語カードの覚え具合（`cstat`）と学ぶの記録（`lrec`）も同期する（カードごとに新しい方・最高得点は高い方）
- 端末の保存キーは `flora.v1`（控え `flora.snap.v1`・中断した演習 `flora.session.v1`）・`flora.auth`、キャッシュ名は `flora-` で始まる（同じドメインの Lemma・ぶつりば・CELESTIA・ALCHEMIA と混ざらない・消し合わない）

## 配信

GitHub Pages（下）のほか、Lemma と同じく `python3 tools/build_dist.py` で配信用の `dist/`（アプリ本体と data/ だけ・セキュリティヘッダー `_headers`・`robots.txt`）を作れる。
`.github/workflows/ci.yml` は push のたびに `node tests/run.mjs --e2e` を実行し、リポジトリの Variables に `CF_PAGES_PROJECT`、Secrets に `CLOUDFLARE_API_TOKEN`・`CLOUDFLARE_ACCOUNT_ID` を登録すると、main への push で dist/ を Cloudflare Pages に置く（登録しなければ検査だけ）。
利用規約は `terms.html`、プライバシーポリシーは `privacy.html`。

## GitHub Pages で公開する

リポジトリ（`kurowasan3/FLORA`、Public）の直下にこのフォルダの中身を置き、Settings → Pages で `main` / `/ (root)` を選ぶ。

- 更新したときは `sw.js` の `VERSION`、各 JS の `FILE_VERSION`、`css/style.css` の `--flora-version` を同じ値に上げる
