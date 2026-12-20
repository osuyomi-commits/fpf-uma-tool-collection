# ウマ娘 攻略ツールの使い方まとめ（First Place Flags）

ウマ娘の攻略に使える、公開されているツールの「入手の仕方」と「使い方」をまとめたものです。

- **まず、誰でも読める記事があります。** ツールごとの使い方の記事（[docs/tools/](docs/tools/)）は、生成 AI に頼らなくても自分の手でツールを使えるように書いたものです。サーバーの Discord にも同じ記事を載せます。
- **その記事を元に、Claude のスキルを作っています。** Claude を使う人は、スキルを通して Claude にツールの使い方を任せたり、ツールどうしの結果をつないでもらったりできます。

- ツール本体・データ・画像は入っていません。各ツールは作者の配布元から取ってきます。
- 各ツールは非公式のファン向けのもので、利用条件は各ツールに従います（→ [docs/rules.md](docs/rules.md)）。
- このリポジトリは試作です。使ってみて気づいたことは、サーバーで教えてください。

## 何ができるか

### チャンミ・LoH（対人）

前提のデッキと使える SP を決めて、取れるスキルと必要 SP を出す（uma-checker）→ 育てるキャラを前提に、そのスキルの強さを確かめて点数にする → 予算の中で点数の合計が大きい組を選ぶ → 取るスキルを持たせて必要スタミナを比べる → デッキで取れない・予算に入らない強いスキル（因子化要件）を出す（uma-checker）→ 親の組を設計する（ウマ娘設計図）→ 因子を集める → 集めた因子に点数を付け、継承率と、埋まらないぶんを補うサポカ・借りるならどの親かも見て使う親を決める → 育成のあと、できた個体を評価する。
→ [docs/flows/champ-loh.md](docs/flows/champ-loh.md)

### 技能試験

育成ウマ娘とサポカを決め、見る用さんのシートで全スキルに技能試験の点を振る → 因子の設計を決める（ウマ娘設計図）→ 因子を集める → その点で因子に点数を付けて因子を作っていく → 使う因子を選ぶ → 育成の後、技能試験の点数（ステータスとスキルの点にスキルごとのボーナスが付く）が最大になるスキルの取り方を決める。
→ [docs/flows/exam.md](docs/flows/exam.md)

### 因子をサーバーで共有する

自分の因子や、ウマ娘DB・chronogenesis.net・X などで見つけた因子を、同じ形式の CSV にしてサーバーで共有します。借りる親を探すときに使えます。サーバーの因子一覧シートも、Claude が読んで借りる親のおすすめに使えます（`/factor-plan`）。
→ [docs/share/inventory-format.md](docs/share/inventory-format.md)

## ツールの一覧

| ツール | 用途 | 記事 |
|---|---|---|
| U-tools | キャラ・サポカ・スキルを人が見て調べる（Claude は使わない） | [u-tools.md](docs/tools/u-tools.md) |
| ウマ娘DB | フレンド・因子の検索、継承確率（Claude は開かない。因子のスクショは読む） | [uma-pure-db.md](docs/tools/uma-pure-db.md) |
| chronogenesis.net | フレンド・因子の検索（Claude は開かない。因子のスクショは読む） | [chronogenesis.md](docs/tools/chronogenesis.md) |
| ウマ娘設計図 | 継承の設計図（Claude は使わない） | [u-ma-design.md](docs/tools/u-ma-design.md) |
| しらす丼+α さんのスキルシミュレーター | スキルが稼ぐバ身差（スキルの強さ） | [shirasudon-skill-sim.md](docs/tools/shirasudon-skill-sim.md) |
| uma-checker（スキルPt計算｜因子要件チェッカー） | デッキで取れるスキルと必要 Pt、因子要件を自分の手で出す（Claude はアクセスしない。コピーして貼ったテキストは読む） | [uma-checker.md](docs/tools/uma-checker.md) |
| 見る用さんのシート | 技能試験や評価点のために取るスキルを決める、相性値 | [miru-sheets.md](docs/tools/miru-sheets.md) |
| へろへろさんの因子要件まとめシート | 因子化要件、SP の試算、継承確率 | [herohero-factor-req.md](docs/tools/herohero-factor-req.md) |
| へろへろさんの因子情報抽出システム | 因子のスクショを文字にする | [herohero-factor-ocr.md](docs/tools/herohero-factor-ocr.md) |
| しなちくさんのウマ娘スキルツールズ | 取るスキルの構成（補助。Claude は使わない） | [shinachiku-skill-tools.md](docs/tools/shinachiku-skill-tools.md) |
| umasim のデータ | スキル・キャラ・サポカのデータ（各自が取ってくる） | [umasim-data.md](docs/tools/umasim-data.md) |
| umaishow の相性の表 | キャラどうしの相性、親の組の6枠の相性値（G1 の勝ち鞍の加算込み）、継承固有の候補に添える相性値と祖の継承率の見込み（各自が取ってくる） | [umaishow.md](docs/tools/umaishow.md) |
| れがさんのレースシステムのまとめ資料 | レースの仕組みの基礎知識 | [race-system-pdf.md](docs/tools/race-system-pdf.md) |
| umasim の計算の道具（試作） | 発動しうる全スキルの強さを測る、発動する位置と位置ごとの強さを出す、想定の個体に持たせる緑スキルの案を出す、スタミナが足りないときの遅れを分布のグラフで出す（`engine/umasim` の MCP。別のリポジトリから取ってくる） | [umasim-mcp.md](docs/tools/umasim-mcp.md) |
| UMACAPTURE（検証中） | 録画から因子を読んで CSV にする | [umacapture.md](docs/tools/umacapture.md) |

- 取るスキルと必要 SP を出す道具は、チャンミ・LoH が uma-checker（段階0・2・3）、技能試験が見る用さんのシートです。前に使っていた切れ者計算機の記事（[kiremono-calc.md](docs/tools/kiremono-calc.md)）は残してありますが、流れでは使っていません。
- **Claude が使うのは、GitHub にあるもの（umasim のデータ・コード、UMACAPTURE など）とスプレッドシート、本人のゲーム画面のスクショだけです**（2026-12-11 の決定）。Web サイトの道具は Claude が開かず、その結果も受け取りません（例外は、uma-checker で保存した CSV とコピーしたテキスト、ウマ娘DB・chronogenesis.net の因子のスクショ、サーバーの因子一覧シート（読むだけ）など）。サイトは自分の手で使ってください（→ [docs/rules.md](docs/rules.md)）。

## Claude と一緒に使う

1. Claude のデスクトップアプリを入れて、「Code」タブを開きます（有料プランが要ります。[SETUP.md](SETUP.md) の 1・2）。
2. このページのリンク（https://github.com/osuyomi-commits/fpf-uma-tool-collection）を貼って、「これを入れて」と頼みます。Claude がこのフォルダを手元に置きます。
3. 入ったフォルダを開くよう Claude が案内したら、そのフォルダを開きます。
4. 「◯◯（レース）の◯◯（レギュレーション）で、◯◯を考察したい」のように、考えたいことを話しかけます。準備（Python・データ・シートのコピーなど）が足りなければ、Claude がそのつど案内します。
   - 例:「次のチャンミ（東京芝2400）で、差しのキャラに取らせるスキルと因子を考えたい」
   - 例:「今回の技能試験で、点数がいちばん高くなるスキルの取り方を考えたい」

### Claude へ（このリポジトリを入れるよう頼まれたとき）

このページのリンクを貼られて「入れて」と頼まれたら、次の順に進めてください（2026-12-16 ユーザーの想定「Claude のデスクトップアプリを入れてもらい、アプリ上で GitHub のリンクを貼って『これを入れて』と頼む。入れたあとは、何々レースの何々レギュレーションについてどのようなことを考察したいかをプロンプトに入れて話してもらう」）。

1. 置き場所を本人に聞く（決まっていなければ、ドキュメントのフォルダの下の `fpf-uma-tool-collection` を提案する）。取ってくる前に、何をどこに置くかを一言伝える。
2. git があれば `git clone https://github.com/osuyomi-commits/fpf-uma-tool-collection.git` で置く。無ければ https://github.com/osuyomi-commits/fpf-uma-tool-collection/archive/refs/heads/main.zip を落として展開し（Windows なら PowerShell の `Invoke-WebRequest` と `Expand-Archive`）、できたフォルダ（`fpf-uma-tool-collection-main`）の名前を `fpf-uma-tool-collection` に変える。
3. 中に `.claude` フォルダ（スキルが入っている）と `CLAUDE.md` があるか確かめる。
4. このフォルダのスキルと決まりは、このフォルダを開いたセッションで使えるようになる。デスクトップアプリなら「Code」タブの「Open folder…」でこのフォルダを開いて新しく始めるよう、本人に案内する（今のセッションの作業フォルダをこのフォルダに移せるなら、そうしてもよい）。
5. 開いたら、「◯◯（レース）の◯◯（レギュレーション）で、◯◯を考察したい」のように話しかけてもらうよう伝える。
- API キーを設定するよう案内しない（使った分だけの課金になるため）。

| Claude のスキル | やること |
|---|---|
| `/uma-setup` | はじめての準備の案内 |
| `/uma-data` | スキル・キャラ・サポカのデータの取得と検索 |
| `/race-knowledge` | レースの仕組みを資料から説明 |
| `/skill-pt` | 最初に、前提のデッキ・使える SP・切れ者か勉強家かと、デッキで取れるスキルと必要 SP を記録（uma-checker の「CSV保存」のファイルから） |
| `/skill-strength` | 育てるキャラを前提に、スキルの強さを確かめて点数にし、予算の中で取るスキルの組を選ぶ。測る前に [想定ステータス](docs/assumed-status.md) を決める |
| `/stamina-check` | 取るスキルを持たせて、スタミナが必ず足りる場合より何秒遅れるかを比べる |
| `/factor-req` | 因子化要件（強いのにデッキで取れない・予算に入らないスキル）と、有用なサポカ |
| `/factor-inventory` | ゲーム画面や、ウマ娘DB・chronogenesis.net の因子のスクショなどから自分の因子を記録する |
| `/factor-plan` | 自分の因子とサーバーの因子一覧から、親の組の継承率（スキルごと）、埋まらないぶんを補うおすすめのサポカ、レンタルのおすすめを出す |
| `/pvp-eval` | 対人の評価カード |
| `/exam-score` | 技能試験の点数 |
| `/server-share` | 自分の因子をサーバーで共有する |
| `/uma-update` | このフォルダを新しい版にする |

新しい版が出たら、Claude に「更新して」と頼むだけで新しくできます。自分の因子と記録はそのまま残ります（→ [SETUP.md](SETUP.md) の「新しい版にする」。変わったことは [CHANGELOG.md](CHANGELOG.md)）。

Claude はゲームの数値を記憶で答えないように作ってあります。答えには、どのツールの結果か・どの資料の何ページかが付きます。

umasim の計算の道具は試作です（[umasim-mcp.md](docs/tools/umasim-mcp.md)）。元の umasim（mee1080 さん作）に手を加えて作っています。

## このリポジトリについて

- このリポジトリ全体は AGPL-3.0 です（[LICENSE](LICENSE)）。umasim（mee1080 さん作、AGPL-3.0）のデータとコードと、umaishow（ウマ娘相性表。mee1080 さん作、AGPL-3.0。https://github.com/mee1080/umaishow ）の相性の表（各自が取ってくる）を使っています。計算の部品 `engine/umasim` は、元の umasim に手を加えた派生版です（変えた所は `engine/umasim/CHANGES.md`）。紹介している第三者のツール・シート・ゲームの名称と画像の権利は、それぞれの作者・権利者にあり、利用条件は各作者に従います（[docs/rules.md](docs/rules.md)）。
- 作る人向けの設計は [docs/DESIGN.md](docs/DESIGN.md) にあります。
