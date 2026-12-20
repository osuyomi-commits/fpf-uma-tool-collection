# 派生版の変更の一覧

元: umasim（mee1080、https://github.com/mee1080/umasim）のコミット `38c8759a5d4a24f9485d6c36d15eb5edbf7b66bc`
変更した人: osuyomi-commits
変更した日: 2026-12-11（表示の追加と README・この一覧・発動位置の道具 skill_activation_positions は 2026-12-13、スタミナの計算 check_stamina と、そのために変えた所は 2026-12-14、その分布のグラフは 2026-12-15、スタートのスキルの条件の確かめ・measure_skill_strength の相手のデバフ・measure_skill_strength と skill_activation_positions のスパートの選び方・legacy_check.py の元のコードの取り方は 2026-12-17、check_stamina の実効HP・比べる回復の組・相手のデバフ1発ごとの当たり判定は 2026-12-19）
置き場所: https://github.com/osuyomi-commits/fpf-uma-tool-collection の `engine/umasim`（2026-12-15 から）。道具の組み立てに要る部分（`utility`・`race`・`mcp`・`tools` と Gradle の設定・README・LICENSE・この一覧）だけを入れています。元の umasim のほかの部品（育成・Web 版・GUI など）と `data/` は入れていません

新しい設定を何も指定しないときは、次の2か所を除いて、レースの計算が元の umasim と同じ動きになるように作っています（確かめる道具は `tools/legacy_check.py`）。

- **わざと変えた所（いつも効く。2026-12-14）**: 位置取り争いの長さに、脚質適性の係数を掛けます（`RaceState.kt` の `leadCompetitionTime`）。
  - 根拠は、レースシステム資料 53 ページの「t = 0.012 × √(700G) × 適性係数（脚質適性の係数）」です。
  - 脚質適性 A なら係数が 1.0 なので、元と同じです。変わるのは、脚質適性が A 以外の逃げ・大逃げ（仮想ペースメーカーを含む）だけです。S なら 1.1 倍長く、B 以下なら短くなります。
  - `tools/legacy_check.py` は、元のコードの写しにも同じ係数を掛けてから比べ、ほかの部分が同じことを確かめます。
- **わざと変えた所（いつも効く。2026-12-17）**: スタートのスキル（出遅れの倍率・加算を持つもの）も、発動条件を満たすときだけ効かせます（`RaceCalculator.kt` の `triggerStartSkills`）。
  - 元は条件を確かめずに、出遅れの変化とスタートでの発動を入れていました。たとえば荒磯好みの黄金船（条件は稍重・重・不良）が、良バ場でもスピード・パワーは上がらないのに出遅れ +0.1 秒だけ入り、発動にも数えられていました。
  - 確かめ方はパッシブと同じ（`skill.check`）です。今のデータで変わるのは、荒磯好みの黄金船（良バ場）と巧妙なるギャンビット（2000〜2500m の芝でないとき。後の速度の効果も発動しなくなる）だけです。条件を満たすときは元と同じです。
  - 巧妙なるギャンビットの2つ目の効果（目標速度）は、データでは「1つ目が発動したこと」が条件なので、範囲外では2つ目も出なくなります。ゲームでも同じかは未確認です。
  - `tools/legacy_check.py` は、元のコードの写しにも同じ確かめを入れてから比べます。

道具の既定でわざと変えた所（レースの計算そのものは変えません。`RaceSetting` の `dropSlowSpurtCandidates` の既定は元と同じ false のままなので、`tools/legacy_check.py` の照合には影響しません）:

- **`measure_skill_strength` と `skill_activation_positions`（2026-12-17）**: 体力が少し足りない回に終盤のスパートをしない元の不具合を、既定で外して測ります（`dropSlowSpurtCandidates = true`）。`check_stamina` が 2026-12-15 から既定で外しているのと同じです。
  - 入力の `original_spurt_choice: true` で、元の umasim と同じスパートの選び方に戻ります（`check_stamina` と同じ名前・同じ意味）。結果の `conditions` に `original_spurt_choice` を書きます。
  - 結果が変わるのは、体力が足りない回があるときだけです。体力が足りている条件では、前と同じです。体力が足りない条件（スタミナを低く・デバフありなど）では、回復スキルの点数のぶれが小さくなります（中山 芝2500m・差し・スタミナ1100・デバフ12% で、円弧のマエストロが −0.91 ± 0.51 秒から +1.48 ± 0.36 秒）。
  - 対照のレースと測るスキルを足したレースの両方に同じ設定がかかります（`MeasureSpec.baseSetting`）。
- **`measure_skill_strength` の既定の測り方（2026-12-19）**: スキルが必ず発動する前提で測るのをやめました。
  - `skill_activate_adjustment` の既定を `ALL`（全乱数固定）から `NONE`（元の umasim の既定）にしました。賢さの発動判定（max(100−9000/賢さ, 20)%）・`random_lot`・区間ごとの速度の乱数・掛かり・出遅れ・下り坂モード・スパート候補の判定を、毎レース引きます。`ALL` を指定すれば前と同じです。
  - 発動位置の分位を、スキルごとに独立にしました（`quantile_mode` の既定 `INDEPENDENT`）。測るスキルは前と同じく (i+0.5)/Q を順に通り、対照の位置がランダムなスキルは、スキルごとに別の乱数で並べ替えた分位を通ります（ラテン超方格）。前は1回のレースの全スキルに同じ分位がかかっていました（`quantile_mode: SHARED` で前と同じ）。
  - 位置が決まっているスキルの `fixed_position_runs` の既定を 1 から 100 にしました（乱数が増えたので、CI95 を前と同じくらいに収めるため）。
  - 対照のレースと測るスキルを足したレースは、同じ種・同じ用途別とスキル別の乱数で走るので、発動判定・発動位置・区間の速度の乱数・掛かりなどは両方で同じ値になります（発動しないスキルを測ると差は厳密に 0。テスト `testNoEffectIsExactlyZeroGameLike`）。
  - `skill_activation_positions` は分位の割り当て方だけを共有し（既定 `INDEPENDENT`）、`skill_activate_adjustment` と `fixed_position_runs` の既定は前と同じ `ALL`・1 のままです。`check_stamina` は前から `NONE` です。
  - 結果の形式の名前を `umasim-skill-strength/2` にし、`conditions` に `quantile_mode` を足しました。
- **`measure_skill_strength` の発動率をそろえる測り方（2026-12-20）**: 測るスキルの賢さの発動判定を、どのスキルも同じ発動率で通すようにしました（`lot_mode` の既定 `STRATIFIED`）。
  - 抽選のあるスキルは、走らせる n 回（1組の回数 × `seeds`）のうち、ちょうど round(n × 発動率) 回だけ判定を通します。発動率はエンジンの `skillActivateRate` の式のままで、全スキル同じ値です。どの回で通すかは組ごとに決めた並べ替え（`lotPassed`）で、スキルによらず同じなので、発動位置の分位とは独立です。
  - エンジンには `RaceSetting.forcedLots`（スキルの id → 通すか）を足しました。載っているスキルも抽選の乱数は引く（そのスキルの発動位置の乱数の並びがずれない）が、通すかはその値で決めます。既定の null では元と同じで、仮想ペースメーカーには引き継ぎません。抽選の無いスキル（`activateLot` が 0）には効きません。
  - 前は各回で抽選を引いていたので、実際に通った割合がスキルごとに理論の発動率から上下にずれていました。中山 芝2500・差し・賢さ1100（発動率 91.8%）、種の組 8・各 100 回を種を 20 通り変えて測ると、がむしゃらは発動した割合が 89.0〜92.6%、点数の種による標準偏差が 0.0023 秒でした。そろえた後は 91.9% で一定、標準偏差 0.0006 秒です。`lot_mode: "RANDOM"` で前と同じです。
  - 抽選の無いスキル・対照のスキル・適性とステータスの比べは変わりません。`skill_activation_positions` も同じ `settingForRun` を通るので、`skill_activate_adjustment` に `NONE` を書いたときは同じそろえ方になります（既定の `ALL` では発動率 100% なので変わらない）。
  - 結果の形式の名前を `umasim-skill-strength/3` にし、`conditions` に `lot_mode`・`lot_rate`、結果の行と CSV の最後の列に `lot_rate`（抽選の無いスキルは書かない）を足しました。結果の `definition` は短くしました。

## 変えたファイル

| ファイル | 変えたこと |
|---|---|
| `README.md` | 派生版であることの表示を先頭に足した |
| `build.gradle.kts` | 実行・テストの JVM のメモリの上限（1g）を足した |
| `gradle.properties` | メモリの上限を下げ、JDK の自動ダウンロードを止めた |
| `gradle/libs.versions.toml` | JVM の対象を 25 から 17 に下げた |
| `mcp/build.gradle.kts` | 起動スクリプトつきの配布物（installDist）を作れるようにした |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/mcpServer.kt` | 派生版で足した道具を登録した（2026-12-14: check_stamina） |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/simulateUmaRace.kt` | 乱数の種とポジションキープの設定を受け取れるようにした |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/RaceCalculator.kt` | 乱数の出どころを渡せるようにした。2026-12-14: 掛かりの長さと始まり方の指定、発動位置は乱数のまま用途ごとに乱数を分ける設定、スタミナデバフの合計 % の設定（どれも既定は無効）を足した。2026-12-17: スタートのスキルも発動条件を確かめるようにした（上の「わざと変えた所」） 2026-12-19: スキルごとの発動位置の分位（`activationRates`）を、スキルの条件と全開スパートのランダム位置に通した（ペースメーカーには引き継がない。既定の null では元どおり）。 2026-12-19: 相手のデバフ1発ごとの当たり判定（`debuffActivateRates` に種類があれば、1発ずつ専用の乱数 `debuffActivate` で決める。外れた1発も位置の乱数は引くので、ほかの乱数の流れは変わらない。既定の null では元どおり全部当たり、乱数も引かない）を足した。持久力を減らす所で、使おうとした量をデバフとそれ以外に分けて記録するようにした（`runSpConsumed`・`debuffSpConsumed`。記録だけで、減らし方は変えない）。 2026-12-20: 発動判定の結果の指定（`forcedLots`。既定は無効）を足した。 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/RaceState.kt` | 乱数の出どころ・発動位置の分位・持久力を減らさない設定を足した。2026-12-14: 掛かりの指定（`fixedTemptation`）と乱数の分け方（`splitRandom`）、相手のスタミナデバフの合計（`staminaDrainPercent`。既定の 0 は無効）の設定を足し、2026-12-15: 体力が足りないときのスパートの候補から、スパートしない速度より遅いものを外す設定（`dropSlowSpurtCandidates`。既定の false は元と同じ）を足した。2026-12-14: 位置取り争いの長さに脚質適性の係数を掛けた（上の「わざと変えた所」） 2026-12-19: スキルごとの発動位置の分位（`activationRates`。既定の null は無効）を足した。 2026-12-19: 相手のデバフ1発ごとの当たる確率（`debuffActivateRates`。既定の null は無効＝全部当たる）と、持久力の使い方の記録（`RaceSimulationState` の `runSpConsumed`・`debuffSpConsumed`。記録だけ）を足した。 2026-12-20: 発動判定の結果の指定（`forcedLots`。既定の null は無効）を足した。 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/SkillChecker.kt` | 発動位置を分位で決められるようにし、乱数を渡せるようにした |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/data/trackData.kt` | 手元のファイルからイベントのコースを読めるようにした |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/data2/SkillData.kt` | 手元のファイルからスキルを読めるようにし、乱数を渡せるようにした |
| `settings.gradle.kts` | 既定でビルドするモジュールを utility・race・mcp に絞った |

## 足したファイル

| ファイル | 中身 |
|---|---|
| `CHANGES.md` | この一覧 |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/localMain.kt` | 手元のデータで動く起動口（stdio / sse / measure / green / positions / stamina）。2026-12-19: 適性・ステータスの比べ（`target_aptitudes`・`target_statuses`）だけでも measure を回し、結果を画面に出すようにした。 2026-12-19: stamina の画面の表に、最大HP・実効HP（名目・実際）・要るHP の列と、比べる組の名前を足した |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/listGreenSpeedSkills.kt` | MCP の道具 list_green_speed_skills |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/measureSkillStrength.kt` | MCP の道具 measure_skill_strength（2026-12-17: 相手のデバフ `debuffs`・`debuff_percents` を入力に足した。スパートの選び方 `original_spurt_choice` の説明を足した。skill_activation_positions・check_stamina と共有の `raceConditionProperties` にある） 2026-12-19: 既定の測り方（NONE・分位は独立・`fixed_position_runs` 100）の説明と `quantile_mode` を足した。 2026-12-19: 適性・ステータスの比べの入力 `target_aptitudes`・`target_statuses` の説明を足し、それだけでも回すようにした。測ったときは `<save_to>.result.aptitude_status.csv` も書く。 2026-12-20: 発動率をそろえる測り方の説明と `lot_mode` を足した。 |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/checkStamina.kt` | MCP の道具 check_stamina（2026-12-14。2026-12-17: `original_spurt_choice` の説明は自分で持つので、共有の説明を足さない指定を付けた） 2026-12-19: 実効HP（`hp`）・比べる回復の組（`compare_sets`）・デバフを撃つ相手の賢さ（`debuff_wisdom`）の説明を足した。 |
| `mcp/src/main/resources/stamina-chart.html` | check_stamina の分布のグラフのひな形（2026-12-15） 2026-12-19: 実効HP（名目・実際を切り替え）を横軸、平均の遅れを縦軸にして回復の組ごとの線を重ねた図、組を選ぶ欄、持久力の升と表の列を足した。 |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/skillActivationPositions.kt` | MCP の道具 skill_activation_positions（2026-12-13） 2026-12-19: `quantile_mode` を足した。 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/RaceRandom.kt` | 乱数の出どころ |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/GreenSpeedSkills.kt` | 最初から持たせる緑スキルの候補 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillStrengthInput.kt` | スキルの強さの測定の入力（2026-12-13: 分位・種の数の既定を渡せるようにした。2026-12-14: 読み取りの部品を check_stamina でも使えるようにした。2026-12-17: 相手のデバフ `debuffs`・`debuff_percents` を、check_stamina と同じ形・同じ意味で読むようにした（`debuff_percents` は1つだけ。対照と測るスキルの両方のレースで受ける。指定しなければ前と同じ）。同じ日、スパートの選び方 `original_spurt_choice`（省略時は false＝元の不具合を外す）も読むようにした（check_stamina と共有。`baseSetting` が `dropSlowSpurtCandidates` に入れる）） 2026-12-19: `skill_activate_adjustment` の既定を NONE、`fixed_position_runs` の既定を 100 にし（どちらも呼ぶ側で変えられる）、分位の割り当て方 `quantile_mode` を読むようにした。 2026-12-19: 適性・ステータスの比べ（`target_aptitudes`・`target_statuses`、`UmaVariant`）を読むようにした。`baseSetting` に走者の能力を渡せるようにした（省略時は前と同じ）。この2つだけを書いたときは、`target_skills` を省いても全スキルを集めない。新しい欄が無ければ前と同じ。 2026-12-20: `lot_mode`（既定 `STRATIFIED`）と発動率 `lotRate` を足し、結果の形式の名前を /3 にした。 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillStrengthMeasurer.kt` | スキルの強さの測定（2026-12-17: 相手のデバフを指定したときだけ、条件の JSON に書く。スパートの選び方 `original_spurt_choice` はいつも書く） 2026-12-19: 分位の入れ方を `settingForRun` にまとめ、既定ではスキルごとに独立に並べ替えた分位にした（`quantile_mode: SHARED` で前と同じ）。 2026-12-19: 適性・ステータスの比べを足した。今の想定の uma と、uma の1つだけを変えたもので、対照のレースを使い回して同じ組・同じ回・同じ種で走らせ、差の平均と CI95 を `aptitude_status_results`（と `toVariantCsv`）に出す。頼まなければ出力もスキルの値も前と同じ。 2026-12-20: 測るスキルの発動判定を n 回のうち round(n × 発動率) 回だけ通すようにし（`lotPassed`・`lotOverride`）、結果に `lot_rate` を足し、`definition` を短くした。 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillActivationPositions.kt` | スキルの発動位置・位置ごとの強さ・加速している間の目安（2026-12-13）。2026-12-17: 相手のデバフ（`debuffs`・`debuff_percents`）はこの道具では受けず、エラーにする。スパートの選び方 `original_spurt_choice` は measure_skill_strength と同じに受ける 2026-12-19: 分位の入れ方を measure_skill_strength と同じ `settingForRun` にした。発動の調整と `fixed_position_runs` の既定は前と同じ ALL・1。 2026-12-19: 適性・ステータスの比べ（`target_aptitudes`・`target_statuses`）はこの道具では受けず、エラーにする。 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillActivationPositionsJson.kt` | その結果の JSON（2026-12-13） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/StaminaCheck.kt` | スタミナの計算（同じ乱数で体力が減らないレースと比べた遅れとその分布、最大スパート率・完走率。相手のスタミナデバフの合計 % の想定も入れられる。2026-12-14）。2026-12-15: 体力が少し足りない回にスパートしない元の不具合を、既定で外す（`dropSlowSpurtCandidates` を使う。入力の `original_spurt_choice` で元に戻せる）。2026-12-17: デバフの読み取りと `original_spurt_choice` の読み取りを measure_skill_strength と共有した（check_stamina の入力と結果は前と同じ） 2026-12-19: 持久力の使い方（最大HP・回復と持久力消費の名目と実際・満タンで捨てた分・デバフの名目（期待値）と実際・当たったデバフの数と分布・実効HP の名目と実際・要るHP の目安・余り）を足した（レースの記録を読むだけで、前からの値と乱数は変えない）。比べる回復の組 `compare_sets` と、デバフを撃つ相手の賢さ `debuff_wisdom`（`debuffs` を書いたら必須。`"always"` なら前と同じく全部当たる）を足した。 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/StaminaCheckJson.kt` | その結果の JSON と CSV（2026-12-14） 2026-12-19: `hp`・`hp_nominal`・`set` と、CSV の後ろの列を足した（前からの欄と列はそのまま）。 |
| `race/src/commonTest/kotlin/io/github/mee1080/umasim/race/calc2/RaceRandomTest.kt` | テスト |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/calc2/StartSkillConditionTest.kt` | テスト（2026-12-17: スタートのスキルの条件の確かめ） |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/GreenSpeedSkillsTest.kt` | テスト |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/SkillStrengthTest.kt` | テスト（2026-12-17: 相手のデバフ、スパートの選び方） 2026-12-19: 既定の測り方・スキルごとの分位・共通乱数（発動しないスキルの差が厳密に 0）のテストを足した。 2026-12-19: 適性・ステータスの比べのテスト（変化 0 なら差が厳密に 0・向き・同じ入力で同じ値・スキルの値が変わらない・見込み・入力の誤り）を足した。 2026-12-20: 発動率をそろえる測り方のテスト（同じ発動率のスキルは通る回数も回も同じ・抽選の無いスキルは変わらない・指定しても抽選の乱数の並びは変わらない・入力と出力）を足した。 |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/SkillActivationPositionsTest.kt` | テスト（2026-12-13） 2026-12-19: 既定の確かめを足した。 |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/StaminaCheckTest.kt` | テスト（2026-12-14） 2026-12-19: 実効HP・比べる組・デバフの当たり判定のテストを足した。 |
| `tools/legacy_check.py` | 既定の動きが元の umasim と同じかを確かめる道具（2026-12-14: 位置取り争いの長さの係数を写しにも掛けるようにし、脚質適性 A 以外の逃げも比べるようにした。2026-12-17: スタートのスキルの条件の確かめを写しにも入れるようにした。また、元のコードを `--upstream` で渡したフォルダ（無ければ `build/legacy-upstream`）へ取ってくるようにした。このリポジトリには upstream のコミットが無いため） |
