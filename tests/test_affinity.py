# -*- coding: utf-8 -*-
"""scripts/affinity.py のテスト。

相性の表（Source.kt の形）とスキル・キャラのデータは、このテストのために手で作った小さな見本（名前もタグも架空）。
本物の umaishow の表は使わない。確かめる値は手で計算した値。ネットには出ない。
実行: リポジトリの直下で  python -m unittest discover -s tests -t .
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import affinity as af  # noqa: E402
import factor_plan  # noqa: E402
import uma_data  # noqa: E402

# 架空の表。タグ 1・2 は点数 2、タグ 7 は点数 7、タグ 9 は点数が無い（1 として数える）
FAKE_SOURCE = '''package x

object Source {

    const val chara: String = """
キャラA:1,2,7,9
キャラB:1,7,9
キャラC:2,7
キャラD:1,2
キャラE:9
キャラF:1
キャラG:2
キャラH:7
キャラI:1,9
キャラJ:2,9
    """

    const val relation: String = """
1:2
2:2
7:7
    """
}
'''

# 架空の umasim のデータ（uma_data.load_converted の形のうち使う分だけ）
FAKE_DATA = {
    "charas": [
        {"name": "[衣装1]キャラA", "chara_id": 1, "chara_name": "キャラA"},
        {"name": "[衣装2]キャラA", "chara_id": 1, "chara_name": "キャラA"},
        {"name": "[衣装1]キャラB", "chara_id": 2, "chara_name": "キャラB"},
        {"name": "[衣装1]キャラC", "chara_id": 3, "chara_name": "キャラC"},
        {"name": "[衣装1]キャラZ", "chara_id": 99, "chara_name": "キャラZ"},
    ],
    "skills": [
        {"name": "固有A1", "rarity": "unique", "holder": "[衣装1]キャラA"},
        {"name": "固有A1", "rarity": "inherit", "holder": None},
        {"name": "固有A2", "rarity": "unique", "holder": "[衣装2]キャラA"},
        {"name": "固有A2", "rarity": "inherit", "holder": None},
        {"name": "固有B", "rarity": "unique", "holder": "[衣装1]キャラB"},
        {"name": "固有B", "rarity": "inherit", "holder": None},
        {"name": "固有B", "rarity": "special", "inherit_evo": True, "inherit_evo_holder": "[衣装1]キャラB"},
        {"name": "固有C", "rarity": "unique", "holder": "[衣装1]キャラC"},
        {"name": "固有C", "rarity": "inherit", "holder": None},
        {"name": "固有Z", "rarity": "unique", "holder": "[衣装1]キャラZ"},
        {"name": "固有Z", "rarity": "inherit", "holder": None},
    ],
}


# 架空の goal_race.txt（umasim の形: キャラの番号<TAB>ターン:レース名:必要ファン:獲得ファン:格:距離:バ場,...）。
# 格 100 が G1。レース名は実在の G1 の名前を使うが、どのキャラの目標かは架空。キャラ E〜H（5〜8）と 11〜16 は名前が引けない番号。
# 2 のキャラB は有馬記念を2回（同じ名前は1回）、金鯱賞（格 200）は G1 でないので数えない。
FAKE_GOALS = "\n".join([
    "1\t12:メイクデビュー:0:700:900:2000:芝,72:有馬記念:25000:30000:100:2500:芝,74,76,78",
    "2\t48:有馬記念:25000:30000:100:2500:芝,53:金鯱賞:2000:6700:200:2000:芝,60:宝塚記念:20000:15000:100:2200:芝,72:有馬記念:25000:30000:100:2500:芝",
    "3\t72:有馬記念:25000:30000:100:2500:芝",
    "4\t53:金鯱賞:2000:6700:200:2000:芝,60:宝塚記念:20000:15000:100:2200:芝,68:天皇賞（秋）:20000:15000:100:2000:芝",
    "9\t70:ジャパンカップ:25000:30000:100:2400:芝",
    "10\t34:東京優駿（日本ダービー）:6000:20000:100:2400:芝,60:宝塚記念:20000:15000:100:2200:芝,70:ジャパンカップ:25000:30000:100:2400:芝",
] + ["%d\t72:有馬記念:25000:30000:100:2500:芝" % i for i in range(11, 17)]) + "\n"
# 番号 → キャラ名（goal_race.txt の番号を名前にする衣装の一覧）。キャラI は 9、キャラJ は 10
GOAL_CHARAS = [{"chara_id": i + 1, "chara_name": "キャラ%s" % c} for i, c in enumerate("ABCDEFGHIJ")]


def goal_map():
    return af.build_goal_map(af.parse_goal_races(FAKE_GOALS), GOAL_CHARAS, "見本の育成目標")


def fake_chara_txt():
    """GOAL_CHARAS を umasim の chara.txt の形（タブ区切り18列）にしたもの。"""
    return "".join("%d01\t[衣装1]%s\t%d\t%s\t3\t1\t0\t0\t0\t0\t0\t80\t80\t80\t80\t80\tスキル\tFFFFFF\n"
                   % (c["chara_id"], c["chara_name"], c["chara_id"], c["chara_name"]) for c in GOAL_CHARAS)


def table():
    return af.parse_source(FAKE_SOURCE)


def grand_rate(stars, value, ability=True):
    """手で書いた式: 1 − (1 − 基礎 × (100 + 10 + 相性) / 100)^2。緑の基礎は ★1/2/3 = 5/10/15%。"""
    base = {1: 0.05, 2: 0.10, 3: 0.15}[stars]
    p = base * (100 + (10 if ability else 0) + value) / 100.0
    return 1 - (1 - p) ** 2


class FormulaTest(unittest.TestCase):
    def test_parse(self):
        t = table()
        self.assertEqual(len(t["tags"]), 10)
        self.assertEqual(t["scores"], {1: 2, 2: 2, 7: 7})

    def test_pair(self):
        t = table()
        # A∩B = {1,7,9} → 2 + 7 + 1（9 は表に無いので 1）
        self.assertEqual(af.pair(t, "キャラA", "キャラB"), 10)
        self.assertEqual(af.pair(t, "キャラB", "キャラA"), 10)
        # 衣装の [..] は外す
        self.assertEqual(af.pair(t, "[衣装1]キャラA", "キャラC"), 9)
        # 同じキャラは 0
        self.assertEqual(af.pair(t, "キャラA", "[衣装2]キャラA"), 0)

    def test_triple(self):
        t = table()
        # A∩B∩C = {7}
        self.assertEqual(af.triple(t, "キャラA", "キャラB", "キャラC"), 7)
        # 祖が育成ウマ娘か親と同じキャラなら 0
        self.assertEqual(af.triple(t, "キャラA", "キャラB", "キャラA"), 0)
        self.assertEqual(af.triple(t, "キャラA", "キャラB", "キャラB"), 0)
        # 3人の相性は、その中のどの2人の相性も超えない
        names = sorted(t["tags"])
        for a in names:
            for b in names:
                for c in names:
                    if len({a, b, c}) == 3:
                        v = af.triple(t, a, b, c)
                        self.assertLessEqual(v, min(af.pair(t, a, b), af.pair(t, a, c), af.pair(t, b, c)))

    def test_unknown_chara_stops(self):
        with self.assertRaises(af.AffinityError):
            af.pair(table(), "キャラA", "いないキャラ")

    def test_grand_rates(self):
        for value in (0, 7, 25):
            for got, star in zip(af.grand_rates(value), (1, 2, 3)):
                self.assertAlmostEqual(got, grand_rate(star, value))
        self.assertAlmostEqual(af.grand_rates(0, ability=False)[2], grand_rate(3, 0, ability=False))

    def test_bad_source_stops(self):
        with self.assertRaises(uma_data.DataError):
            af.parse_source("object Source {}")


class CandidateTest(unittest.TestCase):
    def rows(self, names, trainee="[衣装1]キャラA", parents=(), stars=None, tbl="default"):
        res = af.compute(names, FAKE_DATA, table() if tbl == "default" else tbl, trainee, parents, True, stars)
        return {r["name"]: r for r in res["rows"]}

    def test_same_outfit_cannot(self):
        r = self.rows(["固有A1（継承）"])["固有A1（継承）"]
        self.assertIn("取れない", r["where"])

    def test_same_chara_other_outfit_is_grand_only(self):
        r = self.rows(["固有A2"], parents=["キャラB"])["固有A2"]
        self.assertIn("祖のみ", r["where"])
        self.assertIn("親に置けない", r["parent"])
        # 祖が育成ウマ娘と同じキャラなので3人の相性は 0
        self.assertEqual(r["triples"][0]["value"], 0)

    def test_chara_only_trainee_marks_same_chara(self):
        r = self.rows(["固有A1"], trainee="キャラA")["固有A1"]
        self.assertIn("同じキャラ", r["where"])

    def test_parent_pair_and_undecided_grand(self):
        r = self.rows(["固有C（継承）"])["固有C（継承）"]
        self.assertEqual(r["owner"], "[衣装1]キャラC")
        self.assertEqual(r["pair"], 9)
        self.assertIn("確定", r["parent"])
        self.assertIn("親しだい", r["grand"])
        self.assertIn("9 以下", r["grand"])

    def test_grand_with_parent(self):
        r = self.rows(["固有C"], parents=["キャラB"], stars=3)["固有C"]
        self.assertEqual(r["triples"][0]["value"], 7)
        self.assertAlmostEqual(r["triples"][0]["rates"][2], grand_rate(3, 7))
        self.assertIn("★3 %.1f%%" % (grand_rate(3, 7) * 100), r["grand_rate"])

    def test_owner_is_the_parent(self):
        r = self.rows(["固有B"], parents=["キャラB"])["固有B"]
        self.assertIn("親と同じキャラ", r["grand"])

    def test_evo_is_parent_only(self):
        r = self.rows(["固有B（継承進化）"], parents=["キャラC"])["固有B（継承進化）"]
        self.assertIn("親のみ", r["where"])
        self.assertEqual(r["pair"], 10)
        self.assertIn("継承固有の方", r["grand"])

    def test_no_table_does_not_stop(self):
        r = self.rows(["固有C"], tbl=None)["固有C"]
        self.assertIn(af.NOT_ENTERED, r["parent"])
        self.assertIn(af.NOT_ENTERED, r["grand"])
        self.assertEqual(r["owner"], "[衣装1]キャラC")

    def test_chara_missing_in_table_does_not_stop(self):
        r = self.rows(["固有Z"])["固有Z"]
        self.assertIn(af.NOT_ENTERED, r["parent"])
        self.assertIn("キャラZ", r["parent"])

    def test_unknown_skill(self):
        r = self.rows(["無い名前"])["無い名前"]
        self.assertIn("持ち主が見つからない", r["where"])

    def test_too_many_parents(self):
        with self.assertRaises(af.AffinityError):
            self.rows(["固有C"], parents=["キャラB", "キャラD", "キャラE"])


# 6枠の見本の家族（6枠の組み合わせの和が全部違う値になるように選んだ）。祖4 は育成ウマ娘と同じキャラ
FAMILY = {"親1": "キャラB", "祖1": "キャラC", "祖2": "キャラD", "親2": "キャラJ", "祖3": "キャラI", "祖4": "キャラA"}
# 勝ったG1 を直接渡すときの見本（親1 は同じレースを2回書いても1回）。FAKE_GOALS の育成目標の G1 と同じ組になる
WINS = {"親1": ["有馬記念", "宝塚記念", "有馬記念"], "祖1": ["有馬記念"], "祖2": ["宝塚記念", "天皇賞（秋）"],
        "親2": ["宝塚記念", "ジャパンカップ"], "祖3": ["ジャパンカップ"], "祖4": ["有馬記念"]}
# 上の家族で、G1 の加算と合計（手で計算した値）
# 親1: (親1,祖1) 有馬・(親1,祖2) 宝塚・(親1,親2) 宝塚 → 3組 × 3 ＝ 9（親1 の有馬記念の2回目は数えない）
# 親2: (親2,祖3) ジャパンカップ・(親2,祖4) なし・(親1,親2) 宝塚 → 6。祖4 は親2 と共通なし → 0（祖4 の有馬記念は親1 とは数えない）
G1_BY_HAND = {"親1": 9, "祖1": 3, "祖2": 3, "親2": 6, "祖3": 3, "祖4": 0}
TOTAL_BY_HAND = {"親1": 29, "祖1": 10, "祖2": 5, "親2": 11, "祖3": 4, "祖4": 0}


class SlotTest(unittest.TestCase):
    """6枠の相性値（ツール集シートの足し方）と G1 の加算。値は手で計算したもの。"""

    def test_combo_values_by_hand(self):
        values, reasons = af.combo_values(table(), "キャラA", FAMILY)
        # A∩B={1,7,9}=10 / A∩J={2,9}=3 / B∩J={9}=1 / A∩B∩C={7}=7 / A∩B∩D={1}=2 / A∩J∩I={9}=1 / 祖4＝育成ウマ娘 → 0
        self.assertEqual(values, {"育成・親1": 10, "育成・親2": 3, "親1・親2": 1, "育成・親1・祖1": 7,
                                  "育成・親1・祖2": 2, "育成・親2・祖3": 1, "育成・親2・祖4": 0})
        self.assertEqual(reasons, {})

    def test_slot_totals_without_g1(self):
        got = af.slot_affinities(table(), "[衣装1]キャラA", FAMILY)
        # 親1 = 10 + 1 + 7 + 2、親2 = 3 + 1 + 1 + 0、祖は3人の相性だけ
        self.assertEqual({s: got[s]["total"] for s in af.SLOTS},
                         {"親1": 20, "祖1": 7, "祖2": 2, "親2": 5, "祖3": 1, "祖4": 0})
        self.assertTrue(all(got[s]["g1"] == 0 for s in af.SLOTS))

    def test_g1_bonus_pairs_and_dedup(self):
        got = af.slot_affinities(table(), "キャラA", FAMILY, {k: af.race_set(v) for k, v in WINS.items()})
        self.assertEqual({s: got[s]["g1"] for s in af.SLOTS}, G1_BY_HAND)
        self.assertEqual({s: got[s]["total"] for s in af.SLOTS}, TOTAL_BY_HAND)
        self.assertIn(("親1", "祖1", ["有馬記念"]), got["親1"]["common"])

    def test_goal_g1_are_all_won(self):
        # 「負けたレースはない」前提: 育成目標の G1 を全部勝ったものとして数えると、WINS を手で書いたときと同じ
        wins, missing = af.family_wins(goal_map(), FAMILY)
        self.assertEqual(missing, [])
        self.assertEqual(wins["親1"], frozenset(["有馬記念", "宝塚記念"]))  # 金鯱賞（格 200）は数えない・有馬記念は1回
        got = af.slot_affinities(table(), "キャラA", FAMILY, wins)
        self.assertEqual({s: got[s]["g1"] for s in af.SLOTS}, G1_BY_HAND)
        self.assertEqual({s: got[s]["total"] for s in af.SLOTS}, TOTAL_BY_HAND)

    def test_extra_wins_are_added_with_alias(self):
        # 祖3（キャラI）が育成目標のほかに「日本ダービー」を勝った → 親2（キャラJ）の目標の東京優駿（日本ダービー）と同じレース
        wins, _missing = af.family_wins(goal_map(), FAMILY, {"祖3": af.race_set("日本ダービー")})
        got = af.slot_affinities(table(), "キャラA", FAMILY, wins)
        self.assertEqual(got["祖3"]["g1"], 6)
        self.assertEqual(got["親2"]["g1"], 9)
        self.assertEqual(got["親1"]["g1"], 9)

    def test_chara_without_goals_is_reported(self):
        fam = dict(FAMILY, 祖1="キャラE")
        wins, missing = af.family_wins(goal_map(), fam, {"祖1": af.race_set("有馬記念")})
        self.assertEqual(missing, ["祖1（キャラE）"])
        self.assertEqual(wins["祖1"], frozenset(["有馬記念"]))  # 追加の分だけで数える
        # 育成目標のデータが無いとき（None）は、追加の分だけで数え、「無い」とは言わない
        wins, missing = af.family_wins(None, FAMILY, {"親1": af.race_set("有馬記念")})
        self.assertEqual(missing, [])
        self.assertEqual(wins["親1"], frozenset(["有馬記念"]))
        self.assertEqual(wins["祖1"], frozenset())
        self.assertIn("fetch", af.goal_note(None))

    def test_same_chara_parents_stop(self):
        fam = dict(FAMILY, 親2="[衣装2]キャラB")
        with self.assertRaises(af.AffinityError) as ctx:
            af.slot_affinities(table(), "キャラA", fam)
        self.assertIn("同じキャラ", str(ctx.exception))
        with self.assertRaises(af.AffinityError):
            af.compute(["固有C"], FAKE_DATA, table(), "[衣装1]キャラA", ["キャラB", "[衣装1]キャラB"])

    def test_trainee_wins_are_not_counted(self):
        wins = {"育成": ["有馬記念"], "親1": ["有馬記念"]}
        got = af.g1_bonus(wins)
        self.assertTrue(all(got[s]["bonus"] == 0 for s in af.SLOTS))

    def test_race_names_are_normalized(self):
        got = af.g1_bonus({"親1": "天皇賞(秋), 有馬記念", "祖1": ["天皇賞（秋）", "有馬 記念"]})
        self.assertEqual(got["親1"]["bonus"], 6)
        self.assertEqual(af.race_set("有馬記念,,有馬記念"), frozenset(["有馬記念"]))

    def test_race_aliases(self):
        derby = "東京優駿（日本ダービー）"
        for name in ("日本ダービー", "東京優駿", derby, "東京優駿(日本ダービー)", " 日本 ダービー "):
            self.assertEqual(af.normalize_race(name), derby, name)
        self.assertEqual(af.normalize_race("マイルCS"), "マイルチャンピオンシップ")
        self.assertEqual(af.normalize_race("ｼﾞｬﾊﾟﾝC"), "ジャパンカップ")  # 半角カナも NFKC でそろう
        self.assertEqual(af.normalize_race("マイルCS南部杯"), "マイルチャンピオンシップ南部杯")
        # 略称の先は全部、略称の表の中で正式名として閉じている（言い換えの先をさらに言い換えない）
        for full in af.RACE_ALIASES.values():
            self.assertEqual(af.normalize_race(full), full)
        # 別のレースどうしを同じにしない
        self.assertNotEqual(af.normalize_race("マイルCS"), af.normalize_race("マイルCS南部杯"))
        self.assertNotEqual(af.normalize_race("天皇賞（春）"), af.normalize_race("天皇賞（秋）"))
        got = af.g1_bonus({"親1": ["日本ダービー"], "祖1": ["東京優駿"]})
        self.assertEqual(got["親1"]["bonus"], 3)

    def test_grand_same_as_other_parent_is_counted(self):
        # 祖2 がもう1人の親（親2）と同じキャラでも 0 にしない（ゲームで起きる組）
        fam = dict(FAMILY, 祖2="キャラJ")
        values, _ = af.combo_values(table(), "キャラA", fam)
        self.assertEqual(values["育成・親1・祖2"], af.triple(table(), "キャラA", "キャラB", "キャラJ"))
        self.assertEqual(values["育成・親1・祖2"], 1)

    def test_unknown_chara_is_zero_and_reported(self):
        fam = dict(FAMILY, 祖1="キャラZ", 祖3="")
        got = af.slot_affinities(table(), "キャラA", fam)
        self.assertEqual(got["祖1"]["total"], 0)
        self.assertIn("表に無いキャラ（キャラZ）", got["祖1"]["unknown"][0])
        self.assertIn("キャラが分からない（祖3）", got["祖3"]["unknown"][0])
        # 親1 は分かる組み合わせだけ足す（10 + 1 + 2）
        self.assertEqual(got["親1"]["total"], 13)

    def test_no_table_stops(self):
        with self.assertRaises(af.AffinityError):
            af.slot_affinities(None, "キャラA", FAMILY)

    def write_root(self, root, goals=True):
        folder = os.path.join(root, af.DATA_DIR)
        os.makedirs(folder)
        with io.open(os.path.join(folder, af.SOURCE_FILE), "w", encoding="utf-8", newline="") as f:
            f.write(FAKE_SOURCE)
        if goals:
            os.makedirs(os.path.join(root, "data", "umasim"))
            with io.open(os.path.join(root, af.GOAL_FILE), "w", encoding="utf-8", newline="") as f:
                f.write(FAKE_GOALS)
            with io.open(os.path.join(root, "data", "umasim", "chara.txt"), "w", encoding="utf-8", newline="") as f:
                f.write(fake_chara_txt())

    def test_slots_command_uses_goals(self):
        with tempfile.TemporaryDirectory() as root:
            self.write_root(root)
            argv = ["slots", "--trainee", "キャラA"] + ["--slot=%s=%s" % kv for kv in FAMILY.items()]
            code, out, err = run_main(argv, root)
            self.assertEqual(code, 0, err)
            self.assertIn("| 親1 | キャラB |", out)
            self.assertIn("| 29 |", out)
            self.assertIn("負けたレースはない", out)
            path = os.path.join(root, "家族.json")
            with io.open(path, "w", encoding="utf-8") as f:
                json.dump({"trainee": "キャラA", "slots": dict(FAMILY)}, f, ensure_ascii=False)
            code, out2, err = run_main(["slots", "--family", path], root)
            self.assertEqual(code, 0, err)
            self.assertEqual(out, out2)
            # 追加の勝ち鞍（--extra-wins と古い名前の --wins は同じ）
            code, out3, err = run_main(argv + ["--extra-wins", "祖3=日本ダービー"], root)
            self.assertEqual(code, 0, err)
            code, out4, err = run_main(argv + ["--wins", "祖3=日本ダービー"], root)
            self.assertEqual(out3, out4)
            self.assertIn("追加の勝ち鞍: 祖3", out3)
            code, _out, err = run_main(["slots", "--trainee", "キャラA", "--extra-wins", "育成=有馬記念"], root)
            self.assertEqual(code, 1)
            self.assertIn("育成ウマ娘の勝ち鞍は数えない", err)
            # 2人の親に同じキャラは置けない
            code, _out, err = run_main(["slots", "--trainee", "キャラA", "--slot", "親1=キャラB", "--slot", "親2=[衣装2]キャラB"], root)
            self.assertEqual(code, 1)
            self.assertIn("同じキャラ", err)

    def test_slots_command_without_goals(self):
        with tempfile.TemporaryDirectory() as root:
            self.write_root(root, goals=False)
            argv = ["slots", "--trainee", "キャラA"] + ["--slot=%s=%s" % kv for kv in FAMILY.items()]
            code, out, err = run_main(argv, root)
            self.assertEqual(code, 0, err)
            self.assertIn("| 20 |", out)  # G1 の加算なし（親1 = 20）
            self.assertIn("育成目標の G1 のデータがありません", out)


class GoalRaceTest(unittest.TestCase):
    """goal_race.txt の読み方と、キャラ名 → 育成目標の G1。"""

    def test_parse_keeps_grade_and_skips_bare_turns(self):
        goals = af.parse_goal_races(FAKE_GOALS)
        self.assertEqual(goals[1], [(12, "メイクデビュー", 900), (72, "有馬記念", 100)])
        self.assertEqual(len(goals), 12)

    def test_goal_map_by_chara(self):
        gm = goal_map()
        self.assertEqual(gm["by_chara"]["キャラD"], frozenset(["宝塚記念", af.normalize_race("天皇賞（秋）")]))
        self.assertEqual(gm["by_chara"]["キャラJ"], frozenset(["東京優駿（日本ダービー）", "宝塚記念", "ジャパンカップ"]))
        self.assertNotIn("キャラE", gm["by_chara"])
        got, known = af.assumed_wins(gm, "[衣装9]キャラC", ["日本ダービー"])
        self.assertTrue(known)
        self.assertEqual(got, frozenset(["有馬記念", "東京優駿（日本ダービー）"]))

    def test_bad_goal_text_stops(self):
        with self.assertRaises(uma_data.DataError):
            af.parse_goal_races("1\t72:有馬記念:0:0:100:2500:芝\n")  # 少なすぎる
        with self.assertRaises(uma_data.DataError):
            af.parse_goal_races("1 72:有馬記念\n" * 12)  # タブが無い
        with self.assertRaises(uma_data.DataError):
            af.parse_goal_races(FAKE_GOALS.replace(":100:2500", ":G1:2500"))  # 格が数字でない

    def test_load_goal_map_from_files(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(af.load_goal_map(root))
            os.makedirs(os.path.join(root, "data", "umasim"))
            with io.open(os.path.join(root, af.GOAL_FILE), "w", encoding="utf-8", newline="") as f:
                f.write(FAKE_GOALS)
            # キャラの名前が引けないときは、空の表と理由
            gm = af.load_goal_map(root)
            self.assertEqual(gm["by_chara"], {})
            self.assertIn("引けません", gm["note"])
            # 衣装の一覧を渡せばそれで引く
            gm = af.load_goal_map(root, GOAL_CHARAS)
            self.assertEqual(gm["by_chara"]["キャラB"], frozenset(["有馬記念", "宝塚記念"]))
            # data/umasim/chara.txt があればそれで引く
            with io.open(os.path.join(root, "data", "umasim", "chara.txt"), "w", encoding="utf-8", newline="") as f:
                f.write(fake_chara_txt())
            self.assertEqual(af.load_goal_map(root)["by_chara"]["キャラC"], frozenset(["有馬記念"]))


class InheritG1Test(unittest.TestCase):
    """inherit の親の枠の相性値と、G1 込みの祖の枠の相性値（育成目標の G1 を全部勝った前提）。"""

    def test_grand_and_parent_slot_with_goals(self):
        res = af.compute(["固有C"], FAKE_DATA, table(), "[衣装1]キャラA", ["キャラB"], True, 3, None, goal_map())
        r = res["rows"][0]
        # 祖（親 B の下）: 3人の相性 A∩B∩C={7}=7 ＋ B と C の育成目標の共通の有馬記念 +3 → 10
        self.assertEqual(r["triples"][0]["triple"], 7)
        self.assertEqual(r["triples"][0]["g1"], 3)
        self.assertEqual(r["triples"][0]["value"], 10)
        self.assertAlmostEqual(r["triples"][0]["rates"][2], grand_rate(3, 10))
        self.assertIn("G1 3: 有馬記念", r["grand"])
        # 親（親 B の隣）: 2人 A∩C={2,7}=9 ＋ 親どうし C∩B={7}=7 ＋ G1 3 ＝ 19、祖2人との3人の相性は 0〜9 ずつ → 37
        slot = r["parent_slots"][0]
        self.assertEqual((slot["low"], slot["high"]), (19, 37))
        self.assertIn("親 キャラB の隣: 19〜37", r["parent_slot"])
        self.assertEqual(res["wins"], [])
        self.assertEqual(res["goal_missing"], [])

    def test_extra_wins_are_added(self):
        # キャラC が育成目標のほかに宝塚記念を勝った → キャラB（目標に宝塚記念あり）との共通は有馬記念と宝塚記念の2つ
        extra = {"キャラC": "宝塚記念"}
        r = af.compute(["固有C"], FAKE_DATA, table(), "[衣装1]キャラA", ["キャラB"], True, 3, extra, goal_map())["rows"][0]
        self.assertEqual(r["triples"][0]["g1"], 6)

    def test_without_goals_and_parents(self):
        r = af.compute(["固有C"], FAKE_DATA, table(), "[衣装1]キャラA")["rows"][0]
        self.assertIn("もう1人の親と祖しだい", r["parent_slot"])
        r = af.compute(["固有C"], FAKE_DATA, table(), "[衣装1]キャラA", ["キャラB"])["rows"][0]
        self.assertEqual(r["triples"][0]["value"], 7)
        self.assertEqual(r["parent_slots"][0]["g1"], 0)

    def test_owner_without_goals_is_reported(self):
        res = af.compute(["固有Z"], FAKE_DATA, table(), "[衣装1]キャラA", ["キャラB"], goal_map=goal_map())
        self.assertEqual(res["goal_missing"], ["キャラZ"])
        self.assertIn("育成目標のデータに無いキャラ", af.render_markdown(res))

    def test_evo_has_parent_slot_only(self):
        r = af.compute(["固有B（継承進化）"], FAKE_DATA, table(), "[衣装1]キャラA", ["キャラC"])["rows"][0]
        # 2人 A∩B=10 ＋ 親どうし B∩C={7}=7 → 17〜37
        self.assertEqual((r["parent_slots"][0]["low"], r["parent_slots"][0]["high"]), (17, 37))
        self.assertIn("継承固有の方", r["grand"])

    def test_owner_same_as_parent_cannot_be_next_to_it(self):
        r = af.compute(["固有B"], FAKE_DATA, table(), "[衣装1]キャラA", ["キャラB"])["rows"][0]
        self.assertIn("2人の親に同じキャラは置けない", r["parent_slot"])

    def test_markdown_says_level_assumption(self):
        text = af.render_markdown(af.compute(["固有C"], FAKE_DATA, table(), "[衣装1]キャラA"))
        self.assertIn("Lv には効かないと仮定", text)
        self.assertIn("負けたレースはない", text)

    def test_bad_wins_argument(self):
        with self.assertRaises(af.AffinityError):
            af.parse_assignments(["有馬記念"], "--extra-wins")


PLAN_INVENTORY = "\n".join([
    "個体ID,キャラ,位置,位置のキャラ,種類,因子,星,出典,リンク,フレンドID,持ち主,確認日,登録者,メモ",
    "p-1,キャラB,本人,,白,テスト末脚,1,自分,,,,2026-12-01,,",
    "p-1,キャラB,親1,キャラC,白,テスト直線,1,自分,,,,2026-12-01,,",
    "p-1,キャラB,親2,キャラD,白,テスト直線,1,自分,,,,2026-12-01,,",
    "p-2,キャラJ,本人,,白,テスト直線,2,自分,,,,2026-12-01,,",
    "p-2,キャラJ,親1,キャラI,白,テスト末脚,1,自分,,,,2026-12-01,,",
    "p-2,キャラJ,親2,キャラA,白,テスト末脚,1,自分,,,,2026-12-01,,",
    "r-1,キャラH,本人,,白,テスト末脚,2,自分,,,,2026-12-01,,",
    "r-2,[衣装2]キャラB,本人,,白,テスト末脚,3,自分,,,,2026-12-01,,",
]) + "\n"


class FactorPlanCalcTest(unittest.TestCase):
    """factor_plan の affinity_calc（本人の値が無いときに計算した6枠の値を前提に足す）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.root = self.tmp.name
        os.makedirs(os.path.join(root, "inventory"))
        with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
            f.write(PLAN_INVENTORY)
        os.makedirs(os.path.join(root, af.DATA_DIR))
        with io.open(os.path.join(root, af.DATA_DIR, af.SOURCE_FILE), "w", encoding="utf-8", newline="") as f:
            f.write(FAKE_SOURCE)
        self.config = {"requirements": [{"skill": "テスト末脚", "score": 0.3}], "inventory": ["inventory/my.csv"],
                       "parent_a": "my.csv:p-1", "parent_b": "my.csv:p-2", "suggest_cards": False, "today": "2026-12-19",
                       "ability": False, "trainee": "キャラA", "affinity_calc": True, "_affinity_goals": goal_map()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_calc_scenario_comes_first_without_user_values(self):
        result = factor_plan.run(self.config, self.root, cards=[])
        kinds = [s["scenario"]["kind"] for s in result["scenarios"]]
        self.assertEqual(kinds, [factor_plan.KIND_CALC, factor_plan.KIND_ZERO])
        calc = result["scenarios"][0]
        self.assertEqual(calc["scenario"]["affinity"], {"親1": 29, "祖1": 10, "祖2": 5, "親2": 11, "祖3": 4, "祖4": 0})
        # テスト末脚: 親1 白★1（相性値 29）・祖3 白★1（4）・祖4 白★1（0）
        p = [0.03 * 129 / 100, 0.03 * 104 / 100, 0.03]
        miss = 1.0
        for x in p:
            miss *= (1 - x) ** 2
        self.assertAlmostEqual(calc["table"][factor_plan.skill_key("テスト末脚")]["p_miss"], miss)

    def test_user_values_come_first(self):
        config = dict(self.config, scenarios=[{"name": "本人", "affinity": {"親1": 50}}])
        result = factor_plan.run(config, self.root, cards=[])
        self.assertEqual([s["scenario"]["kind"] for s in result["scenarios"]], [factor_plan.KIND_USER, factor_plan.KIND_CALC])

    def test_rental_is_recomputed_per_candidate(self):
        config = dict(self.config)
        del config["parent_b"]
        result = factor_plan.run(config, self.root, cards=[])
        calc = result["scenarios"][0]
        r1 = [r for r in calc["rentals"] if r["candidate"]["key"] == "my.csv:r-1"][0]
        # キャラH を親2 に: 育成・親2 A∩H={7}=7、親1・親2 B∩H={7}=7、親1 = 10 + 7 + 7 + 2 ＋ G1（祖1・祖2 と共通 → 6。
        # キャラH は育成目標のデータに無いので親1 との共通は 0）＝ 32。親2 = 7 + 7（祖3・祖4 のキャラは CSV に無いので 0）
        self.assertEqual(r1["affinity_used"]["親1"], 32)
        self.assertEqual(r1["affinity_used"]["親2"], 14)
        self.assertTrue(r1["affinity_calc"])
        # 1人目の親（キャラB）と同じキャラの個体は、2人目の親の候補にしない
        self.assertNotIn("my.csv:r-2", [r["candidate"]["key"] for r in calc["rentals"]])
        self.assertIn("1人目の親と同じキャラ", result["same_chara_note"])
        # 0 の前提では計算し直さない
        zero = result["scenarios"][1]
        r0 = [r for r in zero["rentals"] if r["candidate"]["key"] == "my.csv:r-1"][0]
        self.assertFalse(r0["affinity_calc"])
        self.assertEqual(r0["affinity_used"]["親1"], 0)

    def test_extra_wins_by_individual_key(self):
        # 育成目標の共通（有馬記念）に、追加の勝ち鞍の共通（日本ダービー＝東京優駿）を足す: 祖1 = 7 + 3 + 3
        extra = {"my.csv:p-1": ["日本ダービー"], "my.csv:p-1#親1": ["東京優駿"]}
        result = factor_plan.run(dict(self.config, extra_g1_wins=extra), self.root, cards=[])
        self.assertEqual(result["scenarios"][0]["scenario"]["affinity"]["祖1"], 13)
        # 古い名前の g1_wins も「追加の勝ち鞍」として同じに数える
        result = factor_plan.run(dict(self.config, g1_wins=extra), self.root, cards=[])
        self.assertEqual(result["scenarios"][0]["scenario"]["affinity"]["祖1"], 13)

    def test_same_chara_parents_stop(self):
        config = dict(self.config, parent_b="my.csv:r-2")
        with self.assertRaises(factor_plan.PlanError) as ctx:
            factor_plan.run(config, self.root, cards=[])
        self.assertIn("同じキャラ", str(ctx.exception))
        # 計算した相性値を使わないときも止める
        config["affinity_calc"] = False
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.run(config, self.root, cards=[])

    def test_markdown_says_where_values_came_from(self):
        result = factor_plan.run(self.config, self.root, cards=[])
        text = factor_plan.render_markdown(result, self.config)
        self.assertIn("値の出どころ: 計算した値", text)
        self.assertIn("値の出どころ: 仮（相性値0）", text)
        self.assertIn("6-8", text)
        self.assertIn("見本の育成目標", text)

    def test_no_table_does_not_stop(self):
        os.remove(os.path.join(self.root, af.DATA_DIR, af.SOURCE_FILE))
        result = factor_plan.run(self.config, self.root, cards=[])
        self.assertEqual([s["scenario"]["kind"] for s in result["scenarios"]], [factor_plan.KIND_ZERO])
        self.assertIn("fetch", result["affinity_calc_note"])

    def test_trainee_is_required(self):
        config = dict(self.config)
        del config["trainee"]
        with self.assertRaises(factor_plan.PlanError):
            factor_plan.run(config, self.root, cards=[])

    def test_default_is_off(self):
        config = dict(self.config)
        del config["affinity_calc"]
        result = factor_plan.run(config, self.root, cards=[])
        self.assertEqual([s["scenario"]["kind"] for s in result["scenarios"]], [factor_plan.KIND_ZERO])


def fake_fetcher(body, goals=FAKE_GOALS.encode("utf-8")):
    def fetch(url, accept=None):
        if "api.github.com" in url:
            return b"0" * 40
        if url.endswith("/" + af.GOAL_NAME):
            return goals
        return body
    return fetch


def run_main(argv, root):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = af.main(argv, root=root)
    return code, out.getvalue(), err.getvalue()


class FileTest(unittest.TestCase):
    def test_fetch_writes_and_records_commit(self):
        with tempfile.TemporaryDirectory() as root:
            with contextlib.redirect_stdout(io.StringIO()):
                info = af.cmd_fetch(root, fetcher=fake_fetcher(FAKE_SOURCE.encode("utf-8")))
            self.assertEqual(info["commit"], "0" * 40)
            self.assertIn("AGPL-3.0", info["license"])
            self.assertEqual(info["goal_race"]["charas"], 12)
            t = af.load_table(root)
            self.assertEqual(af.pair(t, "キャラA", "キャラB"), 10)
            self.assertIn("0000000", af.table_note(t))
            gm = af.load_goal_map(root, GOAL_CHARAS)
            self.assertEqual(gm["by_chara"]["キャラC"], frozenset(["有馬記念"]))
            self.assertIn("goal_race.txt", gm["note"])

    def test_fetch_bad_body_writes_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(uma_data.DataError):
                    af.cmd_fetch(root, fetcher=fake_fetcher(b"not kotlin"))
            self.assertFalse(os.path.exists(os.path.join(root, af.DATA_DIR, af.SOURCE_FILE)))
            self.assertIsNone(af.load_table(root))
            # 育成目標の方が読めなくても、どちらも書かない
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(uma_data.DataError):
                    af.cmd_fetch(root, fetcher=fake_fetcher(FAKE_SOURCE.encode("utf-8"), b"bad"))
            self.assertIsNone(af.load_table(root))
            self.assertIsNone(af.load_goal_map(root))

    def test_csv_keeps_columns_and_newlines(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "候補.csv")
            with io.open(path, "w", encoding="utf-8", newline="") as f:
                f.write("スキル,点数\r\n固有C（継承）,0.05\r\n固有B（継承進化）,0.04\r\n")
            header, body, col = af.read_candidate_csv(path)
            res = af.compute([line[col] for line in body], FAKE_DATA, table(), "[衣装1]キャラA")
            out = os.path.join(root, "候補.相性.csv")
            af.write_candidate_csv(out, header, body, col, res)
            with io.open(out, encoding="utf-8", newline="") as f:
                text = f.read()
            lines = text.split("\r\n")
            self.assertEqual(lines[0].split(","), ["スキル", "点数"] + af.ADDED_COLUMNS)
            self.assertTrue(lines[1].startswith("固有C（継承）,0.05,[衣装1]キャラC,"))
            self.assertIn("親のみ", lines[2])

    def test_show_command(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, af.DATA_DIR)
            os.makedirs(folder)
            with io.open(os.path.join(folder, af.SOURCE_FILE), "w", encoding="utf-8", newline="") as f:
                f.write(FAKE_SOURCE)
            code, out, _err = run_main(["show", "キャラA", "キャラB", "キャラC"], root)
            self.assertEqual(code, 0)
            self.assertIn("相性: 7", out)
            code, _out, err = run_main(["show", "キャラA"], root)
            self.assertEqual(code, 1)
            self.assertIn("2人か3人", err)

    def test_show_without_table_tells_next_step(self):
        with tempfile.TemporaryDirectory() as root:
            code, _out, err = run_main(["show", "キャラA", "キャラB"], root)
            self.assertEqual(code, 1)
            self.assertIn("fetch", err)

    def test_markdown_has_columns(self):
        res = af.compute(["固有C"], FAKE_DATA, table(), "[衣装1]キャラA")
        text = af.render_markdown(res)
        self.assertIn("相性（親に置いたとき・2人）", text)
        self.assertIn("相性アビリティ: あり", text)
        res = af.compute(["固有C"], FAKE_DATA, None, "[衣装1]キャラA")
        self.assertIn(af.NOT_ENTERED, af.render_markdown(res))


if __name__ == "__main__":
    unittest.main()
