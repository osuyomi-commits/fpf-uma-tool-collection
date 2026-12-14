# -*- coding: utf-8 -*-
"""scripts/update.py のテスト。ネットにはつながず、一時フォルダに置いた zip と一覧を file:// で読む。"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import update  # noqa: E402


class UpdateTest(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.base, True)
        self.root = os.path.join(self.base, "使う人の フォルダ")
        self.remote = os.path.join(self.base, "remote")
        os.makedirs(self.root)
        os.makedirs(self.remote)
        uri = pathlib.Path(self.remote).as_uri()
        for name, value in (("ROOT", self.root), ("RAW_URL", uri + "/manifest.json"), ("ZIP_URL", uri + "/v{version}.zip")):
            self.addCleanup(setattr, update, name, getattr(update, name))
            setattr(update, name, value)
        # 今の版
        self.old = {"CLAUDE.md": "古い説明\n", "docs/a.md": "a1\n", "docs/b.md": "b1\n", "docs/gone.md": "消える\n",
                    "docs/gone2.md": "消える2\n", "inventory/README.md": "在庫の説明1\n"}
        for path, text in self.old.items():
            self.put(path, text)
        self.put("update-source.json", json.dumps({"repo": "someone/tools", "branch": "main"}))
        update.write_json("update-manifest.json", self.manifest("2026.12.13", self.old))
        # 使う人の物
        self.put("inventory/my-inventory.csv", "自分の在庫\n")
        self.put("records/skill-strength/x.csv", "記録\n")
        self.put("CLAUDE.local.md", "自分用\n")
        # 新しい版
        self.new = {"CLAUDE.md": "新しい説明\n", "docs/a.md": "a2\n", "docs/b.md": "b1\n", "docs/c.md": "c1\n",
                    "inventory/README.md": "在庫の説明2\n",
                    "CHANGELOG.md": "# 変更点\n\n## 2026.12.20\n\n- c を足した\n\n## 2026.12.13\n\n- 最初の版\n"}
        self.release("2026.12.20", self.new)

    def put(self, path, text):
        update.write_bytes(path, text.encode("utf-8"))

    def get(self, path):
        target = update.full(path)
        return update.read_bytes(path).decode("utf-8") if os.path.isfile(target) else None

    def manifest(self, version, files):
        return {"version": version, "files": {p: update.digest(t.encode("utf-8")) for p, t in files.items()}}

    def release(self, version, files, manifest=None, extra=None):
        with io.open(os.path.join(self.remote, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest or self.manifest(version, files), f)
        with zipfile.ZipFile(os.path.join(self.remote, "v%s.zip" % version), "w") as z:
            for path, text in dict(files, **(extra or {})).items():
                z.writestr("tools-%s/%s" % (version, path), text)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = update.main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in pathlib.Path(self.root).rglob("*") if p.is_file()}

    def test_見るだけなら書き換えない(self):
        before = self.snapshot()
        for argv in (["check"], ["plan"], ["apply"]):
            code, text = self.run_main(*argv)
            self.assertEqual(code, 0, text)
            self.assertIn("2026.12.20", text)
        self.assertIn("c を足した", text)
        self.assertNotIn("最初の版", text)
        self.assertEqual(before, self.snapshot())

    def test_更新と取り消し(self):
        self.put("docs/a.md", "自分で直した a\n")        # 新しい版でも変わる
        self.put("docs/b.md", "自分で直した b\n")        # 新しい版では変わらない
        self.put("docs/gone2.md", "自分で直した消える2\n")
        before = self.snapshot()
        code, text = self.run_main("apply", "--yes")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.get("CLAUDE.md"), "新しい説明\n")
        self.assertEqual(self.get("docs/a.md"), "a2\n")
        self.assertEqual(self.get("docs/b.md"), "自分で直した b\n")
        self.assertEqual(self.get("docs/c.md"), "c1\n")
        self.assertIsNone(self.get("docs/gone.md"))
        self.assertEqual(self.get("docs/gone2.md"), "自分で直した消える2\n")
        self.assertEqual(self.get("inventory/README.md"), "在庫の説明2\n")
        for path in ("inventory/my-inventory.csv", "records/skill-strength/x.csv", "CLAUDE.local.md"):
            self.assertEqual(self.get(path).encode("utf-8"), before[path.replace("/", os.sep)])
        self.assertEqual(update.local_manifest()["version"], "2026.12.20")
        saved = list(pathlib.Path(self.root, "backup").glob("*/files/docs/a.md"))
        self.assertEqual(saved[0].read_text(encoding="utf-8"), "自分で直した a\n")
        self.assertIn("最新です", self.run_main("apply", "--yes")[1])
        # 取り消すと、控え以外は元どおり
        self.assertEqual(self.run_main("undo", "--yes")[0], 0)
        after = {k: v for k, v in self.snapshot().items() if not k.startswith("backup")}
        self.assertEqual(before, after)
        self.assertIn("取り消せる更新がありません", self.run_main("undo", "--yes")[1])

    def test_中身が一覧と違えば何も書き換えない(self):
        good = self.manifest("2026.12.20", self.new)
        self.release("2026.12.20", dict(self.new, **{"docs/c.md": "すり替え\n"}), manifest=good)
        before = self.snapshot()
        code, text = self.run_main("apply", "--yes")
        self.assertEqual(code, 1)
        self.assertIn("docs/c.md", text)
        self.assertEqual(before, self.snapshot())

    def test_使う人の物とフォルダの外は断る(self):
        for path in ("../x.md", "/x.md", "C:/x.md", "docs\\x.md", "docs/../../x", "inventory/my-inventory.csv", "Records/a.csv",
                     "data/umasim/a.txt", ".git/config", "CLAUDE.local.md", ".claude/settings.local.json", ".env"):
            self.assertFalse(update.is_safe(path), path)
            self.release("2026.12.20", self.new, manifest=self.manifest("2026.12.20", {path: "x"}))
            self.assertEqual(self.run_main("apply", "--yes")[0], 1, path)
        self.assertEqual(self.get("inventory/my-inventory.csv"), "自分の在庫\n")

    def test_途中で失敗したら元に戻す(self):
        before = self.snapshot()
        real = update.write_bytes

        def broken(path, data):
            if path == "docs/a.md" and data == b"a2\n":
                raise OSError("開いています")
            real(path, data)
        update.write_bytes = broken
        try:
            code, text = self.run_main("apply", "--yes")
        finally:
            update.write_bytes = real
        self.assertEqual(code, 1)
        self.assertIn("元に戻しました", text)
        self.assertEqual(before, {k: v for k, v in self.snapshot().items() if not k.startswith("backup")})

    def test_改行が違うだけなら変えたとみなさない(self):
        update.write_bytes("docs/a.md", b"a1\r\n")
        plan = update.make_plan(update.local_manifest(), update.remote_manifest(update.source()))
        self.assertIn("docs/a.md", plan["replace"])
        self.assertEqual(plan["edited"], [])

    def test_版が分からないときは控えを残す(self):
        os.remove(update.full("update-manifest.json"))
        plan = update.make_plan(None, update.remote_manifest(update.source()))
        self.assertIn("docs/a.md", plan["edited"])
        self.assertEqual(plan["remove"], [])

    def test_git_で置いたフォルダはファイルを直接書き換えない(self):
        os.makedirs(update.full(".git"))
        calls = []
        real = update.git_pull
        update.git_pull = lambda: calls.append(1)
        try:
            before = self.snapshot()
            self.run_main("plan")
            self.assertEqual(calls, [])
            self.run_main("apply", "--yes")
        finally:
            update.git_pull = real
        self.assertEqual(calls, [1])
        self.assertEqual(before, self.snapshot())

    def hook(self, now):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            update.cmd_hook(now)
        return out.getvalue()

    def test_フックは知らせるだけ(self):
        before = self.get("CLAUDE.md")
        value = json.loads(self.hook(1000000))
        self.assertIn("2026.12.20", value["systemMessage"])
        self.assertEqual(value["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertEqual(self.get("CLAUDE.md"), before)
        # その日のうちは GitHub に聞かず、覚えた版で知らせる
        os.remove(os.path.join(self.remote, "manifest.json"))
        self.assertIn("2026.12.20", self.hook(1000100))

    def test_フックは失敗しても黙る(self):
        os.remove(os.path.join(self.remote, "manifest.json"))
        self.assertEqual(self.hook(1000000), "")
        self.assertEqual(update.read_json(update.CACHE_FILE)["checked"], 1000000)
        self.put("update-source.json", json.dumps({"repo": ""}))
        self.assertEqual(self.hook(9000000), "")
        self.put("update-source.json", "{こわれた")
        self.assertEqual(self.hook(9000000), "")

    def test_フックの出し入れでほかの設定を消さない(self):
        mine = {"permissions": {"allow": ["Bash(ls)"]},
                "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}], "Stop": []}}
        update.write_json(update.SETTINGS_FILE, mine)
        self.run_main("install-hook")
        self.run_main("install-hook")
        conf = update.read_json(update.SETTINGS_FILE)
        self.assertEqual(len(conf["hooks"]["SessionStart"]), 2)      # 二重に入らない
        entry = conf["hooks"]["SessionStart"][1]["hooks"][0]
        self.assertEqual(entry["command"], sys.executable)
        self.run_main("remove-hook")
        self.assertEqual(update.read_json(update.SETTINGS_FILE), mine)

    def test_公開先が決まるまでは説明して止まる(self):
        self.put("update-source.json", json.dumps({"repo": ""}))
        code, text = self.run_main("check")
        self.assertEqual(code, 1)
        self.assertIn("まだ決まっていません", text)


if __name__ == "__main__":
    unittest.main()
