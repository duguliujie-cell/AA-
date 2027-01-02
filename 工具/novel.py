#!/usr/bin/env python3
"""网文项目统一入口。零依赖，仅用 Python 3 标准库。"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from state_store import (
    CURRENT_VERSION,
    atomic_write_json,
    list_snapshots,
    migrate_to_v3,
    read_state,
    rollback,
    snapshot,
    state_diff,
)


ROOT = Path(__file__).resolve().parents[1]
STATE_DEFAULT = ROOT / "追踪" / "_tracking-state.json"
TRACKING_SCRIPT = ROOT / "工具" / "generate_tracking.py"


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"找不到状态文件: {path}")
    except json.JSONDecodeError as e:
        raise ValueError(f"状态文件不是合法 JSON: {e}")


def validate_state(state: dict) -> list[str]:
    errors = []
    required = ("project", "characters", "foreshadowing", "timeline")
    for key in required:
        if key not in state:
            errors.append(f"缺少顶层字段: {key}")
    if errors:
        return errors

    meta = state.get("_meta")
    if "_meta" in state:
        if not isinstance(meta, dict):
            errors.append("_meta 必须是对象")
        else:
            if meta.get("schema_version") not in (None, CURRENT_VERSION):
                errors.append(f"_meta.schema_version 不受支持: {meta.get('schema_version')}")
            revision = meta.get("revision")
            if revision is not None and (
                not isinstance(revision, int) or isinstance(revision, bool) or revision < 0
            ):
                errors.append("_meta.revision 必须是大于等于 0 的整数")
    if isinstance(meta, dict) and meta.get("schema_version") == CURRENT_VERSION:
        for field in ("world", "evidence", "ledger"):
            if field not in state:
                errors.append(f"v3 缺少顶层字段: {field}")

    if "world" in state:
        world = state["world"]
        if not isinstance(world, dict):
            errors.append("world 必须是对象")
        else:
            for key in ("locations", "items", "factions", "rules", "relationships"):
                if key in world and not isinstance(world[key], list):
                    errors.append(f"world.{key} 必须是数组")
    if "evidence" in state:
        evidence = state["evidence"]
        if not isinstance(evidence, list):
            errors.append("evidence 必须是数组")
        else:
            for item in evidence:
                if not isinstance(item, dict):
                    errors.append("evidence 条目必须是对象")
                    continue
                for field in ("chapter", "target", "quote"):
                    if field not in item:
                        errors.append(f"evidence 条目缺少字段: {field}")
                chapter = item.get("chapter")
                if not isinstance(chapter, int) or isinstance(chapter, bool) or chapter < 1:
                    errors.append("evidence.chapter 必须是正整数")
                for field in ("target", "quote"):
                    if field in item and (not isinstance(item[field], str) or not item[field].strip()):
                        errors.append(f"evidence.{field} 必须是非空字符串")
    if "ledger" in state:
        ledger = state["ledger"]
        if not isinstance(ledger, list):
            errors.append("ledger 必须是数组")
        else:
            for item in ledger:
                if not isinstance(item, dict):
                    errors.append("ledger 条目必须是对象")

    project = state["project"]
    if not isinstance(project, dict):
        return ["project 必须是对象"]
    for field in ("title", "current_chapter", "current_volume", "story_time"):
        if field not in project:
            errors.append(f"project 缺少字段: {field}")
    if not isinstance(project.get("title"), str) or not project["title"].strip():
        errors.append("project.title 必须是非空字符串")
    current = project.get("current_chapter")
    if not isinstance(current, int) or isinstance(current, bool) or current < 0:
        errors.append("project.current_chapter 必须是大于等于 0 的整数")
    for field in ("current_volume", "story_time"):
        if not isinstance(project.get(field), str) or not project[field].strip():
            errors.append(f"project.{field} 必须是非空字符串")

    for key in ("characters", "foreshadowing"):
        if not isinstance(state[key], list):
            errors.append(f"{key} 必须是数组")

    if isinstance(state["characters"], list):
        character_ids = []
        for character in state["characters"]:
            if not isinstance(character, dict):
                errors.append("characters 条目必须是对象")
                continue
            for field in ("id", "name"):
                if field not in character:
                    errors.append(f"characters 条目缺少字段: {field}")
            if "name" in character:
                if not isinstance(character["name"], str) or not character["name"].strip():
                    errors.append("characters.name 必须是非空字符串")
            if "id" in character:
                if not isinstance(character["id"], str) or not re.fullmatch(r"C[0-9]{3,}", character["id"]):
                    errors.append(f"角色编号格式无效: {character['id']}")
                else:
                    character_ids.append(character["id"])
        if len(character_ids) != len(set(character_ids)):
            errors.append("characters 中存在重复编号")

    if isinstance(state["foreshadowing"], list):
        ids = []
        for f in state["foreshadowing"]:
            if not isinstance(f, dict):
                errors.append("foreshadowing 条目必须是对象")
                continue
            for field in ("id", "content", "planted_chapter", "status"):
                if field not in f:
                    errors.append(f"foreshadowing 条目缺少字段: {field}")
            if "id" in f:
                if not isinstance(f["id"], str) or not re.fullmatch(r"F[0-9]{3,}", f["id"]):
                    errors.append(f"伏笔编号格式无效: {f['id']}")
                else:
                    ids.append(f["id"])
            if f.get("status") not in ("active", "resolved", "dropped"):
                errors.append(f"伏笔状态无效: {f.get('status')}")
            if f.get("priority") not in (None, "低", "中", "高"):
                errors.append(f"伏笔优先级无效: {f.get('priority')}")
            if "content" in f:
                if not isinstance(f["content"], str) or not f["content"].strip():
                    errors.append("foreshadowing.content 必须是非空字符串")
            planted = f.get("planted_chapter")
            if planted is not None and (
                not isinstance(planted, int) or isinstance(planted, bool) or planted < 1
            ):
                errors.append("foreshadowing.planted_chapter 必须是正整数或 null")
            reveal = f.get("reveal_chapter")
            if reveal is not None and (
                not isinstance(reveal, int) or isinstance(reveal, bool) or reveal < 1
            ):
                errors.append("foreshadowing.reveal_chapter 必须是正整数或 null")
            if (
                isinstance(planted, int)
                and isinstance(reveal, int)
                and reveal < planted
            ):
                errors.append("伏笔回收章不能早于埋设章")
        if len(ids) != len(set(ids)):
            errors.append("foreshadowing 中存在重复编号")

    timeline = state["timeline"]
    if not isinstance(timeline, dict):
        errors.append("timeline 必须是对象")
    else:
        for key in ("author_truth", "reader_known"):
            if not isinstance(timeline.get(key), list):
                errors.append(f"timeline.{key} 必须是数组")
            else:
                timeline_ids = []
                prefix = "T" if key == "author_truth" else "K"
                required = ("id", "content")
                if key == "reader_known":
                    required += ("known_since_chapter",)
                for item in timeline[key]:
                    if not isinstance(item, dict):
                        errors.append(f"timeline.{key} 条目必须是对象")
                        continue
                    for field in required:
                        if field not in item:
                            errors.append(f"timeline.{key} 条目缺少字段: {field}")
                    if "content" in item:
                        if not isinstance(item["content"], str) or not item["content"].strip():
                            errors.append(f"timeline.{key}.content 必须是非空字符串")
                    if "id" in item:
                        if not isinstance(item["id"], str) or not re.fullmatch(rf"{prefix}[0-9]{{3,}}", item["id"]):
                            errors.append(f"timeline.{key} 编号格式无效: {item['id']}")
                        else:
                            timeline_ids.append(item["id"])
                    if key == "reader_known" and "known_since_chapter" in item:
                        known = item["known_since_chapter"]
                        if not isinstance(known, int) or isinstance(known, bool) or known < 1:
                            errors.append("timeline.reader_known.known_since_chapter 必须是正整数")
                    if key == "author_truth" and "reveal_chapter" in item:
                        reveal = item["reveal_chapter"]
                        if reveal is not None and (
                            not isinstance(reveal, int) or isinstance(reveal, bool) or reveal < 1
                        ):
                            errors.append("timeline.author_truth.reveal_chapter 必须是正整数或 null")
                if len(timeline_ids) != len(set(timeline_ids)):
                    errors.append(f"timeline.{key} 中存在重复编号")

    if "chapter_log" in state:
        if not isinstance(state["chapter_log"], list):
            errors.append("chapter_log 必须是数组")
        else:
            chapters = []
            for item in state["chapter_log"]:
                if not isinstance(item, dict):
                    errors.append("chapter_log 条目必须是对象")
                    continue
                chapter = item.get("chapter")
                status = item.get("status")
                if not isinstance(chapter, int) or isinstance(chapter, bool) or chapter < 1:
                    errors.append("chapter_log.chapter 必须是正整数")
                else:
                    chapters.append(chapter)
                if status not in ("draft", "reviewed", "published"):
                    errors.append(f"chapter_log 状态无效: {status}")
            if len(chapters) != len(set(chapters)):
                errors.append("chapter_log 中存在重复章节")
    return errors


def command_init(args):
    target = Path(args.target).resolve()
    state_path = target / "追踪" / "_tracking-state.json"
    if state_path.exists() and not args.force:
        print(f"阻断：状态文件已存在 {state_path}，使用 --force 覆盖")
        return 1
    (target / "追踪").mkdir(parents=True, exist_ok=True)
    (target / "追踪" / "时间线").mkdir(parents=True, exist_ok=True)
    for directory in ("细纲", "正文", "工具", "schema", "examples"):
        (target / directory).mkdir(parents=True, exist_ok=True)

    state = {
        "_说明": "唯一数据源。改状态只改本文件，然后运行 python3 工具/novel.py generate。",
        "chapter_log": [],
        "characters": [],
        "foreshadowing": [],
        "long_term_constraints": [],
        "next_chapter_promise": "",
        "project": {
            "title": args.title,
            "current_chapter": 0,
            "current_volume": args.volume,
            "story_time": "开篇当日",
        },
        "risks": [],
        "timeline": {"author_truth": [], "reader_known": []},
    }
    state = migrate_to_v3(state)
    atomic_write_json(state_path, state)
    print(f"已初始化 {state_path}")
    return 0


def command_validate(args):
    try:
        state = read_json(args.state)
    except ValueError as e:
        print(f"阻断：{e}")
        return 1
    errors = validate_state(state)
    if errors:
        for error in errors:
            print(f"阻断：{error}")
        print(f"结果：不通过（{len(errors)} 个阻断）")
        return 1
    print("结果：状态校验通过")
    return 0


def command_status(args):
    try:
        state = read_json(args.state)
    except ValueError as e:
        print(f"阻断：{e}")
        return 1
    errors = validate_state(state)
    if errors:
        for error in errors:
            print(f"阻断：{error}")
        return 1

    project = state["project"]
    active = [f for f in state["foreshadowing"] if f.get("status") == "active"]
    unresolved_truths = [t for t in state["timeline"]["author_truth"] if t.get("status") != "已揭示"]
    print(f"书名：{project['title']}")
    print(f"进度：第{project['current_chapter']}章　卷：{project['current_volume']}　故事时间：{project['story_time']}")
    print(f"活跃伏笔：{len(active)}")
    print(f"未揭示真相：{len(unresolved_truths)}")
    print(f"章节记录：{len(state.get('chapter_log', []))}")
    print(f"下一章承诺：{state.get('next_chapter_promise') or '未定'}")
    return 0


def command_generate(args):
    result = subprocess.run(
        [sys.executable, str(TRACKING_SCRIPT), "--state", str(args.state), "--out-dir", str(args.out_dir)],
        cwd=ROOT,
    )
    return result.returncode


def command_finalize(args):
    if args.chapter < 1:
        print("阻断：--chapter 必须是正整数")
        return 1
    if args.word_count is not None and (args.word_count < 0 or isinstance(args.word_count, bool)):
        print("阻断：--word-count 必须是大于等于 0 的整数")
        return 1
    try:
        state = read_json(args.state)
    except ValueError as e:
        print(f"阻断：{e}")
        return 1
    errors = validate_state(state)
    if errors:
        for error in errors:
            print(f"阻断：{error}")
        return 1

    snapshot_entry = snapshot(args.state, f"before-finalize-chapter-{args.chapter}")
    state = migrate_to_v3(state)
    meta = state["_meta"]
    meta["revision"] = int(meta.get("revision", 0)) + 1
    meta["updated_at"] = snapshot_entry["created_at"]

    chapter_log = state.setdefault("chapter_log", [])
    existing = next((item for item in chapter_log if item["chapter"] == args.chapter), None)
    record = existing or {"chapter": args.chapter}
    record["status"] = args.status
    if args.word_count is not None:
        record["word_count"] = args.word_count
    if args.path:
        record["path"] = args.path
    if args.hook:
        record["hook"] = args.hook
    if args.summary:
        record["summary"] = args.summary
    if existing is None:
        chapter_log.append(record)
        chapter_log.sort(key=lambda item: item["chapter"])

    state["project"]["current_chapter"] = max(
        state["project"]["current_chapter"], args.chapter
    )
    if args.next_promise is not None:
        state["next_chapter_promise"] = args.next_promise
    atomic_write_json(args.state, state)
    print(f"已定稿第{args.chapter}章（{args.status}）")
    return command_generate(args)


def command_migrate(args):
    try:
        state = read_state(args.state)
    except FileNotFoundError:
        print(f"阻断：找不到状态文件: {args.state}")
        return 1
    try:
        migrated = migrate_to_v3(state)
    except (TypeError, ValueError, json.JSONDecodeError) as e:
        print(f"阻断：{e}")
        return 1
    snapshot_entry = snapshot(args.state, "pre-v3-migration")
    atomic_write_json(args.state, migrated)
    print(f"已迁移到 v{CURRENT_VERSION}（快照 {snapshot_entry['id']}）")
    return command_generate(args)


def command_snapshot(args):
    try:
        entry = snapshot(args.state, args.reason)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"阻断：无法创建快照: {e}")
        return 1
    print(f"快照已创建：{entry['id']}")
    return 0


def command_snapshots(args):
    entries = list_snapshots(args.state)
    if not entries:
        print("暂无快照")
        return 0
    for entry in entries:
        print(f"{entry['id']}  {entry['created_at']}  {entry['reason']}")
    return 0


def command_rollback(args):
    try:
        entry = rollback(args.state, args.snapshot)
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as e:
        print(f"阻断：{e}")
        return 1
    print(f"已回滚到快照：{entry['id']}")
    return command_generate(args)


def command_diff(args):
    try:
        before = read_state(args.before)
        after = read_state(args.after)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"阻断：无法读取状态文件: {e}")
        return 1
    changes = state_diff(before, after)
    if not changes:
        print("状态无差异")
        return 0
    for change in changes:
        print(change)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="网文项目统一管理入口")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="初始化新书状态")
    init.add_argument("--target", default=".", help="新书目录")
    init.add_argument("--title", default="未命名作品", help="书名")
    init.add_argument("--volume", default="第一卷", help="初始卷名")
    init.add_argument("--force", action="store_true", help="覆盖已有状态文件")
    init.set_defaults(handler=command_init)

    validate = sub.add_parser("validate", help="校验状态文件")
    validate.add_argument("--state", type=Path, default=STATE_DEFAULT)
    validate.set_defaults(handler=command_validate)

    status = sub.add_parser("status", help="查看项目状态")
    status.add_argument("--state", type=Path, default=STATE_DEFAULT)
    status.set_defaults(handler=command_status)

    generate = sub.add_parser("generate", help="生成追踪视图")
    generate.add_argument("--state", type=Path, default=STATE_DEFAULT)
    generate.add_argument("--out-dir", type=Path, default=ROOT / "追踪")
    generate.set_defaults(handler=command_generate)

    migrate = sub.add_parser("migrate", help="迁移状态到 v3")
    migrate.add_argument("--state", type=Path, default=STATE_DEFAULT)
    migrate.add_argument("--out-dir", type=Path, default=ROOT / "追踪")
    migrate.set_defaults(handler=command_migrate)

    snapshot = sub.add_parser("snapshot", help="创建状态快照")
    snapshot.add_argument("--reason", default="manual")
    snapshot.add_argument("--state", type=Path, default=STATE_DEFAULT)
    snapshot.set_defaults(handler=command_snapshot)

    snapshots = sub.add_parser("snapshots", help="列出状态快照")
    snapshots.add_argument("--state", type=Path, default=STATE_DEFAULT)
    snapshots.set_defaults(handler=command_snapshots)

    rollback = sub.add_parser("rollback", help="回滚到指定快照")
    rollback.add_argument("--snapshot", required=True)
    rollback.add_argument("--state", type=Path, default=STATE_DEFAULT)
    rollback.add_argument("--out-dir", type=Path, default=ROOT / "追踪")
    rollback.set_defaults(handler=command_rollback)

    diff = sub.add_parser("diff", help="比较两个状态文件")
    diff.add_argument("--before", type=Path, required=True)
    diff.add_argument("--after", type=Path, required=True)
    diff.set_defaults(handler=command_diff)

    finalize = sub.add_parser("finalize", help="定稿一章并更新追踪状态")
    finalize.add_argument("--chapter", type=int, required=True)
    finalize.add_argument("--status", choices=("draft", "reviewed", "published"), default="reviewed")
    finalize.add_argument("--word-count", type=int)
    finalize.add_argument("--path")
    finalize.add_argument("--hook")
    finalize.add_argument("--summary")
    finalize.add_argument("--next-promise")
    finalize.add_argument("--state", type=Path, default=STATE_DEFAULT)
    finalize.add_argument("--out-dir", type=Path, default=ROOT / "追踪")
    finalize.set_defaults(handler=command_finalize)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if hasattr(args, "state"):
        args.state = Path(args.state).expanduser().resolve()
    if hasattr(args, "out_dir"):
        args.out_dir = Path(args.out_dir).expanduser().resolve()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
