# -*- coding: utf-8 -*-
"""scripts/factor_aptitude.py のテスト。

因子・初期適性・レースは、このテストのために手で作った見本（名前は架空）。確かめる値は、作者が前に確かめた例の値
（例1・例2）と、手で計算した値。ネットには出ない。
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

import factor_aptitude as fa  # noqa: E402
import factor_plan  # noqa: E402


def entry(slot, stars, ftype="赤"):
    return {"slot": slot, "type": ftype, "stars": stars, "name": "長距離"}


def slots_with(**placed):
    slots = {s: [] for s in factor_plan.SLOTS}
    for slot, items in placed.items():
        slots[slot] = [factor_plan.make_factor(n, t, s) for n, t, s in items]
    return slots


class StarTest(unittest.TestCase):
    def test_star_up(self):
        # ★1/4/7/10 で 1/2/3/4 段。10 で打ち止め
        expect = {0: 0, 1: 1, 3: 1, 4: 2, 6: 2, 7: 3, 9: 3, 10: 4, 12: 4, 18: 4}
        for total, up in expect.items():
            self.assertEqual(fa.star_up(total), up, total)

    def test_after_stars_caps_at_a(self):
        self.assertEqual(fa.GRADES[fa.grade_after_stars(fa.grade_index("C"), 10)], "A")
        self.assertEqual(fa.GRADES[fa.grade_after_stars(fa.grade_index("G"), 4)], "E")
        self.assertEqual(fa.GRADES[fa.grade_after_stars(fa.grade_index("A"), 6)], "A")
        self.assertEqual(fa.GRADES[fa.grade_after_stars(fa.grade_index("S"), 6)], "S")

    def test_category_names(self):
        self.assertEqual(fa.category_of("長距離因子"), "長距離")
        self.assertEqual(fa.category_of("追い込み"), "追込")
        self.assertIsNone(fa.category_of("スピード"))


class CategoryOutcomeTest(unittest.TestCase):
    def test_k_hits_raise_k_steps(self):
        # 例1: 長距離D・赤★3 が親1と祖1・相性 親1 150／祖1 60（相性アビリティなし）→ B 64.8% / A 29.8% / S 5.4%
        r = fa.category_outcome("長距離", "D", [entry("親1", 3), entry("祖1", 3)], {"親1": 150, "祖1": 60}, set())
        self.assertEqual(r["after_stars"], "B")
        self.assertAlmostEqual(r["final"]["B"], 0.805 ** 2)
        self.assertAlmostEqual(round(r["final"]["A"], 3), 0.298)
        self.assertAlmostEqual(round(r["final"]["S"], 3), 0.054)
        self.assertAlmostEqual(sum(r["final"].values()), 1.0)

    def test_hit_below_a_raises(self):
        # 例2: 長距離C・祖の赤が計★3（★2＋★1・相性0）→ B 止まりで、赤に選べる（A 以上）確率 7.8%
        r = fa.category_outcome("長距離", "C", [entry("祖1", 2), entry("祖2", 1)], {}, set())
        self.assertEqual(r["after_stars"], "B")
        self.assertAlmostEqual(r["p_a_or_more"], 1 - (0.97 * 0.99) ** 2)
        self.assertAlmostEqual(round(r["p_a_or_more"], 3), 0.078)

    def test_gene_not_in_star_total_but_triggers(self):
        # 遺伝子★3 は★合計に入らない（確定の上昇なし）が、発動すれば1段上がる
        r = fa.category_outcome("芝", "B", [entry("親1", 3, "遺伝子")], {}, set())
        self.assertEqual(r["red_star_total"], 0)
        self.assertEqual(r["after_stars"], "B")
        self.assertAlmostEqual(r["p_a_or_more"], 1 - 0.95 ** 2)
        self.assertAlmostEqual(r["p_s"], 0.05 ** 2)

    def test_stages_and_ability(self):
        # 相性アビリティ（+10）と相性値は factor_plan と同じ式
        r = fa.category_outcome("芝", "A", [entry("親2", 2)], {"親2": 40}, {"親2"})
        p = 0.03 * 1.5
        self.assertAlmostEqual(r["rates"][0]["p"], p)
        self.assertAlmostEqual(r["stages"][0]["A"], 1.0)
        self.assertAlmostEqual(r["stages"][1]["S"], p)
        self.assertAlmostEqual(r["stages"][2]["S"], 1 - (1 - p) ** 2)

    def test_initial_s_stays(self):
        r = fa.category_outcome("芝", "S", [entry("親1", 3)], {}, set())
        self.assertEqual(r["p_s"], 1.0)

    def test_gene_attach(self):
        # ★合計 6〜11 で 40%、12 以上で 100%。★は育成終了時のランク別
        self.assertEqual(fa.gene_attach_rate(5), 0.0)
        self.assertEqual(fa.gene_attach_rate(6), 0.4)
        self.assertEqual(fa.gene_attach_rate(11), 0.4)
        self.assertEqual(fa.gene_attach_rate(12), 1.0)
        r = fa.category_outcome("長距離", "A", [entry(s, 3) for s in ("親1", "祖1", "祖2", "親2")], {}, set())
        self.assertEqual(r["gene"]["p"], 1.0)
        # 最終は A か S なので ★は 20/70/10
        self.assertAlmostEqual(r["gene"]["stars"][1], 0.7)


class EvaluateTest(unittest.TestCase):
    def test_from_slots_and_notes(self):
        slots = slots_with(親1=[("長距離", "赤", 3), ("テスト末脚", "白", 3)], 祖1=[("長距離因子", "赤", 3)],
                           祖3=[("ダート", "赤", 2), ("スピード", "青", 3)], 祖4=[("なにか", "赤", 1)])
        out = fa.evaluate({"長距離": "B", "芝": "A"}, slots, {}, set())
        self.assertEqual(out["categories"]["長距離"]["red_star_total"], 6)
        self.assertEqual(out["order"], ["長距離", "芝"])
        text = "\n".join(out["notes"])
        self.assertIn("ダート", text)             # 初期適性に無いカテゴリ
        self.assertIn("なにか", text)             # カテゴリが読めない
        picks = fa.red_pick(out)
        self.assertAlmostEqual(picks["芝"]["p"], 1.0)

    def test_needs_initial(self):
        with self.assertRaises(fa.AptitudeError):
            fa.evaluate({}, slots_with(), {}, set())
        with self.assertRaises(fa.AptitudeError):
            fa.evaluate({"長距離": "X"}, slots_with(), {}, set())


class RaceTest(unittest.TestCase):
    def test_turn(self):
        self.assertEqual(fa.race_turn({"year": "ジュニア", "month": 1, "half": "前半"}), 1)
        self.assertEqual(fa.race_turn({"year": "ジュニア", "month": 7, "half": "後半"}), 14)
        self.assertEqual(fa.race_turn({"year": "シニア", "month": 12, "half": "後半"}), 72)
        self.assertEqual(fa.turn_label(31), "クラシック 4月前半")
        self.assertEqual([fa.stage_of(t) for t in (30, 31, 54, 55)], [0, 1, 1, 2])
        with self.assertRaises(fa.AptitudeError):
            fa.race_turn({"year": "シニア", "month": 13, "half": "前半"})

    def test_distance_category(self):
        self.assertEqual([fa.distance_category(d) for d in (1400, 1600, 1800, 2000, 2400, 2500)],
                         ["短距離", "マイル", "マイル", "中距離", "中距離", "長距離"])

    def test_win_by_stage_and_factor(self):
        with tempfile.TemporaryDirectory() as root:
            rules = fa.load_rules(root)
            self.assertEqual(rules["win_threshold"]["ダート"], "E")
            # ダート F・赤なし・遺伝子★3（5%）: 開始時は F（E 未満）、1回目の継承の後に E 以上になりうる
            slots = slots_with(親1=[("ダート", "遺伝子", 3)], 祖1=[("テスト記念", "レース", 2)])
            out = fa.evaluate({"ダート": "F", "マイル": "A"}, slots, {}, set())
            races = [{"name": "テスト記念", "ground": "ダート", "distance": 1600, "year": "ジュニア", "month": 12, "half": "前半"},
                     {"name": "テストC", "ground": "ダート", "distance": 1600, "year": "クラシック", "month": 6, "half": "後半"},
                     {"name": "テストD", "ground": "ダート", "distance": 1600, "year": "シニア", "month": 12, "half": "後半"},
                     {"name": "テストE", "ground": "ダート", "distance": 1600, "turn": 72}]
            rows = fa.race_rows(out, races, rules, slots, blocked_turns=[23])
            self.assertEqual([r["p_win"] for r in rows[:1]], [0.0])
            self.assertAlmostEqual(rows[1]["p_win"], 0.05)
            self.assertAlmostEqual(rows[2]["p_win"], 1 - 0.95 ** 2)
            # 祖1 が同じレース因子を持つ → 20% × 1.1
            self.assertEqual(rows[0]["holders"], 1)
            self.assertAlmostEqual(rows[0]["factor_rate"], 0.22)
            self.assertIn("出られないターン", "・".join(rows[0]["notes"]))
            self.assertIn("同じターン", "・".join(rows[3]["notes"]))

    def test_missing_category(self):
        with tempfile.TemporaryDirectory() as root:
            out = fa.evaluate({"芝": "A"}, slots_with(), {}, set())
            rows = fa.race_rows(out, [{"name": "x", "ground": "芝", "distance": 3000, "turn": 60}], fa.load_rules(root), slots_with())
            self.assertIsNone(rows[0]["p_win"])
            self.assertIn("長距離", rows[0]["notes"][0])


class RulesTest(unittest.TestCase):
    def test_default_is_planner_default(self):
        with tempfile.TemporaryDirectory() as root:
            rules = fa.load_rules(root)
            self.assertEqual(rules["win_threshold"], {"芝": "C", "ダート": "E", "短距離": "D", "マイル": "C", "中距離": "D", "長距離": "E"})
            self.assertIn("既定", rules["source"])

    def test_user_file_overrides(self):
        with tempfile.TemporaryDirectory() as root:
            dest = fa.init_rules(root)
            self.assertTrue(os.path.exists(dest))
            with self.assertRaises(fa.AptitudeError):
                fa.init_rules(root)                      # もうあるときは止める
            with io.open(dest, encoding="utf-8") as f:
                data = json.load(f)
            data["win_threshold"]["長距離"] = "C"
            with io.open(dest, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            rules = fa.load_rules(root)
            self.assertEqual(rules["win_threshold"]["長距離"], "C")
            self.assertIn("本人の設定", rules["source"])

    def test_bad_grade_stops(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "r.json")
            with io.open(path, "w", encoding="utf-8") as f:
                json.dump({"win_threshold": {"芝": "Z"}}, f)
            with self.assertRaises(fa.AptitudeError):
                fa.load_rules(root, path)


class ValueAndCliTest(unittest.TestCase):
    def test_use_points_and_cli(self):
        with tempfile.TemporaryDirectory() as root:
            use = {"aptitude": [{"name": "距離（長距離）", "current": "A", "to": "S", "measured": 0.5, "use": 0.47},
                                {"name": "バ場（芝）", "current": "A", "to": "S", "measured": 0.2},
                                {"name": "脚質（差し）", "current": "B", "to": "A", "use": 0.1}]}
            with io.open(os.path.join(root, "use.json"), "w", encoding="utf-8") as f:
                json.dump(use, f, ensure_ascii=False)
            vals = fa.values_from_use_points(os.path.join(root, "use.json"))
            self.assertEqual(vals["長距離"]["seconds"], 0.47)
            self.assertEqual(vals["芝"]["seconds"], 0.2)
            self.assertNotIn("差し", vals)                # S へ上げた値だけ
            config = {"initial": {"長距離": "A", "芝": "A"}, "ability": False, "use_points": "use.json",
                      "slots": {"親1": [{"name": "長距離", "type": "赤", "stars": 3}]},
                      "races": [{"name": "テスト賞", "ground": "芝", "distance": 3000, "year": "シニア", "month": 4, "half": "後半"}]}
            path = os.path.join(root, "in.json")
            with io.open(path, "w", encoding="utf-8") as f:
                json.dump(config, f, ensure_ascii=False)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fa.main(["run", path], root=root), 0)
            with io.open(os.path.join(root, "in.適性.result.json"), encoding="utf-8") as f:
                res = json.load(f)
            p = 1 - 0.95 ** 2
            self.assertAlmostEqual(res["outcome"]["categories"]["長距離"]["p_s"], p)
            self.assertAlmostEqual(res["values"][0]["expected"], 0.47 * p)
            self.assertEqual(res["races"][0]["p_win"], 1.0)
            with io.open(os.path.join(root, "in.適性.md"), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("aptitude-and-farm.md", text)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(fa.main(["show-rules"], root=root), 0)
            self.assertIn("長距離 | E", buf.getvalue())

    def test_distance_s_assumed_uses_s_to_a_delay(self):
        """距離は S が既定の想定。S→A で遅れる秒を、S を取れなかったときの損として渡せる。"""
        with tempfile.TemporaryDirectory() as root:
            use = {"aptitude": [{"name": "距離（長距離）", "current": "S", "to": "A", "measured": 0.47},
                                {"name": "バ場（芝）", "current": "A", "to": "S", "measured": 0.2},
                                {"name": "脚質（逃げ）", "current": "S", "to": "B", "measured": 0.9}]}
            with io.open(os.path.join(root, "use.json"), "w", encoding="utf-8") as f:
                json.dump(use, f, ensure_ascii=False)
            vals = fa.values_from_use_points(os.path.join(root, "use.json"))
            self.assertEqual(vals["長距離"]["seconds"], 0.47)
            self.assertEqual(vals["長距離"]["direction"], "down")
            self.assertEqual(vals["芝"]["direction"], "up")
            self.assertNotIn("逃げ", vals)                # S↔A の差でないものは使わない
            outcome = fa.evaluate({"長距離": "A", "芝": "A"}, {"親1": [{"name": "長距離", "type": "赤", "stars": 3}]},
                                  {}, [])
            rows = fa.s_values(outcome, vals)
            r = [x for x in rows if x["category"] == "長距離"][0]
            p_s = outcome["categories"]["長距離"]["p_s"]
            self.assertAlmostEqual(r["expected"], 0.47 * p_s)
            self.assertAlmostEqual(r["miss_loss"], 0.47 * outcome["categories"]["長距離"]["final"]["A"])
            res = {"outcome": outcome, "values": rows, "races": [], "rules": {}, "red_pick": None}
            text = fa.render_markdown(res)
            self.assertIn("S → A（遅れる）", text)
            self.assertIn("A で終わったときの遅れの見込み", text)


if __name__ == "__main__":
    unittest.main()
