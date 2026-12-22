#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""uma-checker のテキストのコピー（または古い「CSV保存」のファイル）を読み、取れるスキルの一覧と前提を取り出す。

使い方（リポジトリの直下で実行する）:
    今の uma-checker（2026-12-22 以降。「CSV保存」が無くなった）:
    python scripts/uma_checker_csv.py --text <取得スキル全て.txt> --factor-text <因子要件のみ.txt> --premise <前提.json>
        取得にしたスキルの一覧と前提を Markdown で出す。必要 SP は umasim のデータから数え、サイトの総SP と合うか確かめる
        （合わなければ止める）。--json・--deck・--all・--inherit・--awakening-max は CSV と同じように使える。
    python scripts/uma_checker_csv.py --text <取得スキル全て.txt> --premise <前提.json> --inherit-sp 720
        「因子要件のみ」が無いとき（因子要件の印は付かない）。継承固有の仮の行の SP の和を --inherit-sp で渡す。
    2026-12-22 以前の uma-checker の「CSV保存」のファイル（uma-skill-plan.csv）:
    python scripts/uma_checker_csv.py <CSVのパス>            取得にしたスキルの一覧と前提を Markdown で出す
    python scripts/uma_checker_csv.py <CSVのパス> --deck     出どころのあるスキル（デッキで取れるもの）を全部出す
    python scripts/uma_checker_csv.py <CSVのパス> --all      全スキルの行を出す（多いので確かめるときだけ）
    python scripts/uma_checker_csv.py <CSVのパス> --json     表の代わりに JSON で出す
    python scripts/uma_checker_csv.py <CSVのパス> --inherit セイリオス:3   継承固有の必要 SP（見込み）を別の表で出す
    python scripts/uma_checker_csv.py <CSVのパス> --alt <金の選択だけを替えたCSV>   選択式の金の候補を --json に入れる（何回でも。CSV だけ）
    python scripts/uma_checker_csv.py <CSVのパス> --awakening-max 7   育成ウマ娘の覚醒 Lv が 7 まであるときの指定（省くと所持スキルの数で決める）
    CSV のパスと --text は同時に使えない。

テキストの入力（2026-12-22 に今の uma-checker の見本で確かめた形）:
    - 「取得スキル全て」のコピー: 1行目「合計スキル数: N」、2行目「総SP: 8803pt（…）」、空行で区切った節。節の見出しは
      「ウマ娘所持スキル（7スキル）」「育成イベント（2スキル）」「シナリオ（6スキル）」「サポカ1：トウカイテイオー（8スキル）」、
      カテゴリの節（「パッシブ（5スキル）」など。出どころの無いスキル＝因子要件など）、最後に「継承固有（6スキル）」。
      各行は「スキル名（Lv N）」。継承固有の節の行はどのキャラか分からない仮の行（名前も「継承固有」）。
    - 「因子要件のみ」のコピー: 因子要件のスキルの行と、末尾の合計の行（因子要件SP（ヒントLv3/Lv5）・取得元の SP 合計・
      継承固有スキルのSP合計・総合計）。◎ のスキルが「右回り○」のように ○ の名前で出るので、◎ と ○ の違いを吸収して突き合わせる。
    - 前提の JSON（Claude が本人の言葉から書く）。キー: character（衣装の名前。例 "[The Changer]アーモンドアイ"）、
      knowledge（切れ者／勉強家／なし。kiremono／benkyoka／normal でも可。省くと、3つで数えて総SP と合うものが1つだけならそれ
      を使い「総SP から決めた」と出す）、scenario、course、distance、surface（芝／ダート）、turn（右回り／左回り）、
      runningStyle（逃げ／先行／差し／追込）、season、weather、groundCondition、timeOfDay、supports（サポカの名前の並び＝枠の順。
      例 "[天才的ユートピア]トウカイテイオー"）。知らないキーは書き間違いとみなして止める。
    - 必要 SP はスクリプトが数える（下の「必要 SP の数え方」）。数えた和（＋継承固有の仮の行の SP）がサイトの総SP と合うか、
      「因子要件のみ」があれば因子要件SP（Lv3・Lv5）・取得元の SP 合計とも合うかを確かめ、合わなければ差と手がかりを出して止める。
    - 継承固有の仮の行の SP は「因子要件のみ」の「継承固有スキルのSP合計」をそのまま使う（無ければ --inherit-sp。どちらも無ければ止める）。
      行ごとの必要 SP は空のまま（どのキャラか分からない）。どの継承固有にするかの見込みは --inherit で別の表に出す。
    - 出どころは節の見出しから（サポカの節は前提のサポカの名前と合わせて「トウカイテイオー [天才的ユートピア]」の形）。
      スキルは1つの節にしか出ないので、複数の出どころは分からない。
    - 同名が複数あるスキルは、決めつけずに一覧にして止める。
    - 名前で umasim のデータを引けないスキル（umasim のデータに無いスキル（デバフの駆け引き・けん制・焦り・ためらい・トリック・
      目くらまし・読解力・鋭い眼光など）か、名前の違い。どちらか区別はつかない）は、--sp 名前:値（何回でも。全角のコロンも可）で
      サイトの画面のカードの pt を渡すと、その値で数える（ID は空、メモに「画面の値を手で入れた」）。--sp が無く、そういうスキルが
      1つだけなら、総SP（と「因子要件のみ」の内訳のそのスキルが入る側の和）との差から決める（メモと照合の節に「総SP との差から決めた」）。
      2つ以上・差がおかしいときは止めて、--sp で渡すよう出す。
    - 選択式の金の選択（goldChoice）はテキストに出ないので、--alt は使えない（指定すれば止める）。

人が見る一覧（Markdown）に出さないもの（--json には入る）:
    - サポカの ID（support の行の card_id）。
    - 選択式の金（goldChoice）・シナリオのイベントの選択（scenarioEventChoice）の表。--alt の結果も --json の gold_choice_report に入る。
    - 継承固有の行（inheritance-unique-…）のメモ。

育成ウマ娘の所持スキル（apply_owned_skills）:
    育成ウマ娘が持っているスキル（所持スキル。覚醒で増えるものを含む）は、どれもヒント Lv3 で取れる。覚醒 Lv が 7 まであるキャラは Lv5。
    uma-checker の CSV では、所持スキルが Lv1・出どころなしと出ることがあるので、umasim のデータの衣装の所持スキルにあたる行は、
    ヒント Lv を Lv3（--awakening-max 7 なら Lv5）に直し、出どころを「育成ウマ娘（所持スキル）」にする。◎と○は同じヒント Lv にそろえる。
    必要 SP は数え直さず、CSV の値のまま（uma-checker の下のバーの数字が正で、所持スキルの SP も入っている）。
    テキストの入力でも同じで、総SP との照合はテキストの Lv で行い、所持スキルの直しはヒント Lv と出どころだけ（必要 SP は照らした値のまま）。
    今のサイトでは所持スキルがすでに Lv3 で出ているので、直す行はふつう無い。
    直す前の値は csv_hint_level・csv_required_sp・csv_sources に残す（テキストでも同じ名前）。
    覚醒 Lv が 7 まであるかは所持スキル（覚醒スキル込み）の数で分かる（9 個なら 7 まで、7 個なら 5 まで）。umasim のデータの
    衣装の rank は 1〜5 だけで、今は全衣装が 7 個なので、9 個あるキャラは --awakening-max 7 で渡す。

CSV の形（2026-12-15 に uma-checker の画面で確かめた範囲）:
    見出しは "kind","id","value","name","source","hintLevel","requiredSp"。
    - kind=setting: 前提（knowledge＝切れ者／勉強家、character、scenario、course、distance など）。
    - kind=support: デッキのサポカ（ID・slot1〜・名前）。id と value のどちらが slot かは決め打ちしない。
    - kind=skill: value が「取得(1/0):ヒントLv:印」。印が factor なら因子要件にしたスキル。
      source は出どころ（複数は " / " 区切り、無ければ空）。requiredSp は必要 SP。
    - name 列は ◎ のスキルでも ○ の名前になっていることがあるので、名前は ID で umasim のデータから引き直す。
    2026-12-16 にサイトのコードで確かめて足したこと:
    - kind=goldChoice: サポカの金の選択（金を2つから1つ選ぶサポカ）。id はサイトの中のグループの名前、value は選んだ金のスキルの ID。
    - kind=scenarioEventChoice: シナリオのイベントの選択（id はグループ、value は選んだもの）。
    - setting の knowledge の値は normal（なし）・kiremono（切れ者）・benkyoka（勉強家）の3つ。
    - 新しいサポカのスキルには、サイトの仮の ID（9100000xx など）が付くことがある。umasim のデータに ID が無いときは、
      CSV の名前で umasim のデータを引き、1つに決まればその ID に合わせる（umasim_id とメモに残す）。
    選択式の金（2026-12-19 に足したこと）:
    - goldChoice の行には、グループの名前（サイトの中の名前）と値が1つずつしか無く、候補の金の一覧は CSV に無い。
      値はスキルの ID のことも、イベントの選択肢の ID のこともある（2026-12-19 に実物の CSV で確かめた。下の「選択式の金」）。
    - そこで、uma-checker でその金の選択だけを替えて保存した CSV を --alt で渡してもらい、選択肢ごとの選んだ金を
      CSV どうしの差から推定して並べる（名前・ヒント Lv・必要 SP はその CSV の行のまま）。替えたことで変わった行も並べる。
    - --alt が無いときは、そのサポカの金のヒント Lv から推定するだけにし、同じサポカのほかの金を「候補かは未確認」として並べる。

必要 SP の数え方（テキストの入力。2026-12-22 にサイトのコードを読み、見本の 87 件・古い CSV の 627 行で確かめた。詳しくは
HINT_DISCOUNT_PERMILLE のところ）:
    - 必要 SP = 素の SP の和 × 割引（千分率）÷ 1000 の切り捨て。割引 = ヒント Lv 0〜5 の 1000・900・800・700・650・600 から
      切れ者 100／勉強家 40 を引く。金はヒント Lv3 を上限にする。整数で計算する（浮動小数点では 170 × 0.7 が 118 になりサイトと合わない）。
    - 素の SP の和: 金は自分の分だけ、金でないスキルは下位（◎ に対する ○）の分を足す。自分の分は umasim の累積の sp から
      同じ group の白で sp が小さいものの最大を引いた値。
    - 総SP = 取得にしたスキルの必要 SP の和（◎ と ○ を両方取得にしたときの ○ は外す）＋ 継承固有の仮の行の SP。

決まり:
    - 人が見る Markdown の前提の表は、setting の値を日本語に読み替えて出す（nakayama→中山・right→右回り・sashi→差し・kiremono→切れ者 など。
      読み替えの表は SETTING_VALUE_JA。意味の分からないコードは推測で訳さずコードのまま。--json の値はコードのまま）。
    - CSV では、必要 SP は CSV の数字をそのまま出す（数え直さない）。取得にした行の requiredSp を足した値は、
      画面の下のバーの総 SP と合わないことがある（上位と下位の数え方が未確認のため）。総 SP は画面の数字を正とする。
    - 継承固有（umasim の rarity が inherit。他キャラの固有スキルを因子で継承した版）は、uma-checker の「CSV保存」では
      `inheritance-unique-1`（継承の固有）の行にまとめられ、どのキャラのものかが分からない（必要 SP は版で変わる）。
      そこで --inherit 名前:Lv で指定したものを、uma-checker の外の別の表に「見込み」として出す（下の INHERIT_* を参照）。
    - Python 3.9 以上、標準ライブラリだけ。umasim（mee1080、AGPL-3.0）のデータは uma_data.py で手元に置いたものを読む。
"""

import argparse
import csv
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py（umasim のデータの読み込み）

# CSV の見出し（この順で並ぶ。足りない列があれば止める）
EXPECTED_HEADER = ["kind", "id", "value", "name", "source", "hintLevel", "requiredSp"]

# setting の行の id のうち、記録の前提として見せるもの（並び順も兼ねる）
SETTING_ORDER = [
    "character", "scenario", "scenarioChoice", "knowledge", "course", "distance", "surface", "turn",
    "season", "weather", "groundCondition", "timeOfDay", "runningStyle",
]

# setting の id の日本語の呼び名（表示用）
SETTING_JA = {
    "character": "育成ウマ娘",
    "scenario": "シナリオ",
    "scenarioChoice": "シナリオの選択",
    "knowledge": "切れ者／勉強家",
    "course": "コース",
    "distance": "距離",
    "surface": "芝／ダート",
    "turn": "回り",
    "season": "季節",
    "weather": "天候",
    "groundCondition": "バ場",
    "timeOfDay": "時間帯",
    "runningStyle": "脚質",
}

# setting の値の日本語の読み替え（人が見る Markdown の前提の表だけに使う。--json の値はコードのまま）。
# 意味が分かるコードだけを書く。表に無い値は推測で訳さず、コードのまま出す。
SETTING_VALUE_JA = {
    "knowledge": {"normal": "なし", "kiremono": "切れ者", "benkyoka": "勉強家"},
    "surface": {"turf": "芝", "dirt": "ダート"},
    "turn": {"right": "右回り", "left": "左回り"},
    "season": {"spring": "春", "summer": "夏", "autumn": "秋", "winter": "冬"},
    "weather": {"sunny": "晴", "cloudy": "曇", "rainy": "雨", "snowy": "雪"},
    "groundCondition": {"good": "良"},
    "timeOfDay": {"day": "昼"},
    "runningStyle": {"nige": "逃げ", "senko": "先行", "sashi": "差し", "oikomi": "追込"},
}

# 継承固有（uma-checker の外で見込む）------------------------------------------------------
# 決め:
#   - 親2体の継承固有は、育成開始時に確定でヒントがもらえる。ヒント Lv ＝ その親の緑因子の★（1〜3）。
#     さらに育成中2回の継承の抽選で Lv が足されることがある（上限5）。
#   - 祖4体の継承固有は、2回の継承の抽選で来たときだけ。来なければ取れない。
#   - 素の必要 SP は umasim のデータ（rarity == "inherit" の sp）から読む。決め打ちしない。
#   - 必要 SP = 素の SP × 割引の百分率 // 100。割引はヒント Lv 0〜5 ごと。

# 割引の百分率（ヒント Lv 0〜5）。切れ者・勉強家・なし
INHERIT_DISCOUNT = {
    "kiremono": ("切れ者", (90, 80, 70, 60, 55, 50)),
    "benkyo": ("勉強家", (96, 86, 76, 66, 61, 56)),
    "none": ("なし", (100, 90, 80, 70, 65, 60)),
}

# ヒント Lv の上限
INHERIT_MAX_LV = 5

# 継承固有の行（id が inheritance-unique-…）かどうか（この行にはデータの ID・指定の仕方のメモを付けない）
INHERIT_ROW_ID_PREFIX = "inheritance-unique"

# 育成ウマ娘の所持スキル -------------------------------------------------------------------------
# 持ち主が教えた前提: 所持スキルはどれもヒント Lv3 で取れる。覚醒 Lv が 7 まであるキャラは Lv5。◎と○は同じヒント Lv。
# 覚醒 Lv の上限（5 か 7）→ 所持スキルのヒント Lv
AWAKENING_MAX_DEFAULT = 5
OWNED_HINT_LEVEL = {5: 3, 7: 5}
# 覚醒 Lv が 7 まであるかは、育成ウマ娘の所持スキル（覚醒スキル込み）の数で分かる: 9 個なら 7 まで、7 個なら 5 まで。
AWAKENING_7_SKILL_COUNT = 9

# 所持スキルの行の出どころ（CSV で空だったり、キャラの名前だけだったりするものをこれにそろえる）
OWNED_SOURCE_LABEL = "育成ウマ娘（所持スキル）"

# 名前で所持スキルを引くときに外す区分（固有・継承固有・special は所持スキルの欄に入らない）
OWNED_LOOKUP_SKIP_RARITIES = ("inherit", "unique", "special")

# 継承固有の表のメモ
# 候補はいくつでも出す。組に採用できるのは6個まで（親2人＋祖4人）だが、それは段階2の選び方で守る
INHERIT_ROW_NOTE = "緑の★を Lv にした見込み（親の分は開始時に確定、祖の分は継承の抽選で来たときだけ）。2回の継承で Lv が上がれば安くなる。ゲームの画面の数字を正とする"


class CheckerCsvError(Exception):
    """CSV の形が想定と違うなど、利用者に知らせて止めるべきこと。"""


def _to_int_or_none(value):
    """数字なら整数に、空や数字でなければ None にする。"""
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        try:
            return int(float(value))
        except ValueError:
            return None


def parse_skill_value(value):
    """「1:1:factor」の形を (取得したか, ヒントLv, 印) にする。読めない部分は None。"""
    parts = (value or "").split(":")
    acquired = None
    if parts and parts[0].strip() in ("0", "1"):
        acquired = parts[0].strip() == "1"
    hint = _to_int_or_none(parts[1]) if len(parts) > 1 else None
    mark = parts[2].strip() if len(parts) > 2 and parts[2].strip() else ""
    return acquired, hint, mark


def split_sources(source):
    """出どころの欄を " / " で分けてリストにする（空なら空のリスト）。"""
    return [s.strip() for s in (source or "").split(" / ") if s.strip()]


def parse_text(text):
    """CSV の文字列を読み、{"settings", "supports", "skills"} を返す。"""
    reader = csv.reader(io.StringIO(text.lstrip("﻿")))
    rows = list(reader)
    if not rows:
        raise CheckerCsvError("CSV が空です。uma-checker の「CSV保存」で保存したファイルか確かめてください。")
    header = [h.strip() for h in rows[0]]
    if header[:len(EXPECTED_HEADER)] != EXPECTED_HEADER:
        raise CheckerCsvError(
            "1行目の見出しが想定と違います（%s）。uma-checker の「CSV保存」のファイルか確かめてください。"
            "サイトの形が変わったときは、このスクリプトを直す必要があります。" % ",".join(header))
    settings = {}
    supports = []
    skills = []
    gold_choices = []
    scenario_event_choices = []
    for number, row in enumerate(rows[1:], 2):
        if not any(c.strip() for c in row):
            continue
        row = (row + [""] * len(EXPECTED_HEADER))[:len(EXPECTED_HEADER)]
        kind, ident, value, name, source, hint_level, required_sp = [c.strip() for c in row]
        if kind == "setting":
            settings[ident] = {"value": value, "name": name}
        elif kind == "support":
            # id と value のどちらが slot の番号かは決め打ちしない
            if value.lower().startswith("slot"):
                slot, card_id = value, ident
            elif ident.lower().startswith("slot"):
                slot, card_id = ident, value
            else:
                slot, card_id = "", ident or value
            supports.append({"slot": slot, "card_id": card_id, "name": name, "line": number})
        elif kind == "skill":
            acquired, hint_from_value, mark = parse_skill_value(value)
            hint = _to_int_or_none(hint_level)
            skills.append({
                "id": ident,
                "acquired": acquired,
                "hint_level": hint if hint is not None else hint_from_value,
                "factor_mark": mark == "factor",
                "mark": mark,
                "csv_name": name,
                "name": name,
                "name_note": "",
                # umasim のデータでの ID（apply_skill_names で決める。見つからなければ None）
                "umasim_id": None,
                # umasim のデータでの区分（rare＝金 など。apply_skill_names で決める。見つからなければ None）
                "rarity": None,
                "sources": split_sources(source),
                "required_sp": _to_int_or_none(required_sp),
                "line": number,
            })
        elif kind == "goldChoice":
            # サポカの金の選択。id はサイトの中のグループの名前、value は選んだ金のスキルの ID（2026-12-16 に確かめた）
            gold_choices.append({"group": ident, "skill_id": value, "name": "", "line": number})
        elif kind == "scenarioEventChoice":
            # シナリオのイベントの選択。値の意味はサイトの中の名前なので、そのまま残す
            scenario_event_choices.append({"group": ident, "choice": value, "line": number})
        else:
            raise CheckerCsvError(
                "%d 行目の kind が %r でした（setting / support / skill / goldChoice / scenarioEventChoice のはず）。"
                "サイトの形が変わったときは、このスクリプトを直す必要があります。" % (number, kind))
    if not skills:
        raise CheckerCsvError("skill の行がありません。uma-checker の「CSV保存」のファイルか確かめてください。")
    # 金の選択の名前は、同じ CSV の skill の行から引く（あとで apply_skill_names が umasim の名前に置き換える）
    csv_names = {s["id"]: s["csv_name"] for s in skills}
    for choice in gold_choices:
        choice["name"] = csv_names.get(choice["skill_id"], "")
    return {"settings": settings, "supports": supports, "skills": skills,
            "gold_choices": gold_choices, "scenario_event_choices": scenario_event_choices}


def apply_skill_names(parsed, skill_list):
    """スキル名を ID で umasim のデータから引き直す。CSV の名前と違えば name_note に残す。

    skill_list は uma_data の変換後のスキル（{"id","name",...} のリスト）。データに無い ID（継承固有の
    inheritance-unique-1 など）は CSV の名前のまま残す。
    """
    by_id = {s["id"]: s for s in skill_list}
    for skill in parsed["skills"]:
        found = by_id.get(skill["id"])
        if found is None and skill["id"].isdigit():
            # 新しいサポカのスキルはサイトの仮の ID（9100000xx など）のことがあるので、名前で引き直す（2026-12-16）
            found, why = find_by_name(skill_list, skill["csv_name"])
            if found is not None:
                skill["name"] = found["name"]
                skill["umasim_id"] = found["id"]
                skill["rarity"] = found.get("rarity")
                _add_note(skill, "umasim のデータに無い ID（サイトの仮の ID と見られる）。名前で umasim の ID %s に合わせた" % found["id"])
            else:
                _add_note(skill, "データに見つからない（ID でも名前でも。%s。CSV の名前のまま）" % why)
            continue
        if found is None:
            # 継承固有の行は、どのキャラのものか指定できないのが決まりなので、メモを付けない
            if not skill["id"].startswith(INHERIT_ROW_ID_PREFIX):
                _add_note(skill, "データに無い ID（CSV の名前のまま）")
            continue
        skill["name"] = found["name"]
        skill["umasim_id"] = found["id"]
        skill["rarity"] = found.get("rarity")
        if found["name"] != skill["csv_name"]:
            _add_note(skill, "CSV の名前は「%s」" % skill["csv_name"])
    names = {s["id"]: s["name"] for s in parsed["skills"]}
    for choice in parsed.get("gold_choices", []):
        choice["name"] = names.get(choice["skill_id"], choice["name"])
    return parsed


# 名前で引くときに外す区分（育成でデッキから取るスキルではないもの。同じ名前の別物と取り違えないため）
NAME_LOOKUP_SKIP_RARITIES = ("inherit", "unique", "special", "evo")


def find_by_name(skill_list, name):
    """CSV の名前で umasim のスキルを1つに決める。(見つかったスキルか None, 見つからないわけ) を返す。

    完全一致（全角半角・大小をそろえて比べる）だけを使い、部分一致はしない。継承固有・固有・進化などは外す。
    """
    key = uma_data.normalize(name or "").strip()
    if not key:
        return None, "CSV の名前が空"
    hits = [s for s in skill_list if s.get("rarity") not in NAME_LOOKUP_SKIP_RARITIES
            and uma_data.normalize(s["name"]).strip() == key]
    if len(hits) == 1:
        return hits[0], ""
    if not hits:
        return None, "同じ名前のスキルが無い"
    return None, "同じ名前が %d 件（%s）" % (len(hits), ", ".join(s["id"] for s in hits))


def _add_note(skill, text):
    """メモ（name_note）に1つ足す。すでにあれば「／」でつなぐ。"""
    skill["name_note"] = "／".join(x for x in (text, skill["name_note"]) if x)


def deck_skills(parsed):
    """出どころのあるスキル（ウマ娘・サポカ・シナリオなどで取れるもの）の行。"""
    return [s for s in parsed["skills"] if s["sources"]]


def acquired_skills(parsed):
    """取得にしたスキルの行。"""
    return [s for s in parsed["skills"] if s["acquired"]]


# 育成ウマ娘の所持スキル ------------------------------------------------------------------------

def owned_hint_level(awakening_max):
    """覚醒 Lv の上限（5 か 7）から、所持スキルのヒント Lv（3 か 5）を返す。それ以外は止める。"""
    if awakening_max not in OWNED_HINT_LEVEL:
        raise CheckerCsvError("--awakening-max は %s のどちらかで指定してください（値: %s）。" % (
            " か ".join(str(k) for k in sorted(OWNED_HINT_LEVEL)), awakening_max))
    return OWNED_HINT_LEVEL[awakening_max]


def detect_awakening_max(outfit):
    """衣装の所持スキル（覚醒スキル込み）の数から覚醒 Lv の上限を決める。9 個以上なら 7、それより少なければ 5。

    返り値は（上限, 数）。umasim のデータが 7 個までしか載せていない衣装は 5 になるので、9 個あるキャラは --awakening-max 7 で渡す。
    """
    count = len(outfit_skill_names(outfit))
    return (7 if count >= AWAKENING_7_SKILL_COUNT else AWAKENING_MAX_DEFAULT), count


def find_outfit(charas, parsed):
    """character の行（CSV は衣装の ID、テキストの前提は「[The Changer]アーモンドアイ」のような衣装の名前）から、
    umasim のデータの衣装を引く。見つからない・名前が1つに決まらなければ None。"""
    item = parsed["settings"].get("character")
    value = (item or {}).get("value", "").strip()
    if not value:
        return None
    if value.isdigit():
        for outfit in charas or []:
            if str(outfit.get("id")) == value:
                return outfit
        return None
    key = uma_data.normalize(value).strip()
    hits = [o for o in charas or [] if uma_data.normalize(o.get("name", "")).strip() == key]
    return hits[0] if len(hits) == 1 else None


def outfit_skill_names(outfit):
    """衣装の所持スキル・覚醒スキルの名前（いちばん高い rank の状態。重複なし・データの並び順）。"""
    top = max(v["rank"] for v in outfit["variants"])
    names = []
    for variant in outfit["variants"]:
        if variant["rank"] != top:
            continue
        for name in variant["skills"]:
            if name not in names:
                names.append(name)
    return names


def _owned_lookup(skill_list, name):
    """所持スキルの名前から umasim のスキルを1つに決める。決まらなければ None。"""
    key = uma_data.normalize(name or "").strip()
    hits = [s for s in skill_list if s.get("rarity") not in OWNED_LOOKUP_SKIP_RARITIES
            and uma_data.normalize(s["name"]).strip() == key]
    return hits[0] if len(hits) == 1 else None


def apply_owned_skills(parsed, data, awakening_max=None):
    """育成ウマ娘の所持スキルにあたる行を、ヒント Lv3（覚醒 Lv が 7 まであるキャラは Lv5）・出どころ「育成ウマ娘（所持スキル）」に直す。

    - 所持スキル: 衣装（CSV の character の行の ID）の所持スキル・覚醒スキル（umasim の変換済みデータ）。名前で引き、1つに決まるものだけ。
    - ◎と○: 所持スキルと同じ group の白（normal）どうしは同じヒント Lv にそろえる。
    - 直すのは、ヒント Lv が目標より低い行だけ（CSV が高ければそのまま）。出どころは、空・育成ウマ娘のキャラ名だけの行を
      「育成ウマ娘（所持スキル）」にする（ほかの出どころは残す）。
    - 必要 SP は数え直さない（CSV の値のまま。uma-checker の下のバーの数字が正）。
    - awakening_max が None なら、衣装の所持スキルの数から決める（detect_awakening_max。9 個なら 7）。
    結果は parsed["owned_skills"] に入れる（applied・reason・rows・unresolved ほか）。
    """
    outfit = find_outfit((data or {}).get("charas"), parsed)
    awakening_from = "指定"
    if awakening_max is None:
        if outfit is not None:
            awakening_max, count = detect_awakening_max(outfit)
            awakening_from = "所持スキル %d 個から" % count
        else:
            awakening_max, awakening_from = AWAKENING_MAX_DEFAULT, "既定"
    level = owned_hint_level(awakening_max)
    report = {"applied": False, "reason": "", "outfit": "", "awakening_max": awakening_max, "awakening_from": awakening_from,
              "hint_level": level, "rows": [], "unresolved": [], "not_in_csv": [], "chara_source_only": [],
              "input_kind": parsed.get("input_kind", "csv")}
    parsed["owned_skills"] = report
    if outfit is None:
        if parsed.get("input_kind") == "text":
            report["reason"] = ("育成ウマ娘（前提の JSON の character）が umasim のデータの衣装に見つからない（衣装の名前が違う・データが古い可能性）。"
                                "所持スキルはテキストのまま")
        else:
            report["reason"] = "育成ウマ娘（CSV の character の行）が umasim のデータの衣装に見つからない（データが古い・無い可能性）。所持スキルは CSV のまま"
        return report
    skill_list = data.get("skills") or []
    by_id = {s["id"]: s for s in skill_list}
    report["outfit"] = outfit["name"]
    chara_name = outfit.get("chara_name") or ""

    owned = []  # 所持スキルの umasim の ID
    for name in outfit_skill_names(outfit):
        found = _owned_lookup(skill_list, name)
        if found is None:
            report["unresolved"].append(name)
        elif found["id"] not in owned:
            owned.append(found["id"])
    # ◎と○（同じ group の白）は同じヒント Lv。所持スキルが片方なら、もう片方も目標の Lv にそろえる
    targets = {}
    for sid in owned:
        targets[sid] = "owned"
        skill = by_id[sid]
        if skill.get("rarity") == "normal" and skill.get("group") is not None:
            for other in skill_list:
                if (other["id"] != sid and other.get("group") == skill["group"] and other.get("rarity") == "normal"
                        and other["id"] not in targets):
                    targets[other["id"]] = "pair"

    rows_by_key = {}
    for row in parsed["skills"]:
        rows_by_key.setdefault(row["umasim_id"] or row["id"], row)
    for sid in owned:
        if sid not in rows_by_key:
            report["not_in_csv"].append(by_id[sid]["name"])

    for sid, kind in targets.items():
        row = rows_by_key.get(sid)
        if row is None:
            continue
        old_hint, old_sp, old_sources = row["hint_level"], row["required_sp"], list(row["sources"])
        new_hint = max(old_hint if old_hint is not None else 0, level)
        # 出どころ: 空・キャラ名だけの行を「育成ウマ娘（所持スキル）」にする。所持スキルの行は、ほかの出どころがあっても足す
        rest = [x for x in old_sources if x != chara_name]
        had_chara = len(rest) != len(old_sources)
        if kind == "owned" or had_chara:
            new_sources = [OWNED_SOURCE_LABEL] + [x for x in rest if x != OWNED_SOURCE_LABEL]
        else:
            new_sources = old_sources
        new_sp = old_sp  # 必要 SP は CSV のまま（uma-checker の下のバーの数字が正）。テキストでも、総SP と照らした値のまま
        changed = (new_hint != old_hint) or (new_sources != old_sources)
        row.setdefault("csv_hint_level", old_hint)
        row.setdefault("csv_required_sp", old_sp)
        row.setdefault("csv_sources", old_sources)
        row["owned"] = True
        row["owned_kind"] = kind
        row["hint_level"], row["required_sp"], row["sources"] = new_hint, new_sp, new_sources
        if new_hint != old_hint:
            row["hint_adjusted"] = True
            if parsed.get("input_kind") == "text":
                note = "%s。テキストは Lv%s。ヒント Lv は Lv%d に直したが、必要 SP はテキストの Lv で数えて総SP と照らした値のまま" % (
                    "所持スキル" if kind == "owned" else "所持スキルと同じ系統の◎と○",
                    "?" if old_hint is None else old_hint, new_hint)
            else:
                note = "%s。CSV は Lv%s・出どころ%s。Lv%d で数える" % (
                    "所持スキル" if kind == "owned" else "所持スキルと同じ系統の◎と○",
                    "?" if old_hint is None else old_hint,
                    "あり" if old_sources else "なし", new_hint)
            _add_note(row, note)
        report["rows"].append({
            "id": row["id"], "umasim_id": sid, "name": row["name"], "kind": kind, "changed": changed,
            "csv_hint_level": old_hint, "hint_level": new_hint,
            "csv_required_sp": old_sp, "required_sp": new_sp,
            "csv_sources": old_sources, "sources": new_sources,
        })
    # 出どころにキャラ名が出ているのに、umasim のデータの所持スキルに無い行（直していない。本人と確かめる）
    report["chara_source_only"] = [r["name"] for r in parsed["skills"] if chara_name and chara_name in r["sources"] and not r.get("owned")]
    report["applied"] = True
    return report


# 選択式の金 ----------------------------------------------------------------------------------
# 2026-12-19 に uma-checker の実物の CSV（金の選択だけを替えた3通り）で確かめたこと:
#   - goldChoice の value は、スキルの ID のこともあれば、イベントの選択肢の ID（例 1381）のこともある。
#     グループの名前が support-<サポカの ID>-… なら、どのサポカの選択かが分かる。
#   - 選ばなかった金も skill の行に「未取得（0:）・出どころ＝そのサポカ」で出る。選んだ金は「取得（1:）・ヒント Lv がひとつ高い」。
#   - 選択によっては、候補の金の行の出どころが空になる（uma-checker が候補として出していない）。
#   - 選んだ金の行が「未取得・出どころが空」で出ることがある（例 マヤノトップガンの機転、フォーエバーヤングのコール&レスポンス／
#     イノベーション）。uma-checker がその選択肢を候補として扱っていない可能性がある。
#   - 選択と関係なく取れる金（全部の CSV で取得）も同じサポカの出どころに並ぶ（例 マヤノトップガンの英俊豪傑）。選択肢ではない。
# だから、選んだ金は goldChoice の値だけで決めず、CSV どうしの差から「推定」して、根拠と一緒に並べる。

# グループの名前からサポカの ID を取る（例 support-30304-event-1390 → 30304）
SUPPORT_GROUP_RE = re.compile(r"^support-(\d+)-")

# 出どころが空の行につける印
EMPTY_SOURCE_NOTE = "出どころが空（uma-checker が候補として出していない可能性）"


def _skill_brief(skill, origin, basis=""):
    """選択式の金の表に出す、skill の行の要点。origin はどの CSV の行か、basis はその行を選んだ金とした根拠（表示用）。"""
    return {"skill_id": skill["id"], "name": skill["name"], "acquired": skill["acquired"],
            "hint_level": skill["hint_level"], "required_sp": skill["required_sp"],
            "sources": list(skill["sources"]), "rarity": skill.get("rarity"), "origin": origin, "basis": basis}


def _source_owner(source):
    """出どころの文字（例「メイショウドトウ [その執念は怒濤が如く]」）から、持ち主の名前（「メイショウドトウ」）を取る。"""
    return (source or "").split(" [")[0].strip()


def _owned_by(skill_sources, card_name):
    """出どころのどれかが、そのサポカ（持ち主の名前）か。"""
    return bool(card_name) and any(_source_owner(s) == card_name for s in skill_sources)


def _maybe_gold(skill):
    """金かもしれない行か（umasim の区分が rare か、区分が分からない行）。白（normal など）と分かる行は外す。"""
    return skill.get("rarity") in ("rare", None)


def _card_of_group(csvs, group):
    """グループがどのサポカの選択か。(持ち主の名前, 根拠) を返す。分からなければ ("", "")。

    1. グループの名前が support-<ID>-… なら、その ID のサポカの行の名前。
    2. そうでなければ、goldChoice の値がスキルの ID で、その行に出どころがあれば、その持ち主（どの CSV でも1つに決まるとき）。
    """
    m = SUPPORT_GROUP_RE.match(group)
    if m:
        for _label, p in csvs:
            for card in p["supports"]:
                if card["card_id"] == m.group(1) and card["name"]:
                    return card["name"], "グループの名前のサポカの ID %s" % m.group(1)
    owners = set()
    for _label, p in csvs:
        by_id = {s["id"]: s for s in p["skills"]}
        for choice in p.get("gold_choices", []):
            row = by_id.get(choice["skill_id"]) if choice["group"] == group else None
            if row is not None:
                owners.update(_source_owner(s) for s in row["sources"])
    owners.discard("")
    if len(owners) == 1:
        return owners.pop(), "選んだ金の行の出どころ"
    return "", ""


def _row_states(csvs):
    """スキルの ID → CSV ごとの行（無ければ None）の並び。並びは最初に出てきた順。"""
    order, states = [], {}
    for k, (_label, p) in enumerate(csvs):
        for s in p["skills"]:
            if s["id"] not in states:
                order.append(s["id"])
                states[s["id"]] = [None] * len(csvs)
            states[s["id"]][k] = s
    return order, states


def _bumped(rows, k):
    """CSV k で、その行が「選んだ側」に見えるか: ほかの CSV より取得になっているか、ヒント Lv が高いか。

    行が無い CSV は「未取得・ヒント Lv 0」とみなす（出どころもヒントも無い未取得の行は、抜いて保存されることがあるため）。
    """
    def acq(r):
        return bool(r and r["acquired"])

    def hint(r):
        return (r["hint_level"] or 0) if r else 0

    me = rows[k]
    if me is None:
        return False
    others = [r for j, r in enumerate(rows) if j != k]
    return any(acq(me) and not acq(o) for o in others) or hint(me) > min(hint(o) for o in others)


def _guess_from_hint(parsed, card_name):
    """CSV が1つだけのときの推定: そのサポカの金のうち、取得で、未取得の金よりヒント Lv がひとつ高いもの。"""
    golds = [s for s in parsed["skills"] if s.get("rarity") == "rare" and _owned_by(s["sources"], card_name)]
    lows = [s["hint_level"] or 0 for s in golds if not s["acquired"]]
    if not lows:
        return []
    base = min(lows)
    return [s for s in golds if s["acquired"] and (s["hint_level"] or 0) == base + 1]


def gold_choice_report(parsed, alts=None):
    """選択式の金（goldChoice の行）の候補をまとめる。

    alts は [(表示名, 金の選択だけを替えた CSV を読んだもの), ...]。グループごとに goldChoice の値（選択肢）を集め、
    選択肢ごとに「選んだ金」を次の順で決める（根拠を basis に書く）。
      1. CSV どうしの差: そのサポカが出どころの行で、その CSV だけ取得か、ヒント Lv が高い行（推定）。
      2. goldChoice の値がスキルの ID なら、その行。
      3. 出どころが空で、その CSV だけ増えた・ヒント Lv が高い行は、その CSV でほかに選んだ金が決まらない
         グループが1つだけなら、そのグループのもの（推定・出どころが空）。
      4. CSV が1つだけで 1・2 が無いとき: そのサポカの金のうち、取得で、未取得の金よりヒント Lv がひとつ高いもの（推定）。
    umasim のデータで白と分かる行は、選んだ金に入れない（変わった行の一覧には出る）。
    戻り値は {"groups": [...], "alt_files": [...], "unassigned": [...], "warnings": [...]}。
    """
    csvs = [("この CSV", parsed)] + list(alts or [])
    warnings = []
    order, states = _row_states(csvs)
    sources_any = dict((i, [src for r in states[i] if r for src in r["sources"]]) for i in order)
    group_names = []
    for _label, p in csvs:
        for choice in p.get("gold_choices", []):
            if choice["group"] not in group_names:
                group_names.append(choice["group"])
    value_of = dict(((k, c["group"]), c["skill_id"]) for k, (_l, p) in enumerate(csvs) for c in p.get("gold_choices", []))
    cards = dict((g, _card_of_group(csvs, g)) for g in group_names)

    # 1・2: CSV ごと・グループごとの選んだ金
    picked = {}
    for k, (label, p) in enumerate(csvs):
        by_id = {s["id"]: s for s in p["skills"]}
        for g in group_names:
            if (k, g) not in value_of:
                continue
            card_name = cards[g][0]
            rows = []
            if len(csvs) > 1 and card_name:
                rows = [_skill_brief(states[i][k], label, "推定（CSV の差。%s が出どころ）" % card_name)
                        for i in order if _bumped(states[i], k) and _owned_by(sources_any[i], card_name)
                        and _maybe_gold(states[i][k])]
            value_row = by_id.get(value_of[(k, g)])
            if value_row is not None and value_row["id"] not in [r["skill_id"] for r in rows]:
                rows.insert(0, _skill_brief(value_row, label, "goldChoice の値（スキルの ID）"))
                if not value_row["acquired"] or not value_row["sources"]:
                    warnings.append("%s の %s: 選んだ金の行（%s）が%s。uma-checker がこの選択肢を候補として扱っていない"
                                    "可能性があるので、段階1では名前を挙げて測り、必要 SP は CSV の値を仮とする。" % (
                                        label, g, value_row["name"],
                                        "・".join(x for x in ("未取得" if not value_row["acquired"] else "",
                                                              "出どころが空" if not value_row["sources"] else "") if x)))
            picked[(k, g)] = rows

    # 3: 出どころが空で、その CSV だけ増えた・ヒント Lv が高い行
    unassigned = []
    if len(csvs) > 1:
        for k, (label, p) in enumerate(csvs):
            loose = [i for i in order if _bumped(states[i], k) and not sources_any[i]]
            if not loose:
                continue
            golds = [i for i in loose if _maybe_gold(states[i][k])]
            varying = [g for g in group_names if (k, g) in value_of and not picked[(k, g)]
                       and len(set(value_of.get((j, g)) for j in range(len(csvs)))) > 1]
            if golds and len(varying) == 1:
                picked[(k, varying[0])] = [_skill_brief(states[i][k], label, "推定（CSV の差・%s）" % EMPTY_SOURCE_NOTE)
                                           for i in golds]
            else:
                unassigned += [_skill_brief(states[i][k], label, "どの選択のものか決められない（%s）" % EMPTY_SOURCE_NOTE)
                               for i in golds]

    # 4: CSV が1つだけのときの推定
    for (k, g), rows in picked.items():
        if not rows and cards[g][0]:
            picked[(k, g)] = [_skill_brief(s, csvs[k][0], "推定（取得で、未取得の金よりヒント Lv がひとつ高い）")
                              for s in _guess_from_hint(csvs[k][1], cards[g][0])]

    groups = []
    for g in group_names:
        options = []
        for k, (label, _p) in enumerate(csvs):
            if (k, g) not in value_of:
                continue
            value = value_of[(k, g)]
            opt = next((o for o in options if o["value"] == value), None)
            if opt is None:
                opt = {"value": value, "csvs": [], "golds": []}
                options.append(opt)
            opt["csvs"].append(label)
            for r in picked[(k, g)]:
                if r["skill_id"] not in [x["skill_id"] for x in opt["golds"]]:
                    opt["golds"].append(r)
        card_name = cards[g][0]
        chosen_ids = set(r["skill_id"] for o in options for r in o["golds"])
        same_source, always = [], []
        for s in parsed["skills"]:
            if s["id"] in chosen_ids or s.get("rarity") != "rare" or not _owned_by(s["sources"], card_name):
                continue
            # 全部の CSV で取得になっている金は、選択と関係なく取れる金と見て、候補から外す（替えた CSV があるときだけ分かる）
            if len(csvs) > 1 and all(r is not None and r["acquired"] for r in states[s["id"]]):
                always.append(_skill_brief(s, "全部の CSV"))
            else:
                same_source.append(_skill_brief(s, "この CSV"))
        groups.append({"group": g, "card": card_name, "card_basis": cards[g][1], "options": options,
                       "confirmed": len(options) >= 2, "same_source_golds": same_source, "always_golds": always})

    alt_files = []
    for label, alt in csvs[1:]:
        # 金の選択のほかが同じか（育成ウマ娘・シナリオ・切れ者／勉強家・サポカ）。違えば比べにならないので知らせる
        for key in ("character", "scenario", "knowledge"):
            a = (parsed["settings"].get(key) or {}).get("value")
            b = (alt["settings"].get(key) or {}).get("value")
            if a != b:
                warnings.append("%s は %s が違います（%s と %s）。金の選択だけを替えて保存し直してもらってください。"
                                % (label, SETTING_JA.get(key, key), a, b))
        if sorted(c["card_id"] for c in parsed["supports"]) != sorted(c["card_id"] for c in alt["supports"]):
            warnings.append("%s はサポカが違います。金の選択だけを替えて保存し直してもらってください。" % label)
        main_groups = set(c["group"] for c in parsed.get("gold_choices", []))
        extra = [c["group"] for c in alt.get("gold_choices", []) if c["group"] not in main_groups]
        if extra:
            warnings.append("%s にだけある金の選択のグループがあります（%s）。" % (label, "、".join(extra)))
        alt_files.append({"file": label, "differences": alt_differences(parsed, alt)})
    return {"groups": groups, "alt_files": alt_files, "unassigned": unassigned, "warnings": warnings}


def alt_differences(parsed, alt):
    """金の選択を替えた CSV（alt）で、skill の行がどう変わったかを返す（出どころが空の行も含める）。

    戻り値は {"only_alt": [...], "only_main": [...], "changed": [...]}。changed は取得・必要 SP・ヒント Lv・出どころの
    どれかが違う行。出どころが空の行は、uma-checker が候補として出していない可能性があるので、表示で印を付ける。
    """
    main_rows = {s["id"]: s for s in parsed["skills"]}
    alt_rows = {s["id"]: s for s in alt["skills"]}
    only_alt = [_skill_brief(s, "") for i, s in alt_rows.items() if i not in main_rows]
    only_main = [_skill_brief(s, "") for i, s in main_rows.items() if i not in alt_rows]
    changed = []
    for i, s in main_rows.items():
        t = alt_rows.get(i)
        if t is None:
            continue
        key = lambda r: (r["acquired"], r["required_sp"], r["hint_level"], r["sources"])  # noqa: E731
        if key(s) != key(t):
            changed.append({"skill_id": i, "name": s["name"],
                            "main": _skill_brief(s, ""), "alt": _skill_brief(t, "")})
    return {"only_alt": only_alt, "only_main": only_main, "changed": changed}


GOLD_CHOICE_UNKNOWN_NOTE = ("候補の一覧は CSV に無い。uma-checker でこの金の選択だけを替えて保存した CSV を"
                            " --alt で渡すと、候補が並ぶ")


def _brief_text(s):
    """変わった行の一覧に出す、行の要点の文字。"""
    return "%s・ヒント Lv %s・必要 SP %s・出どころ %s" % (
        "取得" if s["acquired"] else "未取得", s["hint_level"], s["required_sp"],
        " / ".join(s["sources"]) or EMPTY_SOURCE_NOTE)


def render_gold_choice_markdown(report):
    """選択式の金の表（選択肢ごとの選んだ金・同じサポカのほかの金・替えて変わった行・注意）。"""
    out = ["## サポカの金の選択（goldChoice。選択式の金は候補のうち1つしか取れない）", "",
           "| グループ（サイトの中の名前） | サポカ | 選択肢（goldChoice の値） | 選んだ金 | ID | 取得 | ヒント Lv | 必要 SP（CSV） | 出どころ | 根拠 | どの CSV |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in report["groups"]:
        for o in g["options"]:
            golds = o["golds"] or [None]
            for r in golds:
                if r is None:
                    out.append("| %s | %s | %s | （決められない） |  |  |  |  |  |  | %s |" % (
                        _cell(g["group"]), _cell(g["card"] or "不明"), _cell(o["value"]), _cell("・".join(o["csvs"]))))
                    continue
                out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    _cell(g["group"]), _cell(g["card"] or "不明"), _cell(o["value"]), _cell(r["name"]), _cell(r["skill_id"]),
                    "○" if r["acquired"] else "", "" if r["hint_level"] is None else r["hint_level"],
                    "" if r["required_sp"] is None else r["required_sp"],
                    _cell(" / ".join(r["sources"]) or "（空）"), _cell(r["basis"]), _cell("・".join(o["csvs"]))))
    notes = []
    for g in report["groups"]:
        if not g["confirmed"]:
            notes.append("- %s: %s。" % (_cell(g["group"]), GOLD_CHOICE_UNKNOWN_NOTE))
        if g["same_source_golds"]:
            notes.append("- %s: 同じサポカのほかの金（この CSV の行。選択の候補かは未確認。本人と確かめる）: %s" % (
                _cell(g["group"]), "、".join("%s（ID %s・%s）" % (
                    s["name"], s["skill_id"], "取得" if s["acquired"] else "未取得") for s in g["same_source_golds"])))
        if g.get("always_golds"):
            notes.append("- %s: 全部の CSV で取得になっている同じサポカの金（選択と関係なく取れると見て、選択肢から外した）: %s" % (
                _cell(g["group"]), "、".join("%s（ID %s）" % (s["name"], s["skill_id"]) for s in g["always_golds"])))
    for s in report.get("unassigned", []):
        notes.append("- %s で増えた・ヒント Lv が上がった行: %s（ID %s）。%s" % (
            _cell(s["origin"]), _cell(s["name"]), s["skill_id"], s["basis"]))
    if any("推定" in r["basis"] for g in report["groups"] for o in g["options"] for r in o["golds"]):
        notes.append("- 「推定」は CSV の行から推し量ったもの。uma-checker の画面で確かめる。")
    if notes:
        out += [""] + notes
    for f in report["alt_files"]:
        d = f["differences"]
        out += ["", "### %s で変わった行" % _cell(f["file"]), ""]
        if not (d["only_alt"] or d["only_main"] or d["changed"]):
            out.append("（金の選択のほかに変わった行はありません）")
            continue
        for label, rows in (("替えた CSV にだけある", d["only_alt"]), ("元の CSV にだけある", d["only_main"])):
            for s in rows:
                out.append("- %s: %s（ID %s・%s）" % (label, s["name"], s["skill_id"], _brief_text(s)))
        for c in d["changed"]:
            out.append("- 値が違う: %s（ID %s）元 %s → 替えた CSV %s" % (
                c["name"], c["skill_id"], _brief_text(c["main"]), _brief_text(c["alt"])))
    if report["warnings"] and out[-1].startswith("|"):
        out.append("")
    for w in report["warnings"]:
        out.append("- 注意: " + w)
    return "\n".join(out)


def summarize(parsed):
    """件数と、取得にした行の requiredSp の足し算（画面の総 SP とは別物）を返す。
    ◎ の行の requiredSp は下位の ○ を含むので、◎ と ○ を両方取得にすると ○ が二重に入る（下のバーは ○ を数えない）。
    """
    acq = acquired_skills(parsed)
    result = {
        "skills_total": len(parsed["skills"]),
        "deck_skills": len(deck_skills(parsed)),
        "acquired": len(acq),
        "acquired_factor_mark": sum(1 for s in acq if s["factor_mark"]),
        "acquired_no_source": sum(1 for s in acq if not s["sources"]),
        "acquired_required_sp_sum": sum(s["required_sp"] or 0 for s in acq),
        "acquired_required_sp_missing": sum(1 for s in acq if s["required_sp"] is None),
        "owned_hint_adjusted": sum(1 for s in parsed["skills"] if s.get("hint_adjusted")),
    }
    check = parsed.get("text_check")
    if check:
        # テキストのとき: 総SP の数え方（上位を取得にした下位を外し、継承固有の仮の行の和を足す）の和と、サイトの総SP
        result["computed_total_sp"] = check["computed_total_sp"]
        result["site_total_sp"] = check["site_total_sp"]
        result["inherit_placeholder_sp"] = check["inherit_sp"]
    return result


def inherit_discount(parsed):
    """CSV の setting の knowledge から、継承固有の割引の表 (キー, 呼び名, 百分率6つ) を選ぶ。

    kiremono → 切れ者、benkyo を含む値（サイトの値は benkyoka）→ 勉強家、空か normal → なし。それ以外・行が無い・両方入っている値は推測せず止める。
    """
    item = parsed["settings"].get("knowledge")
    if item is None:
        raise CheckerCsvError(
            "CSV に knowledge（切れ者／勉強家）の行がありません。継承固有の割引が決められないので、"
            "uma-checker で切れ者／勉強家を入れて保存し直すか、どちらかを本人に確かめてください。")
    value = item["value"].strip().lower()
    has_k, has_b = "kiremono" in value, "benkyo" in value
    if has_k and has_b:
        raise CheckerCsvError("切れ者／勉強家の値が読めません（値: %s）。どちらかを本人に確かめてください。" % item["value"])
    if has_k:
        key = "kiremono"
    elif has_b:
        key = "benkyo"
    elif not value or value == "normal":
        # サイトの値は normal / kiremono / benkyoka の3つ（2026-12-16 にサイトのコードで確かめた）
        key = "none"
    else:
        raise CheckerCsvError("切れ者／勉強家の値が読めません（値: %s）。どちらかを本人に確かめてください。" % item["value"])
    label, table = INHERIT_DISCOUNT[key]
    return key, label, table


def parse_inherit_arg(text):
    """「名前:Lv」を (名前, Lv) にする。Lv は 0〜5 の整数。全角のコロンも可。"""
    body = (text or "").replace("：", ":")
    if ":" not in body:
        raise CheckerCsvError("--inherit は「名前:Lv」の形で指定してください（例: --inherit セイリオス:3。値: %s）。" % text)
    name, lv_text = body.rsplit(":", 1)
    name, lv_text = name.strip(), lv_text.strip()
    if not name or not lv_text.isdigit() or not 0 <= int(lv_text) <= INHERIT_MAX_LV:
        raise CheckerCsvError(
            "--inherit の Lv は 0〜%d の整数で指定してください（例: --inherit セイリオス:3。値: %s）。" % (INHERIT_MAX_LV, text))
    return name, int(lv_text)


def _strip_inherit_label(name):
    """名前の後ろの「（継承）」「(継承)」を外して、検索用にそろえる。"""
    return re.sub(r"\(継承\)$", "", uma_data.normalize(name).strip()).strip()


def find_inherit_skill(skill_list, query):
    """継承固有（rarity inherit）を名前で1つに決めて返す。0件・複数は候補を見せて止める。

    本体の固有（unique）や継承進化固有（special）に同じ名前があるので、必ず rarity inherit だけから引く。
    完全一致が1つならそれ、無ければ部分一致が1つのときだけそれ。「（継承）」の有無は問わない。
    """
    q = _strip_inherit_label(query)
    pool = [s for s in skill_list if s.get("rarity") == "inherit"]
    exact = [s for s in pool if _strip_inherit_label(s["name"]) == q]
    hits = exact or [s for s in pool if q and q in _strip_inherit_label(s["name"])]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise CheckerCsvError(
            "継承固有に「%s」が見つかりません。python scripts/uma_data.py search skill %s --rarity inherit で"
            "名前を確かめてください。" % (query, query))
    raise CheckerCsvError(
        "継承固有の「%s」が複数あります（%s）。もっと長い名前で指定してください。" % (
            query, "、".join("%s(ID %s)" % (s["name"], s["id"]) for s in hits[:10])))


def build_inherit_rows(parsed, skill_list, specs):
    """--inherit の指定（「名前:Lv」の文字列のリスト）から、継承固有の見込みの行を作る。

    必要 SP（見込み）= 素の SP × 割引の百分率 // 100（割引はヒント Lv と CSV の切れ者／勉強家で決まる）。
    """
    if not specs:
        return []
    _key, label, table = inherit_discount(parsed)
    rows = []
    seen = set()
    for spec in specs:
        name, lv = parse_inherit_arg(spec)
        skill = find_inherit_skill(skill_list, name)
        if skill["id"] in seen:
            raise CheckerCsvError("継承固有「%s」を --inherit に2回指定しています。1回だけにしてください。" % skill["name"])
        seen.add(skill["id"])
        base = skill.get("sp")
        if not isinstance(base, int):
            raise CheckerCsvError(
                "継承固有「%s」の素の SP がデータにありません。python scripts/uma_data.py fetch と convert でデータを取り直してください。"
                % skill["name"])
        pct = table[lv]
        rows.append({
            "name": skill["name"], "id": skill["id"], "hint_level": lv,
            "required_sp": base * pct // 100, "base_sp": base,
            "discount": label, "discount_pct": pct, "note": INHERIT_ROW_NOTE,
        })
    return rows


# 必要 SP の数え方（サイトのテキストのコピーを読むとき）-----------------------------------------
# 2026-12-22 に uma-checker のサイトのコードを読み、見本の編成（87 件・総SP 8803）と 2026-12-19 の CSV（3 ファイル・627 行）で確かめた:
#   - 割引（千分率）= ヒント Lv 0〜5 の [1000, 900, 800, 700, 650, 600] − 切れ者 100／勉強家 40／なし 0。金は Lv3 を上限にする。
#   - 必要 SP = 素の SP の和 × 割引 ÷ 1000 の切り捨て（整数で計算する。浮動小数点の 0.8−0.1 などで 1 ずれないように。
#     浮動小数点のまま掛けると、170 × 0.7 が 118 になり、サイトの 119 と合わない）。
#   - 素の SP の和: 金は自分の分だけ（下位の白を含まない）。金でないスキルに下位（◎ に対する ○）があれば下位の分を足す。
#     名前が「○」で終わり下位を持つスキルは、下位の分だけ（古い CSV の ◎ の ID に ○ の名前が付いた行がこれ）。
#   - umasim の sp は累積（◎ 200 = ◎ 110 ＋ ○ 90、金 360 = 金 180 ＋ 下位の白 180）。自分の分は、同じ group の白（normal）の
#     うち sp が小さいものの最大を引いた値。
#   - 総SP（下のバー）= 取得にしたスキルの必要 SP の和。ただし、取得にした金でないスキルの下位（◎ と ○ を両方取得にしたときの ○）は
#     外す。金の下位の白は外さない。＋ 継承固有の仮の行の SP。
HINT_DISCOUNT_PERMILLE = (1000, 900, 800, 700, 650, 600)
KNOWLEDGE_OFF_PERMILLE = {"kiremono": 100, "benkyoka": 40, "normal": 0}
KNOWLEDGE_JA = {"kiremono": "切れ者", "benkyoka": "勉強家", "normal": "なし"}
# 前提の JSON の knowledge に書けるもの（日本語でもコードでも）
KNOWLEDGE_ALIAS = {"切れ者": "kiremono", "kiremono": "kiremono", "勉強家": "benkyoka", "benkyoka": "benkyoka",
                   "benkyo": "benkyoka", "なし": "normal", "normal": "normal", "none": "normal"}
GOLD_MAX_HINT = 3
# 金として数える区分（rare＝金。scenario はシナリオの金で、umasim では金と同じ group・同じ sp。2026-12-22 に見た8件はサイトのスキルに無かったので、ふつうは出てこない）
GOLD_RARITIES = ("rare", "scenario")
# 下位として数える区分（白だけ。× の minus や進化は下位にしない）
LOWER_RARITIES = ("normal",)


def _group_index(skill_list):
    """group → その group のスキルのリスト。"""
    index = {}
    for s in skill_list:
        if s.get("group") is not None:
            index.setdefault(s["group"], []).append(s)
    return index


def is_gold(skill):
    """金として数えるスキルか（rarity が rare か scenario）。"""
    return skill.get("rarity") in GOLD_RARITIES


def lower_skill(skill, index):
    """下位のスキル（同じ group の白で sp が小さいもののうち最大）。無ければ None。"""
    sp = skill.get("sp")
    if not isinstance(sp, int):
        return None
    lows = [s for s in index.get(skill.get("group"), []) if s["id"] != skill["id"] and s.get("rarity") in LOWER_RARITIES
            and isinstance(s.get("sp"), int) and s["sp"] < sp]
    return max(lows, key=lambda s: s["sp"]) if lows else None


def own_sp(skill, index):
    """サイトの素の SP（自分の分）= umasim の累積の sp − 下位の sp。sp が無ければ None。"""
    if not isinstance(skill.get("sp"), int):
        return None
    lower = lower_skill(skill, index)
    return skill["sp"] - (lower["sp"] if lower else 0)


def base_sp(skill, index, name=None):
    """割引の前の素の SP の和（上の決まり）。name は表に出ている名前（「○」で終わるかを見る。省けば umasim の名前）。"""
    mine = own_sp(skill, index)
    if mine is None:
        return None
    if is_gold(skill):
        return mine
    lower = lower_skill(skill, index)
    if lower is None:
        return mine
    if (name or skill["name"]).endswith("○"):
        return own_sp(lower, index)
    return mine + base_sp(lower, index)


def discount_permille(skill, hint_level, knowledge):
    """割引の千分率。ヒント Lv は 0〜5 に収め、金は 3 を上限にする。"""
    k = max(0, min(INHERIT_MAX_LV, hint_level or 0))
    if is_gold(skill):
        k = min(k, GOLD_MAX_HINT)
    return HINT_DISCOUNT_PERMILLE[k] - KNOWLEDGE_OFF_PERMILLE[knowledge]


def required_sp(skill, index, hint_level, knowledge, name=None):
    """1つのスキルの必要 SP（素の SP の和 × 割引 ÷ 1000 の切り捨て）。素の SP が分からなければ None。"""
    base = base_sp(skill, index, name)
    if base is None:
        return None
    return base * discount_permille(skill, hint_level, knowledge) // 1000


# サイトのテキストのコピー（2026-12-22 以降の uma-checker）------------------------------------------
# 「取得スキル全て」: 1行目「合計スキル数: N」、2行目「総SP: 8803pt（…）」、空行で区切った節。節の見出しは「名前（Nスキル）」、
# 各行は「スキル名（Lv N）」。最後の「継承固有」の節は、どのキャラか分からない仮の行（名前も「継承固有」）。
# 「因子要件のみ」: 因子要件にしたスキルの行と、末尾の合計の行。◎ のスキルが ○ の名前で出る（取得スキル全てでは ◎）。
TEXT_TOTAL_COUNT_RE = re.compile(r"^合計スキル数\s*[:：]\s*([\d,]+)")
TEXT_TOTAL_SP_RE = re.compile(r"^総SP\s*[:：]\s*([\d,]+)\s*pt")
TEXT_SECTION_RE = re.compile(r"^(.+?)[（(]\s*(\d+)\s*スキル\s*[）)]$")
TEXT_SKILL_RE = re.compile(r"^(.+?)[（(]\s*Lv\s*(\d+)\s*[）)]$")
TEXT_SUPPORT_SECTION_RE = re.compile(r"^サポカ\s*(\d+)\s*[：:]\s*(.+)$")
# 因子要件のみの末尾の合計の行（キー → 見出しの形）
FACTOR_SUM_RES = (
    ("factor_lv3", re.compile(r"^因子要件SP[（(]ヒントLv3[）)]\s*[:：]\s*([\d,]+)\s*pt")),
    ("factor_lv5", re.compile(r"^因子要件SP[（(]ヒントLv5[）)]\s*[:：]\s*([\d,]+)\s*pt")),
    ("source", re.compile(r"^育成ウマ娘・サポカ・シナリオから取得するスキルのSP合計\s*[:：]\s*([\d,]+)\s*pt")),
    ("inherit", re.compile(r"^継承固有スキルのSP合計\s*[:：]\s*([\d,]+)\s*pt")),
    ("total_lv3", re.compile(r"^総合計[（(]Lv3.*?[）)]\s*[:：]\s*([\d,]+)\s*pt")),
    ("total_lv5", re.compile(r"^総合計[（(]Lv5.*?[）)]\s*[:：]\s*([\d,]+)\s*pt")),
)
# 節の見出し → 出どころ（ほかの見出しは、出どころの無いカテゴリの節＝因子要件などとみなす）
TEXT_SOURCE_SECTIONS = {"ウマ娘所持スキル": OWNED_SOURCE_LABEL, "育成イベント": "育成イベント", "シナリオ": "シナリオ"}
TEXT_INHERIT_SECTION = "継承固有"
TEXT_SOURCE_NOTE = ("出どころはサイトのテキストの節の見出しから。スキルは1つの節にしか出ないので、複数のサポカ・イベントで取れても"
                    "最初の1つしか分からない")
# 前提の JSON に書けるキー（setting の id と同じ名前。supports はサポカの名前の並び＝枠の順）
PREMISE_KEYS = tuple(SETTING_ORDER) + ("supports",)


def _int_text(text):
    return int(text.replace(",", ""))


def _text_lines(text):
    """改行（CRLF も）で分け、前後の空白を取った行のリスト。"""
    return [line.strip() for line in text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n").split("\n")]


def parse_checker_text(text, what="取得スキル全て"):
    """「取得スキル全て」（「因子要件のみ」の行の部分も同じ形）を読む。

    戻り値は {"total_count", "total_sp", "sections": [{"title","count","rows":[{"name","hint_level","line"}]}], "sums"}。
    sums は「因子要件のみ」の末尾の合計の行（無ければ空）。
    """
    lines = _text_lines(text)
    total_count = total_sp = None
    sections, sums, current = [], {}, None
    for number, line in enumerate(lines, 1):
        if not line:
            current = None
            continue
        m = TEXT_TOTAL_COUNT_RE.match(line)
        if m and total_count is None:
            total_count = _int_text(m.group(1))
            continue
        m = TEXT_TOTAL_SP_RE.match(line)
        if m and total_sp is None:
            total_sp = _int_text(m.group(1))
            continue
        hit = next(((key, r.match(line)) for key, r in FACTOR_SUM_RES if r.match(line)), None)
        if hit:
            sums[hit[0]] = _int_text(hit[1].group(1))
            current = None
            continue
        m = TEXT_SKILL_RE.match(line)
        if m and current is not None:
            current["rows"].append({"name": m.group(1).strip(), "hint_level": int(m.group(2)), "line": number})
            continue
        m = TEXT_SECTION_RE.match(line)
        if m:
            current = {"title": m.group(1).strip(), "count": int(m.group(2)), "rows": [], "line": number}
            sections.append(current)
            continue
        raise CheckerCsvError(
            "%s の %d 行目が読めません（%s）。uma-checker の「%s」でコピーしたままのテキストか確かめてください。"
            "サイトの形が変わったときは、このスクリプトを直す必要があります。" % (what, number, line, what))
    if total_count is None or total_sp is None:
        raise CheckerCsvError("%s の先頭に「合計スキル数」「総SP」の行がありません。uma-checker の「%s」でコピーしたテキストか"
                              "確かめてください。" % (what, what))
    for sec in sections:
        if len(sec["rows"]) != sec["count"]:
            raise CheckerCsvError("%s の節「%s」は %d スキルのはずが、%d 行しかありません。コピーが途中で切れていないか確かめてください。"
                                  % (what, sec["title"], sec["count"], len(sec["rows"])))
    count = sum(len(sec["rows"]) for sec in sections)
    if count != total_count:
        raise CheckerCsvError("%s の「合計スキル数: %d」と行の数（%d）が合いません。コピーが途中で切れていないか確かめてください。"
                              % (what, total_count, count))
    return {"total_count": total_count, "total_sp": total_sp, "sections": sections, "sums": sums}


def _premise_value(key, value):
    """前提の JSON の値を setting の {"value": コード, "name": 日本語} にする。読み替えの表にある日本語はコードに直す。"""
    text = str(value).strip()
    table = SETTING_VALUE_JA.get(key, {})
    if text in table:
        return {"value": text, "name": table[text]}
    for code, ja in table.items():
        if ja == text:
            return {"value": code, "name": ja}
    return {"value": text, "name": ""}


def parse_premise(premise):
    """前提の JSON（辞書）から settings と supports を作る。knowledge はコード（無ければ None）にして別に返す。

    戻り値は (settings, supports, knowledge)。知らないキーは書き間違いとみなして止める。
    """
    if not isinstance(premise, dict):
        raise CheckerCsvError("前提の JSON は {\"character\": ..., \"supports\": [...]} の形のオブジェクトにしてください。")
    unknown = [k for k in premise if k not in PREMISE_KEYS]
    if unknown:
        raise CheckerCsvError("前提の JSON に知らないキーがあります（%s）。書けるキー: %s" % ("、".join(unknown), "、".join(PREMISE_KEYS)))
    settings = {}
    knowledge = None
    for key in SETTING_ORDER:
        value = premise.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        if key == "knowledge":
            knowledge = KNOWLEDGE_ALIAS.get(str(value).strip().lower(), KNOWLEDGE_ALIAS.get(str(value).strip()))
            if knowledge is None:
                raise CheckerCsvError("前提の knowledge は 切れ者／勉強家／なし（kiremono／benkyoka／normal）のどれかにしてください"
                                      "（値: %s）。分からなければ書かずに省くと、総SP から決める。" % value)
            settings[key] = {"value": knowledge, "name": KNOWLEDGE_JA[knowledge]}
            continue
        settings[key] = _premise_value(key, value)
    cards = premise.get("supports") or []
    if not isinstance(cards, list) or not all(isinstance(c, str) for c in cards):
        raise CheckerCsvError("前提の supports はサポカの名前の並び（枠の順）にしてください。例: [\"[天才的ユートピア]トウカイテイオー\", ...]")
    supports = [{"slot": "slot%d" % (i + 1), "card_id": "", "name": c.strip(), "line": None} for i, c in enumerate(cards)]
    return settings, supports, knowledge


def _card_parts(name):
    """「[天才的ユートピア]トウカイテイオー」を（「天才的ユートピア」, 「トウカイテイオー」）に分ける。括弧が無ければ（"", 名前）。"""
    m = re.match(r"^\[(.+?)\]\s*(.+)$", name or "")
    return (m.group(1), m.group(2).strip()) if m else ("", (name or "").strip())


def _support_source(slot, header_name, supports):
    """サポカの節（例「サポカ1：トウカイテイオー」）の出どころ。前提の同じ枠のサポカがそのキャラなら CSV と同じ
    「トウカイテイオー [天才的ユートピア]」の形、違えば見出しのキャラ名のまま。"""
    if 1 <= slot <= len(supports):
        title, chara = _card_parts(supports[slot - 1]["name"])
        if title and uma_data.normalize(chara) == uma_data.normalize(header_name):
            return "%s [%s]" % (chara, title)
    return header_name


def _circle_key(name):
    """◎ と ○ の違いを吸収した比べるための名前（「因子要件のみ」では ◎ のスキルが ○ の名前で出る）。"""
    key = uma_data.normalize(name or "").strip()
    return key[:-1] + "○" if key.endswith("◎") else key


# umasim のデータで名前を引けないスキル（デバフはデータに無い。書き間違いと区別がつかない）の呼び方
UNKNOWN_SKILL_NOTE = "umasim のデータに無いスキル（デバフなど）か、名前の違い"
# 総SP との差から決めた1つのスキルの必要 SP がこれを超えたら、おかしいとみなして止める（umasim の金の sp でも 400 前後）
MAX_SINGLE_SP = 1000


def parse_sp_args(specs):
    """--sp の「名前:値」のリスト（または {名前: 値} の辞書）を {比べるための名前: (名前, 値)} にする。全角のコロンも可。
    値は 1 以上の整数。"""
    if isinstance(specs, dict):
        specs = ["%s:%s" % (name, value) for name, value in specs.items()]
    result = {}
    for spec in specs or []:
        body = (spec or "").replace("：", ":")
        if ":" not in body:
            raise CheckerCsvError("--sp は「名前:値」の形で指定してください（例: --sp 差し駆け引き:104。値: %s）。" % spec)
        name, value = [x.strip() for x in body.rsplit(":", 1)]
        if not name or not value.isdigit() or int(value) < 1:
            raise CheckerCsvError("--sp の値は 1 以上の整数で指定してください（サイトの画面のカードの pt。値: %s）。" % spec)
        key = uma_data.normalize(name).strip()
        if key in result:
            raise CheckerCsvError("--sp に「%s」を2回指定しています。1回だけにしてください。" % name)
        result[key] = (name, int(value))
    return result


def build_text_rows(full, supports, skill_list, manual_sp=None):
    """「取得スキル全て」の行を、parse_text の skills と同じ形の行にする（必要 SP はまだ入れない）。

    同名が複数ある行は、決めつけずに一覧にして止める（--sp で値を渡せば、その値で数える）。
    名前で引けない行（umasim のデータに無いスキルか名前の違い）は unknown の印を付ける。--sp の値があれば fixed_sp に入れ、
    無ければ decide_text_sp が総SP との差から決める（1つだけのとき）。--sp の名前がテキストに無い・データで引ける名前なら止める。
    """
    manual_sp = manual_sp or {}
    used, not_needed = set(), []
    rows, problems, categories = [], [], []
    inherit_n = 0
    for sec in full["sections"]:
        title = sec["title"]
        m = TEXT_SUPPORT_SECTION_RE.match(title)
        if title == TEXT_INHERIT_SECTION:
            kind, sources = "inherit", []
        elif m:
            kind, sources = "support", [_support_source(int(m.group(1)), m.group(2).strip(), supports)]
        elif title in TEXT_SOURCE_SECTIONS:
            kind, sources = "source", [TEXT_SOURCE_SECTIONS[title]]
        else:
            kind, sources = "category", []
            categories.append(title)
        for item in sec["rows"]:
            row = {"id": "", "acquired": True, "hint_level": item["hint_level"], "factor_mark": False, "mark": "",
                   "csv_name": item["name"], "name": item["name"], "name_note": "", "umasim_id": None, "rarity": None,
                   "sources": list(sources), "required_sp": None, "line": item["line"], "section": title}
            if kind == "inherit":
                inherit_n += 1
                row["id"] = "%s-%d" % (INHERIT_ROW_ID_PREFIX, inherit_n)
                rows.append(row)
                continue
            found, why = find_by_name(skill_list, item["name"])
            key = uma_data.normalize(item["name"]).strip()
            if found is None and key in manual_sp:
                used.add(key)
                row["unknown"], row["fixed_sp"], row["sp_from"] = True, manual_sp[key][1], "manual"
                _add_note(row, "画面の値を手で入れた（--sp）。%s" % UNKNOWN_SKILL_NOTE)
            elif found is None and why.startswith("同じ名前が"):
                problems.append("「%s」（%s・節「%s」）" % (item["name"], why, title))
            elif found is None:
                row["unknown"] = True
            else:
                if key in manual_sp:
                    used.add(key)
                    not_needed.append(manual_sp[key][0])
                row["id"] = row["umasim_id"] = found["id"]
                row["name"] = found["name"]
                row["rarity"] = found.get("rarity")
                if found["name"] != item["name"]:
                    _add_note(row, "テキストの名前は「%s」" % item["name"])
            rows.append(row)
    unused = [manual_sp[k][0] for k in manual_sp if k not in used]
    if unused:
        raise CheckerCsvError("--sp の「%s」が、取得スキル全てにありません。テキストの名前のとおりに書いてください。" % "」「".join(unused))
    if not_needed:
        raise CheckerCsvError("--sp の「%s」は umasim のデータで引けるので、必要 SP はスクリプトが数えます。--sp から外してください。"
                              % "」「".join(not_needed))
    if problems:
        raise CheckerCsvError(
            "umasim のデータで1つに決められないスキルがあります: %s。同名が複数なら python scripts/uma_data.py search skill <名前> で"
            "確かめるか、サイトの画面のカードの pt を --sp 名前:値 で渡してください（決めつけて数えないので止めます）。"
            % "、".join(problems))
    seen = {}
    for row in rows:
        if row["umasim_id"]:
            if row["umasim_id"] in seen:
                raise CheckerCsvError("同じスキル「%s」が2つの節（%s・%s）に出ています。サイトのテキストでは1回しか出ないはずなので、"
                                      "コピーし直してください。" % (row["name"], seen[row["umasim_id"]], row["section"]))
            seen[row["umasim_id"]] = row["section"]
    return rows, categories


def apply_factor_marks(rows, factor):
    """「因子要件のみ」に出たスキルの行に因子要件の印を付ける。◎ と ○ の違いは吸収する。決められなければ止める。"""
    warnings = []
    by_key = {}
    for row in rows:
        if not row["id"].startswith(INHERIT_ROW_ID_PREFIX):
            by_key.setdefault(_circle_key(row["name"]), []).append(row)
    wanted = {}
    for sec in factor["sections"]:
        for item in sec["rows"]:
            wanted.setdefault(_circle_key(item["name"]), []).append(item)
    missing, ambiguous = [], []
    for key, items in wanted.items():
        cands = by_key.get(key, [])
        if len(cands) < len(items):
            missing.append(items[0]["name"])
            continue
        if len(cands) > len(items):
            exact = [r for r in cands if uma_data.normalize(r["name"]).strip() == uma_data.normalize(items[0]["name"]).strip()]
            if len(items) == 1 and len(cands) == 2 and items[0]["name"].endswith("○"):
                # ◎ と ○ を両方取得にしていて、因子要件が片方だけ。サイトは ◎ も ○ の名前で出すので、どちらか決められない
                ambiguous.append("%s（取得スキル全てでは %s）" % (items[0]["name"], "・".join(r["name"] for r in cands)))
                continue
            if len(exact) != len(items):
                ambiguous.append("%s（取得スキル全てでは %s）" % (items[0]["name"], "・".join(r["name"] for r in cands)))
                continue
            cands = exact
        for row, item in zip(cands, items):
            row["factor_mark"], row["mark"] = True, "factor"
            if item["hint_level"] != row["hint_level"]:
                warnings.append("因子要件「%s」のヒント Lv が、取得スキル全て（Lv%d）と因子要件のみ（Lv%d）で違います。"
                                "取得スキル全ての Lv で数えます。" % (row["name"], row["hint_level"], item["hint_level"]))
    if missing:
        raise CheckerCsvError("因子要件のみのスキルが、取得スキル全てに見つかりません: %s。同じ編成の画面で2つともコピーし直してください。"
                              % "、".join(missing))
    if ambiguous:
        raise CheckerCsvError("因子要件のみのスキルが、取得スキル全てのどの行か決められません: %s。サイトは ◎ も ○ の名前で出すので、"
                              "◎ と ○ を両方取得にしているとどちらが因子要件か分かりません。本人に確かめてください。" % "、".join(ambiguous))
    return warnings


def _skill_by_row(rows, skill_list):
    by_id = {s["id"]: s for s in skill_list}
    return [(row, by_id.get(row["umasim_id"])) for row in rows]


def count_text_sp(rows, skill_list, knowledge):
    """行ごとの必要 SP と、総SP の数え方での和を数える（行は書き換えない）。

    戻り値は {"per_row": {行の番号: 必要 SP}, "excluded": {行の番号: 上位の名前}, "total", "missing", "undetermined",
    "factor_lv3", "factor_lv5", "source", "unverifiable"}。継承固有の仮の行は数えない（別に足す）。
    データに無い行（unknown）は fixed_sp（--sp か差から決めた値）を使い、無ければ undetermined に入れて和に足さない。
    その行が因子要件なら、値はテキストの Lv のものしか無いので、ほかの Lv の因子要件SP は unverifiable に入れる。
    """
    index = _group_index(skill_list)
    pairs = _skill_by_row(rows, skill_list)
    acquired_ids = {row["umasim_id"]: row for row, _s in pairs if row["umasim_id"]}
    excluded = {}
    for row, skill in pairs:
        if skill is None or is_gold(skill):
            continue
        lower = lower_skill(skill, index)
        if lower is not None and lower["id"] in acquired_ids:
            excluded[id(acquired_ids[lower["id"]])] = row["name"]
    per_row, missing, undetermined, unverifiable = {}, [], [], set()
    result = {"total": 0, "factor_lv3": 0, "factor_lv5": 0, "source": 0}
    for row, skill in pairs:
        if row["id"].startswith(INHERIT_ROW_ID_PREFIX):
            continue
        if row.get("unknown"):
            sp = row.get("fixed_sp")
        else:
            sp = required_sp(skill, index, row["hint_level"], knowledge) if skill else None
        per_row[id(row)] = sp
        if sp is None:
            (undetermined if row.get("unknown") else missing).append(row["name"])
            continue
        if id(row) in excluded:
            continue
        result["total"] += sp
        if row["factor_mark"]:
            for lv, key in ((5, "factor_lv5"), (3, "factor_lv3")):
                if skill is not None:
                    result[key] += required_sp(skill, index, lv, knowledge)
                elif row["hint_level"] == lv:
                    result[key] += sp
                else:
                    unverifiable.add(key)
        else:
            result["source"] += sp
    result.update({"per_row": per_row, "excluded": excluded, "missing": missing, "undetermined": undetermined,
                   "unverifiable": unverifiable})
    return result


def _mismatch_hints(rows, skill_list, counted, diff):
    """総SP が合わないときの手がかり（差と同じ必要 SP の行・数え方に仮定が入る行）。"""
    index = _group_index(skill_list)
    same, assumed = [], []
    for row, skill in _skill_by_row(rows, skill_list):
        sp = counted["per_row"].get(id(row))
        if skill is None or sp is None:
            continue
        if sp == abs(diff):
            same.append("%s（%d）" % (row["name"], sp))
        why = []
        if is_gold(skill):
            why.append("金（Lv%d まで）" % GOLD_MAX_HINT)
        if skill.get("rarity") == "scenario":
            why.append("rarity scenario を金として数えた")
        if not is_gold(skill) and lower_skill(skill, index):
            why.append("下位の分を足した")
        if id(row) in counted["excluded"]:
            why.append("上位を取得にしたので外した")
        if why:
            assumed.append("%s（%d・%s）" % (row["name"], sp, "・".join(why)))
    fixed = ["%s（%d・%s）" % (r["name"], r["fixed_sp"], "手で入れた" if r.get("sp_from") == "manual" else "総SP との差から決めた")
             for r in rows if r.get("unknown") and r.get("fixed_sp") is not None]
    out = []
    if fixed:
        out.append("umasim のデータで数えていない行（%s）: %s" % (UNKNOWN_SKILL_NOTE, _join_limited(fixed)))
    if same:
        out.append("差と同じ必要 SP の行: " + _join_limited(same))
    if assumed:
        out.append("数え方に仮定が入る行: " + _join_limited(assumed))
    return out


# 手がかりの一覧に出す件数の上限（多いと読めないので、残りは件数だけ）
HINT_LIST_LIMIT = 20


def _join_limited(items):
    """「、」でつなぐ。上限を超えたら残りは件数だけにする。"""
    if len(items) <= HINT_LIST_LIMIT:
        return "、".join(items)
    return "、".join(items[:HINT_LIST_LIMIT]) + " ほか %d 件" % (len(items) - HINT_LIST_LIMIT)


def decide_text_sp(rows, skill_list, knowledge, site_total, inherit_sp, sums):
    """必要 SP を数えて総SP と照らし、行に必要 SP を入れる。knowledge が None なら3つで数えて合うもの1つを使う。

    合わなければ止める（数えた和・サイトの総SP・差と手がかりを添える）。戻り値は照合の記録（text_check）。
    データに無い行（unknown）で --sp の値が無いものが1つだけなら、総SP との差からその値を決める（derive_unknown_sp）。
    """
    derive_unknown_sp(rows, skill_list, knowledge, site_total, inherit_sp, sums)
    tried = {}
    for kn in KNOWLEDGE_OFF_PERMILLE:
        tried[kn] = count_text_sp(rows, skill_list, kn)
    missing = tried["normal"]["missing"]
    if missing:
        raise CheckerCsvError("umasim のデータに必要 SP（sp）が無いスキルがあるので、総SP と照らせません: %s。"
                              "python scripts/uma_data.py fetch と convert でデータを取り直してください。" % "、".join(missing))
    matches = [kn for kn in KNOWLEDGE_OFF_PERMILLE if tried[kn]["total"] + inherit_sp == site_total]
    knowledge_from = "前提の JSON"
    if knowledge is None:
        if len(matches) != 1:
            raise CheckerCsvError(
                "前提の JSON に knowledge（切れ者／勉強家）が無く、総SP からも決められません（総SP %d に合うのは %s）。"
                "数えた和（継承固有 %d を含む）: %s。切れ者／勉強家／なしのどれかを本人に聞いて、前提の JSON に書いてください。" % (
                    site_total, "・".join(KNOWLEDGE_JA[k] for k in matches) or "なし", inherit_sp,
                    "、".join("%s %d" % (KNOWLEDGE_JA[k], tried[k]["total"] + inherit_sp) for k in KNOWLEDGE_OFF_PERMILLE)))
        knowledge, knowledge_from = matches[0], "総SP から決めた"
    counted = tried[knowledge]
    total = counted["total"] + inherit_sp
    checks = [("総SP", total, site_total)]
    skipped = []
    for key, label in (("factor_lv5", "因子要件SP（ヒントLv5）"), ("factor_lv3", "因子要件SP（ヒントLv3）")):
        if key in sums and key in counted["unverifiable"]:
            skipped.append("%s は、umasim のデータで数えていない因子要件（%s）があり、その Lv の値が分からないので照らしていない"
                           % (label, UNKNOWN_SKILL_NOTE))
        elif key in sums:
            checks.append((label, counted[key], sums[key]))
    if "source" in sums:
        checks.append(("育成ウマ娘・サポカ・シナリオから取得するスキルのSP合計", counted["source"], sums["source"]))
    bad = [(label, mine, site) for label, mine, site in checks if mine != site]
    if bad:
        diff = total - site_total
        lines = ["%s: 数えた和 %d・サイト %d・差 %+d" % (label, mine, site, mine - site) for label, mine, site in bad]
        others = [k for k in matches if k != knowledge]
        if others:
            lines.append("総SP は %s で数えると合います（前提の knowledge を確かめてください）" % "・".join(KNOWLEDGE_JA[k] for k in others))
        lines += _mismatch_hints(rows, skill_list, counted, diff)
        raise CheckerCsvError("数えた必要 SP がサイトの合計と合いません（%s で数えた）。止めます。\n  %s" % (
            KNOWLEDGE_JA[knowledge], "\n  ".join(lines)))
    for row in rows:
        if row["id"].startswith(INHERIT_ROW_ID_PREFIX):
            continue
        row["required_sp"] = counted["per_row"][id(row)]
        row["counted_in_total"] = id(row) not in counted["excluded"]
        if not row["counted_in_total"]:
            _add_note(row, "上位の「%s」も取得なので総SP には数えない（サイトの数え方）" % counted["excluded"][id(row)])
    fixed = [{"name": r["name"], "hint_level": r["hint_level"], "sp": r["fixed_sp"], "from": r["sp_from"]}
             for r in rows if r.get("unknown")]
    return {"knowledge": knowledge, "knowledge_ja": KNOWLEDGE_JA[knowledge], "knowledge_from": knowledge_from,
            "site_total_sp": site_total, "computed_total_sp": total, "inherit_sp": inherit_sp,
            "checks": [{"label": label, "computed": mine, "site": site} for label, mine, site in checks],
            "skipped_checks": skipped, "unknown_skills": fixed}


def derive_unknown_sp(rows, skill_list, knowledge, site_total, inherit_sp, sums):
    """データに無い行（unknown）で --sp の値が無いものを、総SP との差から決める。行の fixed_sp・sp_from に入れる。

    - 2つ以上なら、名前の一覧を出して止める（--sp で渡してもらう）。
    - knowledge が分からなければ止める（差は切れ者／勉強家で変わるので、総SP から knowledge を決めるのと両立しない）。
    - 差が 0 以下・MAX_SINGLE_SP を超えるなら止める。
    - 「因子要件のみ」の内訳があれば、その行が入る側の和（因子要件なら同じ Lv の因子要件SP、そうでなければ取得元の和）との差も
      同じ値になることを確かめ、違えば止める。
    """
    need = [r for r in rows if r.get("unknown") and r.get("fixed_sp") is None]
    if not need:
        return
    if len(need) >= 2:
        raise CheckerCsvError(
            "必要 SP を数えられないスキルが %d 個あります（%s）: %s。サイトの画面のカードの pt を --sp 名前:値 で渡してください"
            "（名前の違いなら、テキストの名前を確かめてください）。" % (len(need), UNKNOWN_SKILL_NOTE, "、".join(r["name"] for r in need)))
    row = need[0]
    if knowledge is None:
        raise CheckerCsvError(
            "「%s」（%s）の必要 SP を総SP との差から決めるには、切れ者／勉強家が要ります（差がそれで変わるため）。前提の JSON に"
            " knowledge を書くか、サイトの画面のカードの pt を --sp %s:値 で渡してください。" % (row["name"], UNKNOWN_SKILL_NOTE, row["name"]))
    base = count_text_sp(rows, skill_list, knowledge)
    if base["missing"]:
        raise CheckerCsvError("umasim のデータに必要 SP（sp）が無いスキルがあるので、総SP と照らせません: %s。"
                              "python scripts/uma_data.py fetch と convert でデータを取り直してください。" % "、".join(base["missing"]))
    diff = site_total - base["total"] - inherit_sp
    if diff <= 0 or diff > MAX_SINGLE_SP:
        raise CheckerCsvError(
            "「%s」（%s）の必要 SP を総SP との差から決められません（総SP %d − ほかの和 %d − 継承固有 %d = %d。1〜%d のはず）。"
            "ほかのスキルの数え方か knowledge が違う可能性があります。サイトの画面のカードの pt を --sp %s:値 で渡して確かめてください。"
            % (row["name"], UNKNOWN_SKILL_NOTE, site_total, base["total"], inherit_sp, diff, MAX_SINGLE_SP, row["name"]))
    side = None
    if row["factor_mark"]:
        key = {5: "factor_lv5", 3: "factor_lv3"}.get(row["hint_level"])
        if key in sums:
            side = ("因子要件SP（ヒントLv%d）" % row["hint_level"], sums[key] - base[key])
    elif "source" in sums:
        side = ("育成ウマ娘・サポカ・シナリオから取得するスキルのSP合計", sums["source"] - base["source"])
    if side is not None and side[1] != diff:
        raise CheckerCsvError(
            "「%s」（%s）の必要 SP が決められません。総SP との差は %d、%s との差は %d で、合いません。"
            "サイトの画面のカードの pt を --sp %s:値 で渡してください。" % (row["name"], UNKNOWN_SKILL_NOTE, diff, side[0], side[1], row["name"]))
    row["fixed_sp"], row["sp_from"] = diff, "diff"
    _add_note(row, "総SP との差から決めた。%s" % UNKNOWN_SKILL_NOTE)


def resolve_inherit_sp(full, factor, inherit_sp_arg):
    """継承固有の仮の行の SP の和を決める。「因子要件のみ」の「継承固有スキルのSP合計」か --inherit-sp。

    仮の行が無ければ 0。両方あって違えば止める。仮の行があるのにどちらも無ければ止める。戻り値は (SP, どこから)。
    """
    count = sum(len(sec["rows"]) for sec in full["sections"] if sec["title"] == TEXT_INHERIT_SECTION)
    from_text = (factor or {}).get("sums", {}).get("inherit")
    if from_text is not None and inherit_sp_arg is not None and from_text != inherit_sp_arg:
        raise CheckerCsvError("--inherit-sp（%d）と、因子要件のみの「継承固有スキルのSP合計」（%d）が違います。どちらかにしてください。"
                              % (inherit_sp_arg, from_text))
    if from_text is not None:
        return from_text, "因子要件のみの「継承固有スキルのSP合計」"
    if inherit_sp_arg is not None:
        return inherit_sp_arg, "--inherit-sp"
    if count == 0:
        return 0, "継承固有の仮の行なし"
    raise CheckerCsvError(
        "取得スキル全てに継承固有の仮の行が %d 個ありますが、その SP の和が分かりません（取得スキル全てには出ない）。"
        "uma-checker の「因子要件のみ」のコピーを --factor-text で渡すか、その末尾の「継承固有スキルのSP合計」の数字を"
        " --inherit-sp で渡してください。" % count)


def _character_like_csv(settings, charas):
    """前提の character（衣装の名前か ID）を、CSV の character の行と同じ形（value＝衣装の ID・name＝衣装の名前）にそろえる。
    umasim のデータで1つに決まらなければ、value と name の両方に前提の値を入れる（factor_plan などが名前で引けるように）。"""
    item = settings.get("character")
    if not item:
        return
    value = item["value"]
    key = uma_data.normalize(value).strip()
    hits = [o for o in charas or [] if str(o.get("id")) == value or uma_data.normalize(o.get("name", "")).strip() == key]
    if len(hits) == 1:
        settings["character"] = {"value": str(hits[0]["id"]), "name": hits[0]["name"]}
    else:
        settings["character"] = {"value": value, "name": value}


def _attach_card_ids(supports, cards):
    """前提のサポカの名前から umasim のサポカの ID を引く（名前が1つに決まるときだけ。無ければ空のまま）。"""
    for card in supports:
        key = uma_data.normalize(card["name"]).strip()
        hits = [c for c in cards or [] if uma_data.normalize(c.get("name", "")).strip() == key]
        if len(hits) == 1:
            card["card_id"] = str(hits[0]["id"])


def parse_text_inputs(full_text, factor_text, premise, data, inherit_sp_arg=None, sp_args=None):
    """3つの入力（取得スキル全て・因子要件のみ・前提の辞書）と umasim のデータから、parse_text と同じ形を作る。

    必要 SP は数えて、サイトの総SP と照らす（合わなければ止める）。所持スキルの直し・継承固有の見込みはここではしない。
    sp_args は --sp の「名前:値」のリスト（umasim のデータに無いスキルの、サイトの画面のカードの pt）。
    """
    manual_sp = parse_sp_args(sp_args)
    full = parse_checker_text(full_text, "取得スキル全て")
    factor = parse_checker_text(factor_text, "因子要件のみ") if factor_text is not None else None
    settings, supports, knowledge = parse_premise(premise)
    _character_like_csv(settings, data.get("charas"))
    skill_list = data.get("skills") or []
    _attach_card_ids(supports, data.get("cards"))
    rows, categories = build_text_rows(full, supports, skill_list, manual_sp)
    warnings = []
    if factor is not None:
        warnings += apply_factor_marks(rows, factor)
        if factor["total_sp"] != full["total_sp"]:
            raise CheckerCsvError("取得スキル全ての総SP（%d）と、因子要件のみの総SP（%d）が違います。同じ編成の画面でコピーし直してください。"
                                  % (full["total_sp"], factor["total_sp"]))
    else:
        warnings.append("因子要件のみのテキストが無いので、因子要件の印は付けていない（--factor-text で渡すと付く）。")
    inherit_sp, inherit_from = resolve_inherit_sp(full, factor, inherit_sp_arg)
    check = decide_text_sp(rows, skill_list, knowledge, full["total_sp"], inherit_sp, (factor or {}).get("sums", {}))
    check.update({"inherit_from": inherit_from, "categories": categories, "warnings": warnings,
                  "site_total_count": full["total_count"]})
    settings["knowledge"] = {"value": check["knowledge"], "name": check["knowledge_ja"]}
    for row in rows:
        if row["id"].startswith(INHERIT_ROW_ID_PREFIX):
            _add_note(row, "仮の行（キャラ不明）。SP は継承固有の和に入っている")
    return {"settings": settings, "supports": supports, "skills": rows, "gold_choices": [], "scenario_event_choices": [],
            "input_kind": "text", "text_check": check}


def render_text_check_markdown(check):
    """サイトの総SP との照合の節。"""
    out = ["## サイトの総SP との照合", "",
           "- 切れ者／勉強家: %s（%s）" % (check["knowledge_ja"], check["knowledge_from"]),
           "- 継承固有の仮の行の SP: %d（%s。キャラ不明の行なので、どの継承固有かは --inherit で別に見込む）" % (
               check["inherit_sp"], check["inherit_from"])]
    for c in check["checks"]:
        out.append("- %s: 数えた和 %d ＝ サイト %d" % (c["label"], c["computed"], c["site"]))
    for item in check.get("unknown_skills", []):
        out.append("- %s: %s（Lv%d）%d（%s）" % (
            "手で入れた必要 SP（--sp）" if item["from"] == "manual" else "総SP との差から決めた必要 SP",
            item["name"], item["hint_level"], item["sp"], UNKNOWN_SKILL_NOTE))
    for text in check.get("skipped_checks", []):
        out.append("- 照らしていない: %s。" % text)
    out.append("- 必要 SP はスクリプトが umasim のデータから数えた値（%sサイトの合計と一致したことを確かめた）。" % (
        "上の手で入れた・差から決めた行を除く。" if check.get("unknown_skills") else ""))
    out.append("- %s。" % TEXT_SOURCE_NOTE)
    if check["categories"]:
        out.append("- 出どころの無い節（カテゴリの節。因子要件など）: %s" % "、".join(check["categories"]))
    for w in check["warnings"]:
        out.append("- 注意: " + w)
    return "\n".join(out)


def _cell(text):
    """Markdown の表のセルに入れるため、縦棒をエスケープする。"""
    return str(text).replace("|", "\\|")


def render_inherit_markdown(rows):
    """継承固有（uma-checker の外・必要 SP は見込み）の表。"""
    out = ["## 継承固有（uma-checker の外・必要 SP は見込み）", "",
           "| スキル（umasim の名前） | ID | ヒント Lv | 必要 SP（見込み） | 素の SP | 割引 | メモ |",
           "|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | %d | %d | %d | %s | %s |" % (
            _cell(r["name"]), _cell(r["id"]), r["hint_level"], r["required_sp"], r["base_sp"],
            _cell("%s %d%%" % (r["discount"], r["discount_pct"])), _cell(r["note"])))
    return "\n".join(out)


def render_owned_markdown(report):
    """育成ウマ娘の所持スキルの扱い（Lv を直した行の、CSV と数える値の並べ）。report が無い・直した行が無ければ空の文字。"""
    if not report:
        return ""
    if not report["applied"]:
        return "## 育成ウマ娘の所持スキル\n\n- %s。" % report["reason"] if report["reason"] else ""
    changed = [r for r in report["rows"] if r["csv_hint_level"] != r["hint_level"]]
    lines = ["## 育成ウマ娘の所持スキル（%s）" % _cell(report["outfit"]), "",
             "- 所持スキル（覚醒で増えるものを含む）はヒント Lv%d で数える（覚醒 Lv の上限 %d。%s。所持スキルが 9 個のキャラは覚醒 Lv7 まであり Lv5。"
             "データに 7 個しか無いときは --awakening-max 7 で渡す）。◎と○は同じヒント Lv。" % (
                 report["hint_level"], report["awakening_max"], report.get("awakening_from", "指定")),
             ("- 必要 SP は数え直さず、サイトのテキストの Lv で数えて総SP と照らした値のまま。"
              if report.get("input_kind") == "text" else "- 必要 SP は数え直さず、CSV の値のまま（uma-checker の下のバーの数字が正）。")]
    moved = sum(1 for r in report["rows"] if r["csv_sources"] != r["sources"])
    if moved:
        lines.append("- 出どころを「%s」にそろえた行: %d（%s では育成ウマ娘のキャラ名だけ、または空）。" % (
            OWNED_SOURCE_LABEL, moved, "テキスト" if report.get("input_kind") == "text" else "CSV"))
    if report.get("chara_source_only"):
        lines.append("- 出どころにキャラ名が出ているが、umasim のデータの所持スキルに無い行（直していない。本人と確かめる）: %s"
                     % "、".join(report["chara_source_only"]))
    if report["unresolved"]:
        lines.append("- umasim のデータで引けなかった所持スキル（名前のまま・行は直していない）: %s" % "、".join(report["unresolved"]))
    if changed:
        lines += ["", "ヒント Lv を直した行:", "",
                  ("| スキル | ヒント Lv（テキスト → 直した値） | 出どころ（テキスト → 直した値） |" if report.get("input_kind") == "text"
                   else "| スキル | ヒント Lv（CSV → 数える） | 出どころ（CSV → 数える） |"), "|---|---|---|"]
        for r in changed:
            lines.append("| %s | %s → %s | %s → %s |" % (
                _cell(r["name"]), "" if r["csv_hint_level"] is None else r["csv_hint_level"], r["hint_level"],
                _cell(" / ".join(r["csv_sources"]) or "（出どころなし）"), _cell(" / ".join(r["sources"]) or "（出どころなし）")))
    else:
        lines += ["", "（ヒント Lv を直した行はありません）"]
    return "\n".join(lines)


def setting_value_ja(parsed, key):
    """setting の値を人が読める日本語にして (値, 名前) を返す。--json の値は変えない。
    読み替えの表にある値はその訳。距離の数字は「2500m」。シナリオの選択は同じ値の scenario の行の名前。
    表に無い英字のコードは、CSV の name 列が入っているときだけその名前、無ければコードのまま（推測で訳さない）。
    ID のような数字は、そのまま値に出して名前を別の欄に出す。"""
    item = parsed["settings"][key]
    value, name = item["value"], item["name"]
    shown = SETTING_VALUE_JA.get(key, {}).get(value)
    if shown is None and key == "distance" and value.isdigit():
        shown = value + "m"
    if shown is None and key == "scenarioChoice":
        same = parsed["settings"].get("scenario")
        if same and same["value"] == value and same["name"]:
            shown = same["name"]
    if shown is None and name and re.fullmatch(r"[A-Za-z][A-Za-z_\-]*", value):
        shown = name
    if shown is None:
        shown = value
    return shown, ("" if name == shown else name)


def render_markdown(parsed, rows, title, inherit=None, gold_report=None):
    """前提・サポカ・スキルの表を Markdown にする。inherit があれば継承固有の表を別に足す。
    サポカの ID・選択式の金・シナリオのイベントの選択は人が見る一覧に出さない（gold_report は後方互換のため受けるだけ。--json に入る）。"""
    text_mode = parsed.get("input_kind") == "text"
    out = ["## 前提（%s）" % ("前提の JSON" if text_mode else "CSV の setting の行"), "", "| 項目 | 値 | 名前 |", "|---|---|---|"]
    keys = [k for k in SETTING_ORDER if k in parsed["settings"]]
    keys += [k for k in parsed["settings"] if k not in keys]
    for key in keys:
        shown, name = setting_value_ja(parsed, key)
        out.append("| %s | %s | %s |" % (_cell(SETTING_JA.get(key, key)), _cell(shown), _cell(name)))
    # サポカの ID は人が見る一覧に出さない（--json の supports には残る）。選択式の金・シナリオのイベントの選択の表も出さない
    out += ["", "## サポカ（%s）" % ("前提の JSON" if text_mode else "CSV の support の行"), "", "| 枠 | 名前 |", "|---|---|"]
    for card in parsed["supports"]:
        out.append("| %s | %s |" % (_cell(card["slot"]), _cell(card["name"])))
    if text_mode:
        out += ["", render_text_check_markdown(parsed["text_check"])]
    owned = render_owned_markdown(parsed.get("owned_skills"))
    if owned:
        out += ["", owned]
    out += ["", "## %s" % title, "",
            "| 取得 | スキル | ID | ヒント Lv | %s | 出どころ | 因子要件の印 | メモ |" % ("必要 SP（数えた値）" if text_mode else "必要 SP（CSV）"),
            "|---|---|---|---|---|---|---|---|"]
    for s in rows:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            "○" if s["acquired"] else "", _cell(s["name"]), _cell(s["id"]),
            "" if s["hint_level"] is None else s["hint_level"],
            "" if s["required_sp"] is None else s["required_sp"],
            _cell(" / ".join(s["sources"]) or "（出どころなし）"),
            "factor" if s["factor_mark"] else "", _cell(s["name_note"])))
    if inherit:
        out += ["", render_inherit_markdown(inherit)]
    summary = summarize(parsed)
    out += ["", "## 件数と合計", "",
            "- スキルの行: %d（うち出どころのあるもの %d）" % (summary["skills_total"], summary["deck_skills"]),
            "- 取得にした行: %d（因子要件の印 %d・出どころなし %d）" % (
                summary["acquired"], summary["acquired_factor_mark"], summary["acquired_no_source"])]
    if text_mode:
        out.append("- 総SP: %d（サイトの数字と一致。うち継承固有の仮の行 %d。上位を取得にした下位は数えない）" % (
            summary["computed_total_sp"], summary["inherit_placeholder_sp"]))
    else:
        out.append("- 取得にした行の requiredSp を足した値: %d（必要 SP の無い行 %d）。"
                   "画面の下のバーの総 SP と合わないことがあり、総 SP は画面の数字を正とする。" % (
                       summary["acquired_required_sp_sum"], summary["acquired_required_sp_missing"]))
    return "\n".join(out)


def read_file(path):
    """CSV のファイルを UTF-8（BOM 付きも可）で読む。"""
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as e:
        raise CheckerCsvError("ファイルが読めません（%s）: %s" % (path, e))
    except UnicodeDecodeError:
        raise CheckerCsvError("UTF-8 として読めません（%s）。uma-checker で保存したままのファイルを使ってください。" % path)


def load(path, root=None, inherit=None, awakening_max=None):
    """ファイルを読み、umasim のデータがあればスキル名を引き直して返す。データが無ければ CSV の名前のまま。

    inherit（「名前:Lv」のリスト）があれば、継承固有の見込みの行を parsed["inherit"] に入れる。
    継承固有の素の SP はデータから読むので、このときだけデータが無ければ止める。
    データがあれば、育成ウマ娘の所持スキルの行も直す（apply_owned_skills。awakening_max は覚醒 Lv の上限 5 か 7。None なら所持スキルの数から）。
    """
    if awakening_max is not None:
        owned_hint_level(awakening_max)  # 値が違えば、ファイルを読む前に止める
    parsed = parse_text(read_file(path))
    parsed["inherit"] = []
    parsed["owned_skills"] = {"applied": False, "reason": "umasim のデータが無いので所持スキルを直していない（CSV のまま）",
                              "outfit": "", "awakening_max": awakening_max or AWAKENING_MAX_DEFAULT,
                              "hint_level": owned_hint_level(awakening_max or AWAKENING_MAX_DEFAULT),
                              "rows": [], "unresolved": [], "not_in_csv": [], "chara_source_only": []}
    try:
        data = uma_data.load_converted(root or uma_data.default_root())
    except uma_data.DataError as e:
        if inherit:
            raise CheckerCsvError(
                "--inherit は素の SP を umasim のデータから読むので、データが要ります。"
                "uma-data スキルでデータを取ってきてください（python scripts/uma_data.py fetch → convert）。（%s）" % e)
        parsed["names_from"] = "umasim のデータが無いので CSV の名前のまま（uma-data スキルで取得すると ID から引き直せる）"
        return parsed
    apply_skill_names(parsed, data["skills"])
    apply_owned_skills(parsed, data, awakening_max)
    parsed["names_from"] = uma_data.footer(data["meta"])
    parsed["inherit"] = build_inherit_rows(parsed, data["skills"], inherit)
    return parsed


def read_premise(path):
    """前提の JSON のファイルを読んで辞書で返す。"""
    try:
        return json.loads(read_file(path))
    except ValueError as e:
        raise CheckerCsvError("前提の JSON が読めません（%s）: %s" % (path, e))


def load_text(text_path, factor_path=None, premise_path=None, root=None, inherit=None, awakening_max=None, inherit_sp=None,
              sp_args=None, data=None):
    """サイトのテキストのコピー（取得スキル全て・因子要件のみ）と前提の JSON を読み、必要 SP を数えて総SP と照らして返す。

    CSV の load と同じ形（settings・supports・skills ほか）を返すので、ほかのスクリプト（factor_plan など）からも呼べる。
    必要 SP は umasim のデータから数えるので、データが無ければ止める。照らして合わなければ止める（decide_text_sp）。
    所持スキルの直し（apply_owned_skills）は総SP と照らしたあとにする: ヒント Lv と出どころだけを直し、必要 SP は照らした値のまま。
    sp_args は --sp の「名前:値」のリストか {名前: 値} の辞書。data は読み込み済みの umasim のデータ（{"skills","cards","charas",
    "meta"}。省けば root から読む）。
    """
    if awakening_max is not None:
        owned_hint_level(awakening_max)
    if premise_path is None:
        raise CheckerCsvError("前提の JSON を --premise で渡してください（育成ウマ娘・サポカ・切れ者／勉強家など。キーは docstring を参照）。")
    if inherit_sp is not None and inherit_sp < 0:
        raise CheckerCsvError("--inherit-sp は 0 以上の整数にしてください（値: %d）。" % inherit_sp)
    full_text = read_file(text_path)
    factor_text = read_file(factor_path) if factor_path else None
    premise = read_premise(premise_path)
    if data is None:
        try:
            data = uma_data.load_converted(root or uma_data.default_root())
        except uma_data.DataError as e:
            raise CheckerCsvError(
                "テキストの入力では必要 SP を umasim のデータから数えるので、データが要ります。"
                "uma-data スキルでデータを取ってきてください（python scripts/uma_data.py fetch → convert）。（%s）" % e)
    parsed = parse_text_inputs(full_text, factor_text, premise, data, inherit_sp, sp_args)
    apply_owned_skills(parsed, data, awakening_max)
    parsed["names_from"] = uma_data.footer(data.get("meta") or {})
    parsed["inherit"] = build_inherit_rows(parsed, data["skills"], inherit)
    return parsed


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    parser = uma_data.JaParser(prog="uma_checker_csv.py",
                               description="uma-checker のテキストのコピー（取得スキル全て・因子要件のみ）と前提の JSON、"
                                           "または古い「CSV保存」のファイルを読みます。")
    parser.add_argument("path", nargs="?", default=None,
                        help="古い CSV のパス（2026-12-22 以前の uma-checker の「CSV保存」の uma-skill-plan.csv）。--text と同時には使えない")
    parser.add_argument("--text", default=None, metavar="パス", help="uma-checker の「取得スキル全て」のコピーを保存したテキスト")
    parser.add_argument("--factor-text", default=None, metavar="パス",
                        help="uma-checker の「因子要件のみ」のコピーを保存したテキスト（因子要件の印・継承固有の SP の和・内訳の照合に使う）")
    parser.add_argument("--premise", default=None, metavar="パス", help="前提の JSON（育成ウマ娘・サポカ・切れ者／勉強家・コースなど）")
    parser.add_argument("--inherit-sp", type=int, default=None, metavar="SP",
                        help="継承固有の仮の行の SP の和（「因子要件のみ」の「継承固有スキルのSP合計」。--factor-text が無いときに使う）")
    parser.add_argument("--sp", action="append", default=[], metavar="名前:値",
                        help="umasim のデータに無いスキル（デバフなど）の必要 SP。サイトの画面のカードの pt を渡す（何回でも。全角のコロンも可）")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--deck", action="store_true", help="出どころのあるスキルを全部出す")
    group.add_argument("--all", action="store_true", help="全スキルの行を出す")
    parser.add_argument("--json", action="store_true", help="表の代わりに JSON で出す")
    parser.add_argument("--inherit", action="append", default=[], metavar="名前:Lv",
                        help="継承固有の必要 SP（見込み）を別の表で出す。例: --inherit セイリオス:3"
                             "（Lv は 0〜5。親の継承固有なら緑の★。何回でも指定できる）")
    parser.add_argument("--alt", action="append", default=[], metavar="CSVのパス",
                        help="uma-checker で金の選択だけを替えて保存した CSV。選択式の金の候補を --json の gold_choice_report に入れる"
                             "（人が見る一覧には出さない。何回でも指定できる）")
    parser.add_argument("--awakening-max", type=int, default=None, metavar="Lv",
                        help="育成ウマ娘の覚醒 Lv の上限（5 か 7）。省くと umasim のデータの所持スキルの数で決める（9 個なら 7）。"
                             "所持スキルのヒント Lv は 5 なら Lv3、7 なら Lv5 で数える")
    args = parser.parse_args(argv)
    try:
        if args.text and args.path:
            raise CheckerCsvError("CSV のパスと --text は同時に使えません。今の uma-checker なら --text（と --factor-text・--premise）だけにしてください。")
        if args.text:
            if args.alt:
                raise CheckerCsvError("--alt（金の選択だけを替えた CSV との比べ）はテキストの入力では使えません。テキストには選択式の金の"
                                      "選択（goldChoice）が出ないので比べられない。金の選択は uma-checker の画面で確かめてください。")
            parsed = load_text(args.text, args.factor_text, args.premise, root, args.inherit, args.awakening_max, args.inherit_sp,
                               args.sp)
            gold_report = {"groups": [], "alt_files": [], "unassigned": [], "warnings": []}
        else:
            if not args.path:
                raise CheckerCsvError("--text（uma-checker の「取得スキル全て」のコピー）か、古い CSV のパスを渡してください。")
            extra = [name for name, value in (("--factor-text", args.factor_text), ("--premise", args.premise),
                                              ("--inherit-sp", args.inherit_sp), ("--sp", args.sp or None)) if value is not None]
            if extra:
                raise CheckerCsvError("%s は --text と一緒に使うものです（CSV では使わない）。" % "・".join(extra))
            parsed = load(args.path, root, args.inherit, args.awakening_max)
            # 金の選択だけを替えた CSV（継承固有の見込みは要らないので inherit なしで読む）
            alts = [(os.path.basename(p), load(p, root, awakening_max=args.awakening_max)) for p in args.alt]
            gold_report = gold_choice_report(parsed, alts)
            if alts and not parsed.get("gold_choices"):
                gold_report["warnings"].append("元の CSV に goldChoice の行がありません（選択式の金を持つサポカが無いか、古い CSV）。")
    except CheckerCsvError as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    if args.all:
        rows, title = parsed["skills"], "全スキル"
    elif args.deck:
        rows, title = deck_skills(parsed), "出どころのあるスキル（デッキで取れるもの）"
    else:
        rows, title = acquired_skills(parsed), "取得にしたスキル"
    if args.json:
        print(json.dumps({"settings": parsed["settings"], "supports": parsed["supports"], "skills": rows,
                          "gold_choices": parsed["gold_choices"], "scenario_event_choices": parsed["scenario_event_choices"],
                          "gold_choice_report": gold_report, "owned_skills": parsed["owned_skills"],
                          "inherit_uniques": parsed["inherit"], "summary": summarize(parsed),
                          "names_from": parsed["names_from"], "input_kind": parsed.get("input_kind", "csv"),
                          "text_check": parsed.get("text_check")},
                         ensure_ascii=False, indent=2))
        return 0
    print(render_markdown(parsed, rows, title, parsed["inherit"], gold_report))
    if gold_report["warnings"] and not parsed.get("gold_choices"):
        print("\n".join("- 注意: " + w for w in gold_report["warnings"]))
    print()
    print("スキル名: %s" % parsed["names_from"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
