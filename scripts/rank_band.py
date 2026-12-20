#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""地点ごとの想定の順位を距離でつなぎ、スキルの順位の条件を満たせるかの印を出す（skill-strength スキルが使う）。

決め（2026-12-19 ユーザー「前提を一番最初の序盤、中盤入り、終盤、ゴール地点として、そこでそれぞれ〇位~〇位などと定義することで、
各地点の間の順位はグラデーションのように指定することで、だんだんと順位が前に行くイメージかも知れないですね」）:
    - 本人に聞くのは4つの地点の順位の幅（スタート直後の序盤・中盤の入り・終盤の入り・ゴール）。
    - ゴールの既定は、チャンミなら1番手、LoH なら1〜3番手（対人の評価は勝つレースが前提。本人が言えば変える）。
    - 地点の距離は umasim の区間の境目（RaceState.kt の phase1Start＝距離/6、phase2Start＝距離×2/3）。スタート＝0 m、ゴール＝距離。
    - 地点と地点の間は、幅の上の端（前の順位）と下の端（後ろの順位）を、それぞれ距離に比例して直線でつなぐ。
    - スキルの条件の距離の範囲で、つないだ幅と条件の順位が一部でも重なれば「満たせる」（既定）。重ならなければ「満たしにくい」。
      幅は小数になるので、前の端は切り捨て・後ろの端は切り上げて整数の順位にしてから比べる（重なりを広めに取る）。

使い方（リポジトリの直下で実行する）:
    python scripts/rank_band.py --distance 2500 --race champ --start 4-7 --mid 4-7 --late 3-5 \\
        --cond "トップギア@終盤:2-9" --cond "精神一到@2083-2400m:3-9"
    --goal を省くと、チャンミは 1-1、LoH は 1-3。--json で JSON を出す。

--cond の形は「名前@場面:順位の幅」。順位の幅は「2-9」（2番手から9番手）か「3」（ちょうど3番手）。場面は次のどれか:
    - 序盤・中盤・終盤（umasim の区間。序盤＝0〜距離/6、中盤＝距離/6〜距離×2/3、終盤＝距離×2/3〜ゴール）
    - 「1800-2400m」（スタートからの m）。最終直線・コーナー・向正面などは、skill_activation_positions の position_range か、
      コースのデータで m を出して渡す。出せなければ本人に聞く（この道具は場面の名前から m を決めない）。
    - 「50-100%」（距離の割合。umasim の「距離割合>=50」なら 50-100%）
順位率の条件は、uma-data の条件の行にあるチャンミ／LoH の順位（例「順位率65～70（チャンミ6/LoH8）」）を順位の幅にして渡す。

決まり:
    - ゲームの数値・式は書かない。区間の境目は umasim のコードの値。
    - Python 3.9 以上、標準ライブラリだけ。
"""

import argparse
import json
import math
import sys

# 頭数（docs/premises/race-premise.md の 6-4: チャンミは 9 人、LoH は 12 人）
FIELD_SIZE = {"champ": 9, "loh": 12}
# ゴールの既定（docs/premises/race-premise.md の 6-4: チャンミは1番手、LoH は1〜3番手）
GOAL_DEFAULT = {"champ": (1, 1), "loh": (1, 3)}
RACE_JA = {"champ": "チャンミ", "loh": "LoH"}
ANCHOR_JA = ["スタート直後の序盤", "中盤の入り", "終盤の入り", "ゴール"]


class BandError(Exception):
    """入力が読めないとき（メッセージは日本語）。"""


def parse_rank(text, field):
    """「2-9」「3」を (前, 後ろ) の整数にする。"""
    t = text.strip().replace("〜", "-").replace("～", "-").replace("位", "").replace("番手", "")
    parts = [p for p in t.split("-") if p.strip()]
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        raise BandError("順位の幅「%s」が読めません。「2-9」か「3」の形で書いてください。" % text)
    if len(nums) == 1:
        nums = nums * 2
    if len(nums) != 2 or nums[0] > nums[1] or nums[0] < 1 or nums[1] > field:
        raise BandError("順位の幅「%s」は 1〜%d の「前-後ろ」で書いてください。" % (text, field))
    return nums[0], nums[1]


def anchors(distance, ranks):
    """4つの地点の (距離 m, 前, 後ろ)。距離は umasim の区間の境目。"""
    xs = [0.0, distance / 6.0, distance * 2.0 / 3.0, float(distance)]
    return [(x, r[0], r[1]) for x, r in zip(xs, ranks)]


def band_at(points, x):
    """距離 x での想定の幅（前, 後ろ。小数）。地点の間は直線でつなぐ。"""
    if x <= points[0][0]:
        return points[0][1], points[0][2]
    for (x0, f0, b0), (x1, f1, b1) in zip(points, points[1:]):
        if x <= x1:
            t = 0.0 if x1 == x0 else (x - x0) / (x1 - x0)
            return f0 + (f1 - f0) * t, b0 + (b1 - b0) * t
    return points[-1][1], points[-1][2]


def band_over(points, lo, hi):
    """距離の範囲 [lo, hi] でとりうる幅（前は最小、後ろは最大）。直線でつなぐので、端と中の地点だけ見ればよい。"""
    xs = [lo, hi] + [p[0] for p in points if lo < p[0] < hi]
    fronts, backs = zip(*[band_at(points, x) for x in xs])
    return min(fronts), max(backs)


def scene_range(scene, distance):
    """場面を距離の範囲 (m, m) にする。決めきれない名前は BandError（本人に聞くか、m で渡す）。"""
    s = scene.strip()
    phases = {"序盤": (0.0, distance / 6.0), "中盤": (distance / 6.0, distance * 2.0 / 3.0),
              "終盤": (distance * 2.0 / 3.0, float(distance))}
    if s in phases:
        return phases[s]
    for unit, scale in (("m", 1.0), ("%", distance / 100.0)):
        if s.endswith(unit):
            body = s[:-1].replace("〜", "-").replace("～", "-")
            try:
                a, b = [float(v) * scale for v in body.split("-")]
            except ValueError:
                break
            if not 0 <= a <= b <= distance + 1e-9:
                raise BandError("場面「%s」の範囲が 0〜%d m に入っていません。" % (scene, distance))
            return a, b
    raise BandError("場面「%s」は距離にできません。序盤・中盤・終盤か、「1800-2400m」「50-100%%」で渡してください。"
                    "最終直線・コーナー・向正面などは skill_activation_positions の position_range かコースのデータで m を出し、"
                    "出せなければ本人に聞いてください。" % scene)


def parse_cond(text, distance, field):
    """「名前@場面:順位の幅」を読む。"""
    if "@" not in text or ":" not in text.split("@", 1)[1]:
        raise BandError("条件「%s」は「名前@場面:順位の幅」の形で書いてください（例「トップギア@終盤:2-9」）。" % text)
    name, rest = text.split("@", 1)
    scene, rank = rest.rsplit(":", 1)
    lo, hi = scene_range(scene, distance)
    return {"name": name.strip(), "scene": scene.strip(), "from_m": lo, "to_m": hi, "rank": parse_rank(rank, field)}


def judge(points, cond):
    """条件の距離の範囲で、想定の幅と条件の順位が一部でも重なるか。"""
    front, back = band_over(points, cond["from_m"], cond["to_m"])
    band = (int(math.floor(front + 1e-9)), int(math.ceil(back - 1e-9)))
    ok = band[0] <= cond["rank"][1] and band[1] >= cond["rank"][0]
    return dict(cond, band=band, ok=ok)


def run(distance, race, start, mid, late, goal=None, conds=()):
    field = FIELD_SIZE[race]
    ranks = [parse_rank(start, field), parse_rank(mid, field), parse_rank(late, field),
             parse_rank(goal, field) if goal else GOAL_DEFAULT[race]]
    points = anchors(distance, ranks)
    results = [judge(points, parse_cond(c, distance, field)) for c in conds]
    return {"distance": distance, "race": race, "field": field, "goal_is_default": not goal,
            "anchors": [{"name": n, "m": p[0], "rank": [p[1], p[2]]} for n, p in zip(ANCHOR_JA, points)],
            "conditions": results}


def _r(a, b):
    return "%d番手" % a if a == b else "%d〜%d番手" % (a, b)


def render(result):
    out = ["%s（%d 人）・%d m の想定の順位（地点の間は距離に比例して直線でつなぐ）" % (
        RACE_JA[result["race"]], result["field"], result["distance"]), "",
        "| 地点 | 距離（m） | 想定の順位 |", "|---|---|---|"]
    for a in result["anchors"]:
        note = "（既定。勝つ前提）" if a["name"] == "ゴール" and result["goal_is_default"] else ""
        out.append("| %s | %.0f | %s%s |" % (a["name"], a["m"], _r(*a["rank"]), note))
    if result["conditions"]:
        out += ["", "| スキル | 場面 | 距離（m） | その間の想定 | 条件の順位 | 印 |", "|---|---|---|---|---|---|"]
        for c in result["conditions"]:
            out.append("| %s | %s | %.0f〜%.0f | %s | %s | %s |" % (
                c["name"], c["scene"], c["from_m"], c["to_m"], _r(*c["band"]), _r(*c["rank"]),
                "満たせる" if c["ok"] else "満たしにくい"))
    out += ["", "区間の境目は umasim（序盤＝距離/6 まで、終盤＝距離×2/3 から）。一部でも重なれば「満たせる」。"]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="地点ごとの想定の順位をつなぎ、順位の条件を満たせるかの印を出す")
    p.add_argument("--distance", type=int, required=True, help="レースの距離（m）")
    p.add_argument("--race", choices=["champ", "loh"], required=True, help="champ（チャンミ）か loh（LoH）")
    p.add_argument("--start", required=True, help="スタート直後の序盤の順位の幅（例 4-7）")
    p.add_argument("--mid", required=True, help="中盤の入りの順位の幅")
    p.add_argument("--late", required=True, help="終盤の入りの順位の幅")
    p.add_argument("--goal", help="ゴールの順位の幅（省くとチャンミ 1、LoH 1-3）")
    p.add_argument("--cond", action="append", default=[], help="「名前@場面:順位の幅」（何度でも）")
    p.add_argument("--json", action="store_true", help="表の代わりに JSON で出す")
    args = p.parse_args(argv)
    try:
        result = run(args.distance, args.race, args.start, args.mid, args.late, args.goal, args.cond)
    except BandError as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
