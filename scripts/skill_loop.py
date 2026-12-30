#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""段階2の「点数の高い順に、予算に入るスキルを全部取る」を計算する（skill-strength スキルが使う）。

使い方（リポジトリの直下で実行する）:
    python scripts/skill_loop.py <候補の表.csv か .json> --budget <想定SP>
        （候補に「選択」の列があれば、選択式の金の選択肢ごとに組を選び直した比べも出す）
        [--control-skill <名前>]...      段階1の対照のスキル（何回でも）。JSON の control_skills でもよい
        [--base-request <入力.json>]     段階1の入力の JSON（course・uma・position_keep などを次の回の入力に引き継ぐ）
        [--prev <前の回の結果.json>]     前の回の --out の JSON。組が変わったかを出す
        [--out <結果.json>]              結果を JSON で書く（次の回の --prev に渡す）
        [--measure-dir <フォルダ>]       次の回の measure_skill_strength の入力を 1 本 1 ファイルで書く
        [--json]                         表の代わりに JSON を画面に出す

候補の表（CSV は 1 行目が見出し。JSON は {"budget":…, "control_skills":[…], "candidates":[{…}]} か、候補だけの配列）:
    スキル名, 必要SP, 点数, CI95下, CI95上, 区分, 系統, 段, 継承固有, 入れる, レア, MCP名, 選択, 前提で取る
    - 必要SP は uma-checker の CSV の requiredSp の数字（そのまま入れる。2026-12-17 にサイトの JS で確かめた）。
      上位の数え方は、金と ◎ で違う。
        金: 行の値は金だけで、下位の白を含まない。金を取るときは「白＋金」を払う（金を取ったら白は持たないが、SP は使う）。
        ◎（白・緑の ◎ と ○）: 行の値が、すでに「○＋◎」の合計。◎ を取るときは ◎ の行の値だけを払う（○を足すと二重になる）。
      どちらかは「レア」列で決まる（レア=1 は金、空は ◎ とみなす）。例外は「下位を含む」列（1＝上位の値が下位を含む、0＝含まない）で上書きする。
    - 点数は縮む秒数（組の中は抜くと遅れる秒数、組の外は足すと縮む秒数）。空なら「未計測」で取らない。
    - 区分は表示用（段階0の一覧／デッキの一覧に無い／継承固有 など）。
    - 系統は、上位と下位の組に同じ名前を付ける（付けなければ単独）。段は「上位」か「下位」（金・◎ と 白・○ でもよい）。
    - 継承固有は 1／0（スキル名が「（継承）」「（継承進化）」で終わるときは自動で 1）。入れる は 1／0。
      「（継承進化）」で終わる名前は継承進化固有（docs/premises/parents-and-inherit.md の 6-3）。持ち主の衣装を親に置いたときだけ取れ、
      同じ名前の「（継承）」の行とはどちらか1つ。親は2人なので、継承進化固有は2個まで（継承固有の6個にも数える）。
    - レアは金スキルなら 1（上位の SP の数え方と、次の回で名前を挙げて測るために使う）。MCP名は umasim の道具に渡す名前（省略可。
      「（継承）」で終わる名前は「名前|inherit」、「（継承進化）」で終わる名前は「名前|special」に直す）。
    - 選択は、選択式の金（サポカのイベントで金を候補から1つ選ぶもの。uma-checker の CSV の goldChoice）の印。
      同じ選択の金には同じグループの名前を書く（例「G1」）。1つのグループからは1つの選択肢しか取れない。
      選択肢はふつうスキルごと（グループの名前だけを書けばよい）。ある選択肢を選んだときにだけ取れるほかのスキル
      （金の選択を替えた CSV にだけ出る白など）があれば、両方に「グループ:選択肢」（例「G1:金A」）と書いてそろえる。
    - 前提で取るは 1／0。前提の進化スキルの元の金（進化スキルは元の金を取ったうえで進化し、元の金の効果は進化スキルに
      置き換わる）に 1 を付ける。SP だけを先に予算から払い、点数は 0 として扱い、
      次の回の測り方の入力には入れない（効果は進化スキルとして対照のスキルに入っているため）。

取り方（SKILL.md の段階2の 3〜4 と同じ）:
    1. 「入れる」を先に入れて、予算から引く。危険回避・ポジションセンス・アオハル点火・賢・アオハル燃焼・賢は、
       逃げのときだけ、候補にあれば必ず「入れる」（決まり）。ほかの脚質（--style か --base-request の脚質）では取らない。おひとり様◎・○・勝負師・ラッキーセブン・スーパーラッキーセブン・やまっけは、
       測った点数があっても 0 として扱い、取らない（使わない決まり。docs/assumed-status.md の 3）。
    2. 残りを点数の高い順に見て、残りの予算に入るものを取る（入らないものは飛ばす）。点数 0 以下・未計測は取らない。
    3. 1 つの系統からは 1 つだけ。継承固有は「入れる」と合わせて 6 個まで（うち継承進化固有は 2 個まで。同じ名前の継承固有と
       継承進化固有はどちらか1つ）。選択式の金は、1 つのグループから 1 つの選択肢だけ。
    選択式の金があれば、グループごとに選択肢を1つに決めて（ほかの選択肢を候補から外して）同じ取り方で選び直し、
    点数の和を並べる（どれを選ぶかの案。決めるのは本人）。ほかのグループは、そのとき自由に選ぶ。
    点数の和は別々に測った秒数の和で、重なりを含まない。CI95 をまとめる式は作らない（並べるだけ）。

決まり:
    - ゲームの数値・式は書かない。必要 SP と点数は入力の値をそのまま使い、足し算と並べ替えだけをする。
    - Python 3.9 以上、標準ライブラリだけ。
"""

import copy
import csv
import io
import json
import os
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py（日本語の引数解析と出力の設定）


# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

# 逃げのとき、候補にあれば必ず「入れる」にするスキル（SKILL.md 段階2の 3）。ほかの脚質では取らない
FORCED_NAMES = ("危険回避", "ポジションセンス", "アオハル点火・賢", "アオハル燃焼・賢")
FORCED_REASON = "決まり（逃げは必ず入れる）"
FORCED_STYLES = ("逃げ", "大逃げ", "nige", "oonige")

# 使わない決まりで、点数を 0 として扱うスキル（docs/assumed-status.md の 3「使わない」）。
# umasim の1人の測り方では条件（同じ作戦が自分だけ・抽選）が満たされて点数が出るが、チャンミ・LoH では出ない前提にする。
ZERO_NAMES = ("おひとり様◎", "おひとり様○", "勝負師", "ラッキーセブン", "スーパーラッキーセブン", "やまっけ")

# 継承固有の採用上限（親2人＋祖4人）
INHERIT_MAX = 6
# 継承進化固有の採用上限（親に置いたときだけ取れる。親は2人）
INHERIT_EVO_MAX = 2
INHERIT_SUFFIXES = ("（継承）", "(継承)")
INHERIT_EVO_SUFFIXES = ("（継承進化）", "(継承進化)")

# 全スキルを測るときに除く区分（SKILL.md の「umasim で測る」の 4）
OUTSIDE_EXCLUDE_RARITIES = ["rare", "unique", "evo", "scenario", "special", "minus"]

# 入力の列名（日本語）と、JSON でよく使われそうな別名
ALIASES = {
    "name": ("スキル名", "スキル", "name", "skill"),
    "sp": ("必要SP", "必要 SP", "sp", "SP"),
    "score": ("点数", "短縮秒数", "score"),
    "lo": ("CI95下", "ci95_low", "ci_low", "lo"),
    "hi": ("CI95上", "ci95_high", "ci_high", "hi"),
    "kind": ("区分", "kind"),
    "family": ("系統", "family"),
    "tier": ("段", "tier"),
    "inherit": ("継承固有", "inherit", "inherit_unique"),
    "must": ("入れる", "must", "force"),
    "rare": ("レア", "金", "rare"),
    "includes_lower": ("下位を含む", "includes_lower"),
    "mcp_name": ("MCP名", "mcp_name"),
    "choice": ("選択", "選択式", "choice", "gold_choice"),
    "premise": ("前提で取る", "前提", "premise"),
}

TRUE_WORDS = ("1", "true", "yes", "y", "t", "はい", "○", "〇", "入れる", "継承固有", "金", "レア", "あり", "有")
UPPER_WORDS = ("上位", "上", "金", "◎", "upper", "gold")
LOWER_WORDS = ("下位", "下", "白", "○", "〇", "lower", "white")


class LoopError(Exception):
    """入力の形が違うなど、利用者に知らせて止めるべきこと。メッセージに次にすることを含める。"""


# ---------------------------------------------------------------------------
# 入力
# ---------------------------------------------------------------------------

def norm(text):
    """名前の突き合わせ用（全角半角・空白をそろえる）。"""
    return "".join(unicodedata.normalize("NFKC", text or "").split())


def to_float(value, label):
    """数字を読む。空なら None。"""
    if value is None or isinstance(value, bool):
        if isinstance(value, bool):
            raise LoopError("%s に真偽値があります。数字にしてください" % label)
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = unicodedata.normalize("NFKC", str(value)).strip().replace(",", "")
    if text == "":
        return None
    try:
        return float(text)
    except ValueError:
        raise LoopError("%s が数字ではありません: %r" % (label, value))


def to_bool(value):
    """1・true・はい などを真にする。"""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return unicodedata.normalize("NFKC", str(value)).strip().lower() in [unicodedata.normalize("NFKC", w).lower() for w in TRUE_WORDS]


def to_tier(value):
    """「上位」「金」「◎」→ upper、「下位」「白」「○」→ lower、空 → ""。"""
    text = unicodedata.normalize("NFKC", str(value or "")).strip().lower()
    if text == "":
        return ""
    for w in UPPER_WORDS:
        if text == unicodedata.normalize("NFKC", w).lower():
            return "upper"
    for w in LOWER_WORDS:
        if text == unicodedata.normalize("NFKC", w).lower():
            return "lower"
    raise LoopError("段が読めません: %r（「上位」か「下位」、または 金・白・◎・○ にしてください）" % value)


def to_choice(value, name):
    """「選択」の列を (グループ, 選択肢) にする。空なら None。選択肢を書かなければスキル名を選択肢にする。"""
    text = unicodedata.normalize("NFKC", str(value or "")).strip()
    if text == "":
        return None
    if ":" in text:
        group, option = [t.strip() for t in text.split(":", 1)]
        if not group or not option:
            raise LoopError("%s の選択が読めません: %r（「グループ」か「グループ:選択肢」にしてください）" % (name, value))
        return (group, norm(option))
    return (text, norm(name))


def pick(row, key):
    """列名の別名のどれかで値を取る。"""
    for alias in ALIASES[key]:
        if alias in row:
            return row[alias]
    return None


def normalize_candidates(rows):
    """入力の行（dict の並び）を候補の dict にそろえる。"""
    cands = []
    for i, row in enumerate(rows):
        name = (pick(row, "name") or "").strip()
        if not name:
            raise LoopError("%d 行目のスキル名が空です" % (i + 1))
        sp = to_float(pick(row, "sp"), "%s の必要SP" % name)
        if sp is None:
            raise LoopError("%s の必要SP が空です。uma-checker の数字を入れてください" % name)
        inherit_evo = name.endswith(INHERIT_EVO_SUFFIXES)
        inherit = to_bool(pick(row, "inherit")) or name.endswith(INHERIT_SUFFIXES) or inherit_evo
        cands.append({
            "idx": i,
            "name": name,
            "sp": int(round(sp)),
            "score": to_float(pick(row, "score"), "%s の点数" % name),
            "lo": to_float(pick(row, "lo"), "%s の CI95下" % name),
            "hi": to_float(pick(row, "hi"), "%s の CI95上" % name),
            "kind": (pick(row, "kind") or "").strip(),
            "family": (pick(row, "family") or "").strip(),
            "tier": to_tier(pick(row, "tier")),
            "inherit": inherit,
            "inherit_evo": inherit_evo,
            "must": to_bool(pick(row, "must")),
            "must_reason": "本人が入れる" if to_bool(pick(row, "must")) else "",
            "rare": to_bool(pick(row, "rare")),
            "includes_lower": None,  # 下の後処理で決める
            "mcp_name": (pick(row, "mcp_name") or "").strip(),
            "choice": to_choice(pick(row, "choice"), name),
            "premise": to_bool(pick(row, "premise")),
        })
    names = [norm(c["name"]) for c in cands]
    dup = sorted(set(n for n in names if names.count(n) > 1))
    if dup:
        raise LoopError("同じスキル名が 2 回あります: %s" % "、".join(dup))
    for c in cands:
        if c["premise"]:
            # 前提の進化スキルの元の金: SP だけ払う（点数は 0。効果は進化スキルに置き換わる）
            c["must"] = True
            c["must_reason"] = "前提の進化スキルの元の金（SP だけ払う・点数 0）"
            c["score"], c["lo"], c["hi"] = 0.0, None, None
    for c in cands:
        c["zero"] = False
        if norm(c["name"]) in [norm(n) for n in ZERO_NAMES] and not c["must"]:
            # 使わない決まり: 測った点数があっても 0 として扱う（取らない）
            c["zero"] = True
            c["score"], c["lo"], c["hi"] = 0.0, None, None
    for c in cands:
        if norm(c["name"]) in [norm(n) for n in FORCED_NAMES] and not c["must"]:
            c["must"] = True
            c["must_reason"] = FORCED_REASON
    for c, row in zip(cands, rows):
        raw = pick(row, "includes_lower")
        # 上位の必要 SP が下位を含むか: 金（レア）は含まない、◎ は含む。「下位を含む」列があればそれを使う
        c["includes_lower"] = to_bool(raw) if (raw is not None and str(raw).strip() != "") else (not c["rare"])
    check_families(cands)
    return cands


def limit_forced_to_nige(cands, style):
    """逃げ以外の脚質なら、決まりで「入れる」にしたスキルを取らない扱いに直す。本人が「入れる」にした行はそのまま。脚質が分からなければ何もしない。"""
    text = norm(style)
    if not text or text.lower() in FORCED_STYLES:
        return cands
    for c in cands:
        if c.get("must_reason") == FORCED_REASON:
            c["must"], c["must_reason"], c["zero"] = False, "", True
            c["score"], c["lo"], c["hi"] = 0.0, None, None
    return cands


def check_families(cands):
    """系統ごとに、上位 1 つ・下位 1 つまでかを確かめる。"""
    fams = {}
    for c in cands:
        if c["family"]:
            fams.setdefault(c["family"], []).append(c)
    for fam, members in fams.items():
        if len(members) > 2:
            raise LoopError("系統 %s に 3 つ以上のスキルがあります。1 つの系統は上位 1 つ・下位 1 つまでです" % fam)
        tiers = [m["tier"] for m in members]
        if len(members) == 2 and (sorted(tiers) != ["lower", "upper"]):
            raise LoopError("系統 %s は、段を「上位」と「下位」に 1 つずつ書いてください（今は %s）"
                            % (fam, "・".join(t or "空" for t in tiers)))
        if len(members) == 1 and not members[0]["tier"]:
            members[0]["tier"] = ""  # 単独の系統は段が空でもよい


def read_text(path):
    """UTF-8（BOM があっても可）で読む。"""
    with io.open(path, encoding="utf-8-sig") as f:
        return f.read()


def load_input(path):
    """候補の表（CSV か JSON）を読む。戻り値は (候補の dict の並び, 入力の追加情報)。"""
    if not os.path.exists(path):
        raise LoopError("候補の表が見つかりません: %s" % path)
    text = read_text(path)
    extra = {}
    if path.lower().endswith(".json"):
        try:
            data = json.loads(text)
        except ValueError as e:
            raise LoopError("候補の JSON が読めません（%s）" % e)
        if isinstance(data, dict):
            rows = data.get("candidates")
            if not isinstance(rows, list):
                raise LoopError("候補の JSON に candidates（配列）がありません")
            extra = {k: v for k, v in data.items() if k != "candidates"}
        else:
            rows = data
    else:
        rows = list(csv.DictReader(io.StringIO(text)))
        if not rows:
            raise LoopError("候補の CSV に行がありません")
    return normalize_candidates(rows), extra


# ---------------------------------------------------------------------------
# 取り方
# ---------------------------------------------------------------------------

def family_key(c):
    """系統のキー。系統が空なら、そのスキルだけの系統。"""
    return c["family"] or ("単独:" + c["name"])


def build_families(cands):
    """系統のキー → {"upper": 候補, "lower": 候補}。単独は段が空なので "single" に入れる。"""
    fams = {}
    for c in cands:
        slot = c["tier"] or "single"
        fams.setdefault(family_key(c), {})[slot] = c
    return fams


def paid_sp(c, fams, held):
    """c を今の持ち物（held: 系統 → 持っている候補）に加えるのに足す SP。"""
    cur = held.get(family_key(c))
    fam = fams[family_key(c)]
    lower = fam.get("lower")
    if c["tier"] != "upper" or lower is None:
        return c["sp"]
    if cur is lower:  # 下位を持っているので、下位の分は払い済み
        return c["sp"] - lower["sp"] if c["includes_lower"] else c["sp"]
    return c["sp"] if c["includes_lower"] else c["sp"] + lower["sp"]


def choice_conflicts(c, held, replacing=None):
    """c を持つと、選択式の金の「1 グループに 1 つの選択肢」に反する持ち物（候補の並び）を返す。replacing は入れ替える持ち物。"""
    if not c["choice"]:
        return []
    group, option = c["choice"]
    return [h for h in held.values()
            if h is not replacing and h is not c and h["choice"] and h["choice"][0] == group and h["choice"][1] != option]


def inherit_base(c):
    """継承固有・継承進化固有の行の、もとのスキル名（それ以外は None）。"""
    for suffix in INHERIT_SUFFIXES + INHERIT_EVO_SUFFIXES:
        if c["name"].endswith(suffix):
            return norm(c["name"][:-len(suffix)])
    return None


def evo_conflicts(c, held):
    """同じ名前の継承固有と継承進化固有は、どちらか1つしか持てない（親に置けば継承進化固有、祖なら継承固有）。"""
    base = inherit_base(c)
    if base is None:
        return []
    return [h for h in held.values()
            if h is not c and inherit_base(h) == base and h.get("inherit_evo") != c.get("inherit_evo")]


def select(cands, budget, inherit_max=INHERIT_MAX):
    """点数の高い順に予算に入るものを全部取る。戻り値は結果の dict（measure は別に足す）。"""
    fams = build_families(cands)
    held = {}  # 系統 → 持っている候補
    spent = 0
    warnings = []
    skip_reason = {}

    def inherit_count():
        return sum(1 for h in held.values() if h["inherit"])

    def evo_count():
        return sum(1 for h in held.values() if h.get("inherit_evo"))

    # 1. 「入れる」を先に
    forced = [c for c in cands if c["must"]]
    # 同じ系統で上位が入るなら、下位は持たない（上位を先に処理する）
    forced.sort(key=lambda c: (0 if c["tier"] == "upper" else 1, c["idx"]))
    for c in forced:
        cur = held.get(family_key(c))
        if cur is not None and (cur["tier"] == "upper" or cur is c):
            continue  # 上位をもう持っている（下位は持てない）
        clash = choice_conflicts(c, held, cur)
        if clash:
            warnings.append("「入れる」の %s は、選択式の金で同じ選択（%s）の %s と両方は取れません。%s は入れませんでした"
                            % (c["name"], c["choice"][0], "・".join(h["name"] for h in clash), c["name"]))
            skip_reason[c["name"]] = "選択式の金で、同じ選択（%s）の %s を入れた" % (c["choice"][0], "・".join(h["name"] for h in clash))
            continue
        evo_clash = evo_conflicts(c, held)
        if evo_clash or (c.get("inherit_evo") and evo_count() >= INHERIT_EVO_MAX):
            reason = ("同じ名前の %s と両方は取れない（親に置けば継承進化固有、祖なら継承固有）" % evo_clash[0]["name"] if evo_clash
                      else "継承進化固有は親2人の分の %d 個まで" % INHERIT_EVO_MAX)
            warnings.append("「入れる」の %s は入れませんでした（%s）" % (c["name"], reason))
            skip_reason[c["name"]] = reason
            continue
        spent += paid_sp(c, fams, held)
        held[family_key(c)] = c
    forced_names = sorted(set(c["name"] for c in held.values() if c["must"]))
    if inherit_count() > inherit_max:
        warnings.append("「入れる」の継承固有だけで %d 個あり、上限の %d 個を超えています。入れる扱いを見直してください"
                        % (inherit_count(), inherit_max))
    if spent > budget:
        warnings.append("「入れる」のスキルだけで必要 SP が %d あり、予算 %d を超えています" % (spent, budget))

    # 2. 残りを点数の高い順に
    rest = [c for c in cands if c not in held.values() and not c["must"]]
    rest.sort(key=lambda c: (-(c["score"] if c["score"] is not None else float("-inf")), c["idx"]))
    for c in rest:
        key = family_key(c)
        cur = held.get(key)
        if c["score"] is None:
            skip_reason[c["name"]] = "未計測（点数が無い）"
            continue
        if c.get("zero"):
            skip_reason[c["name"]] = "使わない決まり（チャンミ・LoH では出ない前提で点数 0）"
            continue
        if c["score"] <= 0:
            skip_reason[c["name"]] = "点数が 0 以下"
            continue
        if cur is not None and (cur["tier"] == "upper" or c["tier"] != "upper"):
            skip_reason[c["name"]] = "同じ系統の %s を取った" % cur["name"]
            continue
        clash = choice_conflicts(c, held, cur)
        if clash:
            skip_reason[c["name"]] = "選択式の金で、同じ選択（%s）の %s を取った" % (c["choice"][0], "・".join(h["name"] for h in clash))
            continue
        evo_clash = evo_conflicts(c, held)
        if evo_clash:
            skip_reason[c["name"]] = "同じ名前の %s を取った（親に置けば継承進化固有、祖なら継承固有のどちらか1つ）" % evo_clash[0]["name"]
            continue
        if c.get("inherit_evo") and evo_count() >= INHERIT_EVO_MAX:
            skip_reason[c["name"]] = "継承進化固有は親2人の分の %d 個まで" % INHERIT_EVO_MAX
            continue
        # ここに来るのは、系統がまだ空か、下位を持っていて上位に替える場合
        extra = paid_sp(c, fams, held)
        new_inherit = inherit_count() + (1 if c["inherit"] else 0) - (1 if (cur is not None and cur["inherit"]) else 0)
        if new_inherit > inherit_max:
            skip_reason[c["name"]] = "継承固有は %d 個まで（今 %d 個）" % (inherit_max, inherit_count())
            continue
        if extra > budget - spent:
            skip_reason[c["name"]] = "予算に入らない（足す SP %d、残り %d）" % (extra, budget - spent)
            continue
        spent += extra
        held[key] = c

    # 3. 結果を整える
    selected = []
    for key, c in held.items():
        lower = fams[key].get("lower")
        pays_lower = c["tier"] == "upper" and lower is not None and not c["includes_lower"]
        total = c["sp"] + (lower["sp"] if pays_lower else 0)
        selected.append({
            "name": c["name"], "kind": c["kind"], "sp": c["sp"], "sp_paid": total,
            "lower_paid": lower["name"] if (c["tier"] == "upper" and lower is not None) else "",
            "score": c["score"], "ci_low": c["lo"], "ci_high": c["hi"],
            "must": c["must"], "must_reason": c["must_reason"] if c["must"] else "",
            "family": c["family"], "tier": c["tier"], "inherit": c["inherit"], "rare": c["rare"],
            "mcp_name": mcp_name(c), "choice": c["choice"][0] if c["choice"] else "",
            "premise": c["premise"],
        })
    selected.sort(key=lambda s: (-(s["score"] if s["score"] is not None else float("-inf")), s["name"]))
    total_sp = sum(s["sp_paid"] for s in selected)
    # 足し上げの検算（途中で数えた spent と食い違えば、このスクリプトの不具合なので止める）
    if total_sp != spent:
        raise LoopError("内部の検算が合いません（%d と %d）。スクリプトの不具合です" % (total_sp, spent))

    held_names = set(s["name"] for s in selected)
    held_upper_fams = set(key for key, c in held.items() if c["tier"] == "upper")
    held_lower_fams = set(key for key, c in held.items() if c["tier"] == "lower")
    not_taken, not_held = [], []
    for c in cands:
        if c["name"] in held_names:
            continue
        key = family_key(c)
        if key in held_upper_fams and c["tier"] == "lower":
            not_held.append({"name": c["name"], "family": c["family"],
                             "reason": "同じ系統の上位 %s を取ったので持たない（SP は上位の分として払う）" % held[key]["name"]})
            continue
        item = {
            "name": c["name"], "kind": c["kind"], "sp": c["sp"], "score": c["score"],
            "ci_low": c["lo"], "ci_high": c["hi"], "family": c["family"], "tier": c["tier"],
            "inherit": c["inherit"], "rare": c["rare"], "mcp_name": mcp_name(c),
            "reason": skip_reason.get(c["name"], "取らなかった"),
            "measure_case": "入れた場合", "replaces": "", "replaces_all": [],
            "choice": c["choice"][0] if c["choice"] else "",
        }
        if key in held_lower_fams and c["tier"] == "upper":
            item["measure_case"] = "下位を上位に替えた場合"
            item["replaces"] = held[key]["name"]
            item["replaces_all"] = [held[key]["name"]]
        clash = choice_conflicts(c, held, held.get(key))
        if clash:
            # 選択式の金で、組が別の選択肢を持っている: その選択肢の持ち物を抜いて測る（同じ系統の下位を持っていればそれも抜く）
            item["measure_case"] = "選択を替えた場合"
            item["replaces_all"] = [h["name"] for h in clash] + item["replaces_all"]
            item["replaces"] = "・".join(item["replaces_all"])
        not_taken.append(item)
    not_taken.sort(key=lambda n: (-(n["score"] if n["score"] is not None else float("-inf")), n["name"]))
    return {
        "budget": budget,
        "selected": selected,
        "total_sp": total_sp,
        "remaining": budget - total_sp,
        "score_sum": round(sum(s["score"] for s in selected if s["score"] is not None), 6),
        "inherit_count": sum(1 for s in selected if s["inherit"]),
        "premise_sp": sum(s["sp_paid"] for s in selected if s["premise"]),
        "inherit_max": inherit_max,
        "forced": forced_names,
        "not_taken": not_taken,
        "not_held": not_held,
        "choice_held": choice_held(cands, held),
        "warnings": warnings,
    }


def choice_groups(cands):
    """選択式の金のグループ → 選択肢の並び（出てきた順）。選択肢は {"option": キー, "names": [スキル名…]}。"""
    groups = {}
    for c in cands:
        if not c["choice"]:
            continue
        group, option = c["choice"]
        opts = groups.setdefault(group, [])
        for o in opts:
            if o["option"] == option:
                o["names"].append(c["name"])
                break
        else:
            opts.append({"option": option, "names": [c["name"]]})
    return groups


def choice_held(cands, held):
    """グループごとに、組が持っている選択肢のスキル名（持っていなければ空）。"""
    out = []
    for group in choice_groups(cands):
        names = [h["name"] for h in held.values() if h["choice"] and h["choice"][0] == group]
        out.append({"group": group, "held": names})
    return out


def compare_choices(cands, budget, inherit_max=INHERIT_MAX):
    """選択式の金のグループごとに、選択肢を1つに決めて（ほかの選択肢を候補から外して）選び直し、点数の和を並べる。

    ほかのグループは、そのとき自由に選ぶ（グループの数が多くても組み合わせを全部は回さない）。
    戻り値は [{"group", "options": [{"names", "taken", "score_sum", "total_sp", "remaining", "selected"}], "best", "warnings"}]。
    """
    out = []
    for group, opts in choice_groups(cands).items():
        rows = []
        for o in opts:
            sub = [c for c in cands if not (c["choice"] and c["choice"][0] == group and c["choice"][1] != o["option"])]
            r = select(sub, budget, inherit_max)
            names = [s["name"] for s in r["selected"]]
            rows.append({"names": o["names"], "taken": [n for n in o["names"] if n in names],
                         "score_sum": r["score_sum"], "total_sp": r["total_sp"], "remaining": r["remaining"],
                         "selected": names})
        warnings = []
        if len(opts) < 2:
            warnings.append("選択 %s の選択肢が 1 つしかありません。ほかの選択肢の金も候補の表に入れてください（skill-pt の --alt）" % group)
        best = max(rows, key=lambda x: x["score_sum"]) if rows else None
        ties = [x for x in rows if best is not None and x["score_sum"] == best["score_sum"]]
        out.append({"group": group, "options": rows,
                    "best": "・".join(best["names"]) if best is not None and len(ties) == 1 else "",
                    "warnings": warnings})
    return out


def mcp_name(c):
    """umasim の道具に渡すスキル名。「（継承）」で終わるものは「名前|inherit」、「（継承進化）」は「名前|special」にする。"""
    if c["mcp_name"]:
        return c["mcp_name"]
    for suffix in INHERIT_EVO_SUFFIXES:
        if c["name"].endswith(suffix):
            return c["name"][:-len(suffix)] + "|special"
    for suffix in ("（継承）", "(継承)"):
        if c["name"].endswith(suffix):
            return c["name"][:-len(suffix)] + "|inherit"
    return c["name"]


# ---------------------------------------------------------------------------
# 次の回の測り方の入力
# ---------------------------------------------------------------------------

def build_requests(result, control_skills, base_request=None):
    """measure_skill_strength に渡す入力を、種類ごとに作る（docs/tools/umasim-mcp.md の 3 章の形）。

    - 組の中: 組のスキルを 1 つずつ抜いた対照で、そのスキルだけを測る（抜くと遅れる秒数）。
    - 組の外_まとめ: 対照＝段階1の対照＋組、target_skills を省略（白・継承固有を全部）。
    - 組の外_金: 取らなかった金（レア）を名前で挙げて測る。
    - 上位に替えた場合: 下位だけを取った系統の上位を、下位を抜いた対照で測る。
    - 選択を替えた場合: 選択式の金で組が別の選択肢を持っているとき、その選択肢の持ち物を抜いた対照で測る。
    - 積み上げ: 組を点数の大きい順に 1 つずつ足して、組の合計の秒数を確かめる。
    """
    base = copy.deepcopy(base_request) if base_request else {}
    for key in ("target_skills", "exclude_rarities", "control_skills", "estimate_only", "save_to"):
        base.pop(key, None)
    base["hp_consumption"] = True  # 段階2のループも体力を減らして測る（SKILL.md）
    control = list(control_skills)
    # 前提の進化スキルの元の金は、SP を払うだけで持たない扱い（効果は進化スキルとして対照に入っている）
    sel = [s for s in result["selected"] if not s.get("premise")]
    set_names = [s["mcp_name"] for s in sel]

    def request(label, purpose, ctrl, target=None, exclude=None):
        req = copy.deepcopy(base)
        req["control_skills"] = ctrl
        if target is not None:
            req["target_skills"] = target
        if exclude is not None:
            req["exclude_rarities"] = exclude
        return {"label": label, "purpose": purpose, "request": req}

    out = []
    for s in sel:
        others = [n for n in set_names if n != s["mcp_name"]]
        out.append(request("組の中_" + s["name"], "組の中の点数（組から抜くと遅れる秒数）", control + others, [s["mcp_name"]]))
    taken_outside = [n for n in result["not_taken"]]
    if taken_outside:
        out.append(request("組の外_まとめ", "組の外の点数（組に足したときに縮む秒数。白・継承固有を全部）",
                           control + set_names, None, list(OUTSIDE_EXCLUDE_RARITIES)))
    golds = [n["mcp_name"] for n in taken_outside if n["rare"] and n["measure_case"] == "入れた場合"]
    if golds:
        out.append(request("組の外_金", "組の外の点数のうち金（名前を挙げて測る。exclude_rarities は付けない）",
                           control + set_names, golds))
    for n in taken_outside:
        if n["measure_case"] == "下位を上位に替えた場合":
            lower = next(s for s in sel if s["name"] == n["replaces"])
            ctrl = control + [m for m in set_names if m != lower["mcp_name"]]
            out.append(request("上位に替えた場合_" + n["name"],
                               "下位 %s を上位に替えた場合（下位を抜いて測る）" % n["replaces"], ctrl, [n["mcp_name"]]))
        elif n["measure_case"] == "選択を替えた場合":
            drop = set(s["mcp_name"] for s in sel if s["name"] in n["replaces_all"])
            ctrl = control + [m for m in set_names if m not in drop]
            out.append(request("選択を替えた場合_" + n["name"],
                               "選択式の金で %s の代わりに選んだ場合（%s を抜いて測る）" % (n["replaces"], n["replaces"]),
                               ctrl, [n["mcp_name"]]))
    for k, s in enumerate(sel):
        out.append(request("積み上げ%d_%s" % (k + 1, s["name"]), "組の合計の秒数（%d 番目を足す）" % (k + 1),
                           control + set_names[:k], [s["mcp_name"]]))
    return out


# ---------------------------------------------------------------------------
# 前の回との比較・出力
# ---------------------------------------------------------------------------

def compare_prev(result, prev):
    """前の回の結果の JSON と組を比べる。"""
    now = [s["name"] for s in result["selected"]]
    before = [s["name"] for s in prev.get("selected", [])]
    added = [n for n in now if n not in before]
    removed = [n for n in before if n not in now]
    return {"prev_round": prev.get("round"), "changed": bool(added or removed), "added": added, "removed": removed}


def fmt_score(v):
    """点数の表示。"""
    return "未計測" if v is None else "%.4f" % v


def fmt_ci(lo, hi):
    """CI95 の表示。"""
    if lo is None or hi is None:
        return "—"
    return "%.4f〜%.4f" % (lo, hi)


def md_table(headers, rows):
    """Markdown の表。"""
    esc = lambda c: str(c).replace("|", "\\|")  # noqa: E731
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(esc(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def render_markdown(result):
    """結果を Markdown にする。"""
    out = ["# 取るスキルの組（第 %s 回）" % result["round"], ""]
    out.append("予算（想定 SP）: %d。「入れる」を先に入れ、残りを点数の高い順に、予算に入るものを全部取りました。" % result["budget"])
    out.append("")
    rows = []
    for i, s in enumerate(result["selected"], 1):
        how = "入れる: %s" % s["must_reason"] if s["must"] else "選んだ"
        sp = str(s["sp_paid"]) if not s["lower_paid"] else "%d（下位 %s の分を含む）" % (s["sp_paid"], s["lower_paid"])
        rows.append([i, s["name"], s["kind"] or "—", sp, fmt_score(s["score"]), fmt_ci(s["ci_low"], s["ci_high"]), how])
    out.append(md_table(["順", "スキル", "区分", "払う SP", "点数（秒）", "CI95", "入れ方"], rows) if rows else "（取るスキルがありません）")
    out.append("")
    out.append("- 必要 SP の合計 %d、残り %d（予算 %d）。足し算は uma-checker の下のバーの数字で確かめてください（バーの数字が正）。"
               % (result["total_sp"], result["remaining"], result["budget"]))
    out.append("- 点数の和 %.4f 秒。別々に測った秒数の和なので、重なりを含みません（まとめて測って確かめます）。" % result["score_sum"])
    out.append("- 継承固有 %d 個（上限 %d 個）。" % (result["inherit_count"], result["inherit_max"]))
    if result.get("premise_sp"):
        out.append("- 必要 SP の合計には、前提の進化スキルの元の金の SP %d を含みます（点数は 0。次の回の測り方には入れません）。"
                   % result["premise_sp"])
    for w in result["warnings"]:
        out.append("- 注意: " + w)
    cmp_ = result.get("compare")
    if cmp_:
        out.append("")
        if cmp_["changed"]:
            out.append("## 前の回（第 %s 回）から組が変わりました" % cmp_["prev_round"])
            out.append("- 増えた: %s" % ("、".join(cmp_["added"]) or "なし"))
            out.append("- 減った: %s" % ("、".join(cmp_["removed"]) or "なし"))
        else:
            out.append("## 前の回（第 %s 回）から組は変わりません" % cmp_["prev_round"])
    if result.get("choice_compare"):
        out.append("")
        out.append(render_choice_compare(result["choice_compare"]))
    out.append("")
    out.append("## 取らなかったスキル（次の回で「入れた場合」を測る対象）")
    if result["not_taken"]:
        rows = [[n["name"], n["kind"] or "—", n["sp"], fmt_score(n["score"]), fmt_ci(n["ci_low"], n["ci_high"]),
                 n["measure_case"] + (("（%s を抜く）" % n["replaces"]) if n["replaces"] else ""), n["reason"]]
                for n in result["not_taken"]]
        out.append(md_table(["スキル", "区分", "必要 SP", "点数（秒）", "CI95", "次の回の測り方", "取らなかったわけ"], rows))
    else:
        out.append("（なし）")
    if result["not_held"]:
        out.append("")
        out.append("## 持たないスキル（上位を取った系統の下位。次の回でも測らない）")
        out.append("\n".join("- %s: %s" % (n["name"], n["reason"]) for n in result["not_held"]))
    if result.get("measure_requests"):
        out.append("")
        out.append("## 次の回の測り方の入力（measure_skill_strength）")
        out.append("%d 本。`--out` で結果の JSON に、`--measure-dir` で 1 本 1 ファイルに書けます。先に estimate_only: true で時間の見込みを伝えます。"
                   % len(result["measure_requests"]))
        out.append("\n".join("- %s: %s" % (m["label"], m["purpose"]) for m in result["measure_requests"]))
    return "\n".join(out)


def render_choice_compare(compare):
    """選択式の金の比べ（選択肢ごとに組を選び直した点数の和）の Markdown。"""
    out = ["## 選択式の金の比べ（どれを選ぶかの案。決めるのは本人）", "",
           "グループごとに選択肢を1つに決め、ほかの選択肢を候補から外して、同じ取り方で組を選び直しました。"]
    rows = []
    for g in compare:
        for o in g["options"]:
            mark = "◀ 点数の和がいちばん大きい" if g["best"] and "・".join(o["names"]) == g["best"] else ""
            rows.append([g["group"], "・".join(o["names"]), "・".join(o["taken"]) or "組に入らない",
                         "%.4f" % o["score_sum"], o["total_sp"], o["remaining"], mark])
    out.append("")
    out.append(md_table(["選択", "選択肢", "組に入ったもの", "点数の和（秒）", "必要 SP の合計", "残り", ""], rows))
    out.append("")
    out.append("- 点数の和は別々に測った秒数の和で、重なりを含みません。差が CI95 の幅より小さい選択肢どうしは、どちらが上とも言えません。"
               "上位の選択肢は、組をまとめて測る（積み上げ）と確かめられます。")
    out.append("- 選ばなかった選択肢の金の点数は、組の外で測った値（組に足したときに縮む秒数）か、選択を替えた場合に測った値です。")
    for g in compare:
        if not g["best"]:
            out.append("- %s: 点数の和がいちばん大きい選択肢が 1 つに決まりません。" % g["group"])
        for w in g["warnings"]:
            out.append("- 注意: " + w)
    return "\n".join(out)


def write_json(path, data):
    """JSON を UTF-8 で書く（フォルダが無ければ作る）。"""
    folder = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def safe_filename(text):
    """ファイル名に使えない文字を「_」にする。"""
    return "".join("_" if ch in '\\/:*?"<>|' else ch for ch in text)


def run(cands, budget, control_skills, base_request=None, prev=None, round_no=None,
        inherit_max=INHERIT_MAX):
    """選んで、前の回と比べ、次の回の測り方の入力まで作る。"""
    result = select(cands, budget, inherit_max)
    result["round"] = round_no if round_no is not None else ((prev.get("round") or 0) + 1 if prev else 1)
    result["control_skills"] = list(control_skills)
    if prev:
        result["compare"] = compare_prev(result, prev)
    result["choice_compare"] = compare_choices(cands, budget, inherit_max)
    result["measure_requests"] = build_requests(result, control_skills, base_request)
    return result


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    parser = uma_data.JaParser(prog="skill_loop.py", description="予算の中で、点数の高い順に取るスキルの組を選びます（段階2）。")
    parser.add_argument("candidates", help="候補の表（CSV か JSON）")
    parser.add_argument("--budget", type=int, help="想定 SP（JSON に budget があれば省略可）")
    parser.add_argument("--control-skill", action="append", default=[], metavar="名前",
                        help="段階1の対照のスキル（何回でも。JSON の control_skills や --base-request の control_skills でもよい）")
    parser.add_argument("--base-request", help="段階1の入力の JSON（course・uma・position_keep などを次の回の入力に引き継ぐ）")
    parser.add_argument("--style", help="脚質（逃げ・先行・差し・追込）。省略すると --base-request の uma.style。逃げ以外では危険回避などを必ず入れる決まりを使わない")
    parser.add_argument("--prev", help="前の回の結果の JSON（--out で書いたもの）。組が変わったかを出す")
    parser.add_argument("--round", type=int, help="回の番号（既定は前の回＋1、前が無ければ 1）")
    parser.add_argument("--inherit-max", type=int, default=INHERIT_MAX, help="継承固有の上限（既定 %d）" % INHERIT_MAX)
    parser.add_argument("--out", help="結果を JSON で書くパス")
    parser.add_argument("--measure-dir", help="次の回の入力を 1 本 1 ファイルで書くフォルダ")
    parser.add_argument("--json", action="store_true", help="表の代わりに JSON を画面に出す")
    args = parser.parse_args(argv)
    try:
        cands, extra = load_input(args.candidates)
        budget = args.budget if args.budget is not None else extra.get("budget")
        if budget is None:
            raise LoopError("予算（想定 SP）がありません。--budget を付けるか、JSON に budget を書いてください")
        base_request = None
        if args.base_request:
            try:
                base_request = json.loads(read_text(args.base_request))
            except (OSError, ValueError) as e:
                raise LoopError("--base-request が読めません（%s）" % e)
        limit_forced_to_nige(cands, args.style or extra.get("style") or ((base_request or {}).get("uma") or {}).get("style"))
        control = list(args.control_skill) or list(extra.get("control_skills") or [])
        if not control and base_request:
            control = list(base_request.get("control_skills") or [])
        prev = None
        if args.prev:
            try:
                prev = json.loads(read_text(args.prev))
            except (OSError, ValueError) as e:
                raise LoopError("--prev が読めません（%s）" % e)
        result = run(cands, int(budget), control, base_request, prev, args.round, args.inherit_max)
        written = []
        if args.out:
            write_json(args.out, result)
            written.append(args.out)
        if args.measure_dir:
            index = []
            for i, m in enumerate(result["measure_requests"], 1):
                path = os.path.join(args.measure_dir, "回%s_%02d_%s.json" % (result["round"], i, safe_filename(m["label"])))
                write_json(path, m["request"])
                index.append({"file": os.path.basename(path), "label": m["label"], "purpose": m["purpose"]})
            write_json(os.path.join(args.measure_dir, "回%s_一覧.json" % result["round"]), index)
            written.append("%s（%d 本と 一覧）" % (args.measure_dir, len(index)))
    except (LoopError, uma_data.DataError) as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(result))
        if written:
            print()
            print("書いたもの: " + "、".join(written))
    return 0


if __name__ == "__main__":
    sys.exit(main())
