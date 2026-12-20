#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""因子で上がる適性を計算する: 親の組を選んだときに適性が S になる確率と、周回のキャラが勝てるレース（factor-plan スキルが使う）。

使い方（リポジトリの直下で実行する）:
    python scripts/factor_aptitude.py run <入力.json>     適性の分布・S になる確率・勝てるレースを出す
    python scripts/factor_aptitude.py show-rules          今使う「レースに勝つのに必要な適性」を出す
    python scripts/factor_aptitude.py init-rules          その設定を records/race-win-aptitude.json に写す（本人が直す用）
    （factor_plan.py の入力に "aptitude" を書くと、その親の組・相性値の前提のまま同じ計算をして報告に足す）

定義の説明は docs/premises/aptitude-and-farm.md（6-5〜6-7）。[ ] の印は根拠の種類（[シートの式]＝ツール集シートの数式と
実際の値で確かめた定義、[記事]＝記事・投稿にあり、このリポジトリでは確かめていない、[実装]＝umasim のコードで確認）。
印の無いものは、このリポジトリの決め。

    適性の段: G < F < E < D < C < B < A < S。
    1. ★合計で育成開始時に確定で上がる（確率なし）。カテゴリごとに、6枠（親2人・祖4人）の赤因子の★を足す。
       ★合計は 10 で打ち止め。上がる段 = 1 + (★合計 − 1) // 3（★1/4/7/10 で 1/2/3/4 段。★0 なら 0 段）。
       ★では A までしか上がらない（S は継承の発動でだけ届く）。初期適性が S ならそのまま。
       [シートの式]
    2. 育成中の継承は2回（クラシックの継承 ターン31・シニアの継承 ターン55）。[実装]（umasim の BaseScenarioEvents）
       1回の継承で、そのカテゴリの赤因子・遺伝子がそれぞれ独立に発動し、発動した本数 k だけ段が上がる（S が上限。A 未満でも上がる）。
       1つの因子が発動する確率は、白や緑と同じ式（factor_plan.py の entity_probability: 基礎継承率 × (100 + 相性アビリティなら 10
       + 枠の相性値) / 100、1 で止める）。基礎継承率は 赤 ★1/2/3 = 1/3/5%、遺伝子も赤と同じ。
       [シートの式]・遺伝子の基礎継承率は [記事]
    3. 遺伝子（適性の因子）の★は★合計に入らない（1 の確定の上昇には効かない）。継承で発動すれば赤と同じく1段上がる。
    4. 遺伝子が付く確率（育てた個体が次の世代に渡す分）: そのカテゴリの赤の★合計が 6〜11 なら 40%、12 以上なら 100%
       （カテゴリごとに独立。複数付く）。[記事]。付いたときの★は、育成終了時のそのカテゴリのランクで
       A 以上 ★1/2/3 = 20/70/10%、B〜C 50/45/5%、D 以下 90/10/0%。[記事]。
       白と同じ「ランダム3つ」の枠から遺伝子が付く道もあるが、確率は未確認なので入れない（付く確率は少なめに出る）。
       A 未満のカテゴリにも付くかは未確認。ここでは付く条件にランクを入れない。
    5. 赤因子は、育成を終えたときに適性が A 以上（S を含む）のカテゴリから自由に1つ選べる（2026年の仕様変更）。
       短距離は、自分で育てる個体の赤の狙いにしない（このリポジトリの決め。理由は未確認）。
    6. レースに勝てるか: そのレースの時期の適性で、バ場と距離の両方が「勝つのに必要な適性」以上なら勝てるとみなす（適性が
       足りれば必ず勝つと仮定する）。時期は、ターン31 より前は1の後の適性、31〜54 は1回目の継承の後、55 からは2回目の後。
       勝つのに必要な適性は本人が変えられる（scripts/race_win_aptitude.default.json と records/race-win-aptitude.json）。
       既定はこのリポジトリの既定（芝 C・ダート E・短距離 D・マイル C・中距離 D・長距離 E）。
       距離の区分は umasim の区分（1400m 以下 短距離・1800m 以下 マイル・2400m 以下 中距離・それより長い 長距離）。[実装]
       1ターンに出られるレースは1つ。育成目標のターンと「G1 出走不可」のターンには入れない。このスクリプトは入力の
       blocked_turns と、同じターンの重なりだけを見る（育成目標は読まないので、本人が入れる）。
    7. 周回でレースの因子を集める流れ: G1 に勝つと、その G1 のレース因子が付く見込みがある（付く確率 20% ×
       1.1^(周回の親・祖6人のうち同じレース因子を持つ人数)、1 で止める）。[記事]（knowledge の排出の章）。
       白と同じ「ランダム3つ」の枠から付く道は入れない（少なめに出る）。家族で同じ G1 を勝つと相性値が上がる（共通のレースの
       組ごとに +3、同じ名前のレースは1回だけ。[シートの式]）。相性値はこのスクリプトでは計算しない（相性値計算シートの値か、
       scripts/affinity.py の計算。docs/premises/affinity.md）。
    カテゴリどうし（芝と長距離など）は、因子が決まっていれば別々の因子の発動なので独立。レースに勝てる確率はバ場と距離の積。
    継承の各回で2パターンから1つを選べることは入れていない（S になる確率は少なめに出る）。

決まり:
    - 初期適性は本人から聞く（ゲームの画面か、本人が確かめた値）。記憶で書かない。入力に無いカテゴリの因子は数えず、そう出す。
    - 相性値は factor_plan.py と同じく推測しない（無い枠は 0）。相性アビリティは、無いと言われない限りあり。
    - Python 3.9 以上、標準ライブラリだけ。
"""

import argparse  # noqa: F401  （uma_data.JaParser が使う）
import io
import json
import os
import re
import shutil
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py（日本語の引数解析と出力の設定）
import factor_plan  # noqa: E402  同じフォルダの factor_plan.py（発動率の式・枠・因子の読み込み）

# ---------------------------------------------------------------------------
# 定数（出典は先頭の説明）
# ---------------------------------------------------------------------------

GRADES = ["G", "F", "E", "D", "C", "B", "A", "S"]
A_INDEX = GRADES.index("A")
S_INDEX = GRADES.index("S")
# バ場・距離（レースの出走に効く）と脚質
RACE_CATEGORIES = ["芝", "ダート", "短距離", "マイル", "中距離", "長距離"]
STYLE_CATEGORIES = ["逃げ", "先行", "差し", "追込"]
CATEGORIES = RACE_CATEGORIES + STYLE_CATEGORIES
CATEGORY_ALIASES = {"追い込み": "追込", "追込み": "追込"}
GROUNDS = ("芝", "ダート")
# 適性を上げる因子の種類（factor_plan の種類の名前）
APTITUDE_TYPES = ("赤", "遺伝子")

STAR_CAP = 10                                   # ★合計の打ち止め（[シートの式]）
INHERIT_TURNS = (31, 55)                        # 育成中の継承のターン（[実装]）
GENE_THRESHOLDS = ((6, 0.4), (12, 1.0))         # 遺伝子が付く確率（★合計がこの値以上。[記事]）
GENE_STAR_RATE_BY_GRADE = (("A", (0.2, 0.7, 0.1)), ("C", (0.5, 0.45, 0.05)), ("G", (0.9, 0.1, 0.0)))  # [記事]
RED_UNAIMED = ("短距離",)                       # 赤の狙いにしないカテゴリ（このリポジトリの決め。理由は未確認）
RACE_FACTOR_RATE = 0.20                         # G1 に勝ったときにレース因子が付く基礎率（knowledge の排出の章 [記事]）
YEARS = ("ジュニア", "クラシック", "シニア")
HALVES = {"前半": 0, "後半": 1}
MAX_TURN = 72

DEFAULT_RULES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "race_win_aptitude.default.json")
USER_RULES = os.path.join("records", "race-win-aptitude.json")


class AptitudeError(Exception):
    """入力の形が違うなど、利用者に知らせて止めるべきこと。"""


# ---------------------------------------------------------------------------
# 等級とカテゴリ
# ---------------------------------------------------------------------------

def grade_index(grade):
    """等級の番号（G=0 … A=6、S=7）。"""
    text = unicodedata.normalize("NFKC", str(grade or "")).strip().upper()
    if text not in GRADES:
        raise AptitudeError("適性の等級「%s」が読めません（G・F・E・D・C・B・A・S のどれか）" % grade)
    return GRADES.index(text)


def category_of(name):
    """因子の名前（「長距離」「長距離因子」など）を適性のカテゴリにする。読めなければ None。"""
    text = unicodedata.normalize("NFKC", name or "").strip()
    text = re.sub(r"(因子|適性)$", "", text).strip()
    text = CATEGORY_ALIASES.get(text, text)
    return text if text in CATEGORIES else None


def star_up(total):
    """★合計で育成開始時に上がる段の数（★1/4/7/10 で 1/2/3/4 段。10 で打ち止め）。"""
    star = min(max(int(total), 0), STAR_CAP)
    return 0 if star == 0 else 1 + (star - 1) // 3


def grade_after_stars(initial_index, total):
    """★による確定の上昇の後の等級の番号。★では A まで。初期が A 以上ならそのまま。"""
    if initial_index >= A_INDEX:
        return initial_index
    return min(A_INDEX, initial_index + star_up(total))


def poisson_binomial(ps):
    """独立な発動の本数の分布（index = 本数）。"""
    dist = [1.0]
    for p in ps:
        nxt = [0.0] * (len(dist) + 1)
        for k, d in enumerate(dist):
            nxt[k] += d * (1.0 - p)
            nxt[k + 1] += d * p
        dist = nxt
    return dist


def prob_at_least(dist, grade):
    """その等級以上になる確率。dist は {等級: 確率}。"""
    need = grade_index(grade)
    return sum(p for g, p in dist.items() if GRADES.index(g) >= need)


def gene_attach_rate(star_total):
    """遺伝子が付く確率（★合計が閾値以上で一番大きい値）。"""
    p = 0.0
    for star, rate in GENE_THRESHOLDS:
        if star_total >= star:
            p = rate
    return p


def gene_star_rates(grade):
    """遺伝子が付いたときの ★1/★2/★3 の割合（育成終了時のランク別）。"""
    for min_grade, rates in GENE_STAR_RATE_BY_GRADE:
        if GRADES.index(grade) >= GRADES.index(min_grade):
            return list(rates)
    return [1.0, 0.0, 0.0]


# ---------------------------------------------------------------------------
# 1カテゴリの適性の分布
# ---------------------------------------------------------------------------

def category_outcome(category, initial, entries, affinity, ability, times=len(INHERIT_TURNS)):
    """1カテゴリの適性の分布（育成開始・各回の継承の後）。

    entries: [{"slot", "type"（赤／遺伝子）, "stars", "name"}]（そのカテゴリの因子だけ）
    affinity: 枠 → 相性値。ability: 相性アビリティのある枠の集合。
    """
    g0 = grade_index(initial)
    red_total = sum(e["stars"] for e in entries if e["type"] == "赤")
    after = grade_after_stars(g0, red_total)
    rates = []
    for e in entries:
        p, capped = factor_plan.entity_probability(e["type"], e["stars"], affinity.get(e["slot"], 0), e["slot"] in ability)
        if p is None:
            raise AptitudeError("%s の %s★%d の基礎継承率がありません" % (e["slot"], e["type"], e["stars"]))
        rates.append({"slot": e["slot"], "type": e["type"], "stars": e["stars"], "p": p, "capped": capped})
    hits = poisson_binomial([r["p"] for r in rates])
    dist = {GRADES[after]: 1.0}
    stages = [dict(dist)]
    for _ in range(times):
        nxt = {}
        for g, pg in dist.items():
            for k, pk in enumerate(hits):
                if pk == 0.0:
                    continue
                g2 = GRADES[min(S_INDEX, GRADES.index(g) + k)]   # 発動した本数だけ上がる（S まで）
                nxt[g2] = nxt.get(g2, 0.0) + pg * pk
        dist = nxt
        stages.append(dict(dist))
    final = {g: dist.get(g, 0.0) for g in GRADES}
    gene_p = gene_attach_rate(red_total)
    gene_stars = [0.0, 0.0, 0.0]
    for g, pg in final.items():
        if pg > 0.0 and gene_p > 0.0:
            for j, r in enumerate(gene_star_rates(g)):
                gene_stars[j] += pg * gene_p * r
    return {
        "category": category, "initial": GRADES[g0], "red_star_total": red_total, "up": GRADES.index(GRADES[after]) - g0,
        "after_stars": GRADES[after], "rates": rates, "p_hit_per_event": 1.0 - hits[0],
        "stages": [{g: s.get(g, 0.0) for g in GRADES} for s in stages], "final": final,
        "p_s": final["S"], "p_a_or_more": final["A"] + final["S"],
        "gene": {"p": gene_p, "stars": gene_stars},
    }


# ---------------------------------------------------------------------------
# 親の組（6枠）から
# ---------------------------------------------------------------------------

def aptitude_factors(slots):
    """6枠の因子のうち、適性を上げる因子（赤・遺伝子）を [{"slot","type","stars","name","category"}] にする。
    カテゴリが読めない赤・遺伝子は unknown に入れる。"""
    used, unknown = [], []
    for slot in factor_plan.SLOTS:
        for f in slots.get(slot) or []:
            if f.get("type") not in APTITUDE_TYPES:
                continue
            cat = category_of(f.get("name"))
            item = {"slot": slot, "type": f["type"], "stars": int(f["stars"]), "name": f.get("name", ""), "category": cat}
            (used if cat else unknown).append(item)
    return used, unknown


def evaluate(initial, slots, affinity=None, ability=None):
    """親の組（6枠の因子）と初期適性から、カテゴリごとの適性の分布を出す。

    initial: {カテゴリ: 等級}（本人から聞いた初期適性。キーの並びが表示の並び）
    slots: 枠 → 因子のリスト（factor_plan.pair_slots の形か、入力の slots）
    """
    affinity = {s: float((affinity or {}).get(s, 0)) for s in factor_plan.SLOTS}
    ability = set(factor_plan.SLOTS) if ability is None else set(ability)
    init = {}
    for name, grade in (initial or {}).items():
        cat = category_of(name)
        if cat is None:
            raise AptitudeError("初期適性のカテゴリ「%s」が読めません（%s）" % (name, "・".join(CATEGORIES)))
        grade_index(grade)
        init[cat] = unicodedata.normalize("NFKC", str(grade)).strip().upper()
    if not init:
        raise AptitudeError("初期適性（initial）がありません。本人に育成ウマ娘の初期適性を聞いて入れてください")
    used, unknown = aptitude_factors(slots)
    notes = []
    if unknown:
        notes.append("カテゴリが読めない赤・遺伝子: " + "、".join("%s %s「%s」★%d" % (u["slot"], u["type"], u["name"], u["stars"])
                                                         for u in unknown))
    outside = [u for u in used if u["category"] not in init]
    if outside:
        notes.append("初期適性を入れていないカテゴリの因子（数えていない）: "
                     + "、".join("%s %s%s★%d" % (u["slot"], u["category"], u["type"], u["stars"]) for u in outside))
    cats = {}
    for cat, grade in init.items():
        entries = [u for u in used if u["category"] == cat]
        cats[cat] = category_outcome(cat, grade, entries, affinity, ability)
    return {"categories": cats, "order": list(init.keys()), "notes": notes,
            "affinity": affinity, "ability": sorted(ability, key=factor_plan.SLOTS.index)}


def red_pick(outcome):
    """赤因子に選べる確率（育成を終えたときに A 以上）。カテゴリ → {"p", "note"}。"""
    out = {}
    for cat in outcome["order"]:
        r = outcome["categories"][cat]
        out[cat] = {"p": r["p_a_or_more"],
                    "note": "赤の狙いにしない（このリポジトリの決め）" if cat in RED_UNAIMED else ""}
    return out


# ---------------------------------------------------------------------------
# 勝つのに必要な適性（本人が変えられる設定）
# ---------------------------------------------------------------------------

def _read_json(path):
    with io.open(path, encoding="utf-8") as f:
        return json.loads(f.read().lstrip("﻿"))


def load_rules(root, path=None):
    """勝つのに必要な適性の設定を読む。path（入力の rules）＞ records/race-win-aptitude.json ＞ 既定の順。"""
    data = _read_json(DEFAULT_RULES)
    source = "既定（scripts/race_win_aptitude.default.json＝このリポジトリの既定）"
    candidates = [path] if path else [os.path.join(root, USER_RULES)]
    for p in candidates:
        full = p if os.path.isabs(p) else os.path.join(root, p)
        if os.path.exists(full):
            user = _read_json(full)
            merged = dict(data.get("win_threshold") or {})
            merged.update(user.get("win_threshold") or {})
            data = dict(data, win_threshold=merged)
            source = "%s（本人の設定）" % os.path.relpath(full, root).replace(os.sep, "/")
        elif path:
            raise AptitudeError("rules の「%s」がありません" % path)
    th = {}
    for cat in RACE_CATEGORIES:
        if cat not in (data.get("win_threshold") or {}):
            raise AptitudeError("勝つのに必要な適性に「%s」がありません（%s）" % (cat, source))
        grade_index(data["win_threshold"][cat])
        th[cat] = unicodedata.normalize("NFKC", data["win_threshold"][cat]).strip().upper()
    extra = [k for k in (data.get("win_threshold") or {}) if k not in RACE_CATEGORIES]
    if extra:
        raise AptitudeError("勝つのに必要な適性に、バ場・距離でないキーがあります: %s" % "・".join(extra))
    return {"win_threshold": th, "source": source}


def init_rules(root, force=False):
    """既定の設定を records/race-win-aptitude.json に写す。既にあれば force のときだけ上書き。写した先のパスを返す。"""
    dest = os.path.join(root, USER_RULES)
    if os.path.exists(dest) and not force:
        raise AptitudeError("%s はもうあります（直すときはそのファイルを開いてください。初めからにするなら --force）" % USER_RULES)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copyfile(DEFAULT_RULES, dest)
    return dest


# ---------------------------------------------------------------------------
# レース
# ---------------------------------------------------------------------------

def distance_category(distance):
    """距離（m）→ 距離の区分（umasim の区分）。"""
    d = int(distance)
    if d <= 1400:
        return "短距離"
    if d <= 1800:
        return "マイル"
    if d <= 2400:
        return "中距離"
    return "長距離"


def race_turn(race):
    """レースのターン（1〜72）。turn か、year（ジュニア／クラシック／シニア）・month・half（前半／後半）から。"""
    if race.get("turn") is not None:
        turn = int(race["turn"])
    else:
        year, month, half = race.get("year"), race.get("month"), race.get("half")
        if year not in YEARS or half not in HALVES or month is None:
            raise AptitudeError("レース「%s」の時期が読めません。turn（1〜72）か、year（%s）・month（1〜12）・half（前半／後半）を書いてください"
                                % (race.get("name", ""), "／".join(YEARS)))
        month = int(month)
        if not 1 <= month <= 12:
            raise AptitudeError("レース「%s」の month は 1〜12 です" % race.get("name", ""))
        turn = YEARS.index(year) * 24 + month * 2 + HALVES[half] - 2 + 1
    if not 1 <= turn <= MAX_TURN:
        raise AptitudeError("レース「%s」のターン %d は 1〜72 の外です" % (race.get("name", ""), turn))
    return turn


def turn_label(turn):
    """ターン → 「クラシック 4月前半」。"""
    y, m, h = (turn - 1) // 24, ((turn - 1) % 24) // 2 + 1, (turn - 1) % 2
    return "%s %d月%s" % (YEARS[y], m, "後半" if h else "前半")


def stage_of(turn):
    """そのターンの適性がどの段階か（0: ★の後、1: 1回目の継承の後、2: 2回目の継承の後）。継承のターンはその後に数える。"""
    return sum(1 for t in INHERIT_TURNS if turn >= t)


def race_rows(outcome, races, rules, slots, blocked_turns=()):
    """レースごとに、勝てる確率（バ場と距離の両方が必要な適性以上）とレース因子の見込み。"""
    th = rules["win_threshold"]
    blocked = set(int(t) for t in blocked_turns or [])
    turns = {}
    rows = []
    for race in races or []:
        name = race.get("name", "")
        ground = race.get("ground")
        if ground not in GROUNDS:
            raise AptitudeError("レース「%s」の ground は 芝 か ダート です" % name)
        if race.get("distance_category"):
            dcat = race["distance_category"]
            if dcat not in RACE_CATEGORIES[2:]:
                raise AptitudeError("レース「%s」の distance_category は 短距離・マイル・中距離・長距離 のどれかです" % name)
        elif race.get("distance") is not None:
            dcat = distance_category(race["distance"])
        else:
            raise AptitudeError("レース「%s」に distance（m）か distance_category がありません" % name)
        turn = race_turn(race)
        stage = stage_of(turn)
        notes = []
        missing = [c for c in (ground, dcat) if c not in outcome["categories"]]
        if missing:
            p_win = None
            notes.append("初期適性に %s が無い" % "・".join(missing))
        else:
            pg = prob_at_least(outcome["categories"][ground]["stages"][stage], th[ground])
            pd = prob_at_least(outcome["categories"][dcat]["stages"][stage], th[dcat])
            p_win = pg * pd
        if turn in blocked:
            notes.append("出られないターン（blocked_turns）")
        turns.setdefault(turn, []).append(name)
        holders = sum(1 for s in factor_plan.SLOTS
                      if any(f.get("type") == "レース" and factor_plan.skill_key(f.get("name")) == factor_plan.skill_key(name)
                             for f in slots.get(s) or []))
        factor_rate = min(1.0, RACE_FACTOR_RATE * factor_plan.FACTOR_ANCESTOR_BONUS ** holders)
        rows.append({"name": name, "ground": ground, "distance_category": dcat, "turn": turn, "when": turn_label(turn),
                     "stage": stage, "need": "%s %s以上・%s %s以上" % (ground, th[ground], dcat, th[dcat]),
                     "p_win": p_win, "holders": holders, "factor_rate": factor_rate,
                     "p_factor": None if p_win is None else p_win * factor_rate, "notes": notes})
    for r in rows:
        same = [n for n in turns[r["turn"]] if n != r["name"]]
        if same:
            r["notes"].append("同じターンに %s（1ターンに1レース）" % "・".join(same))
    return rows


# ---------------------------------------------------------------------------
# 適性の価値（skill-strength の S と A の差の秒）
# ---------------------------------------------------------------------------

def values_from_use_points(path):
    """skill-strength の 使う点.json の aptitude[] から、カテゴリ → {"seconds", "current", "to", "direction"} を引く。

    S と A の差だけを拾う。direction は "up"（今の想定が S 未満で、S へ上げた秒）か "down"（今の想定が S で、A へ下げたときに
    遅れる秒。距離は S が既定の想定なのでこちら）。どちらも seconds は正の値（S と A の差の秒）。
    """
    data = _read_json(path)
    out = {}
    for item in data.get("aptitude") or []:
        match = re.search(r"[（(]([^）)]+)[）)]", item.get("name", ""))
        cat = category_of(match.group(1)) if match else None
        cur, to = str(item.get("current", "")).upper(), str(item.get("to", "")).upper()
        if cat is None:
            continue
        if to == "S":
            direction = "up"
        elif cur == "S" and to == "A":
            direction = "down"
        else:
            continue
        sec = item.get("use", item.get("measured"))
        if sec is None:
            continue
        out[cat] = {"seconds": abs(float(sec)), "current": item.get("current", ""), "to": item.get("to", ""),
                    "direction": direction}
    return out


def s_values(outcome, values):
    """カテゴリごとの「S になる確率 × S と A の差の秒」。values: カテゴリ → 秒か {"seconds", "current", "to", "direction"}。

    S と A の差の秒は、A→S で縮む秒でも、S→A で遅れる秒でも同じ量として使う。direction が down のときは、
    育成を終えたときに A で終わる確率 × その秒（S を取れなかったときの遅れの見込み。A 未満の分は測っていないので入らない）も出す。
    """
    rows = []
    for cat in outcome["order"]:
        v = values.get(cat)
        if v is None:
            continue
        d = v if isinstance(v, dict) else {}
        sec = v["seconds"] if isinstance(v, dict) else float(v)
        r = outcome["categories"][cat]
        row = {"category": cat, "seconds": sec, "current": d.get("current", ""), "to": d.get("to", ""),
               "direction": d.get("direction", "up"), "p_s": r["p_s"], "expected": r["p_s"] * sec}
        if row["direction"] == "down":
            row["miss_loss"] = r["final"].get("A", 0.0) * sec
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# まとめて
# ---------------------------------------------------------------------------

def compute(ap_config, slots, affinity, ability, root):
    """入力の aptitude（または run の入力）と6枠の因子から、全部を計算する。"""
    outcome = evaluate(ap_config.get("initial"), slots, affinity, ability)
    rules = load_rules(root, ap_config.get("rules"))
    values = {}
    if ap_config.get("use_points"):
        values.update(values_from_use_points(factor_plan.resolve(root, ap_config["use_points"])))
    for cat, v in (ap_config.get("values") or {}).items():
        c = category_of(cat)
        if c is None:
            raise AptitudeError("values のカテゴリ「%s」が読めません" % cat)
        values[c] = v
    return {"outcome": outcome, "red_pick": red_pick(outcome), "rules": rules,
            "races": race_rows(outcome, ap_config.get("races"), rules, slots, ap_config.get("blocked_turns")),
            "values": s_values(outcome, values)}


def _pct(p):
    return "—" if p is None else "%.1f%%" % (p * 100)


def _dist_text(dist):
    return "・".join("%s %s" % (g, _pct(p)) for g, p in dist.items() if p > 0.0005) or "—"


def render_markdown(res, title="適性（因子で上がる分）", level="##"):
    """結果を Markdown にする。"""
    o = res["outcome"]
    out = ["%s %s" % (level, title), "",
           "- 定義は `scripts/factor_aptitude.py` の先頭と docs/premises/aptitude-and-farm.md。★合計で開始時に確定で上がり（A まで）、"
           "継承2回（ターン31・55）で赤・遺伝子が発動した本数だけ上がる（S まで）。継承の2パターンからの選択は入れていない（S になる確率は少なめ）。",
           "- 相性値: %s ／ 相性アビリティ: %s" % ("・".join("%s %g" % (s, o["affinity"][s]) for s in factor_plan.SLOTS),
                                          "・".join(o["ability"]) if o["ability"] else "なし")]
    out += ["- " + n for n in o["notes"]]
    rows = []
    for cat in o["order"]:
        r = o["categories"][cat]
        rates = "、".join("%s %s★%d %s" % (x["slot"], x["type"], x["stars"], _pct(x["p"])) for x in r["rates"]) or "なし"
        rows.append([cat, r["initial"], r["red_star_total"], r["after_stars"], rates, _pct(r["p_s"]), _pct(r["p_a_or_more"]),
                     _dist_text(r["final"])])
    out += ["", factor_plan.md_table(["カテゴリ", "初期", "赤の★合計", "★で上がった後", "継承1回の発動率（枠・種類★）",
                                      "S になる確率", "A 以上（赤に選べる）", "育成を終えたときの分布"], rows)]
    if res["values"]:
        down = any(v.get("direction") == "down" for v in res["values"])
        out += ["", "適性の価値（S になる確率 × S と A の差の秒。skill-strength で測った A→S で縮む秒、または S→A で遅れる秒）:", ""]
        heads = ["カテゴリ", "S と A の差（秒）", "測った向き", "S になる確率", "見込み（秒）"]
        rows2 = []
        for v in res["values"]:
            how = "S → A（遅れる）" if v.get("direction") == "down" else (
                "%s → %s" % (v["current"], v["to"] or "S") if v["current"] else "—")
            row = [v["category"], "%.3g" % v["seconds"], how, _pct(v["p_s"]), "%.3g" % v["expected"]]
            if down:
                row.append("%.3g" % v["miss_loss"] if "miss_loss" in v else "—")
            rows2.append(row)
        if down:
            heads.append("A で終わったときの遅れの見込み（秒）")
        out.append(factor_plan.md_table(heads, rows2))
        out.append("")
        out.append("S と A の差だけを使う。A 未満になったときの損は測っていないので入っていない。"
                   "距離は S が既定の想定なので S→A の遅れを測り、因子で S を取れなかったときの損として読む"
                   "（見込みの大きい組ほど、その損を避けられる）。")
    if res["races"]:
        out += ["", "勝てるレース（勝つのに必要な適性: %s。設定は %s）:" % (
            "・".join("%s %s" % (c, res["rules"]["win_threshold"][c]) for c in RACE_CATEGORIES), res["rules"]["source"]), ""]
        out.append(factor_plan.md_table(
            ["レース", "時期", "適性の段階", "条件", "勝てる確率", "レース因子が付く率（同じ因子の人数）", "レース因子の見込み", "注意"],
            [[r["name"], r["when"], ("★の後", "1回目の継承の後", "2回目の継承の後")[r["stage"]], r["need"], _pct(r["p_win"]),
              "%s（%d 人）" % (_pct(r["factor_rate"]), r["holders"]), _pct(r["p_factor"]), "・".join(r["notes"])] for r in res["races"]]))
        out.append("")
        out.append("適性が足りれば勝つ前提。育成目標のターン・G1 出走不可のターンは、入力の blocked_turns に入れたものだけ見ている。"
                   "レース因子は G1 に勝ったときの基礎率 20% × 1.1^人数で、ランダム3つの枠から付く道は入れていない。")
    genes = [(cat, o["categories"][cat]["gene"]) for cat in o["order"] if o["categories"][cat]["gene"]["p"] > 0]
    if genes:
        out += ["", "この個体に遺伝子が付く見込み（次の世代に渡す分。★合計 6〜11 で 40%・12 以上で 100%、★は育成終了時のランク別 [記事]）: "
                + "、".join("%s %s（★1/2/3 = %s）" % (c, _pct(g["p"]), "/".join(_pct(x) for x in g["stars"])) for c, g in genes)]
    return "\n".join(out)


def slots_from_config(config, root):
    """run の入力から6枠の因子を作る（slots か、inventory・server_sheets・parent_a・parent_b）。"""
    if config.get("slots"):
        slots = {s: [] for s in factor_plan.SLOTS}
        for slot, items in config["slots"].items():
            if slot not in factor_plan.SLOTS:
                raise AptitudeError("slots の「%s」は枠の名前ではありません（%s）" % (slot, "・".join(factor_plan.SLOTS)))
            for f in items:
                slots[slot].append(factor_plan.make_factor(f["name"], f["type"], int(f["stars"])))
        return slots, "入力の slots"
    individuals = factor_plan.load_individuals(root, config.get("inventory", []), config.get("server_sheets", []),
                                               config.get("my_names") or [])
    by_key = {i["key"]: i for i in individuals}
    picked = []
    for name in ("parent_a", "parent_b"):
        key = config.get(name)
        if key and key not in by_key:
            raise AptitudeError("%s の「%s」が自分の因子・サーバーの因子一覧のどちらにもありません" % (name, key))
        picked.append(by_key.get(key) if key else None)
    if picked == [None, None]:
        raise AptitudeError("slots か parent_a・parent_b のどちらかを書いてください")
    text = " ＋ ".join(factor_plan.display_of(p) for p in picked if p)
    return factor_plan.pair_slots(picked[0], picked[1]), text


def run(config, root):
    """run の入力（辞書）から計算する。"""
    slots, pair_text = slots_from_config(config, root)
    ability = factor_plan.ability_slots(config.get("ability"))
    res = compute(config, slots, config.get("affinity") or {}, ability, root)
    res["pair"] = pair_text
    return res


def render_rules(rules):
    rows = [[c, rules["win_threshold"][c]] for c in RACE_CATEGORIES]
    return "\n".join(["勝つのに必要な適性（%s）" % rules["source"], "", factor_plan.md_table(["カテゴリ", "この等級以上で勝てる"], rows),
                      "", "変えるときは python scripts/factor_aptitude.py init-rules で records/race-win-aptitude.json を作り、"
                          "その win_threshold を直してください。"])


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    root = root or uma_data.default_root()
    parser = uma_data.JaParser(prog="factor_aptitude.py", description="因子で上がる適性（S になる確率・勝てるレース）を計算します。")
    sub = parser.add_subparsers(dest="command", metavar="コマンド", parser_class=uma_data.JaParser)
    sub.required = True
    p_run = sub.add_parser("run", help="入力の JSON から計算する")
    p_run.add_argument("config", help="入力の JSON のパス")
    p_show = sub.add_parser("show-rules", help="今使う「勝つのに必要な適性」を出す")
    p_show.add_argument("--rules", help="設定のファイル（既定は records/race-win-aptitude.json、無ければ既定）")
    p_init = sub.add_parser("init-rules", help="勝つのに必要な適性の設定を records/race-win-aptitude.json に写す")
    p_init.add_argument("--force", action="store_true", help="もうあっても既定で上書きする")
    args = parser.parse_args(argv)
    try:
        if args.command == "show-rules":
            print(render_rules(load_rules(root, args.rules)))
        elif args.command == "init-rules":
            dest = init_rules(root, args.force)
            print("写しました: %s（win_threshold の等級を直してください）" % os.path.relpath(dest, root))
        else:
            path = factor_plan.resolve(root, args.config)
            config = json.loads(factor_plan.read_text(path))
            res = run(config, root)
            text = render_markdown(res, "適性（%s）" % res["pair"], "#")
            base = os.path.splitext(path)[0]
            with io.open(base + ".適性.md", "w", encoding="utf-8", newline="") as f:
                f.write(text + "\n")
            with io.open(base + ".適性.result.json", "w", encoding="utf-8", newline="") as f:
                json.dump(res, f, ensure_ascii=False, indent=1)
            print(text)
            print()
            print("書いたもの: %s.適性.md・.適性.result.json" % os.path.relpath(base, root))
    except (AptitudeError, factor_plan.PlanError, uma_data.DataError) as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    except (ValueError, KeyError) as e:
        print("エラー: 入力の JSON が読めません（%s）。" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
