# チャンミ・LoH（対人）の流れ

育成する前に「どのスキルが強いか」を決め、「サポカで取れないスキル」を因子で補う親を選び、できた個体を評価するまでの流れです。
各段階は、自分の手でツールを使っても、Claude に頼んでも進められます。

```
1. スキル・キャラの強さ ─→ 2. デッキで取るスキル（必要 Pt）─→ 3. 因子化要件・有用なサポカ
                                                          │
6. できた個体の評価 ←─ 育成 ←─ 5. 親を選ぶ・継承率 ←─ 4. 因子の在庫
```

自分の手で使う道具と、Claude が使うものは違います（2026-12-11 の決定）。Claude は Web サイトの道具（uma-checker・ウマ娘DB・ウマ娘設計図・U-tools など）を使わず、その結果（コピー・CSV・画面のスクショの数値）も受け取りません。Claude が使うのは、GitHub にあるもの（umasim のデータ・コード、UMACAPTURE など）と、スプレッドシート（しらす丼+α さん・見る用さん・へろへろさん）と、本人のゲーム画面のスクショだけです（→ [../rules.md](../rules.md)）。例外は2つで（どちらも 2026-12-13 ユーザーの決定）、本人が撮ったウマ娘DB・[chronogenesis.net](../tools/chronogenesis.md) の因子のスクショ（因子・★・トレーナー ID・キャラ）と、uma-checker で本人が「読込・コピー・保存」でコピーして貼ったテキストは受け取ってよい。Claude がサイトを開かない・操作しないのは同じで、uma-checker の画面のスクショと共有 URL は受け取らない。

| 段階 | やること | 自分の手で使うツール（記事） | Claude と進めるとき | Claude のスキル |
|---|---|---|---|---|
| 1 | コース・脚質ごとに、スキルが稼ぐバ身差を確かめる。ここでの結果を「スキルの強さ」とする。入れるステータスは画面の値ではなく、[想定ステータス](../assumed-status.md)（2つの形・シナリオの上限・必要スタミナ・距離S・最初から持つ緑スキル）を先に決める | [しらす丼+α さんのスキルシミュレーター](../tools/shirasudon-skill-sim.md) | 同じシート（本人のコピー）。名前は [umasim のデータ](../tools/umasim-data.md) でそろえる。詳しく調べるときは [umasim の道具（試作）](../tools/umasim-mcp.md) | `skill-strength` |
| 2 | デッキ（育成ウマ娘・サポカ6枚・シナリオ）で取るスキルと、必要 Pt の合計を出す | [uma-checker](../tools/uma-checker.md) | uma-checker でコピーして貼ったテキストを読む | `skill-pt` |
| 3 | デッキで取れない強いスキル＝因子化要件を出す。そのスキルをスキル欄に持つサポカも見る | [uma-checker](../tools/uma-checker.md)（デッキを選んでスキルを「取得＋因子要件」にすると、因子要件と Pt が出る） | uma-checker でコピーして貼った因子要件のテキストを読み、段階1・2の記録と突き合わせる。サポカは [umasim のデータ](../tools/umasim-data.md)で引く。補助に [因子要件まとめシート](../tools/herohero-factor-req.md) | `factor-req` |
| 4 | 自分の因子、借りられる親の因子を在庫にする | [因子情報抽出システム](../tools/herohero-factor-ocr.md)、[UMACAPTURE（検証中）](../tools/umacapture.md)、親探しに [ウマ娘DB](../tools/uma-pure-db.md)・[chronogenesis.net](../tools/chronogenesis.md)。形式は [在庫の形式](../share/inventory-format.md) | ゲーム画面のスクショ、ウマ娘DB・chronogenesis.net の因子のスクショ、因子情報抽出システムの2列、UMACAPTURE の書き出し、人が書いたテキスト（フレンド ID・確認日など） | `factor-inventory`・`server-share` |
| 5 | 因子化要件を満たす親の組を考え、継承率を確かめる | [因子要件まとめシート](../tools/herohero-factor-req.md) の確率の欄。ほかに [ウマ娘設計図](../tools/u-ma-design.md)、[ウマ娘DB](../tools/uma-pure-db.md)、[U-tools](../tools/u-tools.md) | 在庫と、因子要件まとめシート（本人のコピー）の確率の欄を本人が見た値 | `factor-plan` |
| 6 | できた個体を、1 のスキルの強さの合計点と、適性・ステータスで評価する | [しらす丼+α さんのスキルシミュレーター](../tools/shirasudon-skill-sim.md) | 同じ（個体はゲーム画面のスクショか手入力） | `pvp-eval` |

## 段階2・3の進め方

### 段階2: デッキで取るスキルと必要 Pt

自分の手で:

1. uma-checker で、育成ウマ娘・サポカ・シナリオを選ぶ。取れるスキルがヒント Lv と必要 Pt つきで並ぶ。
2. 取るスキルを選ぶ（カードを押して切り替える）。合計のスキル Pt は画面下のバーに出る。

Claude と（`skill-pt`）:

- 本人が uma-checker の「読込・コピー・保存」でコピーしたテキストを貼り、Claude が読む。合計の Pt は、画面の下のバーの数字を本人に書いてもらう。

### 段階3: 因子化要件

自分の手で:

1. uma-checker でデッキを選び、取りたいスキルを「取得して因子要件にもする（青枠）」にする。因子要件と Pt の合計が出る。

Claude と（`factor-req`）:

1. 本人が uma-checker の「読込・コピー・保存」で因子要件だけをコピーして貼り、Claude が読む。Pt は、画面の下のバーの「因子から取得」の数字を本人に書いてもらう。Claude は計算しない。
2. 段階1で強いと分かったスキルのうち、デッキの分にも因子要件にも無いものを知らせる。足すかどうかは本人が決め、uma-checker で選び直す。
3. 因子化要件のスキルをスキル欄に持つサポカを引き、デッキを組み替える案を考える。
4. へろへろさんの因子要件まとめシートは、サポカごとの取れるスキルと SP の試算・継承確率を別の見方で確かめたいときの補助として使えます。

## 補足

- 記録は、レギュレーションごとに `records/<レギュレーション>/` に集まります。分かったことのまとめは、その中の `考察.md` です（→ [records/README.md](../../records/README.md)）。
- 必要スタミナは、umasim の道具 `check_stamina` で、スタミナの値を並べて比べます（[umasim の MCP の道具](../tools/umasim-mcp.md)の5章）。いくつなら「足りる」とするかは、利用者がそれぞれ判断します。
- 必要 SP と因子要件を umasim だけで全部出すことは、見送りました（2026-12-11）。キャラやサポカのイベントで拾えるスキル、シナリオで取れるスキルが、umasim のデータに無いためです。
- umasim の計算は、Claude から MCP の道具として呼べます（`measure_skill_strength`・`skill_activation_positions`・`check_stamina`・`list_green_speed_skills`・`simulate_uma_race` など。[umasim の MCP の道具](../tools/umasim-mcp.md)）。発動位置が固定・安定しているスキルはしらす丼+α さんのシート、加速スキルなど発動位置で効果量が大きく変わるスキルは umasim の道具で測ります。どちらも先に[想定ステータス](../assumed-status.md)を決めます。
- 評価カードは「スキルの強さの合計点」と「適性」「ステータス」を別々の欄に並べます。重みをつけて1つの数字にする式は、このリポジトリでは決めていません。
