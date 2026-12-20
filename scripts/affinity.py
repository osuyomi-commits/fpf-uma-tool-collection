#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""キャラどうしの相性と6枠の相性値を出し、継承固有の候補に「親に置いたとき・祖に置いたとき」の相性値と継承率の見込みを添える。

使い方（リポジトリの直下で実行する）:
    python scripts/affinity.py fetch                                 相性の表（mee1080/umaishow）と育成目標のレース（mee1080/umasim）を取ってくる
    python scripts/affinity.py show <キャラ> <キャラ> [<キャラ>]       2人・3人の相性を出す
    python scripts/affinity.py slots --trainee <育成ウマ娘> --slot 親1=<キャラ> ... [--extra-wins 親1=レース,レース ...]
    python scripts/affinity.py slots --family <家族.json>
        親の組の6枠（親1・祖1・祖2・親2・祖3・祖4）の相性値を、G1 の勝ち鞍の加算込みで出す（式は下）。
    python scripts/affinity.py inherit --trainee <育成ウマ娘> [--parent <親のキャラ>]... [--extra-wins <キャラ>=レース,レース ...] --skills 名前,名前
    python scripts/affinity.py inherit --trainee <育成ウマ娘> [--parent <親のキャラ>]... [--extra-wins ...] --csv <継承固有の候補.csv>
        継承固有の候補ごとに、持ち主のキャラ・置ける所・親の枠と祖の枠の相性値・祖に置いたときの継承率の見込みを出す（skill-strength の段階2）。
        --csv のときは、元の列の後ろに相性の列を足した <元の名前>.相性.csv も書く。
    レースや名前の区切りは半角カンマだけ（名前に「、」が入ることがあるため）。
    --wins は --extra-wins の古い名前（意味は「追加で勝った G1」。育成目標の G1 は書かなくても入る）。

相性の表の出どころ:
    mee1080/umaishow（ウマ娘相性表。https://github.com/mee1080/umaishow 。Copyright (c) 2021 mee1080、AGPL-3.0）の
    core/src/commonMain/kotlin/io/github/mee1080/umaishow/data/Source.kt を、各自の PC の data/umaishow/ に取ってくる
    （umasim のデータと同じく各自が取ってくる形で、data/ は .gitignore で外してある。取ったコミットは _fetched.json に残す）。
    表の中身（キャラ → タグの番号、タグ → 点数）はこのリポジトリに書き写さない。

育成目標のレースの出どころ:
    mee1080/umasim（AGPL-3.0）の data/goal_race.txt を data/umasim/goal_race.txt に取ってくる（fetch が一緒に取る）。
    1行は「キャラの番号<TAB>目標の並び」で、目標は「ターン:レース名:必要ファン:獲得ファン:格:距離:バ場」（半角カンマ区切り）。
    格の値 100 を G1 とみなす（umasim の race.txt で G1 のレースがこの値。2026-12-19 に確かめた）。キャラの番号から名前は
    umasim の chara.txt（uma_data.py の変換済みデータ、無ければ data/umasim/chara.txt）で引く。umasim のデータはキャラごとで、衣装を分けない。

相性の式（umaishow の data/Store.kt を読んで書いたもの。2026-12-19 に コミット 8a987bb で確かめた）:
    相性(A, B)    = Σ_(A と B の両方が持つタグ t) 点数(t)          A と B が同じキャラなら 0
    相性(C, P, G) = Σ_(C・P・G の3人が持つタグ t) 点数(t)          G が C か P と同じキャラなら 0
    点数が表に無いタグは 1。点数は正なので、3人の相性は、その中のどの2人の相性も超えない。
    ツール集シートの2人・3人の相性も同じ形で、手元の表と全組を照合して、2026-11 の新キャラ1人（ヴィクトワールピサ）の組だけが
    1〜2 違った（表の版の差。2026-12-19）。
    同じキャラどうし: 祖が育成ウマ娘と同じキャラなら3人の相性は 0（ツール集シートの数式と同じ）。2人の親に同じキャラは置けない
    （親は育成ウマ娘と同じキャラにもできない。docs/premises/parents-and-inherit.md の 6-0）ので、親1 と親2 が同じキャラならエラーにする。
    祖がその上の親と同じキャラは、umaishow に合わせて 0 にしている。祖がもう1人の親と同じキャラなのは起きるので、0 にしない。

6枠の相性値（ツール集シートの相性の計算の数式を追い、シートの実際の値と6枠すべてが一致した足し方。
docs/premises/affinity.md の 6-8。親の枠はこの足し方を採る（ゲームに近いと判断）。umaishow の継承率の計算（親どうしの相性 / 2 を足す）とは足し方が違う）:
    親1 = 相性(育成, 親1) + 相性(親1, 親2) + 相性(育成, 親1, 祖1) + 相性(育成, 親1, 祖2) + G1(親1)
    祖1 = 相性(育成, 親1, 祖1) + G1(祖1)          祖2 = 相性(育成, 親1, 祖2) + G1(祖2)
    親2 = 相性(育成, 親2) + 相性(親1, 親2) + 相性(育成, 親2, 祖3) + 相性(育成, 親2, 祖4) + G1(親2)
    祖3 = 相性(育成, 親2, 祖3) + G1(祖3)          祖4 = 相性(育成, 親2, 祖4) + G1(祖4)
    G1(枠) = 3 × Σ_(その枠の組 (i, j)) |勝ったG1(i) ∩ 勝ったG1(j)|   （レース名の集合で数える＝同じ名前のレースは1回だけ）
      組: 親1 → (親1,祖1)・(親1,祖2)・(親1,親2)   祖1 → (親1,祖1)   祖2 → (親1,祖2)
          親2 → (親2,祖3)・(親2,祖4)・(親1,親2)   祖3 → (親2,祖3)   祖4 → (親2,祖4)
      育成ウマ娘の勝ち鞍は数えない（組に入っていない）。+3・組・集合で数えることは、ツール集シートの数式で確かめたもの。
    勝ったG1(キャラ) ＝ そのキャラの育成目標の G1 全部 ∪ 追加で勝った G1（任意の入力）。「負けたレースはない」前提で、
      育成目標の G1 は全部勝ったものとして数える（見る用さんの相性値計算シートと同じ仕組み。シートも育成目標が自動で入り、
      追加で走るレースを足せる）。育成目標のデータに無いキャラは、追加の分だけで数え、そう報告する。
    レース名は略称を正式名に言い換えてから数える（RACE_ALIASES。日本ダービー・東京優駿 → 東京優駿（日本ダービー） など）。
    キャラが分からない・表に無いキャラの組み合わせは 0 にし、そう報告する（止めない）。

継承固有の候補に添える値:
    - 親に置いたとき: 育成ウマ娘との2人の相性と、--parent があれば、その親の隣（もう1人の親）に置いたときの親の枠の相性値
      ＝ 相性(育成, 持ち主) + 相性(持ち主, その親) + G1(持ち主とその親の共通) ＋ 祖2人との3人の相性と G1（その個体の親しだいなので幅で出す。
      3人の相性はそれぞれ 0〜相性(育成, 持ち主)）。親の緑因子（継承固有）は育成開始時に確定で取れる（ヒント Lv ＝ 緑の★。
      factor_plan.py の CONFIRMED_SLOTS）。親の枠の相性値は、その親の因子の継承確率に効き、Lv には効かないと仮定する
      （継承固有の Lv の上乗せには使わない）。だから継承固有そのものの取りやすさは、親に置けば相性値によらない。
    - 祖に置いたとき: 祖の枠の相性値 ＝ 3人の相性（育成ウマ娘・その上の親・この祖）＋ G1（その親とこの祖の共通の G1 1つにつき +3）。
      継承1回の発動率は factor_plan.entity_probability（基礎継承率 緑 ★1/2/3 = 5/10/15% × (100 + 相性アビリティなら 10 + 枠の相性値) / 100）、
      育成中の継承は2回で、1回以上来る確率 ＝ 1 − (1 − p)^2（2パターンからの選択は入れない控えめな値）。
      親が決まっていなければ「親しだい」とし、3人の相性はこの2人の値を超えないことだけを書く。
    - 置ける所: 育成ウマ娘と同じ衣装の継承固有は取れない。同じキャラの別の衣装は祖にだけ置ける。継承進化固有は親に置いたときだけ
      （docs/premises/parents-and-inherit.md の 6-0・6-3）。

決まり:
    - 相性アビリティは、無いと言われない限りあり（+10。factor_plan.py と同じ。--no-ability で外す）。
    - 本人がゲームの継承画面や相性値計算シート（本人のコピー。G1 も自動で入る）で読んだ値があれば、そちらを正とする（factor-plan の scenarios）。
    - 表に無いキャラ・表を取ってきていないときは「相性は未入力」と出し、止まらずに進む。
    - Python 3.9 以上、標準ライブラリだけ。持ち主の衣装は umasim のデータ（uma_data.py）で引く。
"""

import argparse  # noqa: F401  （uma_data.JaParser が使う）
import csv
import hashlib
import io
import json
import os
import re
import sys
import unicodedata
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import uma_data  # noqa: E402  同じフォルダの uma_data.py（取得・データの読み込み・日本語の引数解析）
import factor_plan  # noqa: E402  同じフォルダの factor_plan.py（発動率の式・継承の回数）

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

# 取得元（コミットが分かるときは main の代わりにそのコミットの SHA を URL に入れる）
REPO = "mee1080/umaishow"
SOURCE_PATH = "core/src/commonMain/kotlin/io/github/mee1080/umaishow/data/Source.kt"
RAW_URL = "https://raw.githubusercontent.com/" + REPO + "/{ref}/" + SOURCE_PATH
COMMIT_API_URL = "https://api.github.com/repos/" + REPO + "/commits/main"
COMMIT_FEED_URL = "https://github.com/" + REPO + "/commits/main.atom"
LICENSE_TEXT = "AGPL-3.0（Copyright (c) 2021 mee1080）"

# 手元の置き場（data/ の下なので .gitignore で外れている）
DATA_DIR = os.path.join("data", "umaishow")
SOURCE_FILE = "Source.kt"
FETCHED_FILE = "_fetched.json"

# 育成目標のレース（mee1080/umasim の data/goal_race.txt。uma_data.py の取ってきたデータと同じ data/umasim/ に置く）
GOAL_NAME = "goal_race.txt"
GOAL_FILE = os.path.join("data", "umasim", GOAL_NAME)
# goal_race.txt の格の値のうち G1 とみなす値（umasim の race.txt で G1 のレースがこの値。2026-12-19 に確かめた）
GOAL_G1_GRADE = 100

# レース名の略称 → 正式名（正式名は umasim の goal_race.txt・race.txt の名前に合わせた）。
# 略称は、因子画面に出るレース因子の名前（「日本ダービー」「マイルCS」など）と、東京優駿（日本ダービー）の前半だけの書き方。
# 引くときは NFKC にそろえて空白を消してから比べる（全角・半角の括弧のゆれはこれで吸収する）。
RACE_ALIASES = {
    "日本ダービー": "東京優駿（日本ダービー）",
    "東京優駿": "東京優駿（日本ダービー）",
    "NHKマイルC": "NHKマイルカップ",
    "スプリンターズS": "スプリンターズステークス",
    "マイルCS": "マイルチャンピオンシップ",
    "ジャパンC": "ジャパンカップ",
    "ホープフルS": "ホープフルステークス",
    "JDダービー": "ジャパンダートダービー",
    "マイルCS南部杯": "マイルチャンピオンシップ南部杯",
    "フェブラリーS": "フェブラリーステークス",
    "チャンピオンズC": "チャンピオンズカップ",
    "阪神JF": "阪神ジュベナイルフィリーズ",
    "朝日杯FS": "朝日杯フューチュリティステークス",
    "JBCLクラシック": "JBCレディスクラシック",
}

# 表に点数が無いタグの点数（umaishow の Store.kt の「relationMap[it] ?: 1」）
DEFAULT_TAG_SCORE = 1

# 継承固有の緑因子の★
STARS = (1, 2, 3)

# 記録の名前の後ろに付く印（skill-strength の「<名前>（継承）」「<名前>（継承進化）」）
SUFFIX_INHERIT = "（継承）"
SUFFIX_EVO = "（継承進化）"

# CSV で名前を探す列（前にあるものを優先）
NAME_COLUMNS = ("スキル", "スキル名", "名前")

# CSV に足す列
ADDED_COLUMNS = ["持ち主", "置ける所", "相性（親に置いたとき・育成ウマ娘と2人）", "親の枠の相性値（親に置いたとき）",
                 "祖の枠の相性値（祖に置いたとき・3人＋G1）", "祖に置いたときの継承率（2回で1回以上）"]

# 6枠（factor_plan.py の SLOTS と同じ並び）
SLOTS = list(factor_plan.SLOTS)
PARENTS = ("親1", "親2")
# 祖 → その上の親
GRAND_PARENT = {"祖1": "親1", "祖2": "親1", "祖3": "親2", "祖4": "親2"}

# 相性の組み合わせ（名前 → 枠の並び）。2人は (枠, 枠)、3人は ("育成", 親, 祖)
TRAINEE = "育成"
COMBOS = {
    "育成・親1": (TRAINEE, "親1"),
    "育成・親2": (TRAINEE, "親2"),
    "親1・親2": ("親1", "親2"),
    "育成・親1・祖1": (TRAINEE, "親1", "祖1"),
    "育成・親1・祖2": (TRAINEE, "親1", "祖2"),
    "育成・親2・祖3": (TRAINEE, "親2", "祖3"),
    "育成・親2・祖4": (TRAINEE, "親2", "祖4"),
}
# 枠 → その枠の相性値に足す組み合わせ（ツール集シートの相性の計算の数式を追い、シートの実際の値と一致した足し方）
COMBO_TERMS = {
    "親1": ["育成・親1", "親1・親2", "育成・親1・祖1", "育成・親1・祖2"],
    "祖1": ["育成・親1・祖1"],
    "祖2": ["育成・親1・祖2"],
    "親2": ["育成・親2", "親1・親2", "育成・親2・祖3", "育成・親2・祖4"],
    "祖3": ["育成・親2・祖3"],
    "祖4": ["育成・親2・祖4"],
}
# G1 の勝ち鞍の加算を数える組（共通の G1 1つにつき +3。ツール集シートの数式で確かめた）
G1_EDGES = {
    "親1": [("親1", "祖1"), ("親1", "祖2"), ("親1", "親2")],
    "祖1": [("親1", "祖1")],
    "祖2": [("親1", "祖2")],
    "親2": [("親2", "祖3"), ("親2", "祖4"), ("親1", "親2")],
    "祖3": [("親2", "祖3")],
    "祖4": [("親2", "祖4")],
}
G1_PER_PAIR = 3

NOT_ENTERED = "相性は未入力"


class AffinityError(Exception):
    """入力の形が違うなど、利用者に知らせて止めるべきこと。"""


# ---------------------------------------------------------------------------
# 取得（fetch）と読み込み
# ---------------------------------------------------------------------------

def parse_source(text):
    """umaishow の Source.kt から、キャラ → タグの集合 と タグ → 点数 を読む。形が違えば DataError。"""
    blocks = {}
    for name in ("chara", "relation"):
        found = re.search(r'const\s+val\s+%s\s*:\s*String\s*=\s*"""(.*?)"""' % name, text, re.S)
        if not found:
            raise uma_data.DataError("Source.kt に %s の表が見つかりません。umaishow の形式が変わった可能性があります。" % name)
        blocks[name] = found.group(1)
    tags = {}
    for line in blocks["chara"].splitlines():
        parts = line.strip().split(":")
        if len(parts) != 2:
            continue
        try:
            tags[normalize_name(parts[0])] = frozenset(int(v) for v in parts[1].split(",") if v.strip())
        except ValueError:
            raise uma_data.DataError("Source.kt のキャラの行「%s」が読めません。umaishow の形式が変わった可能性があります。" % parts[0])
    scores = {}
    for line in blocks["relation"].splitlines():
        parts = line.strip().split(":")
        if len(parts) != 2:
            continue
        try:
            scores[int(parts[0])] = int(parts[1])
        except ValueError:
            raise uma_data.DataError("Source.kt の点数の行「%s」が読めません。umaishow の形式が変わった可能性があります。" % line.strip())
    if len(tags) < 10 or not scores:
        raise uma_data.DataError("Source.kt のキャラ（%d 人）か点数（%d 件）が少なすぎます。umaishow の形式が変わった可能性があります。"
                                 % (len(tags), len(scores)))
    return {"tags": tags, "scores": scores}


def latest_commit_sha(fetcher=uma_data.http_get):
    """umaishow の main の最新コミットの SHA。取れなければ None（取得そのものは続けられる）。"""
    try:
        body = fetcher(COMMIT_API_URL, accept="application/vnd.github.sha").decode("ascii", "replace").strip()
        if uma_data._looks_like_sha(body):
            return body
    except uma_data.DataError:
        pass
    try:
        feed = fetcher(COMMIT_FEED_URL).decode("utf-8", "replace")
        found = re.search(r"Grit::Commit/([0-9a-f]{40})", feed)
        if found:
            return found.group(1)
    except uma_data.DataError:
        pass
    print("注意: コミットの SHA を取れませんでした（取得は続けます。記録は「不明」になります）。", file=sys.stderr)
    return None


def _umasim_sha(fetcher):
    """mee1080/umasim の main の最新コミットの SHA。取れなければ None。"""
    try:
        body = fetcher(uma_data.COMMIT_API_URL, accept="application/vnd.github.sha").decode("ascii", "replace").strip()
        if uma_data._looks_like_sha(body):
            return body
    except uma_data.DataError:
        pass
    return None


def cmd_fetch(root, fetcher=uma_data.http_get, sha_getter=None, goal_sha_getter=None):
    """Source.kt（umaishow）と goal_race.txt（umasim）を取り、両方読めることを確かめてから保存する。読めなければ何も書かない。"""
    sha = sha_getter() if sha_getter else latest_commit_sha(fetcher)
    url = RAW_URL.format(ref=sha or "main")
    print("取得中: %s" % SOURCE_PATH)
    body = fetcher(url)
    table = parse_source(body.decode("utf-8-sig", "replace"))
    goal_sha = goal_sha_getter() if goal_sha_getter else _umasim_sha(fetcher)
    print("取得中: mee1080/umasim の data/%s" % GOAL_NAME)
    goal_body = fetcher(uma_data.RAW_URL.format(ref=goal_sha or "main", name=GOAL_NAME))
    goals = parse_goal_races(goal_body.decode("utf-8-sig", "replace"))
    folder = os.path.join(root, DATA_DIR)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, SOURCE_FILE), "wb") as f:
        f.write(body)
    goal_path = os.path.join(root, GOAL_FILE)
    os.makedirs(os.path.dirname(goal_path), exist_ok=True)
    with open(goal_path, "wb") as f:
        f.write(goal_body)
    info = {
        "fetched_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "commit": sha,
        "source": "https://github.com/%s （%s）" % (REPO, SOURCE_PATH),
        "license": LICENSE_TEXT,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "charas": len(table["tags"]),
        "goal_race": {"commit": goal_sha, "source": "https://github.com/%s （data/%s）" % (uma_data.REPO, GOAL_NAME),
                      "license": "AGPL-3.0（mee1080/umasim）", "bytes": len(goal_body),
                      "sha256": hashlib.sha256(goal_body).hexdigest(), "charas": len(goals)},
    }
    with io.open(os.path.join(folder, FETCHED_FILE), "w", encoding="utf-8", newline="") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("保存しました: %s（キャラ %d 人）" % (os.path.join(DATA_DIR, SOURCE_FILE), len(table["tags"])))
    print("保存しました: %s（キャラ %d 人の育成目標）" % (GOAL_FILE, len(goals)))
    print("取得日時: %s  コミット: umaishow %s / umasim %s" % (info["fetched_at"], sha or "不明", goal_sha or "不明"))
    return info


def load_table(root):
    """手元の相性の表を読む。無ければ None（呼ぶ側が「相性は未入力」と出す）。読めなければ DataError。"""
    path = os.path.join(root, DATA_DIR, SOURCE_FILE)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        table = parse_source(f.read().decode("utf-8-sig", "replace"))
    info_path = os.path.join(root, DATA_DIR, FETCHED_FILE)
    info = {}
    if os.path.exists(info_path):
        try:
            with io.open(info_path, encoding="utf-8") as f:
                info = json.load(f)
        except ValueError:
            info = {}
    table["info"] = info
    return table


def table_note(table):
    """報告に書く出どころの1行。"""
    if table is None:
        return ("%s（相性の表がありません。python scripts/affinity.py fetch で mee1080/umaishow から取ってくると出ます）" % NOT_ENTERED)
    info = table.get("info") or {}
    return "相性の表: mee1080/umaishow（AGPL-3.0）のコミット %s、取得 %s" % (
        (info.get("commit") or "不明")[:7], info.get("fetched_at") or "不明")


# ---------------------------------------------------------------------------
# 相性の式
# ---------------------------------------------------------------------------

def normalize_name(name):
    """キャラ名をそろえる（NFKC・前後の空白・衣装の [..] を外す）。"""
    text = unicodedata.normalize("NFKC", name or "").strip()
    return re.sub(r"^\[[^\]]*\]\s*", "", text)


def has_chara(table, name):
    return table is not None and normalize_name(name) in table["tags"]


def _score(table, common):
    return sum(table["scores"].get(t, DEFAULT_TAG_SCORE) for t in common)


def pair(table, a, b):
    """2人の相性。同じキャラなら 0。表に無いキャラは AffinityError。"""
    a, b = normalize_name(a), normalize_name(b)
    _require(table, a, b)
    if a == b:
        return 0
    return _score(table, table["tags"][a] & table["tags"][b])


def triple(table, child, parent, grand):
    """3人の相性（育成ウマ娘・親・祖）。祖が育成ウマ娘か親と同じキャラなら 0。"""
    child, parent, grand = normalize_name(child), normalize_name(parent), normalize_name(grand)
    _require(table, child, parent, grand)
    if grand in (child, parent):
        return 0
    return _score(table, table["tags"][child] & table["tags"][parent] & table["tags"][grand])


def _require(table, *names):
    if table is None:
        raise AffinityError("相性の表がありません。python scripts/affinity.py fetch を実行してください")
    missing = [n for n in names if n not in table["tags"]]
    if missing:
        raise AffinityError("相性の表に無いキャラ: %s（umaishow に未登録か、名前の書き方が違います）" % "・".join(missing))


def grand_rates(affinity, ability=True):
    """祖の緑因子（継承固有）が、育成中の2回の継承で1回以上来る確率（★1/2/3）。"""
    out = []
    for star in STARS:
        p, _capped = factor_plan.entity_probability("緑", star, affinity, ability)
        out.append(1.0 - (1.0 - p) ** factor_plan.INHERIT_TIMES)
    return out


# ---------------------------------------------------------------------------
# 6枠の相性値と G1 の勝ち鞍の加算
# ---------------------------------------------------------------------------

def race_key(name):
    """レース名を比べるための形（NFKC・空白を消す）。"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name or ""))


# 略称と正式名の、比べるための形 → 正式名
_RACE_LOOKUP = {}
for _short, _full in RACE_ALIASES.items():
    _RACE_LOOKUP[race_key(_short)] = _full
    _RACE_LOOKUP[race_key(_full)] = _full


def normalize_race(name):
    """レース名を正式名にそろえる。略称（RACE_ALIASES）は言い換え、表に無い名前は空白を消しただけで残す
    （全角・半角の括弧のゆれは、正式名が表にあるときだけそろう。そろわない名前も、同じ書き方どうしなら同じレースとして数える）。"""
    key = race_key(name)
    if not key:
        return ""
    return _RACE_LOOKUP.get(key, key)


def race_set(names):
    """レース名の一覧を、正式名にそろえた集合にする（同じ名前のレースは1回だけ）。文字列なら半角カンマで切る。"""
    if names is None:
        return frozenset()
    if isinstance(names, str):
        names = names.split(",")
    return frozenset(r for r in (normalize_race(n) for n in names) if r)


# ---------------------------------------------------------------------------
# 育成目標の G1（「負けたレースはない」前提の勝ち鞍）
# ---------------------------------------------------------------------------

def parse_goal_races(text):
    """umasim の goal_race.txt を キャラの番号 → [(ターン, レース名, 格)] にする。形が違えば DataError。"""
    goals = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            raise uma_data.DataError("%s の %d 行目の列の数が違います。umasim の形式が変わった可能性があります。" % (GOAL_NAME, number))
        try:
            chara_id = int(parts[0])
        except ValueError:
            raise uma_data.DataError("%s の %d 行目のキャラの番号が読めません。" % (GOAL_NAME, number))
        races = []
        for item in parts[1].split(","):
            cells = item.strip().split(":")
            if len(cells) < 7:
                continue  # 「74」のようにターンだけの目標（名前が無い）は数えない
            try:
                races.append((int(cells[0]), cells[1], int(cells[4])))
            except ValueError:
                raise uma_data.DataError("%s の %d 行目の目標「%s」が読めません。" % (GOAL_NAME, number, item.strip()))
        goals[chara_id] = races
    if len(goals) < 10 or not any(g == GOAL_G1_GRADE for races in goals.values() for _t, _n, g in races):
        raise uma_data.DataError("%s のキャラ（%d 人）か G1 の目標が少なすぎます。umasim の形式が変わった可能性があります。"
                                 % (GOAL_NAME, len(goals)))
    return goals


def build_goal_map(goals, charas, note=""):
    """キャラの番号の目標と、衣装の一覧（chara_id・chara_name）から、キャラ名 → 育成目標の G1 の集合 を作る。"""
    names = {}
    for outfit in charas or []:
        if outfit.get("chara_id") is not None and outfit.get("chara_name"):
            names[int(outfit["chara_id"])] = normalize_name(outfit["chara_name"])
    by_chara = {}
    for chara_id, races in goals.items():
        name = names.get(chara_id)
        if name:
            by_chara[name] = race_set([n for _t, n, grade in races if grade == GOAL_G1_GRADE])
    return {"by_chara": by_chara, "note": note}


def load_goal_map(root, charas=None):
    """手元の goal_race.txt から キャラ名 → 育成目標の G1 を作る。ファイルが無ければ None（呼ぶ側が「データが無い」と出す）。

    キャラの名前は、charas（衣装の一覧）、無ければ uma_data.py の変換済みデータ、無ければ data/umasim/chara.txt から引く。"""
    path = os.path.join(root, GOAL_FILE)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        goals = parse_goal_races(f.read().decode("utf-8-sig", "replace"))
    if not charas:
        try:
            charas = uma_data.load_converted(root).get("charas") or []
        except uma_data.DataError:
            raw = os.path.join(root, "data", "umasim", "chara.txt")
            if not os.path.exists(raw):
                return {"by_chara": {}, "note": "育成目標のキャラの名前が引けません（python scripts/uma_data.py fetch のあと convert）"}
            with open(raw, "rb") as f:
                charas = uma_data.parse_charas(f.read().decode("utf-8-sig", "replace"))
    info = {}
    info_path = os.path.join(root, DATA_DIR, FETCHED_FILE)
    if os.path.exists(info_path):
        try:
            with io.open(info_path, encoding="utf-8") as f:
                info = (json.load(f) or {}).get("goal_race") or {}
        except ValueError:
            info = {}
    note = "育成目標のレース: mee1080/umasim（AGPL-3.0）の %s（コミット %s）" % (GOAL_NAME, (info.get("commit") or "不明")[:7])
    return build_goal_map(goals, charas, note)


def goal_note(goal_map):
    """報告に書く、育成目標の G1 の出どころの1行。"""
    if goal_map is None:
        return ("育成目標の G1 のデータがありません（python scripts/affinity.py fetch で umasim の %s を取ってくると入ります。"
                "今は追加で書いた勝ち鞍だけで数えています）" % GOAL_NAME)
    return goal_map.get("note") or "育成目標のレース: 手で渡した表"


def assumed_wins(goal_map, chara, extra=None):
    """「負けたレースはない」前提の勝ち鞍 ＝ そのキャラの育成目標の G1 全部 ∪ 追加で勝った G1。

    返り値: (レース名の集合, 育成目標のデータにそのキャラがあったか)。キャラが空なら (追加の分, True)。"""
    extra_set = race_set(extra) if not isinstance(extra, frozenset) else extra
    name = normalize_name(chara or "")
    if not name:
        return extra_set, True
    goals = (goal_map or {}).get("by_chara") or {}
    if name not in goals:
        return extra_set, False
    return goals[name] | extra_set, True


def family_wins(goal_map, family, extra_by_slot=None):
    """6枠のキャラから、枠 → 勝ったG1（育成目標の G1 ∪ 追加）と、育成目標のデータに無い枠の一覧を作る。"""
    wins, missing = {}, []
    for slot in SLOTS:
        got, known = assumed_wins(goal_map, family.get(slot), (extra_by_slot or {}).get(slot))
        wins[slot] = got
        if not known and goal_map is not None:
            missing.append("%s（%s）" % (slot, normalize_name(family.get(slot))))
    return wins, missing


def check_parents(family):
    """2人の親に同じキャラは置けない。同じならわけを添えて AffinityError。"""
    a, b = normalize_name(family.get("親1") or ""), normalize_name(family.get("親2") or "")
    if a and a == b:
        raise AffinityError("親1 と親2 に同じキャラ（%s）は置けません。2人の親に同じキャラを置くことはできないので、"
                            "どちらかを別のキャラにしてください（祖になら同じキャラを置けます）" % a)


def g1_bonus(wins, per_pair=G1_PER_PAIR):
    """枠ごとの G1 の加算。wins は 枠 → レース名の集合（無い枠は空）。

    返り値: 枠 → {"bonus": per_pair × 共通の数の合計, "common": [(枠, 枠, [共通のレース])]}
    """
    out = {}
    for slot in SLOTS:
        total, common = 0, []
        for i, j in G1_EDGES[slot]:
            both = sorted(race_set(wins.get(i)) & race_set(wins.get(j)))
            total += len(both)
            if both:
                common.append((i, j, both))
        out[slot] = {"bonus": per_pair * total, "common": common}
    return out


def combo_values(table, trainee, family):
    """7つの組み合わせの相性。family は 枠 → キャラ（分からなければ None か空）。

    返り値: (組み合わせ → 値（分からなければ None）, 組み合わせ → 分からない理由)
    """
    names = {TRAINEE: normalize_name(trainee) if trainee else ""}
    for slot in SLOTS:
        names[slot] = normalize_name(family.get(slot) or "")
    values, reasons = {}, {}
    for key, members in COMBOS.items():
        missing = [m for m in members if not names[m]]
        unknown = [names[m] for m in members if names[m] and not has_chara(table, names[m])]
        if missing:
            values[key], reasons[key] = None, "キャラが分からない（%s）" % "・".join(
                "育成ウマ娘" if m == TRAINEE else m for m in missing)
        elif unknown:
            values[key], reasons[key] = None, "表に無いキャラ（%s）" % "・".join(sorted(set(unknown)))
        elif len(members) == 2:
            values[key] = pair(table, names[members[0]], names[members[1]])
        else:
            values[key] = triple(table, names[members[0]], names[members[1]], names[members[2]])
    return values, reasons


def slot_affinities(table, trainee, family, wins=None, per_pair=G1_PER_PAIR):
    """6枠それぞれの相性値（ツール集シートの足し方）。組み合わせの和と G1 を分けて返す。

    wins は 枠 → 勝ったG1（family_wins で作った、育成目標の G1 ∪ 追加）。
    返り値: 枠 → {"chara", "combo", "g1", "total", "terms": [(組み合わせ, 値か None)], "unknown": [理由], "common": [...]}
    表が無い・親1 と親2 が同じキャラなら AffinityError。キャラが分からない組み合わせは 0 として足し、unknown に理由を残す。
    """
    if table is None:
        raise AffinityError("相性の表がありません。python scripts/affinity.py fetch を実行してください")
    check_parents(family)
    values, reasons = combo_values(table, trainee, family)
    g1 = g1_bonus(wins or {}, per_pair)
    out = {}
    for slot in SLOTS:
        terms = [(k, values[k]) for k in COMBO_TERMS[slot]]
        combo = sum(v for _k, v in terms if v is not None)
        out[slot] = {"chara": normalize_name(family.get(slot) or ""), "combo": combo, "g1": g1[slot]["bonus"],
                     "total": combo + g1[slot]["bonus"], "terms": terms,
                     "unknown": ["%s: %s" % (k, reasons[k]) for k, v in terms if v is None],
                     "common": g1[slot]["common"]}
    return out


def render_slots(trainee, slots, wins, note, goal_text="", extra=None, missing=None):
    """6枠の相性値を Markdown にする。extra は追加で書いた勝ち鞍（枠 → 集合）、missing は育成目標のデータに無い枠。"""
    have_extra = [s for s in SLOTS if (extra or {}).get(s)]
    out = ["## 6枠の相性値（育成ウマ娘: %s）" % normalize_name(trainee), "",
           "- " + note,
           "- 式はツール集シートの足し方（親の枠＝育成ウマ娘との2人＋親どうし＋3人の相性2つ＋G1、祖の枠＝3人の相性＋G1。"
           "docs/premises/affinity.md の 6-8）。ゲームの画面や相性値計算シート（本人のコピー）の値があれば、そちらを正とする。",
           "- G1 の勝ち鞍: 「負けたレースはない」前提で、各キャラの育成目標の G1 を全部勝ったものとして数える（共通の G1 1つにつき +3）。"
           + ("追加の勝ち鞍: %s" % "・".join(have_extra) if have_extra else "追加の勝ち鞍は無し")]
    if goal_text:
        out.append("- " + goal_text)
    if missing:
        out.append("- 育成目標のデータに無いキャラ（その枠は追加の勝ち鞍だけで数えた）: %s" % "・".join(missing))
    out.append("")
    rows = []
    for slot in SLOTS:
        s = slots[slot]
        terms = " ＋ ".join("%s %s" % (k, "?" if v is None else v) for k, v in s["terms"])
        common = "、".join("%s×%s: %s" % (i, j, "・".join(rs)) for i, j, rs in s["common"]) or "—"
        rows.append([slot, s["chara"] or "（未入力）", terms, "%d（%s）" % (s["g1"], common), s["total"],
                     "・".join(s["unknown"]) or ""])
    out.append(factor_plan.md_table(["枠", "キャラ", "相性の組み合わせ", "G1 の加算（共通のレース）", "相性値", "0 にした組み合わせ"], rows))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 継承固有の持ち主
# ---------------------------------------------------------------------------

def split_skill_name(name):
    """記録の名前から (スキル名, 継承進化か) を出す。「<名前>（継承）」「<名前>（継承進化）」の印を外す。"""
    text = unicodedata.normalize("NFKC", name or "").strip()
    for suffix, evo in ((SUFFIX_EVO, True), (SUFFIX_INHERIT, False)):
        mark = unicodedata.normalize("NFKC", suffix)
        if text.endswith(mark):
            return text[:-len(mark)].strip(), evo
    return text, False


def owner_index(data):
    """umasim のデータから、継承固有の名前 → 持ち主の衣装の一覧、継承進化固有の名前 → 持ち主の衣装 と、衣装 → キャラ を作る。"""
    skills = data.get("skills") or []
    outfits = {o["name"]: o["chara_name"] for o in data.get("charas") or []}
    unique_holders = {}
    for s in skills:
        if s.get("rarity") == "unique" and s.get("holder"):
            unique_holders.setdefault(unicodedata.normalize("NFKC", s["name"]), []).append(s["holder"])
    inherit_names = set(unicodedata.normalize("NFKC", s["name"]) for s in skills if s.get("rarity") == "inherit")
    evo_holders = {}
    for s in skills:
        if s.get("inherit_evo") and s.get("inherit_evo_holder"):
            evo_holders[unicodedata.normalize("NFKC", s["name"])] = s["inherit_evo_holder"]
    return {"unique": unique_holders, "inherit": inherit_names, "evo": evo_holders, "outfits": outfits}


def find_owner(index, skill, evo):
    """スキル名から持ち主の衣装の一覧 [(衣装, キャラ)]。見つからなければ空。"""
    key = unicodedata.normalize("NFKC", skill)
    if evo:
        holders = [index["evo"][key]] if key in index["evo"] else []
    elif key in index["inherit"]:
        holders = index["unique"].get(key, [])
    else:
        holders = []
    return [(h, index["outfits"].get(h) or normalize_name(h)) for h in holders]


def resolve_trainee(index, text):
    """--trainee を (衣装 or None, キャラ) にする。衣装の名前（[..]付き）なら衣装まで決まる。"""
    raw = unicodedata.normalize("NFKC", text or "").strip()
    if not raw:
        raise AffinityError("--trainee（育成ウマ娘）を書いてください")
    if raw in index["outfits"]:
        return raw, index["outfits"][raw]
    return None, normalize_name(raw)


# ---------------------------------------------------------------------------
# 1行ぶんの計算
# ---------------------------------------------------------------------------

def _pct(p):
    return "%.1f%%" % (p * 100)


def _rates_text(rates, stars=None):
    if stars:
        return "★%d %s" % (stars, _pct(rates[STARS.index(stars)]))
    return "・".join("★%d %s" % (s, _pct(r)) for s, r in zip(STARS, rates))


def _wins_of(wins, chara):
    """そのキャラの勝ち鞍（「負けたレースはない」前提）。wins は {"goals": 育成目標の表か None, "extra": キャラ → 追加の集合}。"""
    wins = wins or {}
    got, _known = assumed_wins(wins.get("goals"), chara, (wins.get("extra") or {}).get(normalize_name(chara)))
    return got


def candidate_row(name, index, table, trainee_outfit, trainee_chara, parents, ability=True, stars=None, wins=None):
    """継承固有の候補1つぶんの表示の値（辞書）。wins は {"goals": 育成目標の表, "extra": キャラ → 追加の勝ち鞍}（無くてもよい）。"""
    skill, evo = split_skill_name(name)
    owners = find_owner(index, skill, evo)
    row = {"name": name, "skill": skill, "evo": evo, "owner": "", "where": "", "parent": "", "parent_slot": "", "grand": "",
           "grand_rate": "", "pair": None, "parent_slots": [], "triples": []}
    if not owners:
        row["where"] = "持ち主が見つからない（umasim のデータに無い名前）"
        return row
    outfit, chara = owners[0]
    row["owner"] = "、".join(o for o, _c in owners)
    same_outfit = trainee_outfit is not None and outfit == trainee_outfit
    same_chara = chara == trainee_chara
    can_parent, can_grand = not same_chara, not evo
    if same_outfit:
        row["where"] = "取れない（育成ウマ娘と同じ衣装）"
        return row
    if same_chara:
        if evo:
            row["where"] = "取れない（育成ウマ娘と同じキャラは親に置けない。継承進化固有は親だけ）"
            return row
        row["where"] = "祖のみ（育成ウマ娘と同じキャラの別の衣装）" if trainee_outfit else "同じキャラ（同じ衣装なら取れない・別の衣装なら祖のみ）"
    elif evo:
        row["where"] = "親のみ（継承進化固有）"
    else:
        row["where"] = "親（確定）・祖（抽選）"
    known = has_chara(table, trainee_chara) and has_chara(table, chara)
    if table is None:
        missing_text = NOT_ENTERED
    elif not known:
        missing_text = "%s（表に無いキャラ: %s）" % (NOT_ENTERED, "・".join(
            n for n in (trainee_chara, chara) if not has_chara(table, n)))
    else:
        missing_text = ""
    owner_wins = _wins_of(wins, chara)
    if can_parent:
        if missing_text:
            row["parent"] = row["parent_slot"] = missing_text
        else:
            row["pair"] = pair(table, trainee_chara, chara)
            row["parent"] = "%d（親の緑は開始時に確定）" % row["pair"]
            row["parent_slot"] = _parent_slot_text(row, table, trainee_chara, chara, parents, owner_wins, wins)
    else:
        row["parent"] = row["parent_slot"] = "—（親に置けない）"
    if not can_grand:
        row["grand"] = "—（祖に置くと継承固有の方になる）"
        row["grand_rate"] = "—"
        return row
    if missing_text:
        row["grand"] = missing_text
        row["grand_rate"] = "—"
        return row
    if not parents:
        upper = row["pair"] if row["pair"] is not None else pair(table, trainee_chara, chara)
        row["grand"] = "親しだい（3人の相性は %d 以下。G1 はその親との共通1つにつき +3）" % upper
        row["grand_rate"] = "親しだい（相性値0なら %s）" % _rates_text(grand_rates(0, ability), stars)
        return row
    grand_parts, rate_parts = [], []
    for p in parents:
        if not has_chara(table, p):
            grand_parts.append("親 %s の下: %s（表に無いキャラ）" % (p, NOT_ENTERED))
            rate_parts.append("親 %s の下: —" % p)
            continue
        if normalize_name(p) == chara:
            grand_parts.append("親 %s の下: —（親と同じキャラ）" % p)
            rate_parts.append("親 %s の下: —" % p)
            continue
        three = triple(table, trainee_chara, p, chara)
        common = sorted(_wins_of(wins, p) & owner_wins)
        g1 = G1_PER_PAIR * len(common)
        value = three + g1
        row["triples"].append({"parent": normalize_name(p), "value": value, "triple": three, "g1": g1, "common": common,
                               "rates": grand_rates(value, ability)})
        detail = "（3人 %d ＋ G1 %d: %s）" % (three, g1, "・".join(common)) if g1 else ""
        grand_parts.append("親 %s の下: %d%s" % (normalize_name(p), value, detail))
        rate_parts.append("親 %s の下: %s" % (normalize_name(p), _rates_text(grand_rates(value, ability), stars)))
    row["grand"] = " ／ ".join(grand_parts)
    row["grand_rate"] = " ／ ".join(rate_parts)
    return row


def _parent_slot_text(row, table, trainee_chara, chara, parents, owner_wins, wins):
    """持ち主を、決まっている親の隣（もう1人の親）に置いたときの親の枠の相性値の幅。親が未定なら「親しだい」。"""
    two = row["pair"]
    if not parents:
        return "もう1人の親と祖しだい（育成ウマ娘との2人の相性 %d ＋ 親どうし ＋ 3人の相性2つ ＋ G1）" % two
    parts = []
    for p in parents:
        name = normalize_name(p)
        if not has_chara(table, p):
            parts.append("親 %s の隣: %s（表に無いキャラ）" % (p, NOT_ENTERED))
            continue
        if name == chara:
            parts.append("親 %s の隣: 置けない（2人の親に同じキャラは置けない）" % name)
            continue
        between = pair(table, chara, name)
        common = sorted(_wins_of(wins, name) & owner_wins)
        g1 = G1_PER_PAIR * len(common)
        low = two + between + g1
        # 祖2人（その個体の親）との3人の相性は、それぞれ 0〜育成ウマ娘との2人の相性（3人の相性は2人の相性を超えない）
        high = low + 2 * two
        row["parent_slots"].append({"other": name, "low": low, "high": high, "between": between, "g1": g1, "common": common})
        detail = "2人 %d ＋ 親どうし %d%s ＋ 3人の相性2つ 0〜%d" % (
            two, between, " ＋ G1 %d: %s" % (g1, "・".join(common)) if g1 else "", 2 * two)
        parts.append("親 %s の隣: %d〜%d（%s。その個体の親との G1 は別）" % (name, low, high, detail))
    return " ／ ".join(parts)


def parse_assignments(items, what):
    """「キー=値」の一覧を辞書にする（--slot・--wins）。同じキーが2回あれば後のもの。"""
    out = {}
    for item in items or []:
        if "=" not in item:
            raise AffinityError("%s は「キー=値」の形で書いてください（例 %s）: %s" % (
                what, "親1=有馬記念,宝塚記念" if what in ("--wins", "--extra-wins") else "親1=スペシャルウィーク", item))
        key, value = item.split("=", 1)
        out[unicodedata.normalize("NFKC", key).strip()] = value.strip()
    return out


def compute(names, data, table, trainee, parents=(), ability=True, stars=None, wins=None, goal_map=None):
    """候補の名前の一覧から、全部の行を作る。

    勝ち鞍は「負けたレースはない」前提で、goal_map（load_goal_map の形。無ければ None）の育成目標の G1 を全部勝ったものとし、
    wins（キャラ → 追加で勝った G1。一覧か半角カンマ区切りの文字列）を足す。"""
    extra = {normalize_name(k): race_set(v) for k, v in (wins or {}).items()}
    book = {"goals": goal_map, "extra": extra}
    index = owner_index(data)
    trainee_outfit, trainee_chara = resolve_trainee(index, trainee)
    parents = [normalize_name(p) for p in parents or [] if p and p.strip()]
    if len(parents) > 2:
        raise AffinityError("--parent は2人までです（親は育成ウマ娘の直下の2人）")
    if len(parents) == 2:
        check_parents({"親1": parents[0], "親2": parents[1]})
    if stars is not None and stars not in STARS:
        raise AffinityError("--stars は 1・2・3 のどれかです")
    rows = [candidate_row(n, index, table, trainee_outfit, trainee_chara, parents, ability, stars, book) for n in names]
    # 育成目標のデータに無いキャラ（決まっている親と、候補の持ち主）
    missing = []
    if goal_map is not None:
        for chara in parents + [index["outfits"].get(o.split("、")[0]) or "" for o in (r["owner"] for r in rows) if o]:
            name = normalize_name(chara)
            if name and not assumed_wins(goal_map, name)[1] and name not in missing:
                missing.append(name)
    return {"trainee": trainee_outfit or trainee_chara, "trainee_chara": trainee_chara, "parents": parents,
            "ability": ability, "stars": stars, "rows": rows, "note": table_note(table), "goal_note": goal_note(goal_map),
            "goal_missing": missing, "wins": sorted(k for k, v in extra.items() if v)}


# ---------------------------------------------------------------------------
# 入出力
# ---------------------------------------------------------------------------

def read_candidate_csv(path):
    """候補の CSV を読み、(見出し, 行のリスト, 名前の列) を返す。"""
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        raise AffinityError("%s が空です" % path)
    header = rows[0]
    col = next((header.index(c) for c in NAME_COLUMNS if c in header), None)
    if col is None:
        raise AffinityError("%s に名前の列（%s のどれか）がありません" % (path, "・".join(NAME_COLUMNS)))
    return header, rows[1:], col


def write_candidate_csv(path, header, body, col, result):
    """元の列の後ろに相性の列を足して書く。"""
    by_name = {r["name"]: r for r in result["rows"]}
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header + ADDED_COLUMNS)
        for line in body:
            r = by_name.get(line[col]) if col < len(line) else None
            extra = ([r["owner"], r["where"], r["parent"], r["parent_slot"], r["grand"], r["grand_rate"]] if r
                     else [""] * len(ADDED_COLUMNS))
            w.writerow(line + extra)


def render_markdown(result):
    """結果を Markdown にする。"""
    ab = "あり（+10）" if result["ability"] else "なし"
    parents = "・".join(result["parents"]) if result["parents"] else "未定"
    out = ["## 継承固有の相性（育成ウマ娘: %s ／ 親: %s ／ 相性アビリティ: %s）" % (result["trainee"], parents, ab), "",
           "- " + result["note"],
           "- 親に置いた継承固有は開始時に確定で取れる。親の枠の相性値は、その親の因子の継承確率に効き、継承固有の Lv には効かないと仮定している。"
           "祖に置いた分は2回の継承の抽選で来たときだけ。",
           "- 枠の相性値はツール集シートの足し方（docs/premises/affinity.md の 6-8）。親の枠は、その個体の親（祖2人）が分からないので幅で出す。",
           "- G1 の勝ち鞍: 「負けたレースはない」前提で、各キャラの育成目標の G1 を全部勝ったものとして数える（共通の G1 1つにつき +3）。%s"
           % ("追加の勝ち鞍: %s" % "・".join(result.get("wins") or []) if result.get("wins") else "追加の勝ち鞍は無し"),
           "- " + (result.get("goal_note") or goal_note(None)),
           "- 祖の継承率 = 1 − (1 − 緑の基礎継承率 × (100 + 相性アビリティ + 祖の枠の相性値) / 100)^2。"
           "2パターンからの選択は入れていない（実際はもう少し来やすい）。ゲームの画面や相性値計算シートの値があれば、そちらを正とする。"]
    if result.get("goal_missing"):
        out.append("- 育成目標のデータに無いキャラ（追加の勝ち鞍だけで数えた）: %s" % "・".join(result["goal_missing"]))
    out.append("")
    rows = [[r["name"], r["owner"] or "—", r["where"], r["parent"] or "—", r["parent_slot"] or "—", r["grand"] or "—",
             r["grand_rate"] or "—"] for r in result["rows"]]
    out.append(factor_plan.md_table(["継承固有", "持ち主", "置ける所", "相性（親に置いたとき・2人）", "親の枠の相性値（親に置いたとき）",
                                     "祖の枠の相性値（祖に置いたとき）", "祖に置いたときの継承率（2回で1回以上）"], rows))
    return "\n".join(out)


def cmd_show(root, names):
    table = load_table(root)
    if table is None:
        raise AffinityError("相性の表がありません。python scripts/affinity.py fetch を実行してください")
    if len(names) == 2:
        value = pair(table, names[0], names[1])
        print("%s と %s の相性: %d" % (normalize_name(names[0]), normalize_name(names[1]), value))
    elif len(names) == 3:
        value = triple(table, names[0], names[1], names[2])
        print("%s（育成ウマ娘）・%s（親）・%s（祖）の3人の相性: %d"
              % (normalize_name(names[0]), normalize_name(names[1]), normalize_name(names[2]), value))
    else:
        raise AffinityError("show にはキャラを2人か3人書いてください")
    print(table_note(table))
    return value


def read_family(path):
    """--family の JSON を (育成ウマ娘, 枠 → キャラ, 枠 → 追加で勝ったG1) にする。

    形: {"trainee": "...", "slots": {"親1": "キャラ" か {"chara": "キャラ", "extra_wins": ["レース", ...]}, ...}}
    "wins" は "extra_wins" の古い名前（同じ意味。育成目標の G1 は書かなくても入る）。
    """
    with io.open(path, encoding="utf-8-sig") as f:
        try:
            raw = json.load(f)
        except ValueError as e:
            raise AffinityError("%s が JSON として読めません（%s）" % (path, e))
    family, wins = {}, {}
    for slot, value in (raw.get("slots") or {}).items():
        slot = unicodedata.normalize("NFKC", slot).strip()
        if slot not in SLOTS:
            raise AffinityError("%s の枠「%s」は %s のどれでもありません" % (path, slot, "・".join(SLOTS)))
        if isinstance(value, dict):
            family[slot] = value.get("chara") or ""
            wins[slot] = race_set(value.get("extra_wins") if "extra_wins" in value else value.get("wins"))
        else:
            family[slot] = value or ""
    return raw.get("trainee") or "", family, wins


def cmd_slots(root, args):
    """6枠の相性値を出す。"""
    table = load_table(root)
    if table is None:
        raise AffinityError("相性の表がありません。python scripts/affinity.py fetch を実行してください")
    trainee, family, wins = ("", {}, {})
    if args.family:
        trainee, family, wins = read_family(factor_plan.resolve(root, args.family))
    for slot, chara in parse_assignments(args.slot, "--slot").items():
        if slot not in SLOTS:
            raise AffinityError("--slot の枠「%s」は %s のどれでもありません" % (slot, "・".join(SLOTS)))
        family[slot] = chara
    for slot, races in parse_assignments(args.wins, "--extra-wins").items():
        if slot not in SLOTS:
            raise AffinityError("--extra-wins の枠「%s」は %s のどれでもありません（育成ウマ娘の勝ち鞍は数えない）" % (slot, "・".join(SLOTS)))
        wins[slot] = race_set(races)
    trainee = args.trainee or trainee
    if not trainee:
        raise AffinityError("--trainee（育成ウマ娘）を書いてください")
    check_parents(family)
    goal_map = load_goal_map(root)
    all_wins, missing = family_wins(goal_map, family, wins)
    slots = slot_affinities(table, trainee, family, all_wins)
    print(render_slots(trainee, slots, all_wins, table_note(table), goal_note(goal_map), wins, missing))
    return slots


def cmd_inherit(root, args):
    data = uma_data.load_converted(root)
    table = load_table(root)
    header = body = col = None
    if args.csv:
        path = factor_plan.resolve(root, args.csv)
        header, body, col = read_candidate_csv(path)
        names = [line[col] for line in body if col < len(line) and line[col].strip()]
    else:
        # 区切りは半角カンマだけ（「玄雲散らす、黄金甲矢」のように名前に読点が入るため、「、」では切らない）
        names = [n.strip() for n in (args.skills or "").split(",") if n.strip()]
    if not names:
        raise AffinityError("継承固有の候補がありません（--skills 名前,名前 か --csv <候補の CSV>）")
    wins = {k: race_set(v) for k, v in parse_assignments(args.wins, "--extra-wins").items()}
    goal_map = load_goal_map(root, data.get("charas"))
    result = compute(names, data, table, args.trainee, args.parent, not args.no_ability, args.stars, wins, goal_map)
    text = render_markdown(result)
    print(text)
    if args.csv:
        out = os.path.splitext(path)[0] + ".相性.csv"
        write_candidate_csv(out, header, body, col, result)
        print()
        print("書いたもの: %s" % os.path.relpath(out, root))
    return result


def main(argv=None, root=None):
    """コマンドを実行して終了コードを返す。"""
    uma_data.setup_output()
    root = root or uma_data.default_root()
    parser = uma_data.JaParser(prog="affinity.py", description="キャラどうしの相性・6枠の相性値と、継承固有の候補の相性値・継承率の見込みを出します。"
                                                            "G1 の勝ち鞍は、育成目標の G1 を全部勝った前提で数えます。")
    sub = parser.add_subparsers(dest="command", metavar="コマンド", parser_class=uma_data.JaParser)
    sub.required = True
    sub.add_parser("fetch", help="相性の表（mee1080/umaishow）と育成目標のレース（mee1080/umasim）を GitHub から取ってくる")
    p_show = sub.add_parser("show", help="2人・3人の相性を出す（3人は 育成ウマ娘 親 祖 の順）")
    p_show.add_argument("names", nargs="+", help="キャラ名（衣装の [..] は付けても外す）")
    p_slots = sub.add_parser("slots", help="親の組の6枠の相性値を出す（ツール集シートの足し方。育成目標の G1 の加算込み）")
    p_slots.add_argument("--trainee", help="育成ウマ娘（--family に書いたなら省ける）")
    p_slots.add_argument("--slot", action="append", default=[], help="枠=キャラ（枠は 親1・祖1・祖2・親2・祖3・祖4。何回でも）")
    p_slots.add_argument("--extra-wins", "--wins", dest="wins", action="append", default=[],
                         help="枠=育成目標のほかに勝った G1（任意。半角カンマ区切り。例 親1=有馬記念,宝塚記念）。--wins は古い名前")
    p_slots.add_argument("--family", help="家族の JSON（{\"trainee\": ..., \"slots\": {\"親1\": {\"chara\": ..., \"extra_wins\": [...]}, ...}}）")
    p_inh = sub.add_parser("inherit", help="継承固有の候補ごとに親の枠・祖の枠の相性値と祖の継承率の見込みを出す")
    p_inh.add_argument("--trainee", required=True, help="育成ウマ娘（衣装の名前なら同じ衣装の継承固有も見分ける）")
    p_inh.add_argument("--parent", action="append", default=[], help="決まっている親のキャラ（2人まで。祖の3人の相性に使う）")
    group = p_inh.add_mutually_exclusive_group(required=True)
    group.add_argument("--skills", help="継承固有の名前（半角カンマ区切り。名前の中の「、」では切らない。「（継承）」「（継承進化）」の印は付けたままでよい）")
    group.add_argument("--csv", help="継承固有の候補の CSV（列「スキル」か「スキル名」）。<名前>.相性.csv も書く")
    p_inh.add_argument("--stars", type=int, help="緑因子の★（省くと ★1・★2・★3 を並べる）")
    p_inh.add_argument("--no-ability", action="store_true", help="相性アビリティが無いとき（既定はあり）")
    p_inh.add_argument("--extra-wins", "--wins", dest="wins", action="append", default=[],
                       help="キャラ=育成目標のほかに勝った G1（任意。半角カンマ区切り。例 トウカイテイオー=有馬記念）。--wins は古い名前")
    args = parser.parse_args(argv)
    try:
        if args.command == "fetch":
            cmd_fetch(root)
            print("次にすること: python scripts/affinity.py show <キャラ> <キャラ>  か  slots  か  inherit")
        elif args.command == "show":
            cmd_show(root, args.names)
        elif args.command == "slots":
            cmd_slots(root, args)
        else:
            cmd_inherit(root, args)
    except (AffinityError, factor_plan.PlanError, uma_data.DataError) as e:
        print("エラー: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
