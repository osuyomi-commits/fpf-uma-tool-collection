#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""親（因子）の組の継承率・おすすめのサポカ・レンタルのおすすめを計算する（factor-plan スキルが使う）。

使い方（リポジトリの直下で実行する）:
    python scripts/factor_plan.py fetch-sheet [--tab <名前>]   サーバーの因子一覧シートのタブを CSV で取ってくる
    python scripts/factor_plan.py check-sheet <CSV>...          因子一覧シートの CSV を読めるか確かめ、個体の一覧を出す
    python scripts/factor_plan.py check-inventory <CSV>...      自分の因子の CSV の個体の一覧を出す
    python scripts/factor_plan.py run <入力.json>               継承率の表・サポカ提案・レンタルのおすすめを出す
    python scripts/factor_plan.py farm <入力.json>              因子周回で使えそうなサポカと育成ウマ娘の案だけを出す
                                                                （因子要件が決まったら最初に。因子を貼ってもらう前でよい。
                                                                 親の組を決めたら同じ入力に parent_a・parent_b を足して出し直す）

計算（factor-plan の SKILL.md にも同じ説明がある。値を変えるときは両方を直す）:
    - 継承1回で、ある実体（6枠のどれかの1つの因子）が発動する確率
        p = 基礎継承率[種類][★] × (100 + 相性アビリティなら 10 + 枠の相性値) / 100   （1 を超えたら 1 で止める）
      相性アビリティは、無いと言われない限りあり（+10）で計算する。外すのは入力の ability（false か、ある枠の一覧）だけ。
      枠は 親1・祖1・祖2・親2・祖3・祖4 の6つ。親と祖の違いは枠の相性値だけ。
      ただし親の本人の枠（親1・親2）の緑因子（その親の固有スキル＝継承固有）は抽選ではなく、育成開始時に確定
      （p = 1。ヒント Lv ＝ その親の緑の★）。祖（祖1〜祖4）の緑は今までどおり抽選。
      親＝育成ウマ娘の直下の2人、祖＝その下の4人。
    - 継承進化固有（docs/premises/parents-and-inherit.md の 6-3）: 継承進化固有がある固有スキルの緑因子は、親1・親2 に置くと
      継承進化固有になり、その親からは同じ系統の
      継承固有は来ない。祖に置けば今までどおり継承固有（抽選）。要件の「<名前>（継承進化）」の行は親の緑だけと突き合わせ、
      親に置いたときの扱いは親の継承固有と同じ（p = 1）とみなす（ヒント Lv の決まり方は未確認）。
    - 適性（S になる確率・周回で勝てるレース）は scripts/factor_aptitude.py（入力の aptitude で、この組のまま計算する）。
    - 継承は育成中に2回。2回も実体どうしも独立として扱う:
        P(そのスキルを1回も継承できない) = Π_e (1 − p_e)^2   （そのスキルを与える全実体 e）
      ゲームでは各回に2パターンから1つを選べるので、この値は選択を含まない控えめな値（実際より継承しにくく出る）。
    - おすすめのサポカの点数 = Σ_{s: 因子化要件 ∩ そのサポカのスキル欄} P_miss(s) × 点数(s)
      スキル欄の金は、その直接の下位の白（umasim の同じ group で id がいちばん小さい白。◎ があれば ◎）として数える
      （金のヒントで下位の白も取れるため。重みは gold_lower_weight、既定 1）。金と下位を両方持つカードでは1回だけ数える。
      チャンミ・LoH（因子化要件）でも技能試験（全スキルの点の CSV。前提の編成で取れる行は外してある）でも同じ式。
      これは足し算で、デッキ（deck_csv か deck_text）が無いときだけ使う。デッキがあれば入れ替えの比較（swap_cards）:
        差 = 得る分 − 失う分（デッキの1枚を外して候補を入れたとき。候補ごとに差がいちばん大きい外し方）
        得る分 = Σ_{要件 s: 候補のスキル欄にあり、今のデッキ（育成ウマ娘・シナリオを含む）では取れない} P_miss(s) × 点数(s)
        失う分 = Σ_{s: 外すカードがデッキの中で唯一の出どころ（uma-checker の CSV の出どころ）で、候補でも取れない} P_miss(s) × 点数(s)
          点数は組のスキルの点数（入力の deck_skill_scores）＞ 要件の点数。点数の無いスキルは 0 として数え、名前を残す。
      育成ウマ娘と同じキャラのサポカは本育成のデッキに入れられないので、どちらの形でも候補から外す。
      入れ替えの相手は、既定で候補と同じタイプのカードだけ（swap_same_type）。固定のカード（駿大祭の吾妻・入力の deck_fixed）は外さない。
    - デッキの入力（段階0 の uma-checker）:
        deck_csv: 2026-12-22 以前の uma-checker の「CSV保存」のファイルのパス。
        deck_text: 今の uma-checker のテキストのコピー。{"text": 取得スキル全てのパス, "factor_text": 因子要件のみのパス（省略可）,
          "premise": 前提.json のパス, "sp": {"名前": 値}（省略可。umasim のデータに無いスキルの画面の pt）,
          "inherit_sp": N（省略可。因子要件のみが無いときの継承固有の仮の行の SP の和）}。
          scripts/uma_checker_csv.py の --text・--factor-text・--premise・--sp・--inherit-sp と同じで、必要 SP を数えて総SP と照らす
          （合わなければ止める）。サポカ・育成ウマ娘・シナリオ・出どころは CSV と同じように使う。
        パスはどちらもリポジトリの直下からの相対パスでよい。deck_csv と deck_text は同時に使えない。
      サポカのトレーニングの効果・ヒント Lv の変化・取るのに要る SP・凸やヒントの出やすさは数えない。
    - レンタルの差分 = Σ_s 点数(s) × (P_miss(今の組) − P_miss(その個体を入れた組))
    - 因子周回の使えそうなサポカ（farm）: 周回で取ったスキルは、その系統の白因子（○の名前）として親に付く見込みがある。
        系統の値 = 点数(○) × P_miss(今の組・○) × 白因子が付く確率
        白因子が付く確率 = 基礎率 × 1.1^(周回の親と祖6人のうち、その因子を持つ人数)（1 で止める）
        基礎率: その周回で取れるいちばん上の形で決まる。○（白）20%・◎ 25%（○のヒントがあれば◎まで取れる。○が無いと取れない）・金 40%。
      金は、ヒントがあれば取れるとみなす（下位のヒントが要るかは未確認）。
      元の umasim のサポカのデータには金スキルが無い（連続イベントの金など）ので、サポカの金は本人が card_extra_skills で渡す。
      デッキ（6枚の組）は作らない。サポカは1枚ずつ、そのカードだけで取れる系統の値の合計（1枚ずつの値）を出し、
      値の大きい順の上位30枚（入力の farm.top_cards）を表にする（同じ値なら 持っているカード → レア度の高い順 → ID の順。
      ID は並べるだけで表に出さない）。周回の育成ウマ娘は、所持スキル（いちばん上のレアリティ・覚醒Lv）だけで取れる値の順。
      凸によるヒントの出やすさ・相性値・適性・SP の予算は見ない。参考にしたのはユーザーのツール集の
      「因子スコア計算機」の考え方だけで、シートの表や値は使わない。
    - 点数を付けるのは因子化要件のスキルだけ。本育成のデッキで取れるスキルは、既定で点数から外す。
    - 因子（個体）の点数（★で数える） = Σ_{その個体の因子 f（本人＋祖2人）} 点数(f) × (★_f + [名前に「シナリオ」があり★3なら 1])
      ユーザーの因子 Bot の評価点と同じ式。点数は要件の表（技能試験なら全スキルの点の CSV）から引き、
      Bot の表の値は使わない（その値は特定のキャラの適性で減衰しているため、式だけ参照する）。緑（継承固有）は数えない。
    - 技能試験の 1 SP あたりの点数の方式（入力の exam_efficiency）: 要件の点数（技能試験の点）を
        値 = 技能試験の点 − 基準の効率 × 消費 SP（因子で付くヒント Lv で取ったとき）
      に置き換えてから、上の全部の式（継承率の表・サポカ・レンタル・★で数える点数）に使う。値が 0 以下のスキルは外す。
      計算と既定（基準のスキルとヒント Lv・切れ者／勉強家・因子のヒント Lv）は scripts/exam_efficiency.py と
      scripts/exam_efficiency.default.json。シナリオ因子の行は SP が無いので、そのままの点数で数える。

決まり:
    - 相性値は本人から聞く（ゲームの継承画面か、見る用さんの相性値計算シートの本人のコピー。シートは G1 も自動で入る）。
      本人の値が無いときは、入力の affinity_calc で scripts/affinity.py の計算（umaishow の表・ツール集シートの足し方・
      育成目標の G1 を全部勝った前提の G1 の加算。extra_g1_wins で追加の勝ち鞍を足せる）を前提に足せる
      （既定はオフ。本人の値があれば、その後ろに並ぶ）。報告に「値の出どころ」を出す。
    - 2人の親に同じキャラは置けない。parent_a と parent_b（farm の parents も）が同じキャラならエラーにし、
      レンタルの候補からは parent_a と同じキャラの個体を外す（報告にそう出す）。
      それ以外に値を推測しない。入力に無い枠は 0 として計算し、そう表示する。
      相性アビリティは、本人が「無い」と言わない限りあり（全枠 +10）。
    - 個体の呼び方: 「自分のキャラA（長距離因子）」「<名前>さんのキャラC（芝因子）」の形で出す。
      キャラ名は衣装を外した名前、赤因子は★がいちばん多いもの（同じなら読んだ順）。赤因子が無ければキャラ名だけ。
      それでも同じ呼び方が複数あるときは赤の★を添え（「長距離因子★3」）、それでも同じなら ①② を付ける。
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

# 因子周回のサポカの表に出す枚数（既定）
FARM_TOP_CARDS = 30

# 周回で取ったスキルが白因子になる基礎率（取れるいちばん上の形ごと）
FACTOR_RATE = {"白": 0.20, "◎": 0.25, "金": 0.40}
# 周回の親と祖（6人）のうち、同じ因子を持つ1人につき掛ける倍率（複利）
FACTOR_ANCESTOR_BONUS = 1.1

# 相性アビリティがあるときに足す値
ABILITY_BONUS = 10

# 本人が使う自分の因子の CSV と、サーバーの共有の因子（Discord の CSV）の置き場のフォルダ名（個体の呼び方に使う）
SHARED_DIR_NAME = "server"
# 個体の origin（内部の印）
ORIGIN_MINE = "自分の因子"
ORIGIN_SHEET = "サーバーの因子一覧"

# 継承の回数（育成中）
INHERIT_TIMES = 2

# 育成開始時に確定でヒントがもらえる枠の緑因子（その親の固有スキル＝継承固有）。
# 親2体の継承固有は開始時に確定で、ヒント Lv ＝ その親の緑の★（1〜3）。
# さらに育成中2回の継承の抽選で Lv が足されることがある（上限5）。祖4体の緑は2回の抽選で来たときだけ。
CONFIRMED_SLOTS = ("親1", "親2")
CONFIRMED_TYPE = "緑"

# 6枠。親＝育成ウマ娘の直下の2人（親1・親2）、祖＝その下の4人。
# 前の3つが1人目の親（親1）とその下の祖1・祖2、後ろの3つが2人目の親（親2）とその下の祖3・祖4
SLOTS = ["親1", "祖1", "祖2", "親2", "祖3", "祖4"]
PARENT_SLOTS = {"A": ("親1", "祖1", "祖2"), "B": ("親2", "祖3", "祖4")}

# 相性値の前提の出どころ（報告にどちらの値を使ったかを出す）
KIND_USER = "本人の値"
KIND_CALC = "計算した値"
KIND_ZERO = "仮（相性値0）"
ZERO_SCENARIO_NAME = "相性値0（本人の値が無いときの仮）"
CALC_SCENARIO_NAME = "計算した相性値（umaishow の表・ツール集シートの足し方）"

# 因子一覧シートの A 列の見出し（行番号は決め打ちせず、この文字で始まる行を探す）
SHEET_LABELS = ["見分け名", "キャラ", "登録者", "フレンドID", "確認日", "脚質", "青因子", "赤因子",
                "親1", "親2", "レンタル", "リンク", "メモ", "リストに無い因子"]

# 自分の因子の CSV の必須の列（docs/share/inventory-format.md）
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

# 要件の「<名前>（継承進化）」の行のキーに付ける印（継承固有の行・緑因子の名前と見分ける）
INHERIT_EVO_KEY = "#継承進化"


def skill_key(name):
    """スキル名・因子名を突き合わせるためのキー（全角半角・大小・空白・「（継承）」の違いをそろえる）。
    「（継承進化）」で終わる名前は、名前のキーの後ろに INHERIT_EVO_KEY を付ける（継承固有の行と別の要件にする）。"""
    text = unicodedata.normalize("NFKC", name or "").casefold().strip()
    evo = bool(re.search(r"\(継承進化\)$", text))
    text = re.sub(r"\((継承|継承進化)\)$", "", text)
    return re.sub(r"\s+", "", text) + (INHERIT_EVO_KEY if evo else "")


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
            "origin": ORIGIN_SHEET,
            "source": source,
            "chara": meta("キャラ"),
            "own": own,
            "parent_labels": [meta("親1"), meta("親2")],
            "parent_charas": ["", ""],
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
            # 相性値の計算（affinity_calc）に使う祖のキャラ
            ind["parent_charas"][k] = parent["chara"]
        ind["parent_note"] = "・".join(notes)
    return individuals


# ---------------------------------------------------------------------------
# 自分の因子の CSV（docs/share/inventory-format.md。ファイル名は my-inventory.csv のまま）
# ---------------------------------------------------------------------------

def parse_inventory_text(text, source):
    """自分の因子（または共有の因子）の CSV を読み、個体（ファイル＋個体ID）ごとにまとめて返す。"""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    fields = [f.strip() for f in (reader.fieldnames or [])]
    missing = [c for c in INVENTORY_REQUIRED if c not in fields]
    if missing:
        raise PlanError("%s: 因子の CSV の列が足りません（%s）。docs/share/inventory-format.md の形か確かめてください。"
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
                "origin": ORIGIN_MINE,
                "shared": False,
                "source": source,
                "chara": row.get("キャラ", ""),
                "own": [],
                # 自分の因子の CSV では親の見分け名の代わりに「位置のキャラ」を入れる（下で埋める）
                "parent_labels": ["", ""],
                # 祖のキャラ（「位置のキャラ」。相性値の計算 affinity_calc に使う）
                "parent_charas": ["", ""],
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
                ind["parent_charas"][k] = row["位置のキャラ"]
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
# 「取れる」は前提の編成（サポカ6枚・育成ウマ娘・シナリオ）で取れるかで、全サポカのどれかで取れるかではない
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
    CSV をこの形で渡す。サポカ・育成ウマ娘・シナリオで
    取れるスキルは「育成で取れる」の列に ○ を付けて示し、因子の点数からは外す。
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


def skill_inheritance(slots, key, affinity, ability, evo_on_parent=False):
    """そのスキル（キー）を与える実体と、1回以上継承できる確率・継承できない確率。

    evo_on_parent: そのスキルに継承進化固有がある（継承固有の行のとき）。親1・親2 の緑はこの行には来ない（継承進化固有になる）。
    キーが INHERIT_EVO_KEY で終わる（継承進化固有の行）なら、親1・親2 の同じ名前の緑だけが与える（祖の緑は継承固有になる）。
    """
    givers = []
    miss = 1.0
    evo_row = key.endswith(INHERIT_EVO_KEY)
    base_key = key[:-len(INHERIT_EVO_KEY)] if evo_row else key
    for slot in SLOTS:
        for factor in slots[slot]:
            if skill_key(factor["name"]) != base_key:
                continue
            on_parent_green = slot in CONFIRMED_SLOTS and factor["type"] == CONFIRMED_TYPE
            if evo_row:
                # 継承進化固有は親の緑からだけ。親の継承固有と同じく開始時に確定とみなす
                if not on_parent_green:
                    continue
                givers.append({"slot": slot, "name": factor["name"], "type": factor["type"], "stars": factor["stars"],
                               "p": 1.0, "capped": False, "confirmed": True, "evo": True, "note": ""})
                miss = 0.0
                continue
            if evo_on_parent and on_parent_green:
                # 親に置くと継承進化固有の方になり、この継承固有の行には来ない（同じ系統はどちらか1つ）
                givers.append({"slot": slot, "name": factor["name"], "type": factor["type"], "stars": factor["stars"],
                               "p": 0.0, "capped": False, "confirmed": False,
                               "note": "親なので継承進化固有の方になる（継承固有は来ない）"})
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
    return {r["key"]: skill_inheritance(slots, r["key"], affinity, ability, r.get("evo_on_parent", False)) for r in reqs}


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


def suggest_cards(cards, reqs, table, owned, deck_ids, lower_map=None, gold_lower_weight=1.0, card_types=None,
                  trainee_chara=None):
    """サポカごとに Σ P_miss × 点数 を出し、高い順に並べる（足し算。デッキが無いときに使う。デッキがあれば swap_cards）。
    lower_map: 金のキー → 下位の白の名前（gold_lower_map）。スキル欄の金は下位の白として gold_lower_weight 倍で数える。
    card_types: タイプで絞る（例 ["スピード", "賢さ"]）。None なら全タイプ。候補は持っているかを問わず全サポカ。
    trainee_chara: 育成ウマ娘のキャラ名。同じキャラのサポカは本育成のデッキに入れられないので候補から外す。"""
    req_by_key = {r["key"]: r for r in reqs}
    lower_map = lower_map or {}
    results = []
    for card in cards:
        if card_types and card["type"] not in card_types:
            continue
        if is_trainee_card(card, trainee_chara):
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


# ---------------------------------------------------------------------------
# 本育成のデッキとの入れ替えの比較（docs/premises/deck-and-cards.md の 6-9）
# ---------------------------------------------------------------------------

# 入れ替えの比較で数えていないもの（報告と SKILL.md に同じことを書く）
SWAP_NOT_COUNTED = ("サポカのトレーニングの効果（ステータス・SP）、ヒント Lv の変化、スキルを取るのに要る SP、"
                    "凸・ヒントの出やすさは数えていない（スキルを持つかどうかだけ）")
# デッキが空き枠を持つとき（サポカが6枚より少ない）の、外すカードの欄の表示
EMPTY_SLOT = "（空き枠に入れる）"
DECK_SIZE = 6
# 既定で固定にするサポカのキャラ（駿大祭のシナリオリンクの友人のサポカ。シナリオが駿大祭のときだけ）
DEFAULT_FIXED_CHARA = "吾妻"


def _norm(text):
    """名前の突き合わせ用（NFKC・前後の空白）。"""
    return unicodedata.normalize("NFKC", text or "").strip()


def card_chara(card):
    """サポカのキャラ名（umasim のデータの chara。無ければ名前の [..] を外したもの）。"""
    return _norm(card.get("chara") or chara_key(card.get("name", "")))


def is_trainee_card(card, trainee_chara):
    """育成ウマ娘と同じキャラのサポカか（衣装違いでも同じキャラなら真）。"""
    if not trainee_chara:
        return False
    names = {card_chara(card), _norm(chara_key(card.get("name", "")))}
    return _norm(trainee_chara) in names


def resolve_trainee_chara(config, settings, charas, deck_label="uma-checker の CSV の育成ウマ娘"):
    """育成ウマ娘のキャラ名と、どこから読んだか。入力の trainee ＞ uma-checker の CSV（またはテキストの前提の JSON）の character の行。
    umasim の育成ウマ娘のデータ（衣装の ID・名前）で引ければその chara_name、引けなければ名前の [..] を外したもの。"""
    candidates = []
    if config.get("trainee"):
        candidates.append((str(config["trainee"]), "", "入力の trainee"))
    ch = (settings or {}).get("character")
    if ch and (ch.get("value") or ch.get("name")):
        candidates.append((ch.get("name") or "", ch.get("value") or "", deck_label))
    for name, outfit_id, src in candidates:
        for o in charas or []:
            if (outfit_id and str(o["id"]) == str(outfit_id)) or (name and _norm(o["name"]) == _norm(name)):
                return _norm(o["chara_name"]), src
        if name:
            return _norm(chara_key(name)), src
        for o in charas or []:
            if str(o["id"]) == str(outfit_id):
                return _norm(o["chara_name"]), src
    return None, ""


_CARD_SOURCE = re.compile(r"^(.*?)\s*\[([^\]]+)\]$")


def build_deck(parsed, cards):
    """uma-checker の CSV から、デッキのサポカと、スキルごとの出どころ（どのサポカか・それ以外か）を作る。

    出どころの文字は「<キャラ> [<サポカの名前>]」がサポカ（2026-12-19 の実物の CSV）。デッキのサポカ（support の行）と
    キャラ名か umasim のサポカの正式名で突き合わせる。どのサポカにも当たらない出どころ（育成ウマ娘・シナリオなど）は
    「それ以外」として、サポカを外しても失わないものとして扱う。
    テキスト（deck_text）は出どころが最初の1つしか分からないので、デッキのサポカのヒントのスキル欄（umasim のデータ）で補う。"""
    by_id = {str(c["id"]): c for c in cards or []}
    supports = []
    for s in parsed["supports"]:
        card = by_id.get(str(s["card_id"]))
        supports.append({"card_id": str(s["card_id"]), "csv_name": s["name"], "card": card,
                         "name": card["name"] if card else s["name"], "full_names": set([card["name"]]) if card else set()})

    def match(src):
        m = _CARD_SOURCE.match(_norm(src))
        hits = []
        for i, sup in enumerate(supports):
            if m:
                owner, title = m.group(1).strip(), m.group(2).strip()
                full = "[%s]%s" % (title, owner)
                if full in sup["full_names"] or (owner and owner == _norm(chara_key(sup["csv_name"]))):
                    hits.append((i, full))
            elif _norm(src) in sup["full_names"]:
                hits.append((i, _norm(src)))
            elif _norm(src) and _norm(src) == _norm(chara_key(sup["csv_name"])):
                # テキスト（deck_text）で、前提のサポカの名前に [称号] が無いときは、出どころがキャラ名だけになる
                hits.append((i, sup["name"]))
        return hits

    providers, unmatched = {}, set()
    for row in uma_checker_csv.deck_skills(parsed):
        key = skill_key(row["name"])
        p = providers.setdefault(key, {"name": row["name"], "cards": set(), "other": False})
        for src in row["sources"]:
            hits = match(src)
            if hits:
                for i, full in hits:
                    p["cards"].add(i)
                    supports[i]["full_names"].add(full)
            else:
                p["other"] = True
                if _CARD_SOURCE.match(_norm(src)):
                    unmatched.add(src)
    by_name = {c["name"]: c for c in cards or []}
    for sup in supports:
        if sup["card"] is None:
            # umasim に無い ID（サイトの仮の ID など）は、出どころの文字の「[サポカの名前]キャラ」で呼び、
            # その名前が umasim のサポカの正式名と同じなら、そのサポカとして扱う（タイプ・キャラを引くため）
            named = sorted(sup["full_names"])
            if named:
                sup["name"] = named[0]
                found = [by_name[n] for n in named if n in by_name]
                if len(found) == 1:
                    sup["card"] = found[0]
        sup["type"] = sup["card"]["type"] if sup["card"] else None
        sup["chara"] = card_chara(sup["card"]) if sup["card"] else _norm(chara_key(sup["csv_name"]))
    if parsed.get("input_kind") == "text":
        # テキストではスキルが1つの節にしか出ず、出どころが最初の1つしか分からない。デッキのほかのサポカのヒントのスキル欄
        # （umasim のデータ）にもあれば、そのサポカも出どころに足す（1枚外しても失わないと数えるため）
        for i, sup in enumerate(supports):
            if sup["card"] is None:
                continue
            for hint in card_level(sup["card"], None)["hint_skills"]:
                p = providers.get(skill_key(hint))
                if p is not None:
                    p["cards"].add(i)
    sc = parsed.get("settings", {}).get("scenario") or {}
    return {"supports": supports, "providers": providers, "unmatched_sources": sorted(unmatched),
            "scenario": _norm(sc.get("name") or sc.get("value") or "")}


def _is_scenario_link_default(deck, sup):
    """既定で固定にするサポカか（駿大祭のシナリオリンクの友人のサポカ 吾妻）。
    umasim のデータにはシナリオリンクの印が無いので、uma-checker の CSV のシナリオが駿大祭で、キャラが「吾妻」のサポカを固定にする。"""
    scenario = deck.get("scenario", "")
    return ("駿大祭" in scenario or scenario.lower() == "shuntaisai") and sup.get("chara") == DEFAULT_FIXED_CHARA


def apply_deck_fixed(deck, fixed_refs):
    """デッキの中で固定する（外さない）サポカの印を付ける。既定の固定（駿大祭の吾妻）＋入力の deck_fixed（ID か名前）。
    deck_fixed の名前は、サポカの正式名・uma-checker の CSV の名前・キャラ名のどれかと同じなら当たる。当たらない指定は返す。"""
    left = [str(r) for r in fixed_refs or []]
    for sup in deck["supports"]:
        sup["fixed"] = ""
        if _is_scenario_link_default(deck, sup):
            sup["fixed"] = "駿大祭のシナリオリンクのサポカ（既定）"
    for ref in list(left):
        nref = _norm(ref)
        hit = False
        for sup in deck["supports"]:
            names = {sup["card_id"], _norm(sup["name"]), _norm(sup["csv_name"]), sup.get("chara") or ""}
            if sup["card"] is not None:
                names |= {str(sup["card"]["id"]), _norm(sup["card"]["name"])}
            if nref in names or ref in names:
                sup["fixed"] = sup["fixed"] or "入力の deck_fixed"
                hit = True
        if hit:
            left.remove(ref)
    return left


def _cover_keys(hints, lower_map):
    """サポカのスキル欄で取れるスキルのキー（金なら下位の白のキーも）。"""
    out = set()
    for h in hints:
        k = skill_key(h)
        out.add(k)
        if k in lower_map:
            out.add(skill_key(lower_map[k]))
    return out


def _lost_items(keys, providers, lose_scores, miss_of):
    """失うスキルのキーの集合 → (点数のある失うスキルの一覧, 点数の無い失うスキルの名前の一覧)。"""
    scored, unscored = [], []
    for k in sorted(keys):
        info = lose_scores.get(k)
        name = providers[k]["name"]
        if info is None:
            unscored.append(name)
            continue
        p_miss = miss_of(k)
        scored.append({"key": k, "skill": info["skill"], "score": info["score"], "p_miss": p_miss,
                       "from": info["from"], "value": p_miss * info["score"]})
    scored.sort(key=lambda m: -m["value"])
    return scored, unscored


def deck_losses(deck, lose_scores, miss_of):
    """デッキの各サポカを外したときに失う分（候補で補えるものを引く前）。"""
    out = []
    providers = deck["providers"]
    for i, sup in enumerate(deck["supports"]):
        keys = set(k for k, p in providers.items() if p["cards"] == {i} and not p["other"])
        scored, unscored = _lost_items(keys, providers, lose_scores, miss_of)
        out.append({"name": sup["name"], "card_id": sup["card_id"], "type": sup.get("type") or "",
                    "fixed": sup.get("fixed", ""), "lose": sum(m["value"] for m in scored),
                    "lost": scored, "lost_unscored": unscored})
    return out


def swap_cards(cards, reqs, table, owned, deck, lower_map=None, gold_lower_weight=1.0, card_types=None,
               trainee_chara=None, lose_scores=None, miss_of=None, same_type=True, skipped_out=None):
    """本育成のデッキのサポカ1枚を候補と入れ替えたときの 差 = 得る分 − 失う分 を、候補ごとにいちばん大きい外し方で出す。

    得る分 = Σ_{要件 s: 候補のスキル欄にあり、今のデッキ（育成ウマ娘・シナリオを含む）では取れない} 重み × P_miss(s) × 点数(s)
      （金は下位の白として gold_lower_weight 倍。suggest_cards と同じ数え方）
    失う分 = Σ_{s: 外すサポカがデッキの中で唯一の出どころで、育成ウマ娘・シナリオでも候補でも取れない} P_miss(s) × 点数(s)
      点数は lose_scores（組のスキルの点数 deck_skill_scores ＞ 要件の点数）。点数の無いスキルは失う分0として数え、名前を残す。
    外すサポカと候補の両方にあるスキルは、得る分にも失う分にも入れない（差は同じ）。
    候補: デッキに入っていないサポカ（card_types で絞る）。育成ウマ娘と同じキャラのサポカは入れない。
    外し方: デッキの各サポカ（固定の印 fixed のあるものは外さない）。same_type（既定 true）なら候補と同じタイプ
    （umasim のサポカのデータの値）のサポカだけ。タイプの分からないデッキのサポカは、same_type のとき外し方に入れない。
    デッキが6枚より少なければ、空き枠に入れる外し方（失う分0）も入る。外し方が1つも無い候補は並べず、skipped_out に入れる。"""
    req_by_key = {r["key"]: r for r in reqs}
    lower_map = lower_map or {}
    lose_scores = lose_scores or {}
    miss_of = miss_of or (lambda k: table[k]["p_miss"] if k in table else 1.0)
    providers = deck["providers"]
    have = set(providers)
    deck_ids = set(s["card_id"] for s in deck["supports"])
    deck_names = set(n for s in deck["supports"] for n in s["full_names"])
    deck_charas = {}
    for s in deck["supports"]:
        if s["card"] is not None:
            deck_charas[card_chara(s["card"])] = s["name"]
        deck_charas.setdefault(_norm(chara_key(s["csv_name"])), s["name"])
    # 外し方: デッキの各サポカ（固定は除く。6枚より少なければ空き枠も）
    all_options = []
    if len(deck["supports"]) < DECK_SIZE:
        all_options.append((None, set()))
    for i, sup in enumerate(deck["supports"]):
        if sup.get("fixed"):
            continue
        all_options.append((i, set(k for k, p in providers.items() if p["cards"] == {i} and not p["other"])))
    results = []
    for card in cards:
        if card_types and card["type"] not in card_types:
            continue
        cid = str(card["id"])
        if cid in deck_ids or card["name"] in deck_names or is_trainee_card(card, trainee_chara):
            continue
        lb = owned.get(cid)
        level = card_level(card, lb)
        gained = []
        for key, (weight, via) in _skill_keys(level["hint_skills"], req_by_key, lower_map, gold_lower_weight).items():
            if key in have:
                continue
            req = req_by_key[key]
            p_miss = table[key]["p_miss"]
            gained.append({"key": key, "skill": req["skill"], "score": req["score"], "p_miss": p_miss,
                           "weight": weight, "via": via, "value": weight * p_miss * req["score"]})
        if not gained:
            continue
        gained.sort(key=lambda m: -m["value"])
        gain = sum(m["value"] for m in gained)
        options = [(i, keys) for i, keys in all_options
                   if i is None or not same_type or deck["supports"][i].get("type") == card["type"]]
        if not options:
            if skipped_out is not None:
                skipped_out.append({"name": card["name"], "type": card["type"]})
            continue
        cover = _cover_keys(level["hint_skills"], lower_map)
        tried = []
        for index, lost_keys in options:
            scored, unscored = _lost_items(lost_keys - cover, providers, lose_scores, miss_of)
            lose = sum(m["value"] for m in scored)
            tried.append({"index": index, "name": EMPTY_SLOT if index is None else deck["supports"][index]["name"],
                          "lose": lose, "diff": gain - lose, "lost": scored, "lost_unscored": unscored})
        best = max(tried, key=lambda t: round(t["diff"], 12))  # 同じなら先の外し方（空き枠 → スロットの順）
        same = deck_charas.get(card_chara(card), "")
        results.append({
            "card_id": cid, "name": card["name"], "type": card["type"], "rarity": card["rarity_label"],
            "limit_break": level["limit_break"], "lb_from": "持っている凸" if lb is not None else "最大の凸",
            "owned": cid in owned, "in_deck": False,
            "gain": gain, "lose": best["lose"], "score": best["diff"], "remove": best["name"],
            "matched": gained, "lost": best["lost"], "lost_unscored": best["lost_unscored"],
            "others": [{"name": t["name"], "diff": t["diff"]} for t in sorted(tried, key=lambda t: -t["diff"]) if t is not best],
            "same_chara_in_deck": same,
        })
    rarity_order = {"SSR": 0, "SR": 1, "R": 2}
    results.sort(key=lambda r: (-round(r["score"], 12), not r["owned"], rarity_order.get(r["rarity"], 3), r["card_id"]))
    return results


def trainee_card_names(cards, trainee_chara, card_types=None):
    """育成ウマ娘と同じキャラなので候補から外したサポカの名前（card_types の絞り込みの後）。"""
    return [c["name"] for c in cards or []
            if (not card_types or c["type"] in card_types) and is_trainee_card(c, trainee_chara)]


def star_scores(individuals, reqs, scenario_score=None):
    """因子（個体）ごとの Σ 点数 × ★（シナリオ因子の★3は4として数える）。高い順。
    ユーザーの因子 Bot の評価点（管理用シートの数式）と同じ式。点数は reqs（点数を付ける要件）から引く。
    緑（継承固有）は数えない（Bot の表でも 0 点）。祖が引けていない個体は本人の因子だけで数える。
    scenario_score: 名前ごとの行が無いシナリオ因子に使う点数（CSV の「シナリオ因子」の行）。"""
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


def ancestor_counts(farm_parent_a, farm_parent_b):
    """周回の親の組（親と祖の6人）で、因子（白・緑・シナリオなど名前で）を持つ人数。キー → 人数（1人1回）。"""
    counts = {}
    for slot, factors in pair_slots(farm_parent_a, farm_parent_b).items():
        for key in set(skill_key(f["name"]) for f in factors):
            counts[key] = counts.get(key, 0) + 1
    return counts


def farm_plan(cards, charas, reqs, table, owned, lineage, opts, ancestors=None):
    """因子周回で使えそうなサポカの上位（1枚ずつの値の順）と、周回の育成ウマ娘の案。
    デッキ（6枚の組）は作らない。人が組むときの材料として、カード1枚だけで取れる系統の値の大きい順に並べる。
    opts: top_cards（出す枚数。既定 30）・owned_only（持っているサポカだけ）・card_types（タイプで絞る）・
          top（育成ウマ娘の数。既定 10）。古い入力の size・fixed は使わない（無視する）。
    ancestors: 周回の親と祖6人で、その因子を持つ人数（ancestor_counts）。無ければ 0 人。"""
    req_by_key = {r["key"]: r for r in reqs}
    ancestors = ancestors or {}
    # ◎ のある系統（○のキー → ◎ のスキル名）。サポカのヒントは ○ の名前で載り、○ を取れば ◎ も取れるので、○ のヒントだけで ◎ まで取れると数える
    double = {skill_key(base): name for name, (base, form) in lineage.items() if form == "◎"}
    top_cards = int(opts.get("top_cards", FARM_TOP_CARDS))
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

    def rate_of(bkey, forms):
        """その系統で取れるいちばん上の形の基礎率 × 1.1^人数。◎は○が取れるときだけ（◎のある系統なら、○のヒントだけで◎まで取れる）。"""
        if "金" in forms:
            form = "金"
        elif "白" in forms and ("◎" in forms or bkey in double):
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

    def alone_value(all_forms):
        """そのカード（か育成ウマ娘）1つだけで取れる系統の値の合計と、値の出た系統（値の大きい順）。"""
        new = []
        total = 0.0
        for bkey, forms in all_forms.items():
            v, rate, form = value_of(bkey, forms)
            if v > 1e-12:
                via = forms.get(form) or (double.get(bkey, "") if form == "◎" else "")
                new.append({"key": bkey, "skill": req_by_key[bkey]["skill"], "via": "" if form == "白" else via,
                            "form": form, "rate": rate, "value": v})
                total += v
        new.sort(key=lambda m: -m["value"])
        return total, new

    def card_entry(card):
        cid = str(card["id"])
        lb = owned.get(cid)
        level = card_level(card, lb)
        g, new = alone_value(forms_of(level["hint_skills"]))
        return {"card_id": cid, "name": card["name"], "type": card["type"], "rarity": card["rarity_label"],
                "limit_break": level["limit_break"], "lb_from": "持っている凸" if lb is not None else "最大の凸",
                "owned": cid in owned, "value": g, "new": new}

    rarity_order = {"SSR": 0, "SR": 1, "R": 2}
    entries = [card_entry(c) for c in cards
               if (not types or c["type"] in types) and (not owned_only or str(c["id"]) in owned)]
    # 値の大きい順。同じなら持っているカード → レア度の高い順 → ID の順（並びを決めるだけで、表には出さない）
    entries = [e for e in entries if e["value"] > 1e-12]
    entries.sort(key=lambda e: (-round(e["value"], 12), not e["owned"], rarity_order.get(e["rarity"], 3), e["card_id"]))
    # 周回の育成ウマ娘: 所持スキル（いちばん上のレアリティ・覚醒Lv）だけで取れる系統の値
    chara_rows = []
    for outfit in charas or []:
        if not outfit.get("variants"):
            continue
        variant = max(outfit["variants"], key=lambda v: (v["rarity"], v["rank"]))
        g, new = alone_value(forms_of(variant["skills"]))
        if g > 1e-12:
            chara_rows.append({"name": outfit["name"], "gain": g, "new": new})
    chara_rows.sort(key=lambda r: (-round(r["gain"], 12), r["name"]))
    return {"cards": entries[:top_cards], "cards_total": len(entries), "charas": chara_rows[:top],
            "top_cards": top_cards, "ancestors_used": bool(ancestors)}


def total_value(reqs, table):
    """Σ 点数 × P_miss（取りこぼしの重み。小さいほど要件が埋まっている）。"""
    return sum(r["score"] * table[r["key"]]["p_miss"] for r in reqs)


def recommend_rentals(candidates, parent_a, parent_b, reqs, affinity, ability, candidate_affinity, calc_for=None):
    """候補を1体ずつ2人目の親に入れ、Σ 点数 × (P_miss(今) − P_miss(入れた組)) を出して高い順に並べる。

    calc_for があれば（計算した相性値の前提）、候補を入れた組の6枠を計算し直して使う（親1 も親どうしと G1 で変わる）。
    本人が読んだ candidate_affinity は、それより優先する。"""
    now_table = inheritance_table(pair_slots(parent_a, parent_b), reqs, affinity, ability)
    results = []
    for cand in candidates:
        if parent_a is not None and cand["key"] == parent_a["key"]:
            continue
        if parent_a is not None and same_chara(cand, parent_a):
            continue  # 2人の親に同じキャラは置けない
        aff = dict(affinity)
        calc = calc_for(cand) if calc_for else None
        if calc:
            aff.update(calc)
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
                        "table": new_table, "affinity_used": aff, "affinity_from_candidate": bool(override),
                        "affinity_calc": bool(calc) and not override})
    results.sort(key=lambda r: (-r["gain"], r["candidate"]["key"]))
    return results, now_table


def candidate_group(cand):
    """レンタルの候補の欄の分け方（自分の因子・Discord で共有された因子・サーバーの因子一覧の貸せる／未確認／貸さない）。"""
    if cand["origin"] == ORIGIN_MINE:
        return "共有の因子" if cand.get("shared") else "自分の因子"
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
# 個体の呼び方（「自分の○○因子 ＋ ○○さんの○○因子」の形。「○○因子」には、キャラ名と赤因子の名前を使う）
# ---------------------------------------------------------------------------
# 「○行目」「個体ID」でなく、「自分のキャラA（長距離因子）」「<名前>さんのキャラC（芝因子）」の形で出す。
# キャラ名は衣装を外した名前。赤因子は、その個体の本人の赤因子のうち★がいちばん多いもの（同じ★なら読んだ順）。
# 赤因子が無い個体は「自分のキャラA」だけ。それでも同じ呼び方が複数あるときは、まず赤の★を添え（「長距離因子★3」）、
# それでも同じなら ①②… を付ける。

def short_chara(name):
    """衣装つきのキャラ名「[衣装]キャラ」「【衣装】キャラ」から、キャラ名だけを取り出す。"""
    return re.sub(r"^\s*(\[[^\]]*\]|【[^】]*】|［[^］]*］)\s*", "", name or "").strip()


def label_factor(ind):
    """呼び方に使う赤因子（本人の赤因子で★がいちばん多いもの、同じ★なら読んだ順）。無ければ None。"""
    cands = [(k, f) for k, f in enumerate(ind["own"]) if f["type"] == "赤" and f.get("stars")]
    if not cands:
        return None
    return max(cands, key=lambda kf: (kf[1]["stars"], -kf[0]))[1]


def owner_text(ind, my_names=()):
    """持ち主の言い方。自分の因子なら「自分の」、サーバーの因子一覧や共有の因子なら「<名前>さんの」。"""
    registrant = (ind.get("registrant") or "").strip()
    if ind["origin"] == ORIGIN_MINE and not ind.get("shared"):
        return "自分の"
    if registrant and registrant in my_names:
        return "自分の"
    if registrant:
        return "%sさんの" % registrant
    return "共有の" if ind["origin"] == ORIGIN_MINE else "サーバーの一覧の"


def _call_text(ind, my_names=(), with_stars=False):
    """呼び方「<持ち主><キャラ名>（<赤因子>因子）」。赤因子が無ければ「<持ち主><キャラ名>」。with_stars で赤の★を添える。"""
    chara = short_chara(ind.get("chara")) or ind["label"]
    factor = label_factor(ind)
    text = owner_text(ind, my_names) + chara
    if factor is None:
        return text
    name = factor["name"] if factor["name"].endswith("因子") else factor["name"] + "因子"
    return "%s（%s%s）" % (text, name, "★%d" % factor["stars"] if with_stars else "")


def assign_display_names(individuals, my_names=()):
    """個体ごとに ind["display"]（「自分のキャラA（長距離因子）」の形）を付ける。"""
    groups = {}
    for ind in individuals:
        groups.setdefault(_call_text(ind, my_names), []).append(ind)
    for text, members in groups.items():
        if len(members) == 1:
            members[0]["display"] = text
            continue
        # 同じ呼び方が複数: 赤の★を添え、それでも同じなら ①②…
        sub = {}
        for ind in members:
            sub.setdefault(_call_text(ind, my_names, with_stars=True), []).append(ind)
        for label, same in sub.items():
            for k, ind in enumerate(same, 1):
                mark = "" if len(same) == 1 else (chr(0x2460 + k - 1) if k <= 20 else "(%d)" % k)
                ind["display"] = label + mark


def display_of(ind):
    """個体の呼び方。付いていなければ（直接作った個体など）見分け名か個体ID。"""
    return ind.get("display") or ind["label"]


def pair_text(parent_a, cand):
    """親の組の呼び方「自分のキャラA（長距離因子） ＋ 利用者03さんのキャラC（直線因子）」。1人目の親が無ければ候補だけ。"""
    if parent_a is None:
        return display_of(cand)
    return "%s ＋ %s" % (display_of(parent_a), display_of(cand))


# ---------------------------------------------------------------------------
# 入出力の下回り
# ---------------------------------------------------------------------------

# 入力の deck_text に書けるキー（text と premise は必須）
DECK_TEXT_KEYS = ("text", "factor_text", "premise", "sp", "inherit_sp")


def load_deck_text(spec, root, cards=None, skills=None, charas=None):
    """入力の deck_text（uma-checker の「取得スキル全て」「因子要件のみ」のコピーと前提の JSON）を、uma_checker_csv.load_text で
    読む。返す形は deck_csv の uma_checker_csv.load と同じ（settings・supports・skills）。パスは deck_csv と同じく resolve する。
    skills が渡されていれば（計算の中で読んだ umasim のデータ）、それを使う。無ければ uma_checker_csv が root から読む。"""
    if not isinstance(spec, dict) or not spec.get("text") or not spec.get("premise"):
        raise PlanError("deck_text は {\"text\": 取得スキル全てのパス, \"premise\": 前提.json のパス} の形にしてください"
                        "（省けるもの: factor_text・sp・inherit_sp）。")
    unknown = [k for k in spec if k not in DECK_TEXT_KEYS]
    if unknown:
        raise PlanError("deck_text に知らないキーがあります（%s）。書けるキー: %s" % ("、".join(unknown), "、".join(DECK_TEXT_KEYS)))
    if spec.get("sp") is not None and not isinstance(spec["sp"], dict):
        raise PlanError("deck_text の sp は {\"名前\": 値} の形にしてください（サイトの画面のカードの pt）。")
    data = None
    if skills is not None:
        data = {"meta": {}, "skills": skills, "cards": cards or [], "charas": charas or []}
    return uma_checker_csv.load_text(
        resolve(root, spec["text"]), resolve(root, spec["factor_text"]) if spec.get("factor_text") else None,
        resolve(root, spec["premise"]), root, inherit_sp=spec.get("inherit_sp"), sp_args=spec.get("sp"), data=data)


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


def load_individuals(root, inventory_paths, sheet_paths, my_names=()):
    """自分の因子の CSV（inventory/my-inventory.csv など）とサーバーの因子一覧シートの CSV を読み、個体のリストを返す。
    inventory/server/ の下の CSV（Discord で人が添付したもの）は共有の因子として扱う。
    my_names: サーバーの因子一覧で自分が登録者になっている名前（その個体も「自分の」と呼ぶ）。"""
    individuals = []
    for path in inventory_paths:
        found = parse_inventory_text(read_text(resolve(root, path)), os.path.basename(path))
        if os.path.basename(os.path.dirname(os.path.normpath(resolve(root, path)))) == SHARED_DIR_NAME:
            for ind in found:
                ind["shared"] = True
        individuals += found
    for path in sheet_paths:
        individuals += parse_sheet_text(read_text(resolve(root, path)), os.path.splitext(os.path.basename(path))[0])
    assign_display_names(individuals, tuple(my_names))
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
        if g.get("evo"):
            text += "（親なので継承進化固有。開始時に確定とみなす・ヒント Lv の決まり方は未確認）"
        elif g.get("confirmed"):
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
    # 技能試験の 1 SP あたりの点数の方式（入力の exam_efficiency）: 点数を、因子で付くヒント Lv で
    # 取ったときの値（技能試験の点 − 基準の効率 × 消費 SP）に置き換える。計算は scripts/exam_efficiency.py
    exam_info = None
    if config.get("exam_efficiency") not in (None, False):  # {} や true は既定のまま使う
        import exam_efficiency  # 同じフォルダ
        exam_skills = skills if skills is not None else uma_data.load_converted(root)["skills"]
        try:
            reqs_all, exam_info = exam_efficiency.apply_to_requirements(reqs_all, config["exam_efficiency"], exam_skills)
        except exam_efficiency.ExamError as e:
            raise PlanError("exam_efficiency: %s" % e)
    # 金（rare）は因子で継承できない。技能試験の全スキルの点の CSV に金があっても点数にしない
    rare_keys = set(skill_key(sk["name"]) for sk in skills or [] if sk.get("rarity") == "rare")
    # 継承進化固有があるスキルの名前（親に置くと継承固有の代わりに継承進化固有になる）。
    # 入力の inherit_evo_names が優先。無ければ umasim のデータから引く（データが無ければ空で、そう報告する）
    evo_note = ""
    if config.get("inherit_evo_names") is not None:
        evo_keys = set(skill_key(n) for n in config["inherit_evo_names"])
    else:
        evo_skills = skills
        if evo_skills is None:
            try:
                evo_skills = uma_data.load_converted(root)["skills"]
            except uma_data.DataError:
                evo_skills = []
                evo_note = "umasim のデータが無いので、継承進化固有がある緑因子を見分けていない（親に置いても継承固有として数えた）"
        evo_keys = set(skill_key(n) for n in uma_data.inherit_evo_names(evo_skills))
    deck_keys = set()
    deck_ids = set()
    deck = None
    settings = {}
    deck_label = "uma-checker の CSV の育成ウマ娘"
    if config.get("deck_csv") and config.get("deck_text"):
        raise PlanError("deck_csv と deck_text は同時に使えません。今の uma-checker のテキストなら deck_text だけにしてください。")
    if config.get("deck_csv") or config.get("deck_text"):
        if config.get("deck_text"):
            parsed = load_deck_text(config["deck_text"], root, cards, skills, charas)
            deck_label = "uma-checker のテキストの前提の育成ウマ娘"
        else:
            parsed = uma_checker_csv.load(resolve(root, config["deck_csv"]), root)
        deck_keys = set(skill_key(s["name"]) for s in uma_checker_csv.deck_skills(parsed))
        deck_ids = set(str(s["card_id"]) for s in parsed["supports"] if s["card_id"])
        deck = build_deck(parsed, cards)
        settings = parsed["settings"]
        left = apply_deck_fixed(deck, config.get("deck_fixed"))
        if left:
            raise PlanError("deck_fixed の「%s」がデッキ（%s）のサポカに見つかりません。サポカの ID・正式名・キャラ名のどれかで"
                            "書いてください（デッキのサポカ: %s）。" % ("」「".join(left), "deck_text" if config.get("deck_text") else "deck_csv",
                                                              "・".join(s["name"] for s in deck["supports"])))
    # 育成ウマ娘のキャラ（同じキャラのサポカは本育成のデッキに入れられない）
    trainee_chara, trainee_from = resolve_trainee_chara(config, settings, charas, deck_label)
    # 入れ替えの比較で、外すサポカから失う組のスキルの点数（入力の deck_skill_scores。列 スキル,点数）
    deck_scores = {}
    if config.get("deck_skill_scores"):
        for r in load_requirements(config["deck_skill_scores"], root):
            if r["score"] is not None and r["score"] > 0:
                deck_scores[skill_key(r["skill"])] = {"skill": r["skill"], "score": r["score"], "from": "組のスキルの点数"}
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
            # 技能試験: サポカ・育成ウマ娘・シナリオで取れるスキルは、因子の点数にしない
            skipped.append(dict(r, reason=OWN_SOURCE_REASON))
        elif key in rare_keys:
            skipped.append(dict(r, reason=GOLD_REASON))
        elif r["score"] is None:
            skipped.append(dict(r, reason="点数が無い（未計測）"))
        elif r["score"] <= 0:
            skipped.append(dict(r, reason="点数が0以下"))
        else:
            # デッキで取れる（予算に入らず因子に回した）スキルも、継承率とレンタルの点数には入れる。
            # サポカ提案だけは、既定でこの印のスキルを外す（デッキで既にヒントがあるため）
            reqs.append(dict(r, key=key, deck=key in deck_keys, evo_on_parent=key in evo_keys))
    individuals = load_individuals(root, config.get("inventory", []), config.get("server_sheets", []), config.get("my_names") or [])
    by_key = {i["key"]: i for i in individuals}

    def pick(name):
        if not config.get(name):
            return None
        if config[name] not in by_key:
            raise PlanError("%s の「%s」が自分の因子・サーバーの因子一覧のどちらにもありません。check-inventory / check-sheet で"
                            "キーを確かめてください。" % (name, config[name]))
        return by_key[config[name]]

    def pick_key(key):
        if key not in by_key:
            raise PlanError("farm の parents の「%s」が自分の因子・サーバーの因子一覧のどちらにもありません。check-inventory / check-sheet で"
                            "キーを確かめてください。" % key)
        return by_key[key]

    # サポカ提案に使う要件: exclude_deck_skills（既定 true）なら、デッキで取れるスキルを外す
    exclude_deck = config.get("exclude_deck_skills", True)
    card_reqs = [r for r in reqs if not (exclude_deck and r["deck"])]
    # 失う分の点数: 組のスキルの点数（deck_skill_scores）＞ 要件の点数（点数を付ける要件と、前提の編成で取れる・金で外した行のうち
    # 点数が正のもの。外した行は因子の点数にしないだけで、デッキから取れなくなれば点数ぶん失う）
    lose_scores = {}
    for r in skipped:
        if r.get("reason") in (OWN_SOURCE_REASON, GOLD_REASON) and r.get("score") is not None and r["score"] > 0:
            lose_scores.setdefault(skill_key(r["skill"]), {"skill": r["skill"], "score": r["score"], "from": "要件の点数"})
    for r in reqs:
        lose_scores[r["key"]] = {"skill": r["skill"], "score": r["score"], "from": "要件の点数"}
    lose_scores.update(deck_scores)
    parent_a, parent_b = pick("parent_a"), pick("parent_b")
    check_parent_pair(parent_a, parent_b, "parent_a と parent_b")
    farm_keys = ((config.get("farm") or {}).get("parents") or []) if isinstance(config.get("farm"), dict) else []
    if len(farm_keys) >= 2:
        check_parent_pair(pick_key(farm_keys[0]), pick_key(farm_keys[1]), "farm の parents")
    return {"reqs": reqs, "card_reqs": card_reqs, "skipped": skipped, "individuals": individuals, "parent_a": parent_a,
            "parent_b": parent_b, "deck_ids": deck_ids, "cards": cards, "lower_map": gold_lower_map(skills),
            "scenario_score": scenario_score, "charas": charas or [], "lineage": lineage_map(skills), "evo_note": evo_note,
            "exam_info": exam_info, "deck": deck, "trainee_chara": trainee_chara, "trainee_from": trainee_from,
            "deck_scores_given": bool(config.get("deck_skill_scores")), "lose_scores": lose_scores, "evo_keys": evo_keys,
            "farm_parents": [pick_key(k) for k in ((config.get("farm") or {}).get("parents") or [])
                             ] if isinstance(config.get("farm"), dict) else []}


def chara_key(name):
    """キャラ名をそろえる（NFKC・前後の空白・衣装の [..] を外す。affinity.normalize_name と同じ形）。"""
    text = unicodedata.normalize("NFKC", name or "").strip()
    return re.sub(r"^\[[^\]]*\]\s*", "", text)


def same_chara(a, b):
    """2つの個体が同じキャラか（キャラが分からない個体は同じとみなさない）。"""
    ka, kb = chara_key(a.get("chara")), chara_key(b.get("chara"))
    return bool(ka) and ka == kb


def check_parent_pair(a, b, what):
    """2人の親に同じキャラは置けない。同じならわけを添えて PlanError。"""
    if a is not None and b is not None and same_chara(a, b):
        raise PlanError("%s が同じキャラ（%s）です。2人の親に同じキャラを置くことはできないので、どちらかを別のキャラの個体にしてください"
                        "（祖になら同じキャラを置けます）。" % (what, chara_key(a.get("chara"))))


def ability_slots(value):
    """入力の ability から、相性アビリティのある枠の集合を作る。
    省いたとき・true・「あり」は全枠あり（既定）。
    false・「なし」は全枠なし。枠の名前の一覧なら、その枠だけ。"""
    if value is None or value is True or value in ("あり", "有り"):
        return set(SLOTS)
    if value is False or value in ("なし", "無し"):
        return set()
    if isinstance(value, str):
        value = [value]
    unknown = [v for v in value if v not in SLOTS]
    if unknown:
        raise PlanError("ability の「%s」は枠の名前ではありません（%s）。true・false か、枠の名前の一覧にしてください。"
                        % ("・".join(str(u) for u in unknown), "・".join(SLOTS)))
    return set(value)


def ability_text(slots):
    """相性アビリティの有無の表示（報告用）。"""
    if len(slots) == len(SLOTS):
        return "全枠あり（+%d。既定）" % ABILITY_BONUS
    if not slots:
        return "なし（本人の指定。+0）"
    return "%s だけあり（+%d。本人の指定）" % ("・".join(s for s in SLOTS if s in slots), ABILITY_BONUS)


def scenarios_of(config):
    """相性値の前提の一覧。無ければ「相性値0」の1つ。入力に無い枠は 0。相性アビリティは既定で全枠あり。

    計算した相性値（affinity_calc）の前提は run が calc_scenario で足す（表を読むので、ここでは作らない）。"""
    user = bool(config.get("scenarios"))
    scenarios = config.get("scenarios") or [{"name": ZERO_SCENARIO_NAME, "affinity": {}}]
    out = []
    for sc in scenarios:
        aff = {s: float(sc.get("affinity", {}).get(s, 0)) for s in SLOTS}
        missing = [s for s in SLOTS if s not in sc.get("affinity", {})]
        # 前提ごとの ability > 入力全体の ability > 既定（全枠あり）
        ability = ability_slots(sc["ability"] if "ability" in sc else config.get("ability"))
        out.append({"name": sc.get("name", "前提"), "affinity": aff, "ability": ability,
                    "missing": missing, "from": sc.get("from", ""), "kind": KIND_USER if user else KIND_ZERO, "notes": []})
    return out


def _wins_lookup(g1_wins, slot_key, ind_key):
    """g1_wins から勝ち鞍を引く。枠の名前（今の組だけ）が先、無ければ個体のキー。どちらも無ければ None。"""
    if slot_key and slot_key in g1_wins:
        return g1_wins[slot_key]
    if ind_key and ind_key in g1_wins:
        return g1_wins[ind_key]
    return None


def family_for(parent_a, parent_b, g1_wins, slot_keys_for_b=True):
    """親の組から、6枠のキャラと追加で勝ったG1 を作る（affinity.family_wins に渡す形）。

    追加の勝ち鞍のキー: 枠の名前（親1〜祖4。今の組だけに効く）か、個体のキー（その個体の勝ち鞍）・「<キー>#親1」「<キー>#親2」（その個体の親の勝ち鞍）。
    レンタルの候補を2人目に入れるときは、枠の名前の 親2・祖3・祖4 は今の parent_b のものなので使わない（slot_keys_for_b=False）。"""
    family, wins = {}, {}
    for parent, names, slot_ok in ((parent_a, PARENT_SLOTS["A"], True), (parent_b, PARENT_SLOTS["B"], slot_keys_for_b)):
        if parent is None:
            continue
        family[names[0]] = parent.get("chara", "")
        wins[names[0]] = _wins_lookup(g1_wins, names[0] if slot_ok else None, parent["key"])
        charas = parent.get("parent_charas") or ["", ""]
        for k in range(2):
            family[names[k + 1]] = charas[k]
            wins[names[k + 1]] = _wins_lookup(g1_wins, names[k + 1] if slot_ok else None, "%s#親%d" % (parent["key"], k + 1))
    return family, {k: v for k, v in wins.items() if v is not None}


def calc_scenario(config, prep, root):
    """計算した相性値の前提（affinity_calc。umaishow の表・ツール集シートの足し方・G1 込み）と、候補ごとの計算の関数を作る。

    G1 は「負けたレースはない」前提で、各キャラの育成目標の G1（umasim の goal_race.txt）を全部勝ったものとし、
    入力の extra_g1_wins（古い名前 g1_wins）の追加の勝ち鞍を足す。
    表が無いときは (None, None, 理由) を返し、止めない（報告に理由を出す）。"""
    import affinity  # 循環の import を避けるため、ここで読む（affinity.py が factor_plan を読んでいる）
    trainee = config.get("trainee")
    if not trainee:
        raise PlanError("affinity_calc を使うときは、育成ウマ娘の trainee を書いてください（例 \"trainee\": \"[衣装]キャラ\"）。")
    table = config.get("_affinity_table") or affinity.load_table(root)
    if table is None:
        return None, None, ("計算した相性値は出していません（相性の表がありません。python scripts/affinity.py fetch で取ってくると出ます）")
    extra_input = config.get("extra_g1_wins") if config.get("extra_g1_wins") is not None else config.get("g1_wins")
    g1_wins = {k: affinity.race_set(v) for k, v in (extra_input or {}).items()}
    if "_affinity_goals" in config:
        goal_map = config["_affinity_goals"]  # テスト用（affinity.build_goal_map の形）
    else:
        goal_map = affinity.load_goal_map(root, prep.get("charas") or None)
    family, extra = family_for(prep["parent_a"], prep["parent_b"], g1_wins)
    wins, missing = affinity.family_wins(goal_map, family, extra)
    try:
        slots = affinity.slot_affinities(table, trainee, family, wins)
    except affinity.AffinityError as e:
        raise PlanError(str(e))
    notes = [affinity.goal_note(goal_map)]
    for slot in SLOTS:
        for u in slots[slot]["unknown"]:
            notes.append("%s の %s → 0 として計算" % (slot, u))
    if missing:
        notes.append("育成目標のデータに無いキャラ（その枠は追加の勝ち鞍だけで数えた）: %s" % "・".join(missing))
    g1_text = "・".join("%s +%d" % (s, slots[s]["g1"]) for s in SLOTS if slots[s]["g1"])
    sc = {"name": CALC_SCENARIO_NAME, "affinity": {s: float(slots[s]["total"]) for s in SLOTS},
          "ability": ability_slots(config.get("ability")), "missing": [],
          "from": "scripts/affinity.py で計算（%s。G1 の加算: %s）" % (affinity.table_note(table), g1_text or "なし"),
          "kind": KIND_CALC, "notes": notes, "calc_slots": slots}

    def calc_for(cand):
        fam, ex = family_for(prep["parent_a"], cand, g1_wins, slot_keys_for_b=False)
        w, _missing = affinity.family_wins(goal_map, fam, ex)
        got = affinity.slot_affinities(table, trainee, fam, w)
        return {s: float(got[s]["total"]) for s in SLOTS}

    return sc, calc_for, ""


def card_suggestions(config, prep, table, owned, slots, sc):
    """本育成のサポカ提案。デッキ（deck_csv か deck_text）があれば入れ替えの比較（swap_cards）、無ければ足し算（suggest_cards）。
    戻り値は (候補の一覧, 比べ方の情報)。"""
    trainee = prep.get("trainee_chara")
    card_types = config.get("card_types")
    weight = float(config.get("gold_lower_weight", 1))
    info = {"mode": "add", "trainee_chara": trainee, "trainee_from": prep.get("trainee_from", ""),
            "excluded_trainee": trainee_card_names(prep["cards"], trainee, card_types), "notes": []}
    if not trainee:
        info["notes"].append("育成ウマ娘が分からない（入力の trainee も uma-checker の CSV の育成ウマ娘も無い）ので、"
                             "育成ウマ娘と同じキャラのサポカを候補から外していない")
    deck = prep.get("deck")
    if not deck:
        if config.get("deck_skill_scores") or config.get("deck_fixed"):
            info["notes"].append("deck_csv・deck_text が無いので、deck_skill_scores・deck_fixed は使っていない")
        return suggest_cards(prep["cards"], prep["card_reqs"], table, owned, prep["deck_ids"], prep["lower_map"],
                             weight, card_types, trainee), info
    evo_keys = prep.get("evo_keys") or set()
    cache = {}

    def miss_of(key):
        if key in table:
            return table[key]["p_miss"]
        if key not in cache:
            cache[key] = skill_inheritance(slots, key, sc["affinity"], sc["ability"], key in evo_keys)["p_miss"]
        return cache[key]

    same_type = config.get("swap_same_type", True) is not False
    no_option = []
    results = swap_cards(prep["cards"], prep["reqs"], table, owned, deck, prep["lower_map"], weight, card_types, trainee,
                         prep["lose_scores"], miss_of, same_type, no_option)
    info.update({"mode": "swap", "same_type": same_type, "no_option": no_option,
                 "deck_scores_given": prep.get("deck_scores_given", False),
                 "fixed": [{"name": s["name"], "why": s["fixed"]} for s in deck["supports"] if s.get("fixed")],
                 "untyped": [s["name"] for s in deck["supports"] if not s.get("type")],
                 "unmatched_sources": deck["unmatched_sources"],
                 "losses": deck_losses(deck, prep["lose_scores"], miss_of)})
    return results, info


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
           "parent_a_display": display_of(prep["parent_a"]) if prep["parent_a"] else None,
           "parent_b_display": display_of(prep["parent_b"]) if prep["parent_b"] else None,
           "scenario_score": prep["scenario_score"], "evo_note": prep.get("evo_note", ""),
           "exam_info": prep.get("exam_info"),
           "star_scores": star_scores(prep["individuals"], reqs, prep["scenario_score"])}
    scenarios = scenarios_of(config)
    calc_for = None
    if config.get("affinity_calc"):
        # 計算した相性値: 本人の値があればその後ろに並べ（本人の値が先）、無ければ「相性値0」の前に置く
        calc_sc, calc_for, note = calc_scenario(config, prep, root)
        out["affinity_calc_note"] = note
        if calc_sc:
            scenarios = scenarios + [calc_sc] if config.get("scenarios") else [calc_sc] + scenarios
    if prep["parent_a"] is not None:
        # 2人の親に同じキャラは置けないので、親1 と同じキャラの個体はレンタル・2人目の親の候補から外す
        same = [display_of(c) for c in candidates if c["key"] != prep["parent_a"]["key"] and same_chara(c, prep["parent_a"])]
        if same:
            out["same_chara_note"] = "1人目の親と同じキャラなので、2人目の親の候補から外した個体: %s" % "・".join(same)
    for sc in scenarios:
        slots = pair_slots(prep["parent_a"], prep["parent_b"])
        table = inheritance_table(slots, reqs, sc["affinity"], sc["ability"])
        card_info = None
        if config.get("suggest_cards", True):
            card_results, card_info = card_suggestions(config, prep, table, owned, slots, sc)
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
                                          sc["ability"], config.get("candidate_affinity") or {},
                                          calc_for if sc["kind"] == KIND_CALC else None)
        for r in rentals:
            r["group"] = candidate_group(r["candidate"])
            r["pair"] = pair_text(prep["parent_a"], r["candidate"])
            r["stale"] = stale_note(r["candidate"]["checked"], today, stale_days)
        aptitude = None
        if config.get("aptitude"):
            # 適性（S になる確率・勝てるレース）。この組・この相性値の前提のまま計算する（scripts/factor_aptitude.py）
            import factor_aptitude  # 同じフォルダ。factor_aptitude が factor_plan を読むので、ここで読む
            try:
                aptitude = factor_aptitude.compute(config["aptitude"], slots, sc["affinity"], sc["ability"], root)
            except factor_aptitude.AptitudeError as e:
                raise PlanError("aptitude: %s" % e)
        out["scenarios"].append({"scenario": sc, "table": table, "total_miss_value": total_value(reqs, table),
                                 "cards": card_results, "card_info": card_info, "rentals": rentals, "farm": farm,
                                 "aptitude": aptitude})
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


def farm_basis_text(result):
    """周回の値が、どの親の組に合わせた値か（報告の1行）。"""
    a, b = result.get("parent_a_display"), result.get("parent_b_display")
    if a and b:
        return "親の組（%s ＋ %s）で継承しにくいスキルほど値が大きくなるように数えた。組を変えたら出し直す。" % (a, b)
    if a or b:
        return ("1人目の親（%s）だけを置いた組で継承しにくいスキルほど値が大きくなるように数えた。2人目の親を決めたら出し直す。"
                % (a or b))
    return ("親の組を決める前の案。因子化要件のスキルを全部「継承できない」として数えた。"
            "因子を貼ってもらって親の組を決めたら、その組で継承しにくいスキルに合わせて出し直す。")


def _farm_markdown(farm, basis=""):
    """因子周回の使えそうなサポカ（上位30枚）と育成ウマ娘の案の Markdown。サポカの ID は出さない。"""
    def new_text(new):
        """取れる狙い（値の大きい順に6つまで。金経由は「金名→下位」）。割合と値は表に出さない。"""
        names = ["%s→%s" % (m["via"], m["skill"]) if m.get("via") else m["skill"] for m in new[:6]]
        return "、".join(names) + ("ほか %d" % (len(new) - 6) if len(new) > 6 else "")
    shown = len(farm["cards"])
    out = ["### 因子周回で使えそうなサポカ（値の大きい順の上位 %d 枚）" % shown, ""]
    if basis:
        out += [basis, ""]
    out += ["値 = そのカード1枚だけで取れる狙いの値の合計（組み合わせは見ていない。計算の詳細は factor-plan の SKILL.md）。", ""]
    rows = [[e["name"], e["type"], "%.4g" % e["value"], new_text(e["new"])] for e in farm["cards"]]
    out.append(md_table(["サポカ", "タイプ", "値", "取れる狙いのヒント"], rows) if rows else "使えそうなサポカはありません。")
    if farm.get("cards_total", shown) > shown:
        out += ["", "値の出るカードは全部で %d 枚（残りは CSV の .周回.csv）。" % farm["cards_total"]]
    out += ["", "### 因子周回の育成ウマ娘（所持スキルで取れる値）", "",
            "所持スキルは、いちばん上のレアリティ・覚醒Lv のもの。相性値は本人の値で確かめる（ここでは見ていない）。", ""]
    rows = [[i, r["name"], "%.4g" % r["gain"], new_text(r["new"])] for i, r in enumerate(farm["charas"], 1)]
    out += [md_table(["順", "育成ウマ娘", "値", "取れる狙いのヒント"], rows) if rows
            else "所持スキルで値の出る育成ウマ娘はいません。", ""]
    return out


SKILL_HEADERS = ["スキル", "点数", "与える実体（枠・種類★）", "1回以上継承できる確率", "継承できない確率", "継承で付くヒント Lv の期待値"]


def _lost_text(c):
    """失うスキルの表示（点数のある分と、点数の無い分の数）。"""
    parts = ["%s（%.4g）" % (m["skill"], m["value"]) for m in c["lost"]]
    if c.get("lost_unscored"):
        parts.append("点数なし %d 本" % len(c["lost_unscored"]))
    return "、".join(parts) or "なし"


def _cards_markdown(sres, config, top):
    """おすすめのサポカの節（入れ替えの比較か足し算か）。"""
    info = sres.get("card_info") or {"mode": "add", "notes": [], "excluded_trainee": []}
    out = []
    common = []
    if info.get("excluded_trainee"):
        common.append("育成ウマ娘（%s）と同じキャラのサポカは本育成のデッキに入れられないので、候補から外した: %s"
                      % (info["trainee_chara"], "・".join(info["excluded_trainee"])))
    common += info.get("notes") or []
    if config.get("card_types"):
        common.append("候補のタイプ: %s だけ" % "・".join(config["card_types"]))
    if info["mode"] == "swap":
        out += ["### おすすめのサポカ（本育成のデッキとの入れ替えの比較。上位 %d）" % top, "",
                "- デッキ（deck_csv か deck_text）のサポカを1枚外して候補を入れたときの **差 = 得る分 − 失う分** を、候補ごとに差がいちばん大きい外し方で並べた（差の順）。",
                "- 得る分 = 候補のスキル欄にあり、今のデッキ（育成ウマ娘・シナリオを含む）では取れない要件のスキルの Σ 継承できない確率 × 点数"
                "（金は下位の白として数える。「金名→下位」の形で表示）。",
                "- 失う分 = 外すカードがデッキの中で唯一の出どころだったスキル（uma-checker の CSV の出どころの列。育成ウマ娘・シナリオ・"
                "ほかのカード・候補から取れるものは失わない）の Σ 継承できない確率 × 点数。外すカードと候補の両方にあるスキルは、"
                "得る分にも失う分にも入れていない。",
                "- 失う分の点数: " + ("組のスキルは入力の deck_skill_scores の点数、それ以外は因子要件の点数。" if info.get("deck_scores_given")
                                   else "入力の deck_skill_scores（組のスキルの点数）が無いので、因子要件の点数だけ。") +
                "点数の無いスキルは失う分0として数えた（表の「点数なし」）。",
                "- 入れ替えの相手: " + ("候補と同じタイプのカードだけ（umasim のサポカのデータのタイプ。入力の swap_same_type: false で外せる）。"
                                      if info.get("same_type") else "タイプを問わない（入力の swap_same_type: false）。")
                + ("デッキが6枚より少ないので、空き枠に入れる外し方（失う分0）も比べた。" if any(
                    c["remove"] == EMPTY_SLOT for c in sres["cards"]) else "")]
        for f in info.get("fixed") or []:
            out.append("- 固定（外さない）: %s（%s）" % (f["name"], f["why"]))
        if info.get("same_type") and info.get("untyped"):
            out.append("- タイプが分からない（umasim のデータに無い）ので入れ替えの相手にしていないカード: " + "・".join(info["untyped"]))
        if info.get("no_option"):
            out.append("- 同じタイプの入れ替えの相手がデッキに無い（固定を除く）ので並べなかった候補: %d 枚（タイプ: %s）" % (
                len(info["no_option"]), "・".join(sorted(set(x["type"] for x in info["no_option"])))))
        if info.get("unmatched_sources"):
            out.append("- デッキのサポカに当てはまらない出どころ（失わないものとして数えた）: " + "・".join(info["unmatched_sources"]))
        out += ["- " + t for t in common]
        out.append("")
        rows = []
        for i, c in enumerate(sres["cards"][:top], 1):
            marks = "・".join(m for m in ("持っている" if c["owned"] else "",
                                          "デッキに同じキャラ（%s）" % c["same_chara_in_deck"] if c.get("same_chara_in_deck") else "") if m)
            rows.append([i, c["name"], c["type"], c["rarity"], "%d（%s）" % (c["limit_break"], c["lb_from"]), c["remove"],
                         "%.4g" % c["gain"], "%.4g" % c["lose"], "%.4g" % c["score"],
                         "、".join(_matched_text(m) for m in c["matched"]), _lost_text(c), marks])
        out.append(md_table(["順", "候補", "タイプ", "レア", "凸", "外すカード", "得る分", "失う分", "差", "得るスキル（P_miss×点数）",
                             "失うスキル（P_miss×点数）", "印"], rows) if rows else "得る分のある候補はありません。")
        losses = info.get("losses") or []
        if losses:
            out += ["", "#### デッキの各カードを外したときに失う分（候補で補えるものを引く前）", ""]
            out.append(md_table(["カード", "タイプ", "固定", "失う分", "失うスキル（P_miss×点数）"],
                                [[l["name"], l["type"] or "不明", l["fixed"] or "", "%.4g" % l["lose"], _lost_text(l)] for l in losses]))
        out += ["", "数えていないもの: " + SWAP_NOT_COUNTED + "。サポカのスキル欄は、ヒントとイベントで得るスキルを区別していない（umasim のデータ）。", ""]
        return out
    out += ["### おすすめのサポカ（足し算。上位 %d。この組で埋まらないぶんを補う）" % top, "",
            "- **入れ替えの比較ではない（デッキが無い）。** 点数 = Σ 継承できない確率 × 点数を足しただけで、デッキから外すカードで"
            "取れなくなるスキルを引いていない。デッキ（deck_csv か deck_text）を渡すと入れ替えの比較になる。"]
    out += ["- " + t for t in common]
    out.append("")
    rows = []
    for i, c in enumerate(sres["cards"][:top], 1):
        marks = "・".join(m for m, f in (("持っている", c["owned"]), ("デッキにある", c["in_deck"])) if f)
        rows.append([i, c["name"], c["type"], c["rarity"], "%d（%s）" % (c["limit_break"], c["lb_from"]),
                     "%.4g" % c["score"], "、".join(_matched_text(m) for m in c["matched"]), marks])
    out.append(md_table(["順", "サポカ", "タイプ", "レア", "凸", "点数", "当てはまるスキル（P_miss×点数）", "印"], rows)
               if rows else "当てはまるサポカはありません。")
    out += ["", "サポカのスキル欄は、ヒントとイベントで得るスキルを区別していない（umasim のデータ）。"
            "凸・ヒントの出やすさ・ヒント Lv は点数に入れていない（スキルを持つかどうかだけ）。"
            "金は下位の白として数える（「金名→下位」の形で表示）。", ""]
    return out


def render_markdown(result, config, top=20, detail_top=3):
    """結果を Markdown の報告の下書きにする（上位だけ）。"""
    out = ["# 親の組の継承率・おすすめのサポカ・レンタルのおすすめ", "",
           "- 値は、継承2回と実体どうしを独立とし、各回の2パターンからの選択を含まない**控えめな値**（実際より継承しにくく出る）。",
           "- 継承1回の確率 = 基礎継承率 × (100 + 相性アビリティなら 10 + 枠の相性値) / 100（1 を超えたら 1 で止める）。"
           "相性アビリティは、無いと言われない限りあり（+10）で計算している。"
           "基礎継承率は一般に知られている値（白 3/6/9%・緑 5/10/15%・赤 1/3/5%・レース 1/2/3%）。"
           "ただし親の本人の枠（親1・親2）の緑（継承固有）は抽選でなく育成開始時に確定（ヒント Lv ＝ 緑の★）。祖の緑は抽選のまま。"
           "継承進化固有がある緑は、親に置くと継承進化固有になり（その親からは継承固有は来ない）、祖に置くと継承固有のまま。",
           "- 1人目の親: %s ／ 2人目の親: %s" % (result.get("parent_a_display") or "なし",
                                              result.get("parent_b_display") or "なし（レンタルで探す）")]
    if result["expected_hint_level"] is not None:
        src = (config.get("hint_level_distribution") or {}).get("source", "")
        out.append("- 継承で付くヒント Lv の期待値: %.2f（本人のコピーの表から%s。点数の式には入れていない）"
                   % (result["expected_hint_level"], "・" + src if src else ""))
    if result.get("evo_note"):
        out.append("- " + result["evo_note"])
    if result.get("exam_info"):
        # 技能試験の 1 SP あたりの点数の方式（scripts/exam_efficiency.py）。点数＝値で並べたことを書く
        ei = result["exam_info"]
        out.append("- 技能試験の点数は「値（基準との差×SP）」で数えた: 値 = 技能試験の点 − 基準の効率 × 消費 SP"
                   "（因子で付くヒント Lv%d・%s で取ったとき。値が 0 以下のスキルは外した）。%s。元の技能試験の点は"
                   "要件の表（.継承率.csv の「技能試験の点」）に並べた。" % (ei["factor_hint_level"], ei["knowledge"], ei["baseline_text"]))
    if result.get("affinity_calc_note"):
        out.append("- " + result["affinity_calc_note"])
    if result.get("same_chara_note"):
        out.append("- " + result["same_chara_note"])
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
        rows.append([i, display_of(c), c["chara"], "%.2f" % r["score"], "%.2f" % r["own_score"],
                     "、".join("%s %s★%d（%.4g）" % (p["who"], p["skill"], p["stars"], p["value"]) for p in r["parts"][:5]),
                     "" if r["grandparents_found"] else "祖が引けていない"])
    out.append(md_table(["順", "個体", "キャラ", "点数", "うち本人", "主な因子", "注意"], rows) if rows else "点数の付く因子を持つ個体はありません。")
    for sres in result["scenarios"]:
        sc = sres["scenario"]
        out += ["", "## 相性値の前提: %s" % sc["name"], ""]
        aff_text = "・".join("%s %g" % (s, sc["affinity"][s]) for s in SLOTS)
        out.append("- 値の出どころ: %s" % sc.get("kind", KIND_USER))
        out.append("- 枠の相性値: %s%s" % (aff_text, "（%s）" % sc["from"] if sc["from"] else ""))
        if sc["missing"]:
            out.append("- 値が無く 0 にした枠: %s" % "・".join(sc["missing"]))
        for note in sc.get("notes") or []:
            out.append("- " + note)
        if sc.get("kind") == KIND_CALC:
            out.append("- 式はツール集シートの足し方（docs/premises/affinity.md の 6-8）。G1 の加算は、育成目標の G1 を全部勝った前提。"
                       "ゲームの画面や相性値計算シート（本人のコピー）の値があれば、そちらを正とする。"
                       "レンタルの候補は、候補を2人目の親に入れた組ごとに計算し直している（本人が読んだ candidate_affinity があればそちら）。")
        out.append("- 相性アビリティ: %s" % ability_text(sc["ability"]))
        out += ["", "### 今の組の継承率（因子化要件のスキルごと）", "",
                md_table(SKILL_HEADERS, skill_rows(result["requirements"], sres["table"], result["expected_hint_level"])),
                "", "Σ 点数 × 継承できない確率 = %.4g（小さいほど要件が埋まっている）" % sres["total_miss_value"],
                ""]
        out += _cards_markdown(sres, config, top)
        for group in ("貸せる", "貸せるか未確認", "自分の因子", "共有の因子"):
            items = [r for r in sres["rentals"] if r["group"] == group]
            if group == "共有の因子" and not items:
                continue
            # 自分の因子・共有の因子は借りるのでなく、2人目の親にする候補
            kind = "レンタルのおすすめ" if group in ("貸せる", "貸せるか未確認") else "2人目の親のおすすめ"
            out += ["### %s: %s（上位 %d）" % (kind, group, top), ""]
            if not items:
                out += ["候補はありません。", ""]
                continue
            rows = []
            for i, r in enumerate(items[:top], 1):
                c = r["candidate"]
                rows.append([i, r["pair"], c["chara"], "%.4g" % r["gain"],
                             "、".join("%s %s→%s" % (m["skill"], _pct(m["p_any_now"]), _pct(m["p_any_new"]))
                                      for m in r["improved"][:5]),
                             c["registrant"], c["friend_id"], c["checked"], "・".join(x for x in (r["stale"], c["parent_note"]) if x)])
            out += [md_table(["順", "組（1人目の親 ＋ 2人目の親）" if result.get("parent_a") else "2人目の親", "2人目のキャラ", "差分",
                                  "上がるスキル（1回以上継承できる確率）", "登録者", "フレンドID", "確認日", "注意"], rows), ""]
        if sres.get("aptitude"):
            import factor_aptitude  # 同じフォルダ
            out += [factor_aptitude.render_markdown(sres["aptitude"], "今の組の適性（S になる確率・勝てるレース）", "###"), ""]
        if sres.get("farm"):
            out += _farm_markdown(sres["farm"], farm_basis_text(result))
        best = [r for r in sres["rentals"] if r["group"] != "自分の因子"][:detail_top]
        for r in best:
            out += ["#### %s の組の継承率" % r["pair"], "",
                    md_table(SKILL_HEADERS, skill_rows(result["requirements"], r["table"], result["expected_hint_level"])), ""]
    return "\n".join(out)


def write_farm_csv(result, base):
    """因子周回の CSV（.周回.csv）を書く。周回の計算が無ければ書かない。"""
    if not any(s.get("farm") for s in result["scenarios"]):
        return
    with io.open(base + ".周回.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["相性値の前提", "欄", "順", "サポカID・育成ウマ娘", "名前", "タイプ", "値", "取れる狙いのヒント"])
        for sres in result["scenarios"]:
            farm = sres.get("farm")
            if not farm:
                continue
            for label, items in (("サポカ", farm["cards"]), ("育成ウマ娘", farm["charas"])):
                for i, e in enumerate(items, 1):
                    w.writerow([sres["scenario"]["name"], label, i, e.get("card_id", ""), e["name"], e.get("type", ""),
                                "%.6f" % e.get("value", e.get("gain")),
                                " / ".join("%s=%.6f" % (("%s→%s" % (m["via"], m["skill"])) if m["via"] else m["skill"],
                                                        m["value"]) for m in e["new"])])


def write_outputs(result, base):
    """CSV（継承率・サポカ・レンタル）と JSON を、入力の隣に書く。"""
    with io.open(base + ".継承率.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        # 技能試験の 1 SP あたりの点数の方式では、点数＝値。元の技能試験の点と消費 SP を後ろの2列に並べる（それ以外は空）
        w.writerow(["相性値の前提", "組", "スキル", "点数", "与える実体", "1回以上継承できる確率", "継承できない確率",
                    "技能試験の点", "消費SP"])
        for sres in result["scenarios"]:
            tables = [("今の組", sres["table"])] + [(r["pair"], r["table"]) for r in sres["rentals"][:10]]
            for label, table in tables:
                for r in sorted(result["requirements"], key=lambda x: -x["score"]):
                    t = table[r["key"]]
                    w.writerow([sres["scenario"]["name"], label, r["skill"], r["score"], _givers_text(t["givers"]),
                                "%.6f" % t["p_any"], "%.6f" % t["p_miss"],
                                "" if r.get("exam_points") is None else r["exam_points"],
                                "" if r.get("exam_sp") is None else r["exam_sp"]])
    with io.open(base + ".サポカ.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        # 入れ替えの比較（デッキがあるとき）でも足し算（デッキが無いとき）でも同じ列。足し算では 外すカード・失う分・差 が空
        w.writerow(["相性値の前提", "比べ方", "順", "サポカID", "候補", "タイプ", "レア", "凸", "凸の出どころ", "外すカード",
                    "得る分", "失う分", "差", "得るスキル", "失うスキル", "点数の無い失うスキル", "ほかの外し方の差",
                    "持っている", "デッキにある"])
        for sres in result["scenarios"]:
            swap = (sres.get("card_info") or {}).get("mode") == "swap"
            for i, c in enumerate(sres["cards"], 1):
                gained = " / ".join("%s=%.6f" % (("%s→%s" % (m["via"], m["skill"])) if m.get("via") else m["skill"], m["value"])
                                    for m in c["matched"])
                if swap:
                    w.writerow([sres["scenario"]["name"], "入れ替え", i, c["card_id"], c["name"], c["type"], c["rarity"],
                                c["limit_break"], c["lb_from"], c["remove"], "%.6f" % c["gain"], "%.6f" % c["lose"],
                                "%.6f" % c["score"], gained,
                                " / ".join("%s=%.6f" % (m["skill"], m["value"]) for m in c["lost"]),
                                " / ".join(c["lost_unscored"]),
                                " / ".join("%s=%.6f" % (o["name"], o["diff"]) for o in c["others"]),
                                "1" if c["owned"] else "", ""])
                else:
                    w.writerow([sres["scenario"]["name"], "足し算（デッキが無い。入れ替えの比較ではない）", i, c["card_id"],
                                c["name"], c["type"], c["rarity"], c["limit_break"], c["lb_from"], "", "%.6f" % c["score"],
                                "", "", gained, "", "", "", "1" if c["owned"] else "", "1" if c["in_deck"] else ""])
    write_farm_csv(result, base)
    with io.open(base + ".レンタル.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["相性値の前提", "欄", "順", "キー", "組（1人目の親 ＋ 2人目の親）", "2人目のキャラ", "差分", "上がるスキル", "登録者", "フレンドID",
                    "確認日", "注意", "候補の相性値を使った"])
        for sres in result["scenarios"]:
            rank = {}
            for r in sres["rentals"]:
                rank[r["group"]] = rank.get(r["group"], 0) + 1
                c = r["candidate"]
                w.writerow([sres["scenario"]["name"], r["group"], rank[r["group"]], c["key"], r["pair"], c["chara"],
                            "%.6f" % r["gain"], " / ".join("%s=%.6f" % (m["skill"], m["value"]) for m in r["improved"]),
                            c["registrant"], c["friend_id"], c["checked"],
                            "・".join(x for x in (r["stale"], c["parent_note"]) if x),
                            "1" if r["affinity_from_candidate"] else ("計算" if r.get("affinity_calc") else "")])
    with io.open(base + ".因子の点数.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["順", "キー", "個体", "キャラ", "点数", "うち本人", "祖が引けた", "因子ごとの点数"])
        for i, r in enumerate(result.get("star_scores", []), 1):
            c = r["candidate"]
            w.writerow([i, c["key"], display_of(c), c["chara"], "%.2f" % r["score"], "%.2f" % r["own_score"],
                        "1" if r["grandparents_found"] else "",
                        " / ".join("%s %s★%d=%.4g" % (p["who"], p["skill"], p["stars"], p["value"]) for p in r["parts"])])
    slim = {
        "parent_a": result["parent_a"], "parent_b": result["parent_b"],
        "parent_a_display": result.get("parent_a_display"), "parent_b_display": result.get("parent_b_display"),
        "requirements": result["requirements"],
        "skipped": result["skipped"], "expected_hint_level": result["expected_hint_level"],
        "affinity_calc_note": result.get("affinity_calc_note", ""),
        "exam_info": result.get("exam_info"),
        "star_scores": [{"key": r["candidate"]["key"], "display": display_of(r["candidate"]), "score": r["score"], "own_score": r["own_score"],
                         "grandparents_found": r["grandparents_found"]} for r in result.get("star_scores", [])[:100]],
        "scenarios": [{
            "name": s["scenario"]["name"], "affinity": s["scenario"]["affinity"],
            "kind": s["scenario"].get("kind"), "from": s["scenario"].get("from", ""), "notes": s["scenario"].get("notes") or [],
            "ability": [x for x in SLOTS if x in s["scenario"]["ability"]], "missing": s["scenario"]["missing"],
            "table": s["table"], "total_miss_value": s["total_miss_value"],
            "cards": s["cards"][:50], "card_info": s.get("card_info"),
            "farm": ({"cards": [{k: e[k] for k in ("card_id", "name", "type", "value", "new")} for e in s["farm"]["cards"]],
                      "charas": s["farm"]["charas"]} if s.get("farm") else None),
            "rentals": [{"key": r["candidate"]["key"], "pair": r["pair"], "group": r["group"], "gain": r["gain"],
                         "improved": r["improved"], "stale": r["stale"]} for r in s["rentals"][:50]],
            "aptitude": s.get("aptitude"),
        } for s in result["scenarios"]],
    }
    with io.open(base + ".result.json", "w", encoding="utf-8") as f:
        json.dump(slim, f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# コマンドの入口
# ---------------------------------------------------------------------------

def farm_config(config):
    """farm コマンドの入力: 周回の計算だけをする形にそろえる（サポカ提案はしない。因子の在庫は無くてよい）。"""
    conf = dict(config)
    conf["farm"] = config.get("farm") or True
    conf["suggest_cards"] = False
    conf.setdefault("inventory", [])
    if not conf.get("parent_a") and not conf.get("parent_b"):
        # 親が無いと継承できない確率は全部 1 で、相性値の前提によらない。前提は1つだけにする
        conf["scenarios"] = (config.get("scenarios") or [{"name": ZERO_SCENARIO_NAME, "affinity": {}}])[:1]
        conf.pop("affinity_calc", None)
    return conf


def render_farm_markdown(result):
    """farm コマンドの報告の下書き（周回のサポカと育成ウマ娘の案だけ）。"""
    out = ["# 因子周回で使えそうなサポカと育成ウマ娘の案", ""]
    basis = farm_basis_text(result)
    many = len(result["scenarios"]) > 1
    for sres in result["scenarios"]:
        if many:
            out += ["## 相性値の前提: %s" % sres["scenario"]["name"], ""]
        out += _farm_markdown(sres["farm"], basis)
    if result.get("skipped"):
        out += ["点数から外した要件: %s" % "、".join("%s（%s）" % (r["skill"], r["reason"]) for r in result["skipped"]), ""]
    return "\n".join(out)


def render_individuals(individuals):
    """個体の一覧（キー・呼び方・キャラ・レンタル・因子の数・祖の注意）。キーは入力の parent_a などに書く値。"""
    rows = []
    for i in individuals:
        rental = {True: "貸せる", False: "貸さない", None: "未確認"}[i["rental"]] if i["origin"] != ORIGIN_MINE else ""
        rows.append([i["key"], display_of(i), i["chara"], rental, len(i["own"]),
                     "・".join(str(len(p)) if p is not None else "?" for p in i["parents"]), i["checked"], i["parent_note"]])
    return md_table(["キー", "呼び方", "キャラ", "レンタル", "本人の因子", "親1・親2 の因子", "確認日", "注意"], rows)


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
    p_ci = sub.add_parser("check-inventory", help="自分の因子の CSV の個体の一覧を出す")
    p_ci.add_argument("paths", nargs="+")
    p_run = sub.add_parser("run", help="入力の JSON から計算する")
    p_run.add_argument("config", help="入力の JSON のパス")
    p_farm = sub.add_parser("farm", help="因子周回で使えそうなサポカと育成ウマ娘の案だけを出す（因子の在庫は無くてよい）")
    p_farm.add_argument("config", help="入力の JSON のパス")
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
        elif args.command == "farm":
            config_path = resolve(root, args.config)
            result = run(farm_config(json.loads(read_text(config_path))), root)
            base = os.path.splitext(config_path)[0]
            write_farm_csv(result, base)
            text = render_farm_markdown(result)
            with io.open(base + ".md", "w", encoding="utf-8") as f:
                f.write(text + "\n")
            print(text)
            print()
            print("書いたもの: %s.周回.csv・.md" % os.path.relpath(base, root))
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
