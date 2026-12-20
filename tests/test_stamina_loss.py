# -*- coding: utf-8 -*-
"""scripts/stamina_loss.py と、型 C・D・A の見本・README の決まりのテスト（2026-12-20）。

遅れの散らばりは 0.05 秒きざみで、回復の組ごとにボタンで切り替える。
サポカの ID・長い条件の説明・道具の出力のメモは報告の見本に出さない。
"""

import io
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import stamina_loss  # noqa: E402

TEMPLATES = os.path.join(ROOT, "docs", "report-templates")


def read(*parts):
    with io.open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def sample_case(name, hist, mean=0.1, p90=0.3, stamina=1200, debuff=0):
    return {"set": name, "loss": hist, "stamina": stamina, "debuff_percent": debuff,
            "time_loss": {"mean_seconds": mean}, "loss_quantiles_seconds": {"p90": p90}}


class RebinTest(unittest.TestCase):

    def test_sums_to_one_and_keeps_total(self):
        hist = [[0, 50], [1, 30], [2, 10], [3, 5], [4, 5]]  # 0.02 秒きざみの箱
        out = stamina_loss.rebin(hist, 0.02)
        self.assertAlmostEqual(sum(out.values()), 1.0)
        # 0.1 秒（箱 0〜4）は、0.05 秒の箱 0〜1 にちょうど収まる
        self.assertEqual(sorted(out), [0, 1])
        # 0.05 秒の箱 0 ＝ [0, 0.05) ＝ 元の箱 0・1 と、箱 2（[0.04,0.06)）の半分
        self.assertAlmostEqual(out[0], (50 + 30 + 10 * 0.5) / 100)
        self.assertAlmostEqual(out[1], (10 * 0.5 + 5 + 5) / 100)

    def test_step_is_005(self):
        self.assertEqual(float(stamina_loss.STEP), 0.05)

    def test_empty(self):
        self.assertEqual(stamina_loss.rebin([], 0.02), {})


class PanelsTest(unittest.TestCase):

    def setUp(self):
        self.cases = [sample_case("回復なし", [[0, 600], [5, 300], [30, 100]]),
                      sample_case("金の回復 1つ", [[0, 900], [3, 80], [10, 20]]),
                      sample_case("金の回復 2つ", [[0, 990], [2, 10]])]
        self.html = stamina_loss.render_panels(self.cases, 0.02, current="金の回復 1つ")

    def test_one_button_and_panel_per_set(self):
        self.assertEqual(len(re.findall(r"<button type=\"button\" data-i=", self.html)), 3)
        self.assertEqual(len(re.findall(r"data-panel=", self.html)), 3)
        # 今の想定の組だけが最初に開く
        self.assertEqual(len(re.findall(r" hidden>", self.html)), 2)
        self.assertRegex(self.html, r'data-i="1" aria-pressed="true">金の回復 1つ')

    def test_axis_is_005_and_same_for_all_sets(self):
        self.assertIn("0.05 秒きざみ", self.html)
        panels = self.html.split("<svg")[1:]
        self.assertEqual(len(panels), 3)
        counts = []
        for p in panels:
            # 横軸の目盛り線（0.05 秒ごとに 1 本。0.25 秒ごとの長い目盛りに数字）
            counts.append(len(re.findall(r'stroke="#9aa1a9"/>(?:<text|<line)', p)))
        self.assertEqual(len(set(counts)), 1)
        # 棒の幅は 0.05 秒ぶん（同じ軸なので、どの組でも同じ）
        widths = [set(re.findall(r'<rect x="[\d.]+" y="[\d.]+" width="([\d.]+)"', p)) for p in panels]
        self.assertTrue(all(len(w) == 1 for w in widths))
        self.assertEqual(widths[0], widths[1])
        # 回復なしの 0.6 秒（元の箱 30）まで入る → 軸は 0.75 秒まで
        self.assertIn(">0.75</text>", panels[0])

    def test_bar_tooltips_use_005_bins(self):
        self.assertIn("<title>0〜0.05 秒", self.html)
        self.assertIn("<title>0.05〜0.1 秒", self.html)

    def test_caption_and_no_external_resources(self):
        self.assertIn("平均 0.1 秒", self.html)
        self.assertIn("9 割の回は 0.3 秒以内", self.html)
        self.assertNotRegex(self.html, r"(src|href)\s*=|http|url\(")

    def test_load_and_pick(self):
        data = {"histogram_width": 0.02, "cases": self.cases + [sample_case("別", [[0, 1]], stamina=1400)]}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.stamina.html")
            with io.open(path, "w", encoding="utf-8") as f:
                f.write("<script>\nconst DATA = %s;\nconst W = DATA.histogram_width;\n</script>" % json.dumps(data, ensure_ascii=False))
            loaded = stamina_loss.load_cases(path)
            with self.assertRaises(stamina_loss.LossError):
                stamina_loss.pick_cases(loaded)  # スタミナが2通りあるので選ばせる
            self.assertEqual(len(stamina_loss.pick_cases(loaded, stamina=1200)), 3)
            out = os.path.join(d, "frag.html")
            self.assertEqual(stamina_loss.main([path, "--stamina", "1200", "--out", out]), 0)
            with io.open(out, encoding="utf-8") as f:
                self.assertIn("data-lossgrp", f.read())

    def test_not_a_stamina_html(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.html")
            with io.open(path, "w", encoding="utf-8") as f:
                f.write("<html></html>")
            with self.assertRaises(stamina_loss.LossError):
                stamina_loss.load_cases(path)


class TemplateTest(unittest.TestCase):

    def test_c_template_has_switchable_005_chart(self):
        c = read("docs", "report-templates", "C_stamina-check.html")
        self.assertIn("data-lossgrp", c)
        self.assertEqual(len(re.findall(r'data-i="\d"', c)), 3)
        self.assertIn("0.05 秒きざみ", c)
        self.assertNotIn("今の想定で、遅れはどう散らばるか", c)
        self.assertNotRegex(c, r"(src|href)\s*=|<link|url\(")

    def test_c_chart_script_switches_panels(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node が無いので、JavaScript の確かめを飛ばします")
        c = read("docs", "report-templates", "C_stamina-check.html")
        script = re.search(r"<script>(\(function\(\)\{var gs=.*?)</script>", c, re.S).group(1)
        driver = """
const mk = (attrs) => { const a = Object.assign({}, attrs); return {hidden: false, attrs: a, getAttribute(k) { return this.attrs[k]; }, setAttribute(k, v) { this.attrs[k] = v; }, listeners: {}, addEventListener(t, f) { this.listeners[t] = f; }}; };
const bs = [0, 1, 2].map(i => mk({'data-i': String(i), 'aria-pressed': i === 0 ? 'true' : 'false'}));
const ps = [0, 1, 2].map(i => { const p = mk({'data-panel': String(i)}); p.hidden = i !== 0; return p; });
const g = {querySelectorAll(sel) { return sel === '[data-i]' ? bs : ps; }};
global.document = {querySelectorAll() { return [g]; }};
%s
bs[2].listeners.click();
console.log(JSON.stringify({pressed: bs.map(b => b.attrs['aria-pressed']), hidden: ps.map(p => p.hidden)}));
""" % script
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.js")
            with io.open(path, "w", encoding="utf-8") as f:
                f.write(driver)
            res = subprocess.run([node, path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, encoding="utf-8")
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out["pressed"], ["false", "false", "true"])
        self.assertEqual(out["hidden"], [True, True, False])

    def test_engine_chart_is_005_and_switchable(self):
        e = read("engine", "umasim", "mcp", "src", "main", "resources", "stamina-chart.html")
        self.assertIn("LOSS_STEP = 0.05", e)
        self.assertIn("rebinFixed", e)
        self.assertIn('id="lossSets"', e)

    def test_d_template_top30_table_without_id_columns(self):
        d = read("docs", "report-templates", "D_factor-plan.html")
        self.assertIn("因子周回で使えそうなサポカ（上位30枚）", d)
        self.assertNotIn("因子周回のデッキの案", d)
        sec = d[d.index("因子周回で使えそうなサポカ（上位30枚）"):]
        head = re.search(r"<thead>(.*?)</thead>", sec, re.S).group(1)
        self.assertEqual(re.findall(r">([^<]+)</th>", head), ["サポカ", "タイプ", "値", "取れる狙いのヒント"])
        self.assertNotRegex(d, r"サポカID|カードID|card_id|\b3\d{4}\b")

    def test_a_template_has_no_method_memo_column(self):
        a = read("docs", "report-templates", "A_skill-strength.html")
        self.assertNotIn("測り方のメモ", a)
        self.assertNotIn("measure_skill_strength", a)

    def test_readme_rules(self):
        r = read("docs", "report-templates", "README.md")
        self.assertIn("## 報告に出さないもの", r)
        self.assertIn("### 段階0の報告", r)
        for word in ("サポカの ID", "選択式の金・シナリオのイベントの表", "継承固有の行のメモ", "0.05 秒きざみ", "上位30枚"):
            self.assertIn(word, r)


if __name__ == "__main__":
    unittest.main()
