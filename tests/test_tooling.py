import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run(
        [str(x) for x in args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


class ExampleTest(unittest.TestCase):
    def test_examples_pass(self):
        outline = run(
            "python3",
            "工具/check_outline.py",
            "examples/示例细纲.md",
            "--state",
            "追踪/_tracking-state.json",
        )
        self.assertEqual(outline.returncode, 0, outline.stdout + outline.stderr)

        chapter = run(
            "python3",
            "工具/check_chapter.py",
            "examples/示例章节.md",
            "--min",
            "100",
            "--max",
            "3000",
        )
        self.assertEqual(chapter.returncode, 0, chapter.stdout + chapter.stderr)

    def test_tracking_generation_is_idempotent(self):
        first = run("python3", "工具/generate_tracking.py")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        snapshots = {
            path.relative_to(ROOT): path.read_bytes()
            for path in (ROOT / "追踪").glob("*")
            if path.is_file()
        }
        second = run("python3", "工具/generate_tracking.py")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        for path, content in snapshots.items():
            self.assertEqual((ROOT / path).read_bytes(), content)


class ChapterGuardTest(unittest.TestCase):
    def test_short_chapter_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            chapter = Path(tmp) / "chapter.md"
            chapter.write_text("# Chapter\n一段普通正文。", encoding="utf-8")
            result = run("python3", "工具/check_chapter.py", str(chapter), "--min", "100")
            self.assertEqual(result.returncode, 1)
            self.assertIn("中文字数", result.stdout)

    def test_outline_leak_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            chapter = Path(tmp) / "chapter.md"
            chapter.write_text(
                "# 第1章\n" + "正文内容。" * 30 + "\n这段出现细纲词。",
                encoding="utf-8",
            )
            result = run("python3", "工具/check_chapter.py", str(chapter), "--min", "100")
            self.assertEqual(result.returncode, 1)
            self.assertIn("大纲词泄漏", result.stdout)


class OutlineGuardTest(unittest.TestCase):
    def test_missing_required_field_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            outline = Path(tmp) / "outline.md"
            outline.write_text("# 第1章\n## 本章功能\n开场\n", encoding="utf-8")
            result = run("python3", "工具/check_outline.py", str(outline))
            self.assertEqual(result.returncode, 1)
            self.assertIn("缺必填项", result.stdout)

    def test_unknown_foreshadowing_id_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text(
                json.dumps({"foreshadowing": [], "characters": []}),
                encoding="utf-8",
            )
            outline = Path(tmp) / "outline.md"
            outline.write_text(
                "# 第1章细纲\n"
                "## 本章功能\n推进冲突\n"
                "## 出场角色\n- C001 主角\n"
                "## 情节点\n1. 起\n2. 承\n3. 转\n"
                "## 爽点\n一次反转\n"
                "## 章末钩子\n敌人出现\n"
                "## 字数目标\n2300\n"
                "## 触碰伏笔\n- F999 回收\n",
                encoding="utf-8",
            )
            result = run(
                "python3",
                "工具/check_outline.py",
                str(outline),
                "--state",
                str(state),
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("F999", result.stdout)


class TrackingStateTest(unittest.TestCase):
    def test_duplicate_character_id_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "project": {
                            "title": "Test",
                            "current_chapter": 0,
                            "current_volume": "1",
                            "story_time": "day 1",
                        },
                        "characters": [
                            {"id": "C001", "name": "A"},
                            {"id": "C001", "name": "B"},
                        ],
                        "foreshadowing": [],
                        "timeline": {"author_truth": [], "reader_known": []},
                    }
                ),
                encoding="utf-8",
            )
            result = run(
                "python3",
                "工具/generate_tracking.py",
                "--state",
                str(state),
                "--out-dir",
                tmp,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("重复编号", result.stdout + result.stderr)

    def test_schema_file_is_valid_json(self):
        schema = json.loads((ROOT / "schema/tracking-state.schema.json").read_text(encoding="utf-8"))
        self.assertIn("$schema", schema)
        self.assertIn("chapter_log", schema["properties"])

    def test_malformed_timeline_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "project": {
                            "title": "Test",
                            "current_chapter": 0,
                            "current_volume": "1",
                            "story_time": "day 1",
                        },
                        "characters": [],
                        "foreshadowing": [],
                        "timeline": [],
                    }
                ),
                encoding="utf-8",
            )
            result = run(
                "python3",
                "工具/generate_tracking.py",
                "--state",
                str(state),
                "--out-dir",
                tmp,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("timeline 必须是对象", result.stdout + result.stderr)

    def test_project_schema_fields_are_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "project": {},
                        "characters": [],
                        "foreshadowing": [],
                        "timeline": {"author_truth": [], "reader_known": []},
                    }
                ),
                encoding="utf-8",
            )
            result = run(
                "python3",
                "工具/generate_tracking.py",
                "--state",
                str(state),
                "--out-dir",
                tmp,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("project 缺少字段", result.stdout + result.stderr)

    def test_invalid_foreshadowing_priority_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "project": {
                            "title": "Test",
                            "current_chapter": 0,
                            "current_volume": "1",
                            "story_time": "day 1",
                        },
                        "characters": [],
                        "foreshadowing": [
                            {
                                "id": "F001",
                                "content": "test",
                                "planted_chapter": 1,
                                "priority": "urgent",
                                "status": "active",
                            }
                        ],
                        "timeline": {"author_truth": [], "reader_known": []},
                    }
                ),
                encoding="utf-8",
            )
            result = run(
                "python3",
                "工具/generate_tracking.py",
                "--state",
                str(state),
                "--out-dir",
                tmp,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("优先级无效", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
