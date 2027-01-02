import json
import tempfile
import unittest
from pathlib import Path

from sys import path


ROOT = Path(__file__).resolve().parents[1]
path.insert(0, str(ROOT / "工具"))

from state_store import (  # noqa: E402
    atomic_write_json,
    list_snapshots,
    migrate_to_v3,
    rollback,
    snapshot,
    state_diff,
)


def base_state():
    return {
        "_说明": "test",
        "project": {
            "title": "Test",
            "current_chapter": 0,
            "current_volume": "第一卷",
            "story_time": "开篇",
        },
        "characters": [],
        "foreshadowing": [],
        "timeline": {"author_truth": [], "reader_known": []},
    }


class V3StoreTest(unittest.TestCase):
    def test_migrate_adds_v3_sections(self):
        migrated = migrate_to_v3(base_state())
        self.assertEqual(migrated["_meta"]["schema_version"], "3.0")
        self.assertIn("world", migrated)
        self.assertIn("evidence", migrated)
        self.assertIn("ledger", migrated)

    def test_migrate_rejects_future_schema_version(self):
        state = base_state()
        state["_meta"] = {"schema_version": "4.0", "revision": 1}
        with self.assertRaisesRegex(ValueError, "不受支持"):
            migrate_to_v3(state)

    def test_snapshot_and_rollback_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "_tracking-state.json"
            original = migrate_to_v3(base_state())
            atomic_write_json(state_path, original)

            entry = snapshot(state_path, "test")
            changed = json.loads(json.dumps(original))
            changed["project"]["current_chapter"] = 5
            atomic_write_json(state_path, changed)

            entries = list_snapshots(state_path)
            self.assertEqual(entries[0]["id"], entry["id"])
            rollback(state_path, entry["id"])
            restored = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(restored["project"]["current_chapter"], 0)

    def test_atomic_write_does_not_leave_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "_tracking-state.json"
            atomic_write_json(state_path, base_state())
            self.assertTrue(state_path.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_state_diff_reports_changes(self):
        before = base_state()
        after = json.loads(json.dumps(before))
        after["project"]["current_chapter"] = 2
        changes = state_diff(before, after)
        self.assertTrue(any("project.current_chapter" in change for change in changes))


if __name__ == "__main__":
    unittest.main()
