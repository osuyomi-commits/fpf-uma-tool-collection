# umasim のデータ（スキル・キャラ・サポカ）

umasim は、ウマ娘のシミュレータ（mee1080 さん作）です。その GitHub に置かれているデータのファイルを、自分の PC に取ってきて、スキル・サポカ・キャラを名前で引けるようにします。

## 1. 何に使うか

- スキルの必要 Pt・区分（白・金・固有など）・発動条件の説明を調べる。
- サポカの名前・タイプ・レア度・凸ごとのボーナス・ヒントで出るスキルを調べる。
- 「このスキルのヒントを持つサポカはどれか」を引く（3. 因子化要件を決めるときの材料になります）。
- 育成ウマ娘の衣装ごとの初期ステータス・成長率ボーナス・所持スキルを調べる。
- ゲームの数値や条件を、記憶や噂でなく、データで確かめる（Claude に頼むときも同じです）。

## 2. 入手の仕方

- Python 3.9 以上が必要です（入れ方は [../../SETUP.md](../../SETUP.md) を見てください）。`pip` で入れるものはありません。
- ツール本体のダウンロードは要りません。このリポジトリの `scripts/uma_data.py` が、データを GitHub から取ってきます。
- データはこのリポジトリに入っていません。次の「3.」の手順で、自分の PC に取ってきます。

## 3. 自分の手で使う手順

リポジトリのフォルダでターミナルを開き、次の順に実行します。Windows で `python` が見つからなければ `py` に読み替えてください。

### 最初に1回（データを取ってきて、変換する）

```
python scripts/uma_data.py fetch
python scripts/uma_data.py convert
```

- `fetch` は、データを GitHub から取って `data/umasim/` に保存します。数 MB です。取得日時とコミットも記録します。
- `convert` は、取ってきたデータを読んで `data/converted/` に JSON を書きます。
- 新しいサポカやスキルが出て、データを更新したいときだけ、この2つをやり直します。ふだんは手元のデータを使います。

### 引く

```
python scripts/uma_data.py search skill 末脚
python scripts/uma_data.py search skill 右回り --rarity 金
python scripts/uma_data.py search card ナイスネイチャ
python scripts/uma_data.py search card ネイチャ --type 賢さ --rarity SSR --lb 4
python scripts/uma_data.py search chara スペシャルウィーク
python scripts/uma_data.py cards-with 末脚
```

| コマンド | 何を引くか |
|---|---|
| `search skill <名前の一部>` | スキル。名前に当たらなければ、固有スキルの持ち主の名前でも探す。`--rarity` で区分を絞る（normal rare unique inherit evo minus scenario special。白・金・固有・継承・進化でも可） |
| `search card <名前の一部>` | サポカ。カード名とキャラ名で探す。`--type`（スピード・スタミナ・パワー・根性・賢さ・友人・グループ）、`--rarity`（R・SR・SSR）で絞る。1件に絞れたとき、`--lb`（0〜4）の凸のボーナスなどを出す |
| `search chara <名前の一部>` | 育成ウマ娘。衣装つきの名前とキャラ名で探す。1件に絞れたとき、`--rarity` と `--rank` で選んだ状態の初期ステータス・成長率・所持スキルを出す（省略すると最大） |
| `cards-with <スキル名>` | そのスキルを持つサポカと凸の一覧。スキル名が完全に一致するものがあればそれだけ、無ければ名前の一部が合うものすべて |

- 結果は人が読める表で出ます。`--json` を付けると JSON で出ます。
- 件数が多いときは、先頭の30件だけ出します（`--limit` で変えられます）。条件を足して絞るほうがおすすめです。
- 1件に絞れたときや `--detail` を付けたときは、説明や条件の文章まで出します。
- 全角・半角、英字の大文字小文字は区別しません。
- データが無い・古い・形式が変わって読めないときは、何が起きたかと次にすること（`fetch` や `convert` のやり直しなど）を出して止まります。

### 変換後の JSON の項目

`data/converted/` の JSON は、1件が1行のリストです。項目の確かめ具合は次のとおりです（確認日 2026-12-10）。

- 確認: umasim のデータ読み込みでの列の並びと、実際のデータの値を突き合わせた。
- 推定: 並びは確認したが、意味は名前や値の傾向からの推定。
- 未確認: 意味を確かめていない。

**skills.json（スキル）**

| 項目 | 内容 | 確かめ具合 |
|---|---|---|
| `id`・`name` | スキルの ID と名前 | 確認 |
| `rarity`・`rarity_ja` | 区分。normal（白）・rare（金）・unique（固有）・inherit（継承固有）・evo（進化）・minus（マイナス）・scenario（シナリオ）・special | 確認（special の意味だけ未確認） |
| `sp` | 必要 Pt。固有・special は欄がなく `null` | 確認（白の例: 末脚 170） |
| `holder` | 固有・進化などの持ち主（衣装つきの名前）。無ければ `null` | 確認 |
| `effect_text` | 効果の説明（日本語） | 確認 |
| `condition_texts` | 発動条件・数値の説明（日本語）。条件の正確な内容はここを見る | 確認 |
| `notes` | 補足の説明（あるものだけ） | 確認 |
| `type` | 効果の種類の区分（speed・acceleration・heal・passive・multi・other） | 未確認（passive・multi・other の範囲） |
| `group` | 同系統のスキルをまとめる番号と見られる | 未確認 |

**cards.json（サポカ）** … 1件が1枚。`levels` に凸 0〜4 の5状態が入る。

| 項目 | 内容 | 確かめ具合 |
|---|---|---|
| `id`・`name`・`chara`・`type` | カード ID・カード名・キャラ名・タイプ | 確認 |
| `rarity`・`rarity_label` | 1・2・3 と R・SR・SSR | 確認（ID の先頭の数字・最大レベルと一致） |
| `levels[].limit_break` | 凸の数（0〜4） | 確認 |
| `levels[].max_level` | その凸での最大レベル | 確認 |
| `levels[].status` | ボーナス（基本）。項目は下の表 | 確認（列の並び）／推定（意味） |
| `levels[].unique` | 固有ボーナスの欄（`status` と同じ項目）。0 のカードも多い | 推定 |
| `levels[].hint_skills` | サポカの「スキル」欄。ヒントで出るスキルの名前 | 確認（ただし下の注意） |
| `levels[].hint_status` | ヒントで上がるステータス・Pt（例 `{"賢さ": 6, "スキルPt": 5}`） | 推定 |
| `levels[].special_unique` | 固有効果。`type`（種類の数字）と `values`（5個の数字） | 未確認（種類の数字の意味を確かめていない） |

`status`・`unique` の項目（どちらも同じ26個）: `friend`（友情ボーナス）・`motivation`（やる気効果）・`speed_bonus` `stamina_bonus` `power_bonus` `guts_bonus` `wisdom_bonus`（各ステータスのボーナス）・`training`（トレーニング効果）・`initial_speed` `initial_stamina` `initial_power` `initial_guts` `initial_wisdom`（初期ステータス）・`initial_relation`（初期絆）・`race`（レースボーナス）・`fan`（ファン数ボーナス）・`hint_level`（ヒントLv）・`hint_frequency`（ヒント発生率）・`specialty_rate`（得意率）・`event_recovery`（イベント回復量）・`event_effect`（イベント効果）・`failure_rate`（失敗率ダウン）・`hp_cost`（体力消費）・`skill_pt_bonus`（スキルPtボーナス）・`wisdom_friend_recovery`（賢さ友情回復量）・`initial_skill_pt`（初期スキルPt）。

**charas.json（育成ウマ娘）** … 1件が1衣装。`variants` にレアリティ・ランクごとの状態が入る。

| 項目 | 内容 | 確かめ具合 |
|---|---|---|
| `id`・`name`・`chara_id`・`chara_name`・`image_color` | 衣装 ID・衣装つきの名前・ウマ娘の ID と名前・色コード | 確認 |
| `variants[].rarity` | レアリティ（★の数と見られる。3・4・5が多い） | 推定 |
| `variants[].rank` | 1〜5。上げると所持スキルが1つずつ増える（覚醒レベルと見られる） | 推定 |
| `variants[].growth` | ステータスの成長率ボーナス（%） | 推定 |
| `variants[].initial_status` | 初期ステータス | 確認 |
| `variants[].skills` | 所持スキル | 確認 |

適性（距離・バ場・脚質）は `chara.txt` に入っていません。

**team_members.json** … `team_member.txt` の内容（サポカの ID ごとに1行）。

| 項目 | 内容 | 確かめ具合 |
|---|---|---|
| `support_card_id`・`chara_name`・`type`・`rarity` | サポカ ID・キャラ名・タイプ・レア度 | 確認 |
| `initial_status`・`max_status` | 初期のステータスと、最大のステータスらしい値（700前後） | 推定 |
| `unknown_14` 〜 `unknown_23` | 後ろの10列。1〜7 の数字で、同じキャラの行では同じ値 | 未確認（ウマ娘の適性のようにも見えるが、確かめていない） |

## 4. 注意

- 確認日: 2026-12-10。
- **ライセンス**: umasim のプログラムは AGPL-3.0 です。データの出どころは umasim の README に記載がなく、未確認です。このリポジトリも 2026-12-11 から AGPL-3.0 で、umasim のデータ・コードを入れたり呼んだりしてよい方針です（出典と AGPL の表示を付ける）。ただし、データを同梱するかは検討中で、今は `.gitignore` で外していて、**各自が取ってきて手元で使う形**です（決まるまで外し方は変えません）。
- **一覧を Discord に貼らない**: 検索結果は、必要な数行だけを使ってください。一覧を丸ごと貼る使い方はしません。
- **形式が変わることがある**: umasim のデータのファイルは公開の仕様ではなく、作者が予告なく変えることがあります。そのときは `fetch`・`convert` が「形式が変わった」と知らせて止まります。やり直しても直らなければ、このリポジトリの作者に知らせてください（`fetch` は、読めないデータで手元のデータを上書きしません）。
- **サポカの「スキル」欄**: サポカのデータは、練習で出るヒントのスキルと、イベントで得るスキルを区別していません。`hint_skills` や `cards-with` の結果は、ヒントだけとは限りません（未確認）。大事な判断の前は、ゲーム内のサポカ詳細で確かめてください。
- **元の umasim だけを使う**: 取りに行くのは元の umasim（mee1080/umasim）だけです。改造版や、ほかの人の派生物は参照しません（2026-12-11 の決定）。
- **デッキで取れるスキルは全部は出ない**: キャラやサポカのイベントで拾えるスキル、シナリオで取れるスキルは、このデータに入っていないことがあります。そのため、必要 SP と因子要件をこのデータだけで全部出すことは見送りました（2026-12-11）。足りない分は、ゲーム画面で確かめてください。
- 計算を Claude から呼ぶ MCP の道具は、[umasim-mcp.md](umasim-mcp.md) にまとめています。
- **スキルデータに無いスキル名**: サポカの「スキル」欄の名前の一部（2026-12-10 時点で33種）は、スキルのデータにありません。`search skill` で出てこないことがあります。
- **取得元の新しさ**: `fetch` は GitHub の main の最新を取ります。ゲームの最新の更新が、まだ反映されていないことがあります。取得日時とコミットは、`data/umasim/_fetched.json` と検索結果の最後の行で見られます。
- コミットが取れないとき（`_fetched.json` の `commit` が `null`）は、GitHub への接続が一時的にうまくいかなかっただけです。データ自体は取れています。古い Python では、証明書の確認が失敗して取得が止まることがあります。そのときは時間をおくか、Python を新しくしてください。

## 5. Claude に頼む場合

担当するスキル: `uma-data`（`.claude/skills/uma-data/SKILL.md`）。

Claude がすること:

- データが無ければ、`fetch` と `convert` を案内して（または実行して）から引く。
- スキルの必要 Pt・条件、サポカの凸ごとのボーナス、「このスキルのヒントを持つサポカ」を、データを引いて答える。数値は記憶では答えない。
- 答えには、データの取得日時とコミットを添える。

人がすること:

- データの更新（`fetch`）は、必要なときに頼む。
- データの一覧を丸ごと出すことは頼まない。調べたい対象を決めて頼む。
- 重要な判断の前に、ゲーム内の表示と見比べる。

## 6. 出典

- umasim（作者 mee1080、AGPL-3.0）: https://github.com/mee1080/umasim
  - データ: https://github.com/mee1080/umasim/tree/main/data
