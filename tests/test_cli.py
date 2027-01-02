import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "工具" / "novel.py"


def run(*args):
    return subprocess.run(
        ["python3", str(CLI), *map(str, args)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


class UnifiedCliTest(unittest.TestCase):
    def test_status_and_validate_current_state(self):
        validate = run("validate")
        self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)
        status = run("status")
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        self.assertIn("活跃伏笔", status.stdout)

    def test_init_creates_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run("init", "--target", tmp, "--title", "测试书", "--volume", "第一卷")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            state_path = Path(tmp) / "追踪" / "_tracking-state.json"
            self.assertTrue(state_path.exists())
            state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(state["project"]["title"], "测试书")
            self.assertEqual(state["chapter_log"], [])

    def test_init_refuses_existing_state_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = run("init", "--target", tmp, "--title", "测试书")
            self.assertEqual(first.returncode, 0)
            second = run("init", "--target", tmp, "--title", "改名")
            self.assertEqual(second.returncode, 1)
            self.assertIn("已存在", second.stdout)

    def test_finalize_updates_chapter_and_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            init = run("init", "--target", tmp, "--title", "测试书")
            self.assertEqual(init.returncode, 0)
            state = Path(tmp) / "追踪" / "_tracking-state.json"
            out_dir = Path(tmp) / "追踪"
            finalize = run(
                "finalize",
                "--chapter",
                "1",
                "--status",
                "reviewed",
                "--word-count",
                "2300",
                "--path",
                "正文/第001章.md",
                "--next-promise",
                "下一章主角做选择",
                "--state",
                state,
                "--out-dir",
                out_dir,
            )
            self.assertEqual(finalize.returncode, 0, finalize.stdout + finalize.stderr)
            data = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(data["project"]["current_chapter"], 1)
            self.assertEqual(data["chapter_log"][0]["word_count"], 2300)
            self.assertEqual(data["next_chapter_promise"], "下一章主角做选择")

    def test_finalize_does_not_regress_current_chapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            init = run("init", "--target", tmp, "--title", "测试书")
            self.assertEqual(init.returncode, 0)
            state = Path(tmp) / "追踪" / "_tracking-state.json"
            out_dir = Path(tmp) / "追踪"
            for chapter in (5, 3):
                result = run(
                    "finalize",
                    "--chapter",
                    str(chapter),
                    "--state",
                    state,
                    "--out-dir",
                    out_dir,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(data["project"]["current_chapter"], 5)

    def test_finalize_rejects_invalid_chapter_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            init = run("init", "--target", tmp, "--title", "测试书")
            self.assertEqual(init.returncode, 0)
            state = Path(tmp) / "追踪" / "_tracking-state.json"
            finalize = run(
                "finalize",
                "--chapter",
                "0",
                "--state",
                state,
                "--out-dir",
                Path(tmp) / "追踪",
            )
            self.assertEqual(finalize.returncode, 1)
            self.assertIn("--chapter 必须是正整数", finalize.stdout)
            data = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(data["project"]["current_chapter"], 0)
            self.assertEqual(data["chapter_log"], [])

    def test_malformed_timeline_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "project": {
                            "title": "测试",
                            "current_chapter": 0,
                            "current_volume": "第一卷",
                            "story_time": "开篇",
                        },
                        "characters": [],
                        "foreshadowing": [],
                        "timeline": {"author_truth": ["bad"], "reader_known": []},
                    }
                ),
                encoding="utf-8",
            )
            validate = run("validate", "--state", state)
            self.assertEqual(validate.returncode, 1)
            self.assertIn("条目必须是对象", validate.stdout)

    def test_unhashable_timeline_id_is_rejected_without_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "project": {
                            "title": "测试",
                            "current_chapter": 0,
                            "current_volume": "第一卷",
                            "story_time": "开篇",
                        },
                        "characters": [],
                        "foreshadowing": [],
                        "timeline": {
                            "author_truth": [{"id": [], "content": "test"}],
                            "reader_known": [],
                        },
                    }
                ),
                encoding="utf-8",
            )
            validate = run("validate", "--state", state)
            self.assertEqual(validate.returncode, 1)
            self.assertIn("编号格式无效", validate.stdout)

    def test_invalid_foreshadowing_chapter_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            data = json.loads((ROOT / "追踪" / "_tracking-state.json").read_text(encoding="utf-8"))
            data["foreshadowing"] = [
                {
                    "id": "F001",
                    "content": "test",
                    "planted_chapter": "bad",
                    "status": "active",
                }
            ]
            state.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            validate = run("validate", "--state", state)
            self.assertEqual(validate.returncode, 1)
            self.assertIn("planted_chapter", validate.stdout)

    def test_v3_evidence_entries_are_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            data = json.loads((ROOT / "追踪" / "_tracking-state.json").read_text(encoding="utf-8"))
            data["evidence"] = [{"chapter": 0, "target": "", "quote": ""}]
            state.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            validate = run("validate", "--state", state)
            self.assertEqual(validate.returncode, 1)
            self.assertIn("evidence", validate.stdout)

    def test_non_object_meta_is_rejected_without_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            data = json.loads((ROOT / "追踪" / "_tracking-state.json").read_text(encoding="utf-8"))
            data["_meta"] = []
            state.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            validate = run("validate", "--state", state)
            self.assertEqual(validate.returncode, 1)
            self.assertIn("_meta 必须是对象", validate.stdout)

    def test_finalize_does_not_modify_invalid_character_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            init = run("init", "--target", tmp, "--title", "测试书")
            self.assertEqual(init.returncode, 0)
            state = Path(tmp) / "追踪" / "_tracking-state.json"
            data = json.loads(state.read_text(encoding="utf-8"))
            data["characters"] = [{"id": "C001", "name": ""}]
            state.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            before = state.read_text(encoding="utf-8")

            finalize = run(
                "finalize",
                "--chapter",
                "1",
                "--state",
                state,
                "--out-dir",
                Path(tmp) / "追踪",
            )
            self.assertEqual(finalize.returncode, 1)
            self.assertIn("characters.name", finalize.stdout)
            self.assertEqual(state.read_text(encoding="utf-8"), before)

    def test_migrate_rejects_future_schema_before_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            data = json.loads((ROOT / "追踪" / "_tracking-state.json").read_text(encoding="utf-8"))
            data["_meta"]["schema_version"] = "4.0"
            state.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            migrate = run("migrate", "--state", state)
            self.assertEqual(migrate.returncode, 1)
            self.assertIn("不受支持", migrate.stdout)
            self.assertFalse((state.parent / ".versions").exists())

    def test_migrate_snapshot_and_rollback_v3_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            init = run("init", "--target", tmp, "--title", "测试书")
            self.assertEqual(init.returncode, 0)
            state = Path(tmp) / "追踪" / "_tracking-state.json"
            out_dir = Path(tmp) / "追踪"

            snapshot = run(
                "snapshot",
                "--reason",
                "test-snapshot",
                "--state",
                state,
            )
            self.assertEqual(snapshot.returncode, 0, snapshot.stdout + snapshot.stderr)
            snapshot_id = snapshot.stdout.strip().split("：", 1)[1]

            data = json.loads(state.read_text(encoding="utf-8"))
            data["project"]["current_chapter"] = 9
            state.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            rollback = run(
                "rollback",
                "--snapshot",
                snapshot_id,
                "--state",
                state,
                "--out-dir",
                out_dir,
            )
            self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
            restored = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(restored["project"]["current_chapter"], 0)


if __name__ == "__main__":
    unittest.main()
