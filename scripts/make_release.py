#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新しい版を出す人（作る側）用。配るファイルの一覧とハッシュ（update-manifest.json）を作る。

    python scripts/make_release.py 2026.12.20      一覧を作る（commit・タグ・push はしない）
    python scripts/make_release.py --check         一覧と手元のファイルが合っているか確かめる

版は日付（同じ日の2つ目は 2026.12.20.2）。先に CHANGELOG.md に「## 2026.12.20」の見出しと、
使う人向けの変更点を書く。手順の全体は docs/DESIGN.md の「新しい版の出し方」。
"""

import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import update  # noqa: E402


def release_files():
    """配るファイル: git が見ているもの（.gitignore で外したものは入らない）。"""
    out = subprocess.run(["git", "-C", update.ROOT, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         stdout=subprocess.PIPE, check=True).stdout.decode("utf-8")
    names = sorted({n for n in out.split("\0") if n and os.path.isfile(update.full(n))} - {update.MANIFEST_FILE})
    bad = [n for n in names if not update.is_safe(n)]
    if bad:
        raise SystemExit("配ってはいけない場所のファイルが入っています: " + "、".join(bad))
    return {n: update.local_digest(n) for n in names}


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    files = release_files()
    old = update.local_manifest()
    if argv == ["--check"]:
        if old is None or old["files"] != files:
            print("一覧が古いです。make_release.py で作り直してください。")
            return 1
        print("一覧は合っています（%s・%d ファイル）。" % (old["version"], len(files)))
        return 0
    if len(argv) != 1 or not update.VERSION_RE.match(argv[0]):
        print(__doc__)
        return 2
    version = argv[0]
    if old and update.version_key(version) <= update.version_key(old["version"]):
        print("今の版（%s）より新しい番号にしてください。" % old["version"])
        return 1
    log = update.read_bytes(update.CHANGELOG_FILE).decode("utf-8")
    if not re.search(r"^##\s+%s\s*$" % re.escape(version), log, re.M):
        print("CHANGELOG.md に「## %s」の見出しと変更点を書いてください。" % version)
        return 1
    update.write_json(update.MANIFEST_FILE, {"version": version, "files": files})
    print("%s を作りました（%s・%d ファイル）。" % (update.MANIFEST_FILE, version, len(files)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
