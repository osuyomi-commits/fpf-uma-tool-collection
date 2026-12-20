# 前提の資料（Claude が読む）— 目次

チャンミ・LoH・技能試験で Claude が取り違えやすい前提を、話題ごとに分けた。**作業に要るファイルだけを読む。全部を読まない。** 人向けの文書ではない（人向けの書き分けは [audience.md](../audience.md)）。

## 育成とスキル取得の前提（6-0〜6-10）

ここにある前提は本人に聞き直さずに使う。ここに無いゲームの前提は、記憶で足さず本人に聞く。

| ファイル | 中身 | 読む作業 |
|---|---|---|
| [evolution-and-gold.md](evolution-and-gold.md) | 6-1 進化スキル（元の金を取ったうえで進化・系統の全部を払う・同じ元スキルの進化は1つだけ）、6-2 金スキル（因子で継承できない・選択式の金は1つだけ） | スキルの組・SP の予算・進化スキル・金スキルを扱うとき（`skill-pt`・`skill-strength`・`pvp-eval`・`exam-score`） |
| [parents-and-inherit.md](parents-and-inherit.md) | 6-0 親と祖（2人の親に同じキャラは置けない・同じキャラの別の衣装は祖だけ）、6-3 継承進化固有（親に置けば取れる・必要 SP は見込み 200）、6-4 因子になるスキル（◎は○と同じヒント Lv で重ねて取れる・星の煌きは因子にならない） | 継承固有・親の組を扱うとき（`skill-pt`・`skill-strength`・`factor-req`・`factor-plan`） |
| [race-premise.md](race-premise.md) | 6-4 対人の評価は勝つレースが前提（チャンミ1位・LoH 3位以内）・4つの地点の順位の幅 | 順位条件・位置の想定を扱うとき（`skill-strength`） |
| [aptitude-and-farm.md](aptitude-and-farm.md) | 6-5 技能試験の適性、6-6 適性が S になる確率と遺伝子、6-7 因子周回のキャラが勝てるレース | 適性・周回を扱うとき（`factor-plan`・`exam-score`・`skill-strength` の S と A の差） |
| [affinity.md](affinity.md) | 6-8 相性値（6枠）と G1 の勝ち鞍の加算（育成目標の G1 を全部勝った前提・略称の言い換え・相性値は Lv に効かない仮定） | 相性値・継承率を扱うとき（`factor-plan`・`skill-strength` の継承固有の表） |
| [deck-and-cards.md](deck-and-cards.md) | 6-9 本育成のデッキとサポカ（育成ウマ娘と同じキャラのサポカは入れられない・サポカの案は入れ替えで比べる・駿大祭の吾妻は入れ替えない・入れ替えは同じタイプどうし）、6-10 育成ウマ娘の所持スキルのヒント Lv（どれも Lv3・覚醒 Lv が 7 まであるキャラは Lv5・◎と○は同じ Lv・CSV では Lv1・出どころなしと出ることがある） | 本育成のサポカをすすめる・デッキを組み替えるとき（`factor-plan`）、uma-checker の CSV を読むとき（`skill-pt`） |

## プレイヤーの常識（1〜5）

| ファイル | 中身 | 読む作業 |
|---|---|---|
| [skill-judgement.md](skill-judgement.md) | 1 スキルの強弱の見方の入口（出典の数え方・照合の印と、下の4つのファイルの一覧） | スキルの強さを本人と話す・測る前に見方をそろえるとき（入口を読み、要る節のファイルだけを開く） |
| [skill-speed-accel.md](skill-speed-accel.md) | 1-1 最速・1-2 有効率・1-4 積みすぎ・1-5 固有との重なり・1-9 接続 | 加速・速度スキルの取捨を話すとき |
| [skill-conditions.md](skill-conditions.md) | 1-3 順位条件・1-6 相手の脚質・1-10 緑スキル | 条件つきのスキル・緑を話すとき |
| [skill-stamina-stats.md](skill-stamina-stats.md) | 1-7 回復・1-8 ステの目安 | 回復・ステの目安を話すとき（`stamina-check` の前にも） |
| [claims-check.md](claims-check.md) | 1-11 記事・動画でよく出る主張と umasim との照合 | 主張が合っているかを聞かれたとき |
| [terms.md](terms.md) | 2 説明なしで通じる語 | 人の言い方の意味が分からないとき |
| [disputes-and-stale.md](disputes-and-stale.md) | 3 意見が割れていること、4 古い情報 | 記事・動画の主張を引くとき |
| [reading-players.md](reading-players.md) | 5 人の言い方の読み方（決めつけない・換算と場面で読む・確かめたいときは測る） | 1〜4 を使うとき（短いので一緒に読む） |

## 前の番号との対応

前は `docs/player-common-sense.md` の1つのファイルだった。番号はそのまま使っている（1-1〜1-11・6-0〜6-8）。6-9・6-10 はあとから足した。
