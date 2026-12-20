# -*- coding: utf-8 -*-
"""scripts/rank_band.py のテスト（地点ごとの順位を距離でつなぐ。2026-12-19）。"""

import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import rank_band  # noqa: E402


class RankBandTest(unittest.TestCase):

    def test_anchor_positions_follow_umasim_phases(self):
        r = rank_band.run(2400, "champ", "4-7", "4-7", "3-5")
        self.assertEqual([a["m"] for a in r["anchors"]], [0.0, 400.0, 1600.0, 2400.0])
        # ゴールは既定（チャンミは1番手）
        self.assertEqual(r["anchors"][3]["rank"], [1, 1])
        self.assertTrue(r["goal_is_default"])
        self.assertEqual(rank_band.run(2400, "loh", "4-7", "4-7", "3-5")["anchors"][3]["rank"], [1, 3])

    def test_linear_between_anchors(self):
        points = rank_band.anchors(2400, [(4, 7), (4, 7), (3, 5), (1, 1)])
        # 終盤の入り（1600m・3〜5）とゴール（2400m・1）の真ん中は 2〜3
        front, back = rank_band.band_at(points, 2000)
        self.assertAlmostEqual(front, 2.0)
        self.assertAlmostEqual(back, 3.0)

    def test_overlap_judgement(self):
        r = rank_band.run(2400, "champ", "4-7", "4-7", "3-5", conds=[
            "最後の直線で2番手以下@2000-2400m:2-9",   # 2000m で 2〜3 → 満たせる
            "ゴール前で4番手以下@2300-2400m:4-9",      # 2300m で 1.25〜1.5 → 1〜2 → 満たしにくい
            "終盤で5番手@終盤:5",                       # 1600m で 3〜5 → 満たせる
        ])
        self.assertEqual([c["ok"] for c in r["conditions"]], [True, False, True])
        self.assertEqual(r["conditions"][1]["band"], (1, 2))
        self.assertEqual(r["conditions"][2]["from_m"], 1600.0)

    def test_percent_scene_and_goal_override(self):
        r = rank_band.run(2000, "loh", "6-9", "6-9", "5-8", goal="4-6", conds=["割合@50-100%:7-12"])
        self.assertEqual(r["conditions"][0]["from_m"], 1000.0)
        self.assertTrue(r["conditions"][0]["ok"])
        self.assertFalse(r["goal_is_default"])

    def test_unknown_scene_is_not_guessed(self):
        with self.assertRaises(rank_band.BandError) as ctx:
            rank_band.run(2400, "champ", "4-7", "4-7", "3-5", conds=["何か@最終直線:2-9"])
        self.assertIn("本人に聞いて", str(ctx.exception))
        with self.assertRaises(rank_band.BandError):
            rank_band.run(2400, "champ", "4-10", "4-7", "3-5")

    def test_cli_markdown(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rank_band.main(["--distance", "2400", "--race", "champ", "--start", "4-7", "--mid", "4-7",
                                   "--late", "3-5", "--cond", "テスト@終盤:2-9"])
        self.assertEqual(code, 0)
        self.assertIn("| ゴール | 2400 | 1番手（既定。勝つ前提） |", buf.getvalue())
        self.assertIn("満たせる", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
