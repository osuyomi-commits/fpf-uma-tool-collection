# -*- coding: utf-8 -*-
"""scripts/exam_efficiency.py のテスト（技能試験の 1 SP あたりの点数の方式。2026-12-19 ユーザー）。

スキル・点数・SP は、このテストのために手で作った見本（名前も数も架空。ゲームの値ではない）。ネットには出ない。
実行: リポジトリの直下で  python -m unittest discover -s tests -t .
"""

import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import exam_efficiency  # noqa: E402
import factor_plan  # noqa: E402

# 架空のスキル（umasim の変換済みデータと同じ形のうち、使う項目だけ）
SKILLS = [
    {"id": "1", "name": "テスト基準", "rarity": "normal", "group": 1, "sp": 100},
    {"id": "2", "name": "テスト安い", "rarity": "normal", "group": 2, "sp": 50},
    {"id": "3", "name": "テスト高い", "rarity": "normal", "group": 3, "sp": 200},
    {"id": "4", "name": "テスト中", "rarity": "normal", "group": 4, "sp": 100},
    {"id": "51", "name": "テスト金", "rarity": "rare", "group": 5, "sp": 300},
    {"id": "52", "name": "テスト金の下位", "rarity": "normal", "group": 5, "sp": 150},
]

# 架空の全スキルの点（見る用さんのシートから読んだ形の CSV）
POINTS_CSV = ("スキル,点数,点数の出どころ,育成で取れる\n"
              "テスト基準,400,見本,\n"
              "テスト安い,300,見本,\n"
              "テスト高い,500,見本,\n"
              "テスト中,420,見本,○\n"
              "テスト未計測,,見本,\n"
              "シナリオ因子,100,見本,\n")


def cfg(**over):
    """基準を架空のスキルにした設定（既定ファイルの上に重ねる）。"""
    base = {"baseline": {"skill": "テスト基準", "hint_level": 0}, "knowledge": "none", "factor_hint_level": 0}
    base.update(over)
    return exam_efficiency.load_config(overrides=base)


class ConsumedSpTest(unittest.TestCase):
    """消費 SP は uma_checker_csv の割引の表（素の SP × 百分率 // 100）。"""

    def test_tables(self):
        # なし・Lv0 は素の SP のまま。表の値どおりに切り捨てる
        self.assertEqual(exam_efficiency.consumed_sp(100, 0, "none"), 100)
        table_none = exam_efficiency.uma_checker_csv.INHERIT_DISCOUNT["none"][1]
        table_k = exam_efficiency.uma_checker_csv.INHERIT_DISCOUNT["kiremono"][1]
        self.assertEqual(exam_efficiency.consumed_sp(95, 3, "なし"), 95 * table_none[3] // 100)
        self.assertEqual(exam_efficiency.consumed_sp(95, 1, "切れ者"), 95 * table_k[1] // 100)
        with self.assertRaises(exam_efficiency.ExamError):
            exam_efficiency.consumed_sp(100, 6, "none")
        with self.assertRaises(exam_efficiency.ExamError):
            exam_efficiency.knowledge_key("ふしぎ")


class ValueTest(unittest.TestCase):
    """値 = 技能試験の点 − 基準の効率 × 消費 SP。基準のスキル自身の値は 0。"""

    def test_evaluate(self):
        rows = exam_efficiency.parse_rows(POINTS_CSV)
        out, base = exam_efficiency.evaluate(rows, cfg(), SKILLS)
        self.assertAlmostEqual(base["efficiency"], 4.0)  # 400 ÷ 100
        by = {r["skill"]: r for r in out}
        self.assertNotIn("シナリオ因子", by)  # シナリオ因子の行は SP が無いので並べない
        self.assertAlmostEqual(by["テスト基準"]["value"], 0.0)
        self.assertAlmostEqual(by["テスト安い"]["value"], 300 - 4.0 * 50)  # 100
        self.assertAlmostEqual(by["テスト高い"]["value"], 500 - 4.0 * 200)  # −300（基準に回す方がよい）
        self.assertAlmostEqual(by["テスト安い"]["efficiency"], 6.0)
        self.assertIsNone(by["テスト未計測"]["value"])
        self.assertIn("未計測", by["テスト未計測"]["note"])
        # 値の順と点の順は違う（点の順なら「テスト高い」が先頭）
        self.assertEqual(exam_efficiency.sort_rows(out, "value")[0]["skill"], "テスト安い")
        self.assertEqual(exam_efficiency.sort_rows(out, "points")[0]["skill"], "テスト高い")

    def test_hint_level_raises_value(self):
        # ヒント Lv を上げると消費 SP が下がり、値が上がる（因子のヒントの効き方）
        rows = exam_efficiency.parse_rows(POINTS_CSV)
        lv0, _ = exam_efficiency.evaluate(rows, cfg(factor_hint_level=0), SKILLS)
        lv3, _ = exam_efficiency.evaluate(rows, cfg(factor_hint_level=3), SKILLS)
        v0 = {r["skill"]: r["value"] for r in lv0}["テスト高い"]
        v3 = {r["skill"]: r["value"] for r in lv3}["テスト高い"]
        self.assertGreater(v3, v0)

    def test_csv_sp_and_baseline_overrides(self):
        text = "スキル,点数,必要SP\nテスト基準,400,\nテスト安い,300,30\n"
        rows = exam_efficiency.parse_rows(text)
        out, base = exam_efficiency.evaluate(rows, cfg(), SKILLS)
        by = {r["skill"]: r for r in out}
        self.assertEqual(by["テスト安い"]["used_sp"], 30)  # CSV の必要SP が優先
        self.assertAlmostEqual(by["テスト安い"]["value"], 300 - 4.0 * 30)
        # 基準の効率の直接指定
        out2, base2 = exam_efficiency.evaluate(rows, cfg(baseline={"efficiency": 5.0}), SKILLS)
        self.assertEqual(base2["efficiency"], 5.0)
        # 基準のスキルの点が CSV に無ければ止める（推測しない）
        with self.assertRaises(exam_efficiency.ExamError):
            exam_efficiency.evaluate(exam_efficiency.parse_rows("スキル,点数\nテスト安い,300\n"), cfg(), SKILLS)

    def test_default_config_file(self):
        # 既定ファイルが読め、基準のスキル・切れ者／勉強家・因子のヒント Lv が入っている
        c = exam_efficiency.load_config()
        self.assertTrue(c["baseline"]["skill"])
        exam_efficiency.knowledge_key(c["knowledge"])
        exam_efficiency.check_hint(c["factor_hint_level"], "既定")


class PickTest(unittest.TestCase):
    """使える SP の中で値（または点）の和が最大の組。同じ系統からは1つ。"""

    def test_knapsack_exact(self):
        items = [{"gain": 10, "sp": 5, "family": ""}, {"gain": 7, "sp": 3, "family": ""},
                 {"gain": 7, "sp": 3, "family": ""}, {"gain": -1, "sp": 1, "family": ""}]
        # 予算 6: 貪欲（効率順）でも点順でもなく、3+3 で 14 が最大
        self.assertEqual(exam_efficiency.knapsack(items, 6), [1, 2])
        # 同じ系統なら1つだけ
        items[2]["family"] = items[1]["family"] = "G"
        self.assertEqual(exam_efficiency.knapsack(items, 6), [0])

    def test_pick_value_and_points(self):
        text = ("スキル,点数,ヒントLv,系統\n"
                "テスト基準,400,0,\n"
                "テスト安い,300,0,\n"
                "テスト高い,500,0,\n"
                "テスト金の下位,450,0,金\n"
                "テスト金,900,0,金\n")
        rows = exam_efficiency.parse_rows(text)
        out, base = exam_efficiency.evaluate(rows, cfg(), SKILLS, default_hint=0)
        res = exam_efficiency.pick(out, 300, base, "value")
        names = [r["skill"] for r in res["chosen"]]
        # 値: 安い +100・金の下位 −150・金 −300・高い −300・基準 0 → 値が正の「テスト安い」だけ
        self.assertEqual(names, ["テスト安い"])
        self.assertEqual(res["left_sp"], 250)
        self.assertAlmostEqual(res["estimate"], 300 + 4.0 * 250)
        # 点の和が最大: 予算 300 で 安い(50)+基準(100)+金の下位(150)=1150 が最大（金だけは 900、基準+高いは 900）
        res2 = exam_efficiency.pick(out, 300, base, "points")
        self.assertAlmostEqual(res2["total_points"], 1150)
        self.assertEqual(sorted(r["skill"] for r in res2["chosen"]), sorted(["テスト安い", "テスト基準", "テスト金の下位"]))
        self.assertEqual(res2["used_sp"], 300)
        # 同じ系統（金と金の下位）は1つだけ
        self.assertLessEqual(sum(1 for r in res2["chosen"] if r["family"] == "金"), 1)
        md = exam_efficiency.render_pick(res)
        self.assertIn("値（基準との差×SP）の合計が最大", md)


class FactorPlanHookTest(unittest.TestCase):
    """factor_plan.py の入力の exam_efficiency: 点数を値に置き換え、元の点を残す。"""

    def test_run_with_exam_efficiency(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "inventory"))
            with io.open(os.path.join(root, "inventory", "my.csv"), "w", encoding="utf-8") as f:
                f.write("個体ID,キャラ,位置,位置のキャラ,種類,因子,星,出典,リンク,フレンドID,持ち主,確認日,登録者,メモ\n"
                        "me-1,テストウマM,本人,,白,テスト安い,2,自分,,,,2026-12-01,,\n"
                        "me-1,テストウマM,本人,,白,テスト高い,3,自分,,,,2026-12-01,,\n")
            with io.open(os.path.join(root, "exam.csv"), "w", encoding="utf-8") as f:
                f.write(POINTS_CSV)
            config = {"requirements": "exam.csv", "inventory": ["inventory/my.csv"], "suggest_cards": False,
                      "today": "2026-12-19", "ability": False,
                      "exam_efficiency": {"baseline": {"skill": "テスト基準", "hint_level": 0}, "knowledge": "none",
                                          "factor_hint_level": 0}}
            result = factor_plan.run(config, root, cards=[], skills=SKILLS)
            reqs = {r["skill"]: r for r in result["requirements"]}
            # 値が正の「テスト安い」だけが点数になる（値 100・元の点 300）。値 0 以下と育成で取れる行は外れる
            self.assertEqual(sorted(reqs), ["テスト安い"])
            self.assertAlmostEqual(reqs["テスト安い"]["score"], 100)
            self.assertEqual(reqs["テスト安い"]["exam_points"], 300)
            self.assertEqual(reqs["テスト安い"]["exam_sp"], 50)
            skipped = {s["skill"]: s["reason"] for s in result["skipped"]}
            self.assertEqual(skipped["テスト高い"], "点数が0以下")
            self.assertEqual(skipped["テスト中"], factor_plan.OWN_SOURCE_REASON)
            # 個体の点数 = Σ 値 × ★（テスト安い 100 × ★2。テスト高いは値が負なので 0）
            star = {r["candidate"]["key"]: r for r in result["star_scores"]}
            self.assertAlmostEqual(star["my.csv:me-1"]["score"], 200)
            # シナリオ因子の行はそのまま（SP の無い行）
            self.assertEqual(result["scenario_score"], 100)
            md = factor_plan.render_markdown(result, config)
            self.assertIn("値（基準との差×SP）", md)
            base = os.path.join(root, "out")
            factor_plan.write_outputs(result, base)
            with io.open(base + ".継承率.csv", encoding="utf-8") as f:
                text = f.read()
            self.assertIn("技能試験の点", text)
            with io.open(base + ".result.json", encoding="utf-8") as f:
                self.assertIn("exam_info", json.load(f))


class CliTest(unittest.TestCase):
    """コマンドの table と pick（CSV の置き場は一時フォルダ）。"""

    def _root(self, tmp):
        path = os.path.join(tmp, "points.csv")
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(POINTS_CSV)
        return path

    def setUp(self):
        # umasim のデータの代わりに架空のスキルを渡す
        self._orig = exam_efficiency.load_skills
        exam_efficiency.load_skills = lambda root: SKILLS

    def tearDown(self):
        exam_efficiency.load_skills = self._orig

    def test_table_and_pick(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._root(tmp)
            out_csv = os.path.join(tmp, "records", "table.csv")
            args = ["table", path, "--base-skill", "テスト基準", "--base-hint", "0", "--knowledge", "none", "--hint", "0",
                    "--out", out_csv]
            buf = io.StringIO()
            old = sys.stdout
            sys.stdout = buf
            try:
                code = exam_efficiency.main(args, root=tmp)
                code2 = exam_efficiency.main(["pick", path, "--sp", "150", "--base-skill", "テスト基準", "--base-hint", "0",
                                              "--knowledge", "none"], root=tmp)
            finally:
                sys.stdout = old
            self.assertEqual((code, code2), (0, 0))
            text = buf.getvalue()
            self.assertIn("値（基準との差×SP）の高い順", text)
            self.assertIn("使える SP 150", text)
            with io.open(out_csv, encoding="utf-8") as f:
                first = f.read().splitlines()[1]
            self.assertTrue(first.startswith("テスト安い,"))


if __name__ == "__main__":
    unittest.main()
