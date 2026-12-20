#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""このフォルダ（スキル・説明・スクリプト）を新しい版に更新するスクリプト。git を知らなくても使える。

使い方（リポジトリの直下で実行する）:
    python scripts/update.py check          新しい版があるか確かめる
    python scripts/update.py plan           更新すると何が変わるかを見る（何も書き換えない）
    python scripts/update.py apply --yes    更新する（書き換える前のファイルは backup/ に残す）
    python scripts/update.py undo --yes     直前の更新を取り消す
    python scripts/update.py install-hook   Claude Code を開いたときに、新しい版があるか自動で確かめる
    python scripts/update.py remove-hook    自動の確認をやめる

決まり:
    - 自分の因子（inventory/）・記録（records/）・データ（data/）・自分用の設定には触らない。
    - 自動でするのは「確かめて知らせる」まで。書き換えは apply --yes のときだけ。
    - 落としてきたファイルは、一覧（update-manifest.json）のハッシュと全部合うことを確かめてから書き換える。
    - Python 3.9 以上、標準ライブラリだけ（pip は要らない）。
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SOURCE_FILE = "update-source.json"      # どの GitHub リポジトリから更新するか
MANIFEST_FILE = "update-manifest.json"  # 版と、配っているファイルのハッシュの一覧
CHANGELOG_FILE = "CHANGELOG.md"
CACHE_FILE = ".update-check.local.json"  # 最後に確かめた日時（リポジトリに入れない）
BACKUP_DIR = "backup"
SETTINGS_FILE = ".claude/settings.local.json"

RAW_URL = "https://raw.githubusercontent.com/{repo}/{branch}/" + MANIFEST_FILE
ZIP_URL = "https://github.com/{repo}/archive/refs/tags/v{version}.zip"

VERSION_RE = re.compile(r"^\d{4}\.\d{1,2}\.\d{1,2}(\.\d{1,3})?$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
MAX_ZIP = 100 * 1024 * 1024
CHECK_INTERVAL = 20 * 60 * 60           # 自動の確認は、だいたい1日に1回

# 更新で触らない場所（使う人の物）。中の README.md だけは配っている説明なので更新する
USER_DIRS = ("inventory/", "records/", "data/")
NEVER = (".git/", BACKUP_DIR + "/", "drafts/", ".venv/")


class UpdateError(Exception):
    """使う人に見せる説明つきの失敗。"""


# ---------------------------------------------------------------------------
# 小さな部品
# ---------------------------------------------------------------------------

def version_key(text):
    return tuple(int(x) for x in text.split("."))


def digest(data):
    # Windows の git は改行を CRLF に変えることがあるので、そろえてから比べる
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def full(path):
    return os.path.join(ROOT, *path.split("/"))


def read_bytes(path):
    with open(full(path), "rb") as f:
        return f.read()


def local_digest(path):
    return digest(read_bytes(path)) if os.path.isfile(full(path)) else None


def write_bytes(path, data):
    target = full(path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temp = target + ".updating"
    with open(temp, "wb") as f:
        f.write(data)
    os.replace(temp, target)


def read_json(path, default=None):
    try:
        with io.open(full(path), encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except ValueError:
        raise UpdateError("%s が壊れていて読めません。" % path)


def write_json(path, value):
    write_bytes(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def is_safe(path):
    """更新で書き換えてよい場所か。フォルダの外と、使う人の物は断る。"""
    if not isinstance(path, str) or not path or "\\" in path or ":" in path or path.startswith("/"):
        return False
    parts = path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    low = path.lower()
    if low.startswith(NEVER) or ".local." in parts[-1].lower() or parts[-1].lower() == ".env":
        return False
    if low.startswith(USER_DIRS):
        return len(parts) == 2 and parts[1] == "README.md"
    # リンクをたどってフォルダの外へ出ないようにする
    root = os.path.realpath(ROOT)
    return os.path.realpath(full(path)).startswith(root + os.sep)


def check_manifest(value):
    if not isinstance(value, dict) or not isinstance(value.get("files"), dict) \
            or not VERSION_RE.match(str(value.get("version", ""))):
        raise UpdateError("版の一覧（%s）の形が違います。" % MANIFEST_FILE)
    bad = [p for p in value["files"] if not is_safe(p)]
    if bad:
        raise UpdateError("更新してはいけない場所が一覧に入っています: " + "、".join(bad[:5]))
    return value


def source():
    """更新元（リポジトリ名, ブランチ）。公開先が決まるまでは空で、None を返す。"""
    conf = read_json(SOURCE_FILE, {}) or {}
    repo, branch = conf.get("repo") or "", conf.get("branch") or "main"
    if not repo:
        return None
    if not REPO_RE.match(repo) or not BRANCH_RE.match(branch):
        raise UpdateError("%s の書き方が違います。" % SOURCE_FILE)
    return repo, branch


def download(url, timeout, limit):
    request = urllib.request.Request(url, headers={"User-Agent": "fpf-uma-tool-collection-update"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(limit + 1)
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError("GitHub から取ってこられませんでした（%s）。ネットの接続を確かめて、少し待ってからもう一度試してください。" % e)
    if len(data) > limit:
        raise UpdateError("取ってきたファイルが大きすぎるので止めました。")
    return data


def remote_manifest(src, timeout=20):
    data = download(RAW_URL.format(repo=src[0], branch=src[1]), timeout, 5 * 1024 * 1024)
    try:
        value = json.loads(data.decode("utf-8"))
    except ValueError:
        raise UpdateError("版の一覧が読めませんでした。")
    return check_manifest(value)


def local_manifest():
    value = read_json(MANIFEST_FILE)
    return check_manifest(value) if value else None


def is_git():
    return os.path.exists(full(".git"))


# ---------------------------------------------------------------------------
# 何が変わるかを決める
# ---------------------------------------------------------------------------

def make_plan(old, new):
    """手元と新しい版を比べる。old が無い（版が分からない）ときは、違うファイルを全部「自分で変えた」とみなす。"""
    before = old["files"] if old else {}
    plan = {"add": [], "replace": [], "edited": [], "remove": [], "keep": []}
    for path, want in sorted(new["files"].items()):
        have = local_digest(path)
        if have == want:
            continue
        if have is None:
            plan["add"].append(path)
        elif have == before.get(path):
            plan["replace"].append(path)
        elif want == before.get(path):
            plan["keep"].append(path)       # 使う人が変えたが、新しい版では変わっていない。そのまま残す
        else:
            plan["edited"].append(path)     # 両方で変わった。控えを残して新しい版にする
    for path, was in sorted(before.items()):
        if path in new["files"] or not os.path.isfile(full(path)):
            continue
        plan["remove" if local_digest(path) == was else "keep"].append(path)
    return plan


def changes_since(text, current):
    """CHANGELOG.md から、今の版より新しい所だけを抜き出す。"""
    out, on = [], False
    for line in text.splitlines():
        m = re.match(r"^##\s+(\S+)", line)
        if m:
            on = bool(VERSION_RE.match(m.group(1))) and (
                current is None or version_key(m.group(1)) > version_key(current))
        if on:
            out.append(line)
    return "\n".join(out).strip()


def fetch_release(src, manifest):
    """その版の zip を取ってきて、一覧のハッシュと全部照らす。{パス: 中身} を返す。"""
    data = download(ZIP_URL.format(repo=src[0], version=manifest["version"]), 120, MAX_ZIP)
    files = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = {}
            for info in z.infolist():
                if not info.is_dir() and "/" in info.filename:
                    names[info.filename.split("/", 1)[1]] = info   # 先頭は「リポジトリ名-版」のフォルダ
            if sum(names[p].file_size for p in manifest["files"] if p in names) > MAX_ZIP:
                raise UpdateError("中身が大きすぎるので止めました。")
            for path, want in manifest["files"].items():
                body = z.read(names[path]) if path in names else None
                if body is None or digest(body) != want:
                    raise UpdateError("取ってきたファイルが一覧と合わないので止めました（%s）。何も書き換えていません。" % path)
                files[path] = body
    except zipfile.BadZipFile:
        raise UpdateError("取ってきた zip が壊れていました。何も書き換えていません。")
    return files


# ---------------------------------------------------------------------------
# 書き換えと取り消し
# ---------------------------------------------------------------------------

def restore(folder, record):
    """控えのフォルダから、更新の前の状態に戻す。"""
    for path in record["added"]:
        if os.path.isfile(full(path)):
            os.remove(full(path))
    for path in record["saved"]:
        with open(os.path.join(folder, "files", *path.split("/")), "rb") as f:
            write_bytes(path, f.read())


def apply_files(plan, files, new, old):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    folder = full(BACKUP_DIR + "/" + stamp)
    number = 1
    while os.path.exists(folder):
        number += 1
        folder = full("%s/%s-%d" % (BACKUP_DIR, stamp, number))
    saved = plan["replace"] + plan["edited"] + plan["remove"]
    if os.path.isfile(full(MANIFEST_FILE)):
        saved = saved + [MANIFEST_FILE]
    added = list(plan["add"]) + ([] if MANIFEST_FILE in saved else [MANIFEST_FILE])
    for path in saved:
        target = os.path.join(folder, "files", *path.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(full(path), target)
    record = {"from": old["version"] if old else None, "to": new["version"],
              "saved": saved, "added": added, "edited": plan["edited"], "undone": False}
    os.makedirs(folder, exist_ok=True)
    with io.open(os.path.join(folder, "record.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    try:
        for path in plan["add"] + plan["replace"] + plan["edited"]:
            write_bytes(path, files[path])
        for path in plan["remove"]:
            os.remove(full(path))
        write_json(MANIFEST_FILE, new)      # 版の記録は最後
    except OSError as e:
        restore(folder, record)
        raise UpdateError("書き換えの途中で失敗したので、元に戻しました（%s）。ファイルを開いているアプリがあれば閉じてください。" % e)
    return os.path.relpath(folder, ROOT).replace("\\", "/")


def git_pull():
    """git で置いた人は、git の形のまま新しくする。手元の変更があれば触らずに止める。"""
    def run(*args):
        try:
            return subprocess.run(["git", "-C", ROOT] + list(args), stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
        except OSError:
            raise UpdateError("git が見つかりません。GitHub Desktop などで「Pull」してください。")
    state = run("status", "--porcelain", "--untracked-files=no")
    if state.returncode or state.stdout.strip():
        raise UpdateError("このフォルダは git で置いたもので、手元で変えたファイルがあります。何も書き換えていません。\n" + state.stdout.strip())
    result = run("pull", "--ff-only")
    if result.returncode:
        raise UpdateError("git で新しくできませんでした。\n" + result.stdout.strip())
    print(result.stdout.strip())


# ---------------------------------------------------------------------------
# 命令
# ---------------------------------------------------------------------------

NO_SOURCE = "更新元の GitHub リポジトリがまだ決まっていません（%s の repo が空です）。" % SOURCE_FILE


def newer(timeout=20):
    """(今の版の一覧, 新しい版の一覧か None, 更新元) を返す。"""
    src = source()
    if src is None:
        raise UpdateError(NO_SOURCE)
    old, new = local_manifest(), remote_manifest(src, timeout)
    if old and version_key(new["version"]) <= version_key(old["version"]):
        return old, None, src
    return old, new, src


def cmd_check():
    old, new, _ = newer()
    print("今の版: " + (old["version"] if old else "分からない"))
    print("新しい版があります: " + new["version"] if new else "最新です。")


def show_plan(plan):
    names = [("add", "増えるファイル"), ("replace", "新しくなるファイル"), ("remove", "無くなるファイル"),
             ("edited", "自分で変えたファイル（backup/ に控えを残して、新しい版にします）"),
             ("keep", "自分で変えたファイル（そのまま残します）")]
    for key, title in names:
        if plan[key]:
            print("\n%s: %d" % (title, len(plan[key])))
            for path in plan[key]:
                print("  - " + path)


def cmd_update(write):
    old, new, src = newer()
    if new is None:
        print("最新です（%s）。" % old["version"])
        return
    print("%s → %s" % (old["version"] if old else "分からない", new["version"]))
    if is_git():
        if write:
            git_pull()
        else:
            print("このフォルダは git で置いたものです。apply --yes で git pull をします。")
        return
    files = fetch_release(src, new)
    news = changes_since(files.get(CHANGELOG_FILE, b"").decode("utf-8", "replace"), old["version"] if old else None)
    if news:
        print("\n変わったこと:\n" + news)
    plan = make_plan(old, new)
    show_plan(plan)
    if not write:
        print("\nまだ何も書き換えていません。更新するなら apply --yes")
        return
    folder = apply_files(plan, files, new, old)
    print("\n更新しました。前のファイルの控え: %s" % folder)
    print("新しいスキルを読み込むために、Claude の新しい会話を始めてください。")


def cmd_undo(write):
    base = full(BACKUP_DIR)
    for name in sorted(os.listdir(base) if os.path.isdir(base) else [], reverse=True):
        folder = os.path.join(base, name)
        try:
            with io.open(os.path.join(folder, "record.json"), encoding="utf-8") as f:
                record = json.load(f)
        except (OSError, ValueError):
            continue
        if record.get("undone"):
            continue
        print("%s の更新（%s → %s）を取り消します。" % (name, record["from"] or "分からない", record["to"]))
        if not write:
            print("まだ何も書き換えていません。取り消すなら undo --yes")
            return
        restore(folder, record)
        record["undone"] = True
        with io.open(os.path.join(folder, "record.json"), "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        print("元に戻しました。")
        return
    print("取り消せる更新がありません。")


def cmd_hook(now=None):
    """Claude Code の SessionStart から呼ばれる。失敗しても何も言わず、会話の開始を邪魔しない。"""
    try:
        now = now or time.time()
        src = source()
        old = local_manifest()
        if src is None or old is None:
            return
        cache = read_json(CACHE_FILE, {}) or {}
        latest = cache.get("latest")
        if not 0 <= now - cache.get("checked", 0) < CHECK_INTERVAL:
            try:
                latest = remote_manifest(src, 4)["version"]
            finally:
                # つながらなかったときも記録して、開くたびに待たせない
                write_json(CACHE_FILE, {"checked": now, "latest": latest})
        if not latest or not VERSION_RE.match(latest) or version_key(latest) <= version_key(old["version"]):
            return
        print(json.dumps({
            "systemMessage": "ウマ娘ツールの新しい版 %s があります（今は %s）。「更新して」と頼むと新しくできます。" % (latest, old["version"]),
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "このフォルダの新しい版 %s がある（今は %s）。最初の返事の終わりに一言だけ知らせる。"
                                     "本人が頼むまで更新しない。頼まれたら uma-update スキルを使う。" % (latest, old["version"]),
            }}, ensure_ascii=True))
    except Exception:  # 確認の失敗で会話を止めない
        return


def hook_entry():
    # この PC の Python を直接呼ぶ（python / python3 / py の違いで失敗しないように）
    return {"type": "command", "command": sys.executable, "args": [full("scripts/update.py"), "hook"], "timeout": 10}


def is_our_hook(hook):
    args = hook.get("args") or []
    return len(args) == 2 and args[1] == "hook" and os.path.basename(str(args[0]).replace("\\", "/")) == "update.py"


def cmd_hook_setting(install):
    conf = read_json(SETTINGS_FILE, {}) or {}
    hooks = conf.setdefault("hooks", {})
    groups = []
    for group in hooks.get("SessionStart", []):
        rest = [h for h in group.get("hooks", []) if not is_our_hook(h)]
        if rest:
            groups.append(dict(group, hooks=rest))
    if install:
        groups.append({"matcher": "startup|resume", "hooks": [hook_entry()]})
    if groups:
        hooks["SessionStart"] = groups
    else:
        hooks.pop("SessionStart", None)
    if not hooks:
        conf.pop("hooks")
    write_json(SETTINGS_FILE, conf)
    print("自動の確認を入れました。次に Claude Code を開いたときから働きます。" if install else "自動の確認をやめました。")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="このフォルダを新しい版に更新する")
    parser.add_argument("command", choices=["check", "plan", "apply", "undo", "hook", "install-hook", "remove-hook"])
    parser.add_argument("--yes", action="store_true", help="本当に書き換える（apply と undo）")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            cmd_check()
        elif args.command in ("plan", "apply"):
            cmd_update(args.command == "apply" and args.yes)
        elif args.command == "undo":
            cmd_undo(args.yes)
        elif args.command == "hook":
            cmd_hook()
        else:
            cmd_hook_setting(args.command == "install-hook")
    except UpdateError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
