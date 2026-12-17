#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""親（因子）の組の継承率・おすすめのサポカ・レンタルのおすすめを計算する（factor-plan スキルが使う）。

使い方（リポジトリの直下で実行する）:
    python scripts/factor_plan.py fetch-sheet [--tab <名前>]   サーバーの因子一覧シートのタブを CSV で取ってくる
    python scripts/factor_plan.py check-sheet <CSV>...          因子一覧シートの CSV を読めるか確かめ、個体の一覧を出す
    python scripts/factor_plan.py check-inventory <CSV>...      在庫の CSV の個体の一覧を出す
    python scripts/factor_plan.py run <入力.json>               継承率の表・サポカ提案・レンタルのおすすめを出す

計算（factor-plan の SKILL.md にも同じ説明がある。値を変えるときは両方を直す）:
    - 継承1回で、ある実体（6枠のどれかの1つの因子）が発動する確率
        p = 基礎継承率[種類][★] × (100 + 相性アビリティなら 10 + 枠の相性値) / 100   （1 を超えたら 1 で止める）
      枠は 親1・祖1・祖2・親2・祖3・祖4 の6つ。親と祖の違いは枠の相性値だけ。
      ただし親の本人の枠（親1・親2）の緑因子（その親の固有スキル＝継承固有）は抽選ではなく、育成開始時に確定
      （p = 1。ヒント Lv ＝ その親の緑の★。2026-12-16 ユーザー）。祖（祖1〜祖4）の緑は今までどおり抽選。
    - 継承は育成中に2回。2回も実体どうしも独立として扱う:
        P(そのスキルを1回も継承できない) = Π_e (1 − p_e)^2   （そのスキルを与える全実体 e）
      ゲームでは各回に2パターンから1つを選べるので、この値は選択を含まない控えめな値（実際より継承しにくく出る）。
    - おすすめのサポカの点数 = Σ_{s: 因子化要件 ∩ そのサポカのスキル欄} P_miss(s) × 点数(s)
      スキル欄の金は、その直接の下位の白（umasim の同じ group で id がいちばん小さい白。◎ があれば ◎）として数える
      （金のヒントで下位の白も取れるため。重みは gold_lower_weight、既定 1）。金と下位を両方持つカードでは1回だけ数える。
      チャンミ・LoH（因子化要件）でも技能試験（全スキルの点の CSV。前提の編成で取れる行は外してある）でも同じ式。
    - レンタルの差分 = Σ_s 点数(s) × (P_miss(今の組) − P_miss(その個体を入れた組))
    - 因子周回のデッキの案（farm）: 周回で取ったスキルは、その系統の白因子（○の名前）として親に付く見込みがある。
        系統の値 = 点数(○) × P_miss(今の組・○) × 白因子が付く確率
        白因子が付く確率 = 基礎率 × 1.1^(周回の親と祖6人のうち、その因子を持つ人数)（1 で止める）
        基礎率: その周回で取れるいちばん上の形で決まる。○（白）20%・◎ 25%（○を持っていないと取れない）・金 40%
      （2026-12-17 ユーザー）。金は、ヒントがあれば取れるとみなす（下位のヒントが要るかは未確認）。
      元の umasim のサポカのデータには金スキルが無い（連続イベントの金など）ので、サポカの金は本人が card_extra_skills で渡す。
      サポカを1枚ずつ足して、系統の値の合計の増え方が最大のカードを選ぶ（貪欲）。周回の育成ウマ娘は、
      デッキに足したときの増え方（所持スキル＝いちばん上のレアリティ・覚醒Lv）の順。凸によるヒントの出やすさ・相性値・
      適性・SP の予算は見ない。参考にしたのはユーザーのツール集の「因子スコア計算機」の考え方だけで、シートの表や値は
      使わない（2026-12-17 ユーザー）。
    - 点数を付けるのは因子化要件のスキルだけ。本育成のデッキで取れるスキルは、既定で点数から外す。
    - 因子（個体）の点数（★で数える） = Σ_{その個体の因子 f（本人＋祖2人）} 点数(f) × (★_f + [名前に「シナリオ」があり★3なら 1])
      ユーザーの因子 Bot の評価点と同じ式（2026-12-17 ユーザー）。点数は要件の表（技能試験なら全スキルの点の CSV）から引き、
      Bot の表の値は使わない（その値は特定のキャラの適性で減衰しているため、式だけ参照する）。緑（継承固有）は数えない。

決まり:
    - 相性値と相性アビリティは本人から聞く（ゲームの継承画面か、見る用さんの相性値計算シートの本人のコピー）。
      このスクリプトは値を推測しない。入力に無い枠は 0 として計算し、そう表示する。
    - ヒント Lv の分布は、本人のコピーから読んだときだけ入力で渡す（リポジトリに数値を書かない）。
    - サーバーの因子一覧シートの URL は公開リポジトリに書かない。手元の inventory/server-sheet.local.json に置く。
    - Python 3.9 以上、標準ライブラリだけ。サポカのスキル欄は umasim（mee1080、AGPL-3.0）のデータを uma_data.py で読む。
"""

import argparse
import csv
import io
import json
import os
import re
import sys
import unicodedata
import urllib.request
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py
import uma_checker_csv  # noqa: E402  同じフォルダの uma_checker_csv.py

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

# 一般に知られている基礎継承率（%）。種類 → ★ → 値。青は未確認なので入れない（スキルを与えないので計算にも使わない）
BASE_RATE = {
    "白": {1: 3, 2: 6, 3: 9},
    "緑": {1: 5, 2: 10, 3: 15},
    "赤": {1: 1, 2: 3, 3: 5},
    "レース": {1: 1, 2: 2, 3: 3},
}
# 白と同じ値の種類・赤と同じ値の種類
BASE_RATE["シナリオ"] = BASE_RATE["白"]
BASE_RATE["隠し"] = BASE_RATE["白"]
BASE_RATE["遺伝子"] = BASE_RATE["赤"]

# 周回で取ったスキルが白因子になる基礎率（取れるいちばん上の形ごと。2026-12-17 ユーザー）
FACTOR_RATE = {"白": 0.20, "◎": 0.25, "金": 0.40}
# 周回の親と祖（6人）のうち、同じ因子を持つ1人につき掛ける倍率（2026-12-17 ユーザー。複利）
FACTOR_ANCESTOR_BONUS = 1.1

# 相性アビリティがあるときに足す値
ABILITY_BONUS = 10

# 継承の回数（育成中）
INHERIT_TIMES = 2

# 育成開始時に確定でヒントがもらえる枠の緑因子（その親の固有スキル＝継承固有）。
# 2026-12-16 ユーザー（前の因子プランナーの決めと同じ）: 親2体の継承固有は開始時に確定で、ヒント Lv ＝ その親の緑の★（1〜3）。
# さらに育成中2回の継承の抽選で Lv が足されることがある（上限5）。祖4体の緑は2回の抽選で来たときだけ。
CONFIRMED_SLOTS = ("親1", "親2")
CONFIRMED_TYPE = "緑"

# 6枠。前の3つが1人目の親（本人・その親1・その親2）、後ろの3つが2人目の親
SLOTS = ["親1", "祖1", "祖2", "親2", "祖3", "祖4"]
PARENT_SLOTS = {"A": ("親1", "祖1", "祖2"), "B": ("親2", "祖3", "祖4")}

# 因子一覧シートの A 列の見出し（行番号は決め打ちせず、この文字で始まる行を探す）
SHEET_LABELS = ["見分け名", "キャラ", "登録者", "フレンドID", "確認日", "脚質", "青因子", "赤因子",
                "親1", "親2", "レンタル", "リンク", "メモ", "リストに無い因子"]

# 在庫の CSV の必須の列（docs/share/inventory-format.md）
INVENTORY_REQUIRED = ["個体ID", "キャラ", "位置", "種類", "因子", "星"]

# 手元の設定ファイルと、取ってきた CSV の置き場（どちらも inventory/ の下なので .gitignore で外れている）
SHEET_CONFIG = os.path.join("inventory", "server-sheet.local.json")
SHEET_DIR = os.path.join("inventory", "server-sheet")

# 確認日が古いとみなす日数の既定
DEFAULT_STALE_DAYS = 30


class PlanError(Exception):
    """入力の形が違うなど、利用者に知らせて止めるべきこと。メッセージに次にすることを含める。"""


# ---------------------------------------------------------------------------
# 名前と因子
# ---------------------------------------------------------------------------

def skill_key(name):
    """スキル名・因子名を突き合わせるためのキー（全角半角・大小・空白・「（継承）」の違いをそろえる）。"""
    text = unicodedata.normalize("NFKC", name or "").casefold()
    text = re.sub(r"\(継承\)$", "", text.strip())
    return re.sub(r"\s+", "", text)


def make_factor(name, ftype, stars, note=""):
    """因子1つ（名前・種類・★）。"""
    return {"name": name.strip(), "type": ftype, "stars": stars, "note": note}


def parse_stars(value):
    """「3」「★3」などから 1〜3 の★を取り出す。無ければ None。"""
    match = re.search(r"([1-3])", unicodedata.normalize("NFKC", value or ""))
    return int(match.group(1)) if match else None


def parse_star_items(text):
    """「スピード★3」「〇〇★2、△△★1」の形を [(名前, ★)] にする。"""
    text = unicodedata.normalize("NFKC", text or "")
    return [(m.group(1).strip(), int(m.group(2)))
            for m in re.finditer(r"([^,、;；/\n★]+?)\s*★\s*([1-3])", text) if m.group(1).strip()]


def sheet_type(value):
    """因子一覧シートの B 列（種類）を、基礎継承率の表の種類にそろえる。"""
    text = unicodedata.normalize("NFKC", value or "").strip()
    if text.startswith("緑"):
        return "緑"
    if text.startswith("白(シナリオ"):
        return "シナリオ"
    if text.startswith("白"):
        return "白"
    if text.startswith("レース"):
        return "レース"
    return text or "不明"


def base_rate(ftype, stars):
    """基礎継承率（%）。表に無い種類・★なら None。"""
    return BASE_RATE.get(ftype, {}).get(stars)


# ---------------------------------------------------------------------------
# 因子一覧シート（サーバーの共有のスプレッドシート）の CSV
# ---------------------------------------------------------------------------

def _cell(row, index):
    """行の index 番目の文字（無ければ空）。"""
    return row[index].strip() if index < len(row) and row[index] is not None else ""


def parse_rental(value):
    """レンタルの欄。TRUE → True、FALSE → False、空・ほか → None（貸せるか未確認）。"""
    text = (value or "").strip().upper()
    if text in ("TRUE", "はい"):
        return True
    if text in ("FALSE", "いいえ"):
        return False
    return None


def parse_sheet_text(text, source):
    """因子一覧シートのタブの CSV を読み、個体のリストを返す（親1・親2 は同じタブの見分け名で引く）。

    列＝1体。A 列＝見出し・因子名、B 列＝補足・種類、C 列から右が個体。見出しの行は A 列の文字で探し、
    「━ 緑・白因子」の行の次から下を因子の行として読む。
    """
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿"))))
    labels = {}
    factor_start = None
    for index, row in enumerate(rows):
        head = _cell(row, 0)
        if factor_start is None and (head.startswith("━") or "緑・白因子" in head):
            factor_start = index + 1
            break
        for label in SHEET_LABELS:
            # 「親1」と「親10」のような食い違いを避けるため、見出しの後ろは区切りか終わりだけを許す
            if label not in labels and re.match(re.escape(label) + r"($|[\s（(：:｜|])", head):
                labels[label] = index
                break
    if "見分け名" not in labels or factor_start is None:
        raise PlanError(
            "%s: 因子一覧シートの形として読めません（A 列に「見分け名」と「━ 緑・白因子」の行が要ります）。"
            "タブの CSV か確かめてください。" % source)
    name_row = rows[labels["見分け名"]]
    width = max(len(r) for r in rows)
    individuals = []
    for col in range(2, width):
        label = _cell(name_row, col)
        if not label:
            continue

        def meta(key, _col=col):
            return _cell(rows[labels[key]], _col) if key in labels else ""

        own = []
        for row in rows[factor_start:]:
            fname = _cell(row, 0)
            stars = parse_stars(_cell(row, col))
            if fname and stars:
                own.append(make_factor(fname, sheet_type(_cell(row, 1)), stars))
        for fname, stars in parse_star_items(meta("リストに無い因子")):
            own.append(make_factor(fname, "白", stars, "リストに無い因子の欄から（種類は白とみなした）"))
        blue = parse_star_items(meta("青因子"))
        red = parse_star_items(meta("赤因子"))
        for fname, stars in blue:
            own.append(make_factor(fname, "青", stars))
        for fname, stars in red:
            own.append(make_factor(fname, "赤", stars))
        individuals.append({
            "key": "%s:%s" % (source, label),
            "label": label,
            "origin": "サーバーの因子一覧",
            "source": source,
            "chara": meta("キャラ"),
            "own": own,
            "parent_labels": [meta("親1"), meta("親2")],
            "parents": [None, None],
            "registrant": meta("登録者"),
            "friend_id": meta("フレンドID"),
            "checked": meta("確認日"),
            "style": meta("脚質"),
            "blue": meta("青因子"),
            "red": meta("赤因子"),
            "rental": parse_rental(meta("レンタル")),
            "link": meta("リンク"),
            "memo": meta("メモ"),
        })
    by_label = {i["label"]: i for i in individuals}
    for ind in individuals:
        notes = []
        for k, plabel in enumerate(ind["parent_labels"]):
            if not plabel:
                notes.append("親%d が空欄" % (k + 1))
                continue
            parent = by_label.get(plabel)
            if parent is None:
                notes.append("親%d「%s」が同じタブに無い" % (k + 1, plabel))
                continue
            # 祖として継承に出るのは、その親の本人の因子だけ
            ind["parents"][k] = list(parent["own"])
        ind["parent_note"] = "・".join(notes)
    return individuals


# ---------------------------------------------------------------------------
# 在庫の CSV（docs/share/inventory-format.md）
# ---------------------------------------------------------------------------

def parse_inventory_text(text, source):
    """在庫の CSV を読み、個体（ファイル＋個体ID）ごとにまとめて返す。"""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    fields = [f.strip() for f in (reader.fieldnames or [])]
    missing = [c for c in INVENTORY_REQUIRED if c not in fields]
    if missing:
        raise PlanError("%s: 在庫の列が足りません（%s）。docs/share/inventory-format.md の形か確かめてください。"
                        % (source, "・".join(missing)))
    by_id = {}
    order = []
    for row in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        ident = row.get("個体ID", "")
        if not ident:
            continue
        ind = by_id.get(ident)
        if ind is None:
            ind = {
                "key": "%s:%s" % (source, ident),
                "label": ident,
                "origin": "在庫",
                "source": source,
                "chara": row.get("キャラ", ""),
                "own": [],
                # 在庫では親の見分け名の代わりに「位置のキャラ」を入れる（下で埋める）
                "parent_labels": ["", ""],
                "parents": [None, None],
                "registrant": row.get("登録者", ""),
                "friend_id": row.get("フレンドID", ""),
                "checked": row.get("確認日", ""),
                "style": "",
                "blue": "",
                "red": "",
                "rental": None,
                "link": row.get("リンク", ""),
                "memo": row.get("メモ", ""),
                "parent_note": "",
            }
            by_id[ident] = ind
            order.append(ident)
        stars = parse_stars(row.get("星", ""))
        if not stars:
            continue
        ftype = row.get("種類", "")
        factor = make_factor(row.get("因子", ""), ftype, stars)
        place = row.get("位置", "")
        if place == "本人":
            ind["own"].append(factor)
        elif place in ("親1", "親2"):
            k = 0 if place == "親1" else 1
            if ind["parents"][k] is None:
                ind["parents"][k] = []
            ind["parents"][k].append(factor)
            if row.get("位置のキャラ"):
                ind["parent_labels"][k] = row["位置のキャラ"]
        if row.get("確認日") and row["確認日"] > ind["checked"]:
            ind["checked"] = row["確認日"]
    individuals = [by_id[i] for i in order]
    for ind in individuals:
        notes = ["親%d の行が無い" % (k + 1) for k in range(2) if ind["parents"][k] is None]
        ind["parent_note"] = "・".join(notes)
    return individuals


# ---------------------------------------------------------------------------
# 要件（因子化要件のスキルと点数）
# ---------------------------------------------------------------------------

def _to_float(value):
    """「0.123」「0.12秒」などを数にする。読めなければ None。"""
    match = re.search(r"-?\d+(?:\.\d+)?", unicodedata.normalize("NFKC", value or ""))
    return float(match.group(0)) if match else None


# 技能試験の全スキルの点の CSV で「育成で取れる」を示す列の名前（前の名前「デッキ」も読む）。
# 「取れる」は前提の編成（サポカ6枚・育成ウマ娘・シナリオ）で取れるかで、全サポカのどれかで取れるかではない（2026-12-17 ユーザー）
OWN_SOURCE_COLS = ("育成で取れる", "デッキ")
# 全スキルの点の CSV で、すべてのシナリオ因子にまとめて点数を付ける行の名前（★で数える点数にだけ使う）
SCENARIO_ROW = "シナリオ因子"
GOLD_REASON = "金は因子で継承できない（サポカ提案では、金のヒントを下位の白として数える）"
OWN_SOURCE_REASON = "前提の編成（サポカ6枚・育成ウマ娘・シナリオ）で取れる（因子では点数にしない）"


def _is_deck_mark(value):
    """「育成で取れる」の列の印（○・◯・はい・true・1）を真にする。空や×は偽。"""
    v = unicodedata.normalize("NFKC", value or "").strip().lower()
    return v in ("○", "◯", "〇", "o", "はい", "yes", "true", "1")


def parse_requirements_csv(text):
    """「スキル（またはスキル名）,点数[,点数の出どころ][,育成で取れる]」の CSV を読む。

    技能試験では、育成ウマ娘とサポカを決めたあと、見る用さんのシートの「技能試験」の点を全スキルぶん並べた
    CSV をこの形で渡す（2026-12-17 ユーザー「技能試験に因子化要件は必要ない」）。サポカ・育成ウマ娘・シナリオで
    取れるスキルは「育成で取れる」の列に ○ を付けて示し、因子の点数からは外す（2026-12-17 ユーザー「サポカと
    育成ウマ娘とシナリオから取れるスキルに関しては、因子側では点数にしない」）。
    """
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    fields = [f.strip() for f in (reader.fieldnames or [])]
    name_col = "スキル" if "スキル" in fields else ("スキル名" if "スキル名" in fields else None)
    if name_col is None or "点数" not in fields:
        raise PlanError("要件の CSV には「スキル」（または「スキル名」）と「点数」の列が要ります。")
    reqs = []
    for row in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        if row.get(name_col):
            req = {"skill": row[name_col], "score": _to_float(row.get("点数", "")),
                   "score_from": row.get("点数の出どころ", "")}
            # 「育成で取れる」の列があるときだけ印を持たせる（無い CSV では従来どおり deck_csv だけで決まる）
            own_col = next((c for c in OWN_SOURCE_COLS if c in fields), None)
            if own_col:
                req["own_source"] = _is_deck_mark(row.get(own_col, ""))
            reqs.append(req)
    return reqs


def parse_requirements_md(text):
    """factor-req の記録（Markdown）の「因子化要件」の表を読む。

    見出しに「スキル」と「点数」を含む最初の表を使う。「組に足したときに縮む秒数」に数があればそれを点数にし、
    無ければ「点数」の列を使う。
    """
    lines = [l.strip() for l in text.splitlines()]
    for index, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        name_idx = next((i for i, c in enumerate(cols) if c.startswith("スキル")), None)
        score_idx = next((i for i, c in enumerate(cols) if c.startswith("点数")), None)
        if name_idx is None or score_idx is None:
            continue
        added_idx = next((i for i, c in enumerate(cols) if "組に足した" in c), None)
        reqs = []
        for body in lines[index + 1:]:
            if not body.startswith("|"):
                break
            cells = [c.strip() for c in body.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
                continue
            cells += [""] * len(cols)
            name = cells[name_idx]
            if not name:
                continue
            added = _to_float(cells[added_idx]) if added_idx is not None else None
            if added is not None:
                reqs.append({"skill": name, "score": added, "score_from": "組に足したときに縮む秒数"})
            else:
                reqs.append({"skill": name, "score": _to_float(cells[score_idx]), "score_from": cols[score_idx]})
        return reqs
    raise PlanError("要件の記録に、見出しに「スキル」と「点数」を含む表が見つかりません。")


def load_requirements(spec, root):
    """入力の requirements（ファイルのパスか、{"skill","score"} のリスト）を読む。"""
    if isinstance(spec, list):
        return [dict({"skill": r["skill"], "score": r.get("score"), "score_from": r.get("score_from", "")},
                     **({"own_source": bool(r["own_source"])} if "own_source" in r else {})) for r in spec]
    path = resolve(root, spec)
    text = read_text(path)
    if path.lower().endswith(".csv"):
        return parse_requirements_csv(text)
    return parse_requirements_md(text)


# ---------------------------------------------------------------------------
# 継承の計算
# ---------------------------------------------------------------------------

def is_confirmed(slot, ftype):
    """育成開始時に確定でヒントがもらえる実体か（親の本人の枠の緑因子）。"""
    return slot in CONFIRMED_SLOTS and ftype == CONFIRMED_TYPE


def entity_probability(ftype, stars, affinity, ability):
    """継承1回で、その実体が発動する確率と、1 で止めたかどうか。基礎継承率が無ければ (None, False)。"""
    base = base_rate(ftype, stars)
    if base is None:
        return None, False
    p = base / 100.0 * (100 + (ABILITY_BONUS if ability else 0) + affinity) / 100.0
    if p > 1:
        return 1.0, True
    return max(p, 0.0), False


def pair_slots(parent_a, parent_b):
    """親の組を6枠の因子のリストにする（親が無い枠・祖が分からない枠は空）。"""
    slots = {s: [] for s in SLOTS}
    for parent, names in ((parent_a, PARENT_SLOTS["A"]), (parent_b, PARENT_SLOTS["B"])):
        if parent is None:
            continue
        slots[names[0]] = list(parent["own"])
        for k in range(2):
            slots[names[k + 1]] = list(parent["parents"][k] or [])
    return slots


def skill_inheritance(slots, key, affinity, ability):
    """そのスキル（キー）を与える実体と、1回以上継承できる確率・継承できない確率。"""
    givers = []
    miss = 1.0
    for slot in SLOTS:
        for factor in slots[slot]:
            if skill_key(factor["name"]) != key:
                continue
            confirmed = is_confirmed(slot, factor["type"])
            if confirmed:
                # 親の緑（継承固有）は開始時に確定。相性値・抽選は関係しない（ヒント Lv は★）
                p, capped = 1.0, False
            else:
                p, capped = entity_probability(factor["type"], factor["stars"], affinity.get(slot, 0), slot in ability)
            givers.append({"slot": slot, "name": factor["name"], "type": factor["type"], "stars": factor["stars"],
                           "p": p, "capped": capped, "confirmed": confirmed, "note": factor.get("note", "")})
            if p is not None:
                miss *= (1 - p) ** INHERIT_TIMES
    return {"givers": givers, "p_miss": miss, "p_any": 1 - miss}


def inheritance_table(slots, reqs, affinity, ability):
    """点数を付ける要件ごとの継承の表（キー → 結果）。"""
    return {r["key"]: skill_inheritance(slots, r["key"], affinity, ability) for r in reqs}


def expected_hint_level(distribution):
    """ヒント Lv の分布（{"1": 件数, ...}）から期待値を出す。無い・空なら None。"""
    if not distribution:
        return None
    counts = distribution.get("counts", distribution)
    total = 0
    weighted = 0
    for level, count in counts.items():
        lv = _to_float(str(level))
        if lv is None:
            continue
        total += count
        weighted += lv * count
    return weighted / total if total else None


# ---------------------------------------------------------------------------
# サポカ提案とレンタルのおすすめ
# ---------------------------------------------------------------------------

def card_level(card, limit_break):
    """そのサポカの、指定の凸（無ければ最大の凸）の行。"""
    levels = card["levels"]
    if limit_break is not None:
        for level in levels:
            if level["limit_break"] == limit_break:
                return level
    return levels[-1]


def gold_lower_map(skills):
    """金（rare）のスキル名のキー → 直接の下位の白のスキル名。
    umasim の skill_data は金と下位の白が同じ group を持ち、id の末尾が ◎＝1・○＝2・金＝1 か 4 になっている。
    直接の下位は同じ group の白のうち id がいちばん小さいもの（◎ があれば ◎、無ければ ○）。
    参考にした見る用さんの技能試験シートの「下位スキル番号」と同じ対応（右回りの鬼 → 右回り◎、弧線のプロフェッサー → コーナー巧者○）。
    下位の白が無い金（大逃げなど）は入れない。"""
    normals = {}
    for sk in skills or []:
        if sk.get("rarity") == "normal" and sk.get("group") is not None:
            normals.setdefault(sk["group"], []).append(sk)
    out = {}
    for sk in skills or []:
        if sk.get("rarity") != "rare" or sk.get("group") not in normals:
            continue
        lower = min(normals[sk["group"]], key=lambda x: int(x["id"]))
        out[skill_key(sk["name"])] = lower["name"]
    return out


def suggest_cards(cards, reqs, table, owned, deck_ids, lower_map=None, gold_lower_weight=1.0, card_types=None):
    """サポカごとに Σ P_miss × 点数 を出し、高い順に並べる。
    lower_map: 金のキー → 下位の白の名前（gold_lower_map）。スキル欄の金は下位の白として gold_lower_weight 倍で数える。
    card_types: タイプで絞る（例 ["スピード", "賢さ"]）。None なら全タイプ。候補は持っているかを問わず全サポカ。"""
    req_by_key = {r["key"]: r for r in reqs}
    lower_map = lower_map or {}
    results = []
    for card in cards:
        if card_types and card["type"] not in card_types:
            continue
        cid = str(card["id"])
        lb = owned.get(cid)
        level = card_level(card, lb)
        matched = []
        for hint in level["hint_skills"]:
            key = skill_key(hint)
            weight, via = 1.0, ""
            if key not in req_by_key and key in lower_map:
                # 金のヒント: 金そのものは因子で継承できないので、下位の白の取りこぼしを補う分として数える
                via, key, weight = hint, skill_key(lower_map[key]), gold_lower_weight
            req = req_by_key.get(key)
            if req is None:
                continue
            same = [m for m in matched if m["key"] == key]
            if same:
                # 金と下位を両方持つカードは1回だけ数える（重みの大きい方、同じなら下位そのものを残す）
                if weight > same[0]["weight"] or (weight == same[0]["weight"] and same[0]["via"] and not via):
                    matched.remove(same[0])
                else:
                    continue
            p_miss = table[key]["p_miss"]
            matched.append({"key": key, "skill": req["skill"], "score": req["score"], "p_miss": p_miss,
                            "weight": weight, "via": via, "value": weight * p_miss * req["score"]})
        if not matched:
            continue
        matched.sort(key=lambda m: -m["value"])
        results.append({
            "card_id": cid, "name": card["name"], "type": card["type"], "rarity": card["rarity_label"],
            "limit_break": level["limit_break"], "lb_from": "持っている凸" if lb is not None else "最大の凸",
            "owned": cid in owned, "in_deck": cid in deck_ids,
            "score": sum(m["value"] for m in matched), "matched": matched,
        })
    # 点数が同じなら、持っているカード → レア度の高い順 → ID の順
    rarity_order = {"SSR": 0, "SR": 1, "R": 2}
    results.sort(key=lambda r: (-round(r["score"], 12), not r["owned"], rarity_order.get(r["rarity"], 3), r["card_id"]))
    return results


def star_scores(individuals, reqs, scenario_score=None):
    """因子（個体）ごとの Σ 点数 × ★（シナリオ因子の★3は4として数える）。高い順。
    ユーザーの因子 Bot の評価点（管理用シートの数式）と同じ式。点数は reqs（点数を付ける要件）から引く。
    緑（継承固有）は数えない（Bot の表でも 0 点）。祖が引けていない個体は本人の因子だけで数える。
    scenario_score: 名前ごとの行が無いシナリオ因子に使う点数（CSV の「シナリオ因子」の行。2026-12-17 ユーザー「288 で数える」）。"""
    score_by_key = {r["key"]: r for r in reqs}
    results = []
    for ind in individuals:
        sources = [("本人", ind["own"])] + [("祖%d" % (k + 1), p) for k, p in enumerate(ind["parents"]) if p]
        parts = []
        own_total = 0.0
        total = 0.0
        for who, factors in sources:
            for f in factors:
                if f["type"] == "緑":
                    continue
                is_scenario = "シナリオ" in f["name"] or f["type"] == "シナリオ"
                req = score_by_key.get(skill_key(f["name"]))
                if req is None and is_scenario and scenario_score:
                    req = {"skill": f["name"], "score": scenario_score}
                if req is None or not f["stars"]:
                    continue
                # 名前に「シナリオ」が入る因子は★3を4として数える（Bot の式と同じ）
                mult = f["stars"] + (1 if is_scenario and f["stars"] == 3 else 0)
                value = req["score"] * mult
                total += value
                if who == "本人":
                    own_total += value
                parts.append({"who": who, "skill": req["skill"], "stars": f["stars"], "mult": mult, "value": value})
        parts.sort(key=lambda x: -x["value"])
        results.append({"candidate": ind, "score": round(total, 2), "own_score": round(own_total, 2),
                        "grandparents_found": all(ind["parents"]), "parts": parts})
    results.sort(key=lambda r: (-r["score"], r["candidate"]["key"]))
    return results


def _skill_keys(names, req_by_key, lower_map, gold_lower_weight):
    """スキル名の並び → {要件のキー: (重み, 金の名前か "")}。金は下位の白に読み替え、同じキーは重みの大きい方（同じなら下位そのもの）。"""
    out = {}
    for name in names:
        key = skill_key(name)
        weight, via = 1.0, ""
        if key not in req_by_key and key in lower_map:
            via, key, weight = name, skill_key(lower_map[key]), gold_lower_weight
        if key not in req_by_key:
            continue
        old = out.get(key)
        if old is None or weight > old[0] or (weight == old[0] and old[1] and not via):
            out[key] = (weight, via)
    return out


def _find_card(cards, ref):
    """サポカを ID か名前（完全一致）で探す。"""
    ref = str(ref)
    for card in cards:
        if str(card["id"]) == ref or card["name"] == ref:
            return card
    raise PlanError("farm の fixed にある「%s」がサポカに見つかりません。uma_data.py search card で ID か正式名を確かめてください。" % ref)


def add_card_extra_skills(cards, extra):
    """サポカのスキル欄に、本人が入れたスキルを足した写しを返す（元の cards は変えない）。
    元の umasim（mee1080）のサポカのデータには金スキル（連続イベントなど）が入っていないので、
    取れる金はゲーム画面などで本人が確かめて card_extra_skills（{"ID か正式名": ["スキル名", ...]}）で渡す。"""
    if not extra:
        return cards
    left = dict((str(k), list(v)) for k, v in extra.items())
    out = []
    for card in cards:
        add = left.pop(str(card["id"]), []) + left.pop(card["name"], [])
        if not add:
            out.append(card)
            continue
        levels = [dict(level, hint_skills=list(level["hint_skills"]) + [x for x in add if x not in level["hint_skills"]])
                  for level in card["levels"]]
        out.append(dict(card, levels=levels))
    if left:
        raise PlanError("card_extra_skills の「%s」がサポカに見つかりません。uma_data.py search card で ID か正式名を確かめてください。"
                        % "」「".join(left))
    return out


def lineage_map(skills):
    """スキル名のキー → (系統の○のスキル名, 形)。形は "白"・"◎"・"金"。
    umasim の skill_data は同じ系統の白（◎・○）と金が同じ group を持つ。系統の因子は ○（group の白のうち id がいちばん大きいもの）の名前。
    白が2つある group の、id の小さい白が ◎（○を持っていると取れる）。下位の白が無い金と、group の無いスキルは載せない
    （そのスキル自身を ○ として扱う）。"""
    normals = {}
    for sk in skills or []:
        if sk.get("rarity") == "normal" and sk.get("group") is not None:
            normals.setdefault(sk["group"], []).append(sk)
    out = {}
    for group, items in normals.items():
        base = max(items, key=lambda x: int(x["id"]))
        for sk in items:
            out[skill_key(sk["name"])] = (base["name"], "白" if sk is base else "◎")
    for sk in skills or []:
        if sk.get("rarity") == "rare" and sk.get("group") in normals:
            base = max(normals[sk["group"]], key=lambda x: int(x["id"]))
            out[skill_key(sk["name"])] = (base["name"], "金")
    return out


def _find_card(cards, ref):
    """サポカを ID か名前（完全一致）で探す。"""
    ref = str(ref)
    for card in cards:
        if str(card["id"]) == ref or card["name"] == ref:
            return card
    raise PlanError("farm の fixed にある「%s」がサポカに見つかりません。uma_data.py search card で ID か正式名を確かめてください。" % ref)


def ancestor_counts(farm_parent_a, farm_parent_b):
    """周回の親の組（親と祖の6人）で、因子（白・緑・シナリオなど名前で）を持つ人数。キー → 人数（1人1回）。"""
    counts = {}
    for slot, factors in pair_slots(farm_parent_a, farm_parent_b).items():
        for key in set(skill_key(f["name"]) for f in factors):
            counts[key] = counts.get(key, 0) + 1
    return counts


def farm_plan(cards, charas, reqs, table, owned, lineage, opts, ancestors=None):
    """因子周回のデッキ（貪欲に1枚ずつ）と、周回の育成ウマ娘の案。
    opts: size（枚数。既定 6）・fixed（先に入れるサポカの ID か名前）・owned_only（持っているサポカだけ）・
          card_types（タイプで絞る）・top（育成ウマ娘と残りの候補の数。既定 10）。
    ancestors: 周回の親と祖6人で、その因子を持つ人数（ancestor_counts）。無ければ 0 人。"""
    req_by_key = {r["key"]: r for r in reqs}
    ancestors = ancestors or {}
    size = int(opts.get("size", 6))
    top = int(opts.get("top", 10))
    types = opts.get("card_types")
    owned_only = bool(opts.get("owned_only"))

    def forms_of(names):
        """スキル名の並び → {系統の○のキー: {形: スキル名}}。点数の付く系統（○が要件にある）だけ。"""
        out = {}
        for name in names:
            base, form = lineage.get(skill_key(name), (name, "白"))
            bkey = skill_key(base)
            if bkey in req_by_key:
                out.setdefault(bkey, {}).setdefault(form, name)
        return out

    def merge(a, b):
        out = {k: dict(v) for k, v in a.items()}
        for k, v in b.items():
            for form, name in v.items():
                out.setdefault(k, {}).setdefault(form, name)
        return out

    def rate_of(bkey, forms):
        """その系統で取れるいちばん上の形の基礎率 × 1.1^人数。◎は○も取れるときだけ。"""
        if "金" in forms:
            form = "金"
        elif "◎" in forms and "白" in forms:
            form = "◎"
        elif "白" in forms:
            form = "白"
        else:
            return 0.0, None
        return min(1.0, FACTOR_RATE[form] * FACTOR_ANCESTOR_BONUS ** ancestors.get(bkey, 0)), form

    def value_of(bkey, forms):
        rate, form = rate_of(bkey, forms)
        r = req_by_key[bkey]
        return r["score"] * table[bkey]["p_miss"] * rate, rate, form

    def gain_of(have, extra):
        """have に extra を足したときの、系統の値の合計の増え方と、値が増えた系統。"""
        after = merge(have, extra)
        new = []
        total = 0.0
        for bkey, forms in after.items():
            v_new, rate, form = value_of(bkey, forms)
            v_old = value_of(bkey, have[bkey])[0] if bkey in have else 0.0
            if v_new - v_old > 1e-12:
                via = forms.get(form, "")
                new.append({"key": bkey, "skill": req_by_key[bkey]["skill"], "via": "" if form == "白" else via,
                            "form": form, "rate": rate, "value": v_new - v_old})
                total += v_new - v_old
        new.sort(key=lambda m: -m["value"])
        return total, new, after

    def card_entry(card, fixed=False):
        cid = str(card["id"])
        lb = owned.get(cid)
        level = card_level(card, lb)
        return {"card_id": cid, "name": card["name"], "type": card["type"], "rarity": card["rarity_label"],
                "limit_break": level["limit_break"], "lb_from": "持っている凸" if lb is not None else "最大の凸",
                "owned": cid in owned, "fixed": fixed, "forms": forms_of(level["hint_skills"])}

    rarity_order = {"SSR": 0, "SR": 1, "R": 2}

    def rank_key(entry, g):
        return (-round(g, 12), not entry["owned"], rarity_order.get(entry["rarity"], 3), entry["card_id"])

    pool = [card_entry(c) for c in cards
            if (not types or c["type"] in types) and (not owned_only or str(c["id"]) in owned)]
    have = {}
    picks = []
    for ref in opts.get("fixed") or []:
        entry = card_entry(_find_card(cards, ref), fixed=True)
        g, new, have = gain_of(have, entry["forms"])
        picks.append(dict(entry, gain=g, new=new))
    picked_ids = set(e["card_id"] for e in picks)
    while len(picks) < size:
        best = None
        for entry in pool:
            if entry["card_id"] in picked_ids:
                continue
            g, new, after = gain_of(have, entry["forms"])
            if g > 1e-12 and (best is None or rank_key(entry, g) < best[0]):
                best = (rank_key(entry, g), entry, g, new, after)
        if best is None:
            break
        _, entry, g, new, have = best
        picks.append(dict(entry, gain=g, new=new))
        picked_ids.add(entry["card_id"])
    # デッキができたあとに、まだ足せるカード（入れ替えの目安）
    alternatives = []
    for entry in pool:
        if entry["card_id"] in picked_ids:
            continue
        g, new, _ = gain_of(have, entry["forms"])
        if g > 1e-12:
            alternatives.append(dict(entry, gain=g, new=new))
    alternatives.sort(key=lambda e: rank_key(e, e["gain"]))
    # 周回の育成ウマ娘: 所持スキル（いちばん上のレアリティ・覚醒Lv）をデッキに足したときの増え方
    chara_rows = []
    for outfit in charas or []:
        if not outfit.get("variants"):
            continue
        variant = max(outfit["variants"], key=lambda v: (v["rarity"], v["rank"]))
        g, new, _ = gain_of(have, forms_of(variant["skills"]))
        if g > 1e-12:
            chara_rows.append({"name": outfit["name"], "gain": g, "new": new})
    chara_rows.sort(key=lambda r: (-round(r["gain"], 12), r["name"]))
    covered = sum(value_of(k, f)[0] for k, f in have.items())
    # 要件全体の上限の目安: どの系統も金（40%）で取れたときの値
    ceiling = sum(r["score"] * table[r["key"]]["p_miss"] * min(1.0, FACTOR_RATE["金"] * FACTOR_ANCESTOR_BONUS ** ancestors.get(r["key"], 0))
                  for r in reqs if r["score"] > 0)
    return {"picks": picks, "alternatives": alternatives[:top], "charas": chara_rows[:top],
            "covered_value": covered, "all_value": ceiling, "size": size,
            "ancestors_used": bool(ancestors)}


def total_value(reqs, table):
    """Σ 点数 × P_miss（取りこぼしの重み。小さいほど要件が埋まっている）。"""
    return sum(r["score"] * table[r["key"]]["p_miss"] for r in reqs)


def recommend_rentals(candidates, parent_a, parent_b, reqs, affinity, ability, candidate_affinity):
    """候補を1体ずつ2人目の親に入れ、Σ 点数 × (P_miss(今) − P_miss(入れた組)) を出して高い順に並べる。"""
    now_table = inheritance_table(pair_slots(parent_a, parent_b), reqs, affinity, ability)
    results = []
    for cand in candidates:
        if parent_a is not None and cand["key"] == parent_a["key"]:
            continue
        aff = dict(affinity)
        override = candidate_affinity.get(cand["key"])
        if override:
            aff.update({k: v for k, v in override.items() if k in PARENT_SLOTS["B"]})
        new_table = inheritance_table(pair_slots(parent_a, cand), reqs, aff, ability)
        improved = []
        for r in reqs:
            diff = now_table[r["key"]]["p_miss"] - new_table[r["key"]]["p_miss"]
            if abs(diff) > 1e-12:
                improved.append({"skill": r["skill"], "key": r["key"], "score": r["score"],
                                 "p_any_now": now_table[r["key"]]["p_any"], "p_any_new": new_table[r["key"]]["p_any"],
                                 "value": r["score"] * diff})
        improved.sort(key=lambda m: -m["value"])
        results.append({"candidate": cand, "gain": sum(m["value"] for m in improved), "improved": improved,
                        "table": new_table, "affinity_used": aff, "affinity_from_candidate": bool(override)})
    results.sort(key=lambda r: (-r["gain"], r["candidate"]["key"]))
    return results, now_table


def candidate_group(cand):
    """レンタルの候補の欄の分け方。"""
    if cand["origin"] == "在庫":
        return "自分の在庫"
    if cand["rental"] is True:
        return "貸せる"
    if cand["rental"] is None:
        return "貸せるか未確認"
    return "貸さない"


def stale_note(checked, today, stale_days):
    """確認日が古い・読めないときの印。"""
    if not checked:
        return "確認日なし"
    text = checked.replace("/", "-")
    try:
        day = datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError:
        return "確認日が読めない"
    if (today - day).days > stale_days:
        return "確認日が古い（%d 日前）" % (today - day).days
    return ""


# ---------------------------------------------------------------------------
# 入出力の下回り
# ---------------------------------------------------------------------------

def resolve(root, path):
    """リポジトリの直下からの相対パスを絶対パスにする。"""
    return path if os.path.isabs(path) else os.path.join(root, path)


def read_text(path):
    """UTF-8（BOM 付きも可）で読む。"""
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as e:
        raise PlanError("ファイルが読めません（%s）: %s" % (path, e))
    except UnicodeDecodeError:
        raise PlanError("UTF-8 として読めません（%s）。" % path)


def load_individuals(root, inventory_paths, sheet_paths):
    """在庫と因子一覧シートの CSV を読み、個体のリストを返す。"""
    individuals = []
    for path in inventory_paths:
        individuals += parse_inventory_text(read_text(resolve(root, path)), os.path.basename(path))
    for path in sheet_paths:
        individuals += parse_sheet_text(read_text(resolve(root, path)), os.path.splitext(os.path.basename(path))[0])
    return individuals


def export_url(url):
    """タブの URL（…/spreadsheets/d/<ID>/edit#gid=<GID>）から、認証なしの CSV 書き出しの URL を作る。"""
    match = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", url or "")
    if not match:
        raise PlanError("スプレッドシートの URL として読めません。Discord の📋スレッドの最初の投稿のリンクを貼ってください。")
    gid = re.search(r"[#&?]gid=(\d+)", url)
    if not gid:
        raise PlanError("URL にタブの番号（gid=…）がありません。タブを開いた状態の URL を貼ってください。")
    return "https://docs.google.com/spreadsheets/d/%s/export?format=csv&gid=%s" % (match.group(1), gid.group(1))


def http_get_text(url):
    """URL の中身を UTF-8 の文字列で返す（取得に失敗したら PlanError）。"""
    request = urllib.request.Request(url, headers={"User-Agent": "fpf-uma-tools"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8-sig")
    except Exception as e:  # noqa: BLE001  通信の失敗はまとめて知らせる
        raise PlanError("因子一覧シートを取れませんでした（%s）。リンクが今も開けるか、本人に確かめてもらってください。" % e)


def safe_file_name(name):
    """タブの名前をファイル名に使える形にする。"""
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("_") or "tab"


def cmd_fetch_sheet(root, tab=None, fetcher=http_get_text, today=None):
    """手元の設定（inventory/server-sheet.local.json）のタブを CSV で取ってきて inventory/server-sheet/ に置く。"""
    config_path = resolve(root, SHEET_CONFIG)
    if not os.path.exists(config_path):
        raise PlanError(
            "手元の設定 %s がありません。Discord の📋スレッドの最初の投稿にあるタブのリンクを本人に貼ってもらい、"
            '{"tabs": [{"name": "タブの名前", "url": "リンク"}]} の形で作ってください（公開リポジトリには入りません）。'
            % SHEET_CONFIG)
    try:
        config = json.loads(read_text(config_path))
    except ValueError as e:
        raise PlanError("%s が JSON として読めません（%s）。" % (SHEET_CONFIG, e))
    tabs = config.get("tabs") or []
    if tab:
        tabs = [t for t in tabs if t.get("name") == tab]
        if not tabs:
            raise PlanError("%s に「%s」のタブがありません。" % (SHEET_CONFIG, tab))
    if not tabs:
        raise PlanError("%s にタブがありません。" % SHEET_CONFIG)
    out_dir = resolve(root, SHEET_DIR)
    os.makedirs(out_dir, exist_ok=True)
    fetched = []
    for t in tabs:
        text = fetcher(export_url(t.get("url", "")))
        individuals = parse_sheet_text(text, t.get("name", "tab"))
        path = os.path.join(out_dir, safe_file_name(t.get("name", "tab")) + ".csv")
        with io.open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        fetched.append({"name": t.get("name"), "file": os.path.relpath(path, root), "individuals": len(individuals)})
    info = {"fetched_on": (today or date.today()).isoformat(), "tabs": fetched}
    with io.open(os.path.join(out_dir, "_fetched.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return info


# ---------------------------------------------------------------------------
# 実行（run）
# ---------------------------------------------------------------------------

def _pct(value):
    """確率を % の文字列にする。"""
    return "" if value is None else "%.1f%%" % (value * 100)


def _givers_text(givers):
    """与える実体の一覧を「親1 白★3・祖2 白★1」の形にする。"""
    parts = []
    for g in givers:
        text = "%s %s★%d" % (g["slot"], g["type"], g["stars"])
        if g.get("confirmed"):
            text += "（開始時に確定・ヒント Lv%d）" % g["stars"]
        elif g["p"] is None:
            text += "（基礎継承率が無い種類）"
        elif g["capped"]:
            text += "（1 で止めた）"
        if g["note"]:
            text += "（%s）" % g["note"]
        parts.append(text)
    return "・".join(parts) or "なし"


def prepare(config, root, cards=None, skills=None, charas=None):
    """入力を読み、計算に使う形にそろえる。"""
    reqs_all = load_requirements(config["requirements"], root)
    if cards is None:
        if config.get("suggest_cards", True) or config.get("farm"):
            converted = uma_data.load_converted(root)
            cards = converted["cards"]
            if skills is None:
                skills = converted["skills"]
            if charas is None:
                charas = converted.get("charas", [])
        else:
            cards = []
    # 連続イベントの金など、umasim のスキル欄に無いスキルを本人の入力で足す
    cards = add_card_extra_skills(cards, config.get("card_extra_skills"))
    # 金（rare）は因子で継承できない（2026-12-16 ユーザー）。技能試験の全スキルの点の CSV に金があっても点数にしない
    rare_keys = set(skill_key(sk["name"]) for sk in skills or [] if sk.get("rarity") == "rare")
    deck_keys = set()
    deck_ids = set()
    if config.get("deck_csv"):
        parsed = uma_checker_csv.load(resolve(root, config["deck_csv"]), root)
        deck_keys = set(skill_key(s["name"]) for s in uma_checker_csv.deck_skills(parsed))
        deck_ids = set(str(s["card_id"]) for s in parsed["supports"] if s["card_id"])
    reqs, skipped = [], []
    seen = set()
    scenario_score = None
    for r in reqs_all:
        key = skill_key(r["skill"])
        if key == skill_key(SCENARIO_ROW):
            # 「シナリオ因子」の行は、名前ごとの行が無いシナリオ因子の点数（★で数える点数だけに使う。継承率の表には出さない）
            scenario_score = r["score"]
            continue
        if key in seen:
            skipped.append(dict(r, reason="同じスキルが2回ある"))
            continue
        seen.add(key)
        if r.get("own_source"):
            # 技能試験: サポカ・育成ウマ娘・シナリオで取れるスキルは、因子の点数にしない（2026-12-17 ユーザー）
            skipped.append(dict(r, reason=OWN_SOURCE_REASON))
        elif key in rare_keys:
            skipped.append(dict(r, reason=GOLD_REASON))
        elif r["score"] is None:
            skipped.append(dict(r, reason="点数が無い（未計測）"))
        elif r["score"] <= 0:
            skipped.append(dict(r, reason="点数が0以下"))
        else:
            # デッキで取れる（予算に入らず因子に回した）スキルも、継承率とレンタルの点数には入れる（2026-12-15 ユーザー）。
            # サポカ提案だけは、既定でこの印のスキルを外す（デッキで既にヒントがあるため）
            reqs.append(dict(r, key=key, deck=key in deck_keys))
    individuals = load_individuals(root, config.get("inventory", []), config.get("server_sheets", []))
    by_key = {i["key"]: i for i in individuals}

    def pick(name):
        if not config.get(name):
            return None
        if config[name] not in by_key:
            raise PlanError("%s の「%s」が在庫・因子一覧のどちらにもありません。check-inventory / check-sheet で"
                            "キーを確かめてください。" % (name, config[name]))
        return by_key[config[name]]

    def pick_key(key):
        if key not in by_key:
            raise PlanError("farm の parents の「%s」が在庫・因子一覧のどちらにもありません。check-inventory / check-sheet で"
                            "キーを確かめてください。" % key)
        return by_key[key]

    # サポカ提案に使う要件: exclude_deck_skills（既定 true）なら、デッキで取れるスキルを外す
    exclude_deck = config.get("exclude_deck_skills", True)
    card_reqs = [r for r in reqs if not (exclude_deck and r["deck"])]
    return {"reqs": reqs, "card_reqs": card_reqs, "skipped": skipped, "individuals": individuals, "parent_a": pick("parent_a"),
            "parent_b": pick("parent_b"), "deck_ids": deck_ids, "cards": cards, "lower_map": gold_lower_map(skills),
            "scenario_score": scenario_score, "charas": charas or [], "lineage": lineage_map(skills),
            "farm_parents": [pick_key(k) for k in ((config.get("farm") or {}).get("parents") or [])
                             ] if isinstance(config.get("farm"), dict) else []}


def scenarios_of(config):
    """相性値の前提の一覧。無ければ「相性値0」の1つ。入力に無い枠は 0。"""
    scenarios = config.get("scenarios") or [{"name": "相性値0（本人の値が無いときの仮）", "affinity": {}}]
    out = []
    for sc in scenarios:
        aff = {s: float(sc.get("affinity", {}).get(s, 0)) for s in SLOTS}
        missing = [s for s in SLOTS if s not in sc.get("affinity", {})]
        out.append({"name": sc.get("name", "前提"), "affinity": aff, "ability": set(sc.get("ability", [])),
                    "missing": missing, "from": sc.get("from", "")})
    return out


def run(config, root, cards=None, today=None, skills=None, charas=None):
    """入力の JSON（辞書）から全部を計算して、結果の辞書を返す。"""
    prep = prepare(config, root, cards, skills, charas)
    reqs = prep["reqs"]
    today = today or (datetime.strptime(config["today"], "%Y-%m-%d").date() if config.get("today") else date.today())
    stale_days = config.get("stale_days", DEFAULT_STALE_DAYS)
    owned = {str(k): v for k, v in (config.get("owned_cards") or {}).items()}
    hint_lv = expected_hint_level(config.get("hint_level_distribution"))
    candidates = [i for i in prep["individuals"] if candidate_group(i) != "貸さない"]
    out = {"scenarios": [], "skipped": prep["skipped"], "requirements": reqs, "expected_hint_level": hint_lv,
           "parent_a": prep["parent_a"]["key"] if prep["parent_a"] else None,
           "parent_b": prep["parent_b"]["key"] if prep["parent_b"] else None,
           "scenario_score": prep["scenario_score"],
           "star_scores": star_scores(prep["individuals"], reqs, prep["scenario_score"])}
    for sc in scenarios_of(config):
        slots = pair_slots(prep["parent_a"], prep["parent_b"])
        table = inheritance_table(slots, reqs, sc["affinity"], sc["ability"])
        if config.get("suggest_cards", True):
            card_results = suggest_cards(prep["cards"], prep["card_reqs"], table, owned, prep["deck_ids"], prep["lower_map"],
                                         float(config.get("gold_lower_weight", 1)), config.get("card_types"))
        else:
            card_results = []
        farm = None
        if config.get("farm"):
            # 周回で取るのは因子にしたいスキルなので、デッキで取れる・予算外のスキルも含めた全部の要件で数える
            farm_opts = config["farm"] if isinstance(config["farm"], dict) else {}
            fp = prep["farm_parents"] + [None, None]
            ancestors = ancestor_counts(fp[0], fp[1]) if prep["farm_parents"] else {}
            farm = farm_plan(prep["cards"], prep["charas"], reqs, table, owned, prep["lineage"], farm_opts, ancestors)
        rentals, _now = recommend_rentals(candidates, prep["parent_a"], prep["parent_b"], reqs, sc["affinity"],
                                          sc["ability"], config.get("candidate_affinity") or {})
        for r in rentals:
            r["group"] = candidate_group(r["candidate"])
            r["stale"] = stale_note(r["candidate"]["checked"], today, stale_days)
        out["scenarios"].append({"scenario": sc, "table": table, "total_miss_value": total_value(reqs, table),
                                 "cards": card_results, "rentals": rentals, "farm": farm})
    return out


def _hint_cell(givers, hint_lv):
    """「継承で付くヒント Lv の期待値」の列。親の緑（確定）には、期待値の式を変えずに注記だけ足す。"""
    if not givers:
        return ""
    text = "" if hint_lv is None else "%.2f" % hint_lv
    if any(g.get("confirmed") for g in givers):
        text = (text + " " if text else "") + "（親の緑は開始時に Lv＝★で確定。抽選で上乗せ・上限5）"
    return text


def skill_rows(reqs, table, hint_lv):
    """継承率の表の行（点数の大きい順）。"""
    rows = []
    for r in sorted(reqs, key=lambda x: -x["score"]):
        t = table[r["key"]]
        rows.append([r["skill"] + ("（デッキで取れる・予算外）" if r.get("deck") else ""), "%.4g" % r["score"], _givers_text(t["givers"]), _pct(t["p_any"]), _pct(t["p_miss"]),
                     _hint_cell(t["givers"], hint_lv)])
    return rows


def md_table(headers, rows):
    """Markdown の表。"""
    esc = lambda c: str(c).replace("|", "\\|")  # noqa: E731
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(esc(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _matched_text(m):
    """当てはまるスキル1つの表示（金・◎経由なら「金→下位」、周回なら因子が付く確率も）。"""
    name = "%s→%s" % (m["via"], m["skill"]) if m.get("via") else m["skill"]
    if m.get("rate") is not None:
        return "%s %.0f%%（%.4g）" % (name, m["rate"] * 100, m["value"])
    return "%s（%.4g）" % (name, m["value"])


def _farm_markdown(farm):
    """因子周回のデッキと育成ウマ娘の案の Markdown。"""
    def new_text(new):
        return "、".join(_matched_text(m) for m in new[:6]) + ("ほか %d" % (len(new) - 6) if len(new) > 6 else "")
    out = ["### 因子周回のデッキの案（%d 枚まで・1枚ずつ足す）" % farm["size"], "",
           "系統の値 = 点数(○) × 今の組で継承できない確率 × 白因子が付く確率（○ 20%・◎ 25%（○も取れるとき）・金 40%、"
           "周回の親と祖6人のうち同じ因子を持つ1人につき ×1.1）。カードは、系統の値の合計がいちばん増えるものから足す。"
           "金はヒントがあれば取れるとみなした（下位のヒントが要るかは未確認）。凸によるヒントの出やすさ・相性値・適性・SP の予算は見ていない。"
           + ("周回の親の組を入れて人数を数えた。" if farm.get("ancestors_used") else "周回の親の組が入力に無いので、人数は 0 として数えた。"), ""]
    rows = []
    for i, e in enumerate(farm["picks"], 1):
        marks = "・".join(m for m, f in (("先に指定", e["fixed"]), ("持っている", e["owned"])) if f)
        rows.append([i, e["name"], e["type"], "%d（%s）" % (e["limit_break"], e["lb_from"]), "%.4g" % e["gain"],
                     new_text(e["new"]) or "なし", marks])
    out.append(md_table(["順", "サポカ", "タイプ", "凸", "足される値", "新しく取れるスキル（値）", "印"], rows)
               if rows else "足せるサポカはありません。")
    out += ["", "このデッキで取れる値: %.4g ／ 全部の系統を金で取れたときの値（上限の目安）: %.4g" % (farm["covered_value"], farm["all_value"]), ""]
    if farm["alternatives"]:
        rows = [[i, e["name"], e["type"], "%.4g" % e["gain"], new_text(e["new"])] for i, e in enumerate(farm["alternatives"], 1)]
        out += ["#### このデッキにまだ足せるサポカ（入れ替えの目安）", "",
                md_table(["順", "サポカ", "タイプ", "足される値", "新しく取れるスキル（値）"], rows), ""]
    out += ["### 因子周回の育成ウマ娘（デッキで取れないスキルを所持スキルで足す）", "",
            "所持スキルは、いちばん上のレアリティ・覚醒Lv のもの。相性値は本人の値で確かめる（ここでは見ていない）。", ""]
    rows = [[i, r["name"], "%.4g" % r["gain"], new_text(r["new"])] for i, r in enumerate(farm["charas"], 1)]
    out += [md_table(["順", "育成ウマ娘", "足される値", "新しく取れるスキル（値）"], rows) if rows
            else "デッキで取れないスキルを足せる育成ウマ娘はいません。", ""]
    return out


SKILL_HEADERS = ["スキル", "点数", "与える実体（枠・種類★）", "1回以上継承できる確率", "継承できない確率", "継承で付くヒント Lv の期待値"]


def render_markdown(result, config, top=20, detail_top=3):
    """結果を Markdown の報告の下書きにする（上位だけ）。"""
    out = ["# 親の組の継承率・おすすめのサポカ・レンタルのおすすめ", "",
           "- 値は、継承2回と実体どうしを独立とし、各回の2パターンからの選択を含まない**控えめな値**（実際より継承しにくく出る）。",
           "- 継承1回の確率 = 基礎継承率 × (100 + 相性アビリティなら 10 + 枠の相性値) / 100（1 を超えたら 1 で止める）。"
           "基礎継承率は一般に知られている値（白 3/6/9%・緑 5/10/15%・赤 1/3/5%・レース 1/2/3%）。"
           "ただし親の本人の枠（親1・親2）の緑（継承固有）は抽選でなく育成開始時に確定（ヒント Lv ＝ 緑の★）。祖の緑は抽選のまま。",
           "- 1人目の親: %s ／ 2人目の親: %s" % (result["parent_a"] or "なし", result["parent_b"] or "なし（レンタルで探す）")]
    if result["expected_hint_level"] is not None:
        src = (config.get("hint_level_distribution") or {}).get("source", "")
        out.append("- 継承で付くヒント Lv の期待値: %.2f（本人のコピーの表から%s。点数の式には入れていない）"
                   % (result["expected_hint_level"], "・" + src if src else ""))
    if result["skipped"]:
        out.append("- 点数から外した要件: " + "、".join("%s（%s）" % (s["skill"], s["reason"]) for s in result["skipped"]))
    stars = [r for r in result.get("star_scores", []) if r["score"] > 0]
    out += ["", "## 因子（個体）の点数（★で数える）", "",
            "Σ 点数 × ★（名前に「シナリオ」がある因子の★3は4として数える）。本人と祖2人の因子を数え、緑（継承固有）は数えない。"
            "相性値・継承の確率は入らない（それは下の継承率とレンタルの差分）。"
            + ("シナリオ因子は %g 点（CSV の「シナリオ因子」の行）。" % result["scenario_score"] if result.get("scenario_score")
               else "CSV に「シナリオ因子」の行が無いので、名前ごとの行の無いシナリオ因子は数えていない。"), ""]
    rows = []
    for i, r in enumerate(stars[:top], 1):
        c = r["candidate"]
        rows.append([i, c["label"], c["chara"], "%.2f" % r["score"], "%.2f" % r["own_score"],
                     "、".join("%s %s★%d（%.4g）" % (p["who"], p["skill"], p["stars"], p["value"]) for p in r["parts"][:5]),
                     "" if r["grandparents_found"] else "祖が引けていない"])
    out.append(md_table(["順", "個体", "キャラ", "点数", "うち本人", "主な因子", "注意"], rows) if rows else "点数の付く因子を持つ個体はありません。")
    for sres in result["scenarios"]:
        sc = sres["scenario"]
        out += ["", "## 相性値の前提: %s" % sc["name"], ""]
        aff_text = "・".join("%s %g" % (s, sc["affinity"][s]) for s in SLOTS)
        out.append("- 枠の相性値: %s%s" % (aff_text, "（%s）" % sc["from"] if sc["from"] else ""))
        if sc["missing"]:
            out.append("- 値が無く 0 にした枠: %s" % "・".join(sc["missing"]))
        if sc["ability"]:
            out.append("- 相性アビリティ: %s" % "・".join(sorted(sc["ability"])))
        out += ["", "### 今の組の継承率（因子化要件のスキルごと）", "",
                md_table(SKILL_HEADERS, skill_rows(result["requirements"], sres["table"], result["expected_hint_level"])),
                "", "Σ 点数 × 継承できない確率 = %.4g（小さいほど要件が埋まっている）" % sres["total_miss_value"],
                "", "### おすすめのサポカ（上位 %d。この組で埋まらないぶんを補う）" % top, ""]
        rows = []
        for i, c in enumerate(sres["cards"][:top], 1):
            marks = "・".join(m for m, f in (("持っている", c["owned"]), ("デッキにある", c["in_deck"])) if f)
            rows.append([i, c["name"], c["type"], c["rarity"], "%d（%s）" % (c["limit_break"], c["lb_from"]),
                         "%.4g" % c["score"], "、".join(_matched_text(m) for m in c["matched"]), marks])
        out.append(md_table(["順", "サポカ", "タイプ", "レア", "凸", "点数", "当てはまるスキル（P_miss×点数）", "印"], rows)
                   if rows else "当てはまるサポカはありません。")
        out += ["", "サポカのスキル欄は、ヒントとイベントで得るスキルを区別していない（umasim のデータ）。"
                "凸・ヒントの出やすさ・ヒント Lv は点数に入れていない（スキルを持つかどうかだけ）。"
                "金は下位の白として数える（「金名→下位」の形で表示）。"
                + ("タイプ: %s だけ。" % "・".join(config["card_types"]) if config.get("card_types") else ""), ""]
        for group in ("貸せる", "貸せるか未確認", "自分の在庫"):
            items = [r for r in sres["rentals"] if r["group"] == group]
            out += ["### レンタルのおすすめ: %s（上位 %d）" % (group, top), ""]
            if not items:
                out += ["候補はありません。", ""]
                continue
            rows = []
            for i, r in enumerate(items[:top], 1):
                c = r["candidate"]
                rows.append([i, c["label"], c["chara"], "%.4g" % r["gain"],
                             "、".join("%s %s→%s" % (m["skill"], _pct(m["p_any_now"]), _pct(m["p_any_new"]))
                                      for m in r["improved"][:5]),
                             c["registrant"], c["friend_id"], c["checked"], "・".join(x for x in (r["stale"], c["parent_note"]) if x)])
            out += [md_table(["順", "個体", "キャラ", "差分", "上がるスキル（1回以上継承できる確率）", "登録者", "フレンドID", "確認日", "注意"], rows), ""]
        if sres.get("farm"):
            out += _farm_markdown(sres["farm"])
        best = [r for r in sres["rentals"] if r["group"] != "自分の在庫"][:detail_top]
        for r in best:
            out += ["#### %s を2人目の親にしたときの継承率" % r["candidate"]["label"], "",
                    md_table(SKILL_HEADERS, skill_rows(result["requirements"], r["table"], result["expected_hint_level"])), ""]
    return "\n".join(out)


def write_outputs(result, base):
    """CSV（継承率・サポカ・レンタル）と JSON を、入力の隣に書く。"""
    with io.open(base + ".継承率.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["相性値の前提", "組", "スキル", "点数", "与える実体", "1回以上継承できる確率", "継承できない確率"])
        for sres in result["scenarios"]:
            tables = [("今の組", sres["table"])] + [(r["candidate"]["key"], r["table"]) for r in sres["rentals"][:10]]
            for label, table in tables:
                for r in sorted(result["requirements"], key=lambda x: -x["score"]):
                    t = table[r["key"]]
                    w.writerow([sres["scenario"]["name"], label, r["skill"], r["score"], _givers_text(t["givers"]),
                                "%.6f" % t["p_any"], "%.6f" % t["p_miss"]])
    with io.open(base + ".サポカ.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["相性値の前提", "順", "サポカID", "サポカ", "タイプ", "レア", "凸", "凸の出どころ", "点数",
                    "当てはまるスキル", "持っている", "デッキにある"])
        for sres in result["scenarios"]:
            for i, c in enumerate(sres["cards"], 1):
                w.writerow([sres["scenario"]["name"], i, c["card_id"], c["name"], c["type"], c["rarity"], c["limit_break"],
                            c["lb_from"], "%.6f" % c["score"],
                            " / ".join("%s=%.6f" % (("%s→%s" % (m["via"], m["skill"])) if m.get("via") else m["skill"], m["value"])
                                       for m in c["matched"]),
                            "1" if c["owned"] else "", "1" if c["in_deck"] else ""])
    if any(s.get("farm") for s in result["scenarios"]):
        with io.open(base + ".周回.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["相性値の前提", "欄", "順", "サポカID・育成ウマ娘", "名前", "足される値", "新しく取れるスキル"])
            for sres in result["scenarios"]:
                farm = sres.get("farm")
                if not farm:
                    continue
                for label, items in (("デッキ", farm["picks"]), ("まだ足せるサポカ", farm["alternatives"]),
                                     ("育成ウマ娘", farm["charas"])):
                    for i, e in enumerate(items, 1):
                        w.writerow([sres["scenario"]["name"], label, i, e.get("card_id", ""), e["name"], "%.6f" % e["gain"],
                                    " / ".join("%s=%.6f" % (("%s→%s" % (m["via"], m["skill"])) if m["via"] else m["skill"],
                                                            m["value"]) for m in e["new"])])
    with io.open(base + ".レンタル.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["相性値の前提", "欄", "順", "キー", "個体", "キャラ", "差分", "上がるスキル", "登録者", "フレンドID",
                    "確認日", "注意", "候補の相性値を使った"])
        for sres in result["scenarios"]:
            rank = {}
            for r in sres["rentals"]:
                rank[r["group"]] = rank.get(r["group"], 0) + 1
                c = r["candidate"]
                w.writerow([sres["scenario"]["name"], r["group"], rank[r["group"]], c["key"], c["label"], c["chara"],
                            "%.6f" % r["gain"], " / ".join("%s=%.6f" % (m["skill"], m["value"]) for m in r["improved"]),
                            c["registrant"], c["friend_id"], c["checked"],
                            "・".join(x for x in (r["stale"], c["parent_note"]) if x), "1" if r["affinity_from_candidate"] else ""])
    with io.open(base + ".因子の点数.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["順", "キー", "個体", "キャラ", "点数", "うち本人", "祖が引けた", "因子ごとの点数"])
        for i, r in enumerate(result.get("star_scores", []), 1):
            c = r["candidate"]
            w.writerow([i, c["key"], c["label"], c["chara"], "%.2f" % r["score"], "%.2f" % r["own_score"],
                        "1" if r["grandparents_found"] else "",
                        " / ".join("%s %s★%d=%.4g" % (p["who"], p["skill"], p["stars"], p["value"]) for p in r["parts"])])
    slim = {
        "parent_a": result["parent_a"], "parent_b": result["parent_b"], "requirements": result["requirements"],
        "skipped": result["skipped"], "expected_hint_level": result["expected_hint_level"],
        "star_scores": [{"key": r["candidate"]["key"], "score": r["score"], "own_score": r["own_score"],
                         "grandparents_found": r["grandparents_found"]} for r in result.get("star_scores", [])[:100]],
        "scenarios": [{
            "name": s["scenario"]["name"], "affinity": s["scenario"]["affinity"],
            "ability": sorted(s["scenario"]["ability"]), "missing": s["scenario"]["missing"],
            "table": s["table"], "total_miss_value": s["total_miss_value"],
            "cards": s["cards"][:50],
            "farm": ({"picks": [{k: e[k] for k in ("card_id", "name", "gain", "new")} for e in s["farm"]["picks"]],
                      "charas": s["farm"]["charas"], "covered_value": s["farm"]["covered_value"]} if s.get("farm") else None),
            "rentals": [{"key": r["candidate"]["key"], "group": r["group"], "gain": r["gain"],
                         "improved": r["improved"], "stale": r["stale"]} for r in s["rentals"][:50]],
        } for s in result["scenarios"]],
    }
    with io.open(base + ".result.json", "w", encoding="utf-8") as f:
        json.dump(slim, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# コマンドの入口
# ---------------------------------------------------------------------------

def render_individuals(individuals):
    """個体の一覧（キー・キャラ・レンタル・因子の数・祖の注意）。"""
    rows = []
    for i in individuals:
        rental = {True: "貸せる", False: "貸さない", None: "未確認"}[i["rental"]] if i["origin"] != "在庫" else ""
        rows.append([i["key"], i["chara"], rental, len(i["own"]),
                     "・".join(str(len(p)) if p is not None else "?" for p in i["parents"]), i["checked"], i["parent_note"]])
    return md_table(["キー", "キャラ", "レンタル", "本人の因子", "親1・親2 の因子", "確認日", "注意"], rows)


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    root = root or uma_data.default_root()
    parser = uma_data.JaParser(prog="factor_plan.py", description="親の組の継承率・おすすめのサポカ・レンタルのおすすめを計算します。")
    sub = parser.add_subparsers(dest="command", metavar="コマンド", parser_class=uma_data.JaParser)
    sub.required = True
    p_fetch = sub.add_parser("fetch-sheet", help="サーバーの因子一覧シートのタブを CSV で取ってくる")
    p_fetch.add_argument("--tab", help="取るタブの名前（既定は設定の全部）")
    p_cs = sub.add_parser("check-sheet", help="因子一覧シートの CSV を読めるか確かめる")
    p_cs.add_argument("paths", nargs="+")
    p_ci = sub.add_parser("check-inventory", help="在庫の CSV の個体の一覧を出す")
    p_ci.add_argument("paths", nargs="+")
    p_run = sub.add_parser("run", help="入力の JSON から計算する")
    p_run.add_argument("config", help="入力の JSON のパス")
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch-sheet":
            info = cmd_fetch_sheet(root, args.tab)
            for t in info["tabs"]:
                print("取りました: %s → %s（%d 体）" % (t["name"], t["file"], t["individuals"]))
            print("取った日: %s" % info["fetched_on"])
        elif args.command == "check-sheet":
            print(render_individuals(load_individuals(root, [], args.paths)))
        elif args.command == "check-inventory":
            print(render_individuals(load_individuals(root, args.paths, [])))
        else:
            config_path = resolve(root, args.config)
            config = json.loads(read_text(config_path))
            result = run(config, root)
            base = os.path.splitext(config_path)[0]
            write_outputs(result, base)
            text = render_markdown(result, config, config.get("top", 20), config.get("detail_top", 3))
            with io.open(base + ".md", "w", encoding="utf-8") as f:
                f.write(text + "\n")
            print(text)
            print()
            print("書いたもの: %s.{継承率,サポカ,レンタル}.csv・.result.json・.md" % os.path.relpath(base, root))
    except (PlanError, uma_data.DataError, uma_checker_csv.CheckerCsvError) as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    except ValueError as e:
        print("エラー: 入力の JSON が読めません（%s）。" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
