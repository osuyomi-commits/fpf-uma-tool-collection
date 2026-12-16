# 派生版の変更の一覧

元: umasim（mee1080、https://github.com/mee1080/umasim）のコミット `38c8759a5d4a24f9485d6c36d15eb5edbf7b66bc`
変更した人: osuyomi-commits
変更した日: 2026-12-11（表示の追加と README・この一覧・発動位置の道具 skill_activation_positions は 2026-12-13、スタミナの計算 check_stamina と、そのために変えた所は 2026-12-14、その分布のグラフは 2026-12-15、スタートのスキルの条件の確かめは 2026-12-17）
置き場所: https://github.com/osuyomi-commits/fpf-uma-tool-collection の `engine/umasim`（2026-12-15 から）。道具の組み立てに要る部分（`utility`・`race`・`mcp`・`tools` と Gradle の設定・README・LICENSE・この一覧）だけを入れています。元の umasim のほかの部品（育成・Web 版・GUI など）と `data/` は入れていません

新しい設定を何も指定しないときは、次の2か所を除いて、レースの計算が元の umasim と同じ動きになるように作っています（確かめる道具は `tools/legacy_check.py`）。

- **わざと変えた所（いつも効く。2026-12-14）**: 位置取り争いの長さに、脚質適性の係数を掛けます（`RaceState.kt` の `leadCompetitionTime`）。
  - 根拠は、レースシステム資料 53 ページの「t = 0.012 × √(700G) × 適性係数（脚質適性の係数）」です。
  - 脚質適性 A なら係数が 1.0 なので、元と同じです。変わるのは、脚質適性が A 以外の逃げ・大逃げ（仮想ペースメーカーを含む）だけです。S なら 1.1 倍長く、B 以下なら短くなります。
  - `tools/legacy_check.py` は、元のコードの写しにも同じ係数を掛けてから比べ、ほかの部分が同じことを確かめます。
- **わざと変えた所（いつも効く。2026-12-17）**: スタートのスキル（出遅れの倍率・加算を持つもの）も、発動条件を満たすときだけ効かせます（`RaceCalculator.kt` の `triggerStartSkills`）。
  - 元は条件を確かめずに、出遅れの変化とスタートでの発動を入れていました。たとえば荒磯好みの黄金船（条件は稍重・重・不良）が、良バ場でもスピード・パワーは上がらないのに出遅れ +0.1 秒だけ入り、発動にも数えられていました。
  - 確かめ方はパッシブと同じ（`skill.check`）です。今のデータで変わるのは、荒磯好みの黄金船（良バ場）と巧妙なるギャンビット（2000〜2500m の芝でないとき。後の速度の効果も発動しなくなる）だけです。条件を満たすときは元と同じです。
  - `tools/legacy_check.py` は、元のコードの写しにも同じ確かめを入れてから比べます。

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
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/RaceCalculator.kt` | 乱数の出どころを渡せるようにした。2026-12-14: 掛かりの長さと始まり方の指定、発動位置は乱数のまま用途ごとに乱数を分ける設定、スタミナデバフの合計 % の設定（どれも既定は無効）を足した。2026-12-17: スタートのスキルも発動条件を確かめるようにした（上の「わざと変えた所」） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/RaceState.kt` | 乱数の出どころ・発動位置の分位・持久力を減らさない設定を足した。2026-12-14: 掛かりの指定（`fixedTemptation`）と乱数の分け方（`splitRandom`）、相手のスタミナデバフの合計（`staminaDrainPercent`。既定の 0 は無効）の設定を足し、2026-12-15: 体力が足りないときのスパートの候補から、スパートしない速度より遅いものを外す設定（`dropSlowSpurtCandidates`。既定の false は元と同じ）を足した。2026-12-14: 位置取り争いの長さに脚質適性の係数を掛けた（上の「わざと変えた所」） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/SkillChecker.kt` | 発動位置を分位で決められるようにし、乱数を渡せるようにした |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/data/trackData.kt` | 手元のファイルからイベントのコースを読めるようにした |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/data2/SkillData.kt` | 手元のファイルからスキルを読めるようにし、乱数を渡せるようにした |
| `settings.gradle.kts` | 既定でビルドするモジュールを utility・race・mcp に絞った |

## 足したファイル

| ファイル | 中身 |
|---|---|
| `CHANGES.md` | この一覧 |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/localMain.kt` | 手元のデータで動く起動口（stdio / sse / measure / green / positions / stamina） |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/listGreenSpeedSkills.kt` | MCP の道具 list_green_speed_skills |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/measureSkillStrength.kt` | MCP の道具 measure_skill_strength |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/checkStamina.kt` | MCP の道具 check_stamina（2026-12-14） |
| `mcp/src/main/resources/stamina-chart.html` | check_stamina の分布のグラフのひな形（2026-12-15） |
| `mcp/src/main/kotlin/io/github/mee1080/umasim/mcp/tools/skillActivationPositions.kt` | MCP の道具 skill_activation_positions（2026-12-13） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/calc2/RaceRandom.kt` | 乱数の出どころ |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/GreenSpeedSkills.kt` | 最初から持たせる緑スキルの候補 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillStrengthInput.kt` | スキルの強さの測定の入力（2026-12-13: 分位・種の数の既定を渡せるようにした。2026-12-14: 読み取りの部品を check_stamina でも使えるようにした） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillStrengthMeasurer.kt` | スキルの強さの測定 |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillActivationPositions.kt` | スキルの発動位置・位置ごとの強さ・加速している間の目安（2026-12-13） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/SkillActivationPositionsJson.kt` | その結果の JSON（2026-12-13） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/StaminaCheck.kt` | スタミナの計算（同じ乱数で体力が減らないレースと比べた遅れとその分布、最大スパート率・完走率。相手のスタミナデバフの合計 % の想定も入れられる。2026-12-14）。2026-12-15: 体力が少し足りない回にスパートしない元の不具合を、既定で外す（`dropSlowSpurtCandidates` を使う。入力の `original_spurt_choice` で元に戻せる） |
| `race/src/commonMain/kotlin/io/github/mee1080/umasim/race/strength/StaminaCheckJson.kt` | その結果の JSON と CSV（2026-12-14） |
| `race/src/commonTest/kotlin/io/github/mee1080/umasim/race/calc2/RaceRandomTest.kt` | テスト |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/calc2/StartSkillConditionTest.kt` | テスト（2026-12-17: スタートのスキルの条件の確かめ） |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/GreenSpeedSkillsTest.kt` | テスト |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/SkillStrengthTest.kt` | テスト |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/SkillActivationPositionsTest.kt` | テスト（2026-12-13） |
| `race/src/jvmTest/kotlin/io/github/mee1080/umasim/race/strength/StaminaCheckTest.kt` | テスト（2026-12-14） |
| `tools/legacy_check.py` | 既定の動きが元の umasim と同じかを確かめる道具（2026-12-14: 位置取り争いの長さの係数を写しにも掛けるようにし、脚質適性 A 以外の逃げも比べるようにした。2026-12-17: スタートのスキルの条件の確かめを写しにも入れるようにした） |
