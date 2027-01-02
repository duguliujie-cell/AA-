#!/usr/bin/env python3
"""从追踪/_tracking-state.json 生成追踪视图。零依赖，仅用 Python 3 标准库。

用法（在仓库根目录）:
    python3 工具/generate_tracking.py
    python3 工具/generate_tracking.py --state 追踪/_tracking-state.json --out-dir 追踪

原则：_tracking-state.json 是唯一数据源；生成的 .md 禁止手改，
改状态先改 JSON，再重新运行本脚本。
"""
import argparse
import json
import re
import sys
from pathlib import Path

HEADER = "<!-- 由 工具/generate_tracking.py 从 _tracking-state.json 生成，禁止手改。 -->\n\n"


def load_state(path: Path) -> dict:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"找不到状态文件: {path}")
    except json.JSONDecodeError as e:
        sys.exit(f"状态文件不是合法 JSON: {e}")
    # 基本校验：顶层结构、编号唯一、伏笔回收章不早于埋设章
    required = ("project", "characters", "foreshadowing", "timeline")
    missing = [key for key in required if key not in state]
    if missing:
        sys.exit(f"状态文件缺少顶层字段: {', '.join(missing)}")
    if not isinstance(state.get("project"), dict):
        sys.exit("project 必须是对象")
    project = state["project"]
    for field in ("title", "current_chapter", "current_volume", "story_time"):
        if field not in project:
            sys.exit(f"project 缺少字段: {field}")
    if not isinstance(project["title"], str) or not project["title"].strip():
        sys.exit("project.title 必须是非空字符串")
    if not isinstance(project["current_chapter"], int) or isinstance(project["current_chapter"], bool) or project["current_chapter"] < 0:
        sys.exit("project.current_chapter 必须是大于等于 0 的整数")
    for field in ("current_volume", "story_time"):
        if not isinstance(project[field], str) or not project[field].strip():
            sys.exit(f"project.{field} 必须是非空字符串")
    if not isinstance(state.get("timeline"), dict):
        sys.exit("timeline 必须是对象")
    for key in ("characters", "foreshadowing"):
        if not isinstance(state.get(key), list):
            sys.exit(f"{key} 必须是数组")
    for key, required_fields in (
        ("characters", ("id", "name")),
        ("foreshadowing", ("id", "content", "planted_chapter", "status")),
    ):
        ids = []
        for item in state.get(key, []):
            if not isinstance(item, dict):
                sys.exit(f"{key} 的条目必须是对象")
            missing_fields = [field for field in required_fields if field not in item]
            if missing_fields:
                sys.exit(f"{key} 条目缺少字段: {', '.join(missing_fields)}")
            prefix = "C" if key == "characters" else "F"
            if not isinstance(item["id"], str) or not re.fullmatch(rf"^{prefix}[0-9]{{3,}}$", item["id"]):
                sys.exit(f"{key} 的编号格式无效: {item['id']}")
            if key == "characters":
                if not isinstance(item["name"], str) or not item["name"].strip():
                    sys.exit("characters.name 必须是非空字符串")
            else:
                if not isinstance(item["content"], str) or not item["content"].strip():
                    sys.exit("foreshadowing.content 必须是非空字符串")
                if item["status"] not in ("active", "resolved", "dropped"):
                    sys.exit(f"伏笔 {item['id']} 的状态无效: {item['status']}")
                if "priority" in item and item["priority"] not in ("低", "中", "高"):
                    sys.exit(f"伏笔 {item['id']} 的优先级无效: {item['priority']}")
                planted = item["planted_chapter"]
                if planted is not None and (not isinstance(planted, int) or isinstance(planted, bool) or planted < 1):
                    sys.exit(f"伏笔 {item['id']} 的埋设章必须是正整数或 null")
                reveal = item.get("reveal_chapter")
                if reveal is not None:
                    if not isinstance(reveal, int) or isinstance(reveal, bool) or reveal < 1:
                        sys.exit(f"伏笔 {item['id']} 的回收章必须是正整数或 null")
                    if planted is not None and reveal < planted:
                        sys.exit(f"伏笔 {item['id']} 回收章({reveal})早于埋设章({planted})")
            ids.append(item.get("id"))
        if len(ids) != len(set(ids)):
            sys.exit(f"{key} 中存在重复编号: {ids}")
    timeline = state["timeline"]
    for key in ("author_truth", "reader_known"):
        if not isinstance(timeline.get(key), list):
            sys.exit(f"timeline.{key} 必须是数组")
    for key, required_fields in (
        ("author_truth", ("id", "content")),
        ("reader_known", ("id", "content", "known_since_chapter")),
    ):
        ids = []
        for item in timeline.get(key, []):
            if not isinstance(item, dict):
                sys.exit(f"timeline.{key} 的条目必须是对象")
            missing_fields = [field for field in required_fields if field not in item]
            if missing_fields:
                sys.exit(f"timeline.{key} 条目缺少字段: {', '.join(missing_fields)}")
            prefix = "T" if key == "author_truth" else "K"
            if not isinstance(item["id"], str) or not re.fullmatch(rf"^{prefix}[0-9]{{3,}}$", item["id"]):
                sys.exit(f"timeline.{key} 的编号格式无效: {item['id']}")
            if not isinstance(item["content"], str) or not item["content"].strip():
                sys.exit(f"timeline.{key}.content 必须是非空字符串")
            if key == "reader_known":
                known = item["known_since_chapter"]
                if not isinstance(known, int) or isinstance(known, bool) or known < 1:
                    sys.exit(f"timeline.reader_known {item['id']} 的章节必须是正整数")
            else:
                reveal = item.get("reveal_chapter")
                if reveal is not None:
                    if not isinstance(reveal, int) or isinstance(reveal, bool) or reveal < 1:
                        sys.exit(f"timeline.author_truth {item['id']} 的揭示章必须是正整数或 null")
            ids.append(item.get("id"))
        if len(ids) != len(set(ids)):
            sys.exit(f"timeline.{key} 中存在重复编号: {ids}")
    if "chapter_log" in state:
        if not isinstance(state["chapter_log"], list):
            sys.exit("chapter_log 必须是数组")
        chapter_ids = []
        for item in state["chapter_log"]:
            if not isinstance(item, dict):
                sys.exit("chapter_log 的条目必须是对象")
            for field in ("chapter", "status"):
                if field not in item:
                    sys.exit(f"chapter_log 条目缺少字段: {field}")
            if not isinstance(item["chapter"], int) or isinstance(item["chapter"], bool) or item["chapter"] < 1:
                sys.exit("chapter_log.chapter 必须是正整数")
            if item["status"] not in ("draft", "reviewed", "published"):
                sys.exit(f"chapter_log 第{item['chapter']}章的状态无效: {item['status']}")
            chapter_ids.append(item["chapter"])
        if len(chapter_ids) != len(set(chapter_ids)):
            sys.exit("chapter_log 中存在重复章节")
    for f in state.get("foreshadowing", []):
        planted, reveal = f.get("planted_chapter"), f.get("reveal_chapter")
        if planted is not None and reveal is not None and reveal < planted:
            sys.exit(f"伏笔 {f.get('id')} 回收章({reveal})早于埋设章({planted})")
    return state


def render_context(s: dict) -> str:
    p = s.get("project", {})
    lines = [HEADER, "# 上下文状态卡\n", "## 当前位置"]
    lines.append(f"- 当前章：第{p.get('current_chapter', '?')}章　卷：{p.get('current_volume', '未定')}　故事时间：{p.get('story_time', '未定')}")
    lines += ["", "## 长期约束"]
    lines += [f"- {c}" for c in s.get("long_term_constraints", [])] or ["- （无）"]
    lines += ["", "## 活跃伏笔"]
    active = [f for f in s.get("foreshadowing", []) if f.get("status") == "active"]
    lines += [
        f"- {f['id']}｜{f['content']}｜埋第{f.get('planted_chapter', '?')}章｜计划第{f.get('reveal_chapter', '?')}章回收｜{f.get('priority', '中')}"
        for f in active
    ] or ["- （无）"]
    lines += ["", "## 下一章承诺", s.get("next_chapter_promise") or "（未定，写细纲前先补）"]
    lines += ["", "## 连贯性风险"]
    lines += [f"- {r}" for r in s.get("risks", [])] or ["- （无）"]
    return "\n".join(lines) + "\n"


def render_foreshadowing(s: dict) -> str:
    lines = [HEADER, "# 伏笔清单\n"]
    for status, title in (("active", "活跃"), ("resolved", "已回收"), ("dropped", "已放弃")):
        items = [f for f in s.get("foreshadowing", []) if f.get("status") == status]
        lines.append(f"## {title}")
        lines += [
            f"- {f['id']}｜{f['content']}｜埋第{f.get('planted_chapter', '?')}章｜计划第{f.get('reveal_chapter', '?')}章回收｜优先级：{f.get('priority', '中')}"
            for f in items
        ] or ["- （无）"]
        lines.append("")
    return "\n".join(lines)


def render_characters(s: dict) -> str:
    lines = [HEADER, "# 角色状态\n"]
    for c in s.get("characters", []):
        lines.append(f"## {c.get('id', '')} {c.get('name', '未命名')}")
        lines.append(f"- 状态：{c.get('status', '未定')}　位置：{c.get('location', '未定')}")
        lines.append(f"- 当前目标：{c.get('goal', '未定')}")
        known = c.get("known_facts", [])
        lines.append(f"- 已知信息：{'；'.join(known) if known else '（无）'}")
        lines.append("")
    return "\n".join(lines) if s.get("characters") else HEADER + "# 角色状态\n\n（暂无角色，先在 _tracking-state.json 里添加）\n"


def render_author_truth(s: dict) -> str:
    lines = [HEADER, "# 作者真相（读者尚未知晓，禁止提前写进正文）\n"]
    items = s.get("timeline", {}).get("author_truth", [])
    lines += [
        f"- {t['id']}｜{t['content']}｜计划第{t.get('reveal_chapter', '?')}章揭示｜状态：{t.get('status', '未揭示')}"
        for t in items
    ] or ["- （无）"]
    return "\n".join(lines) + "\n"


def render_reader_known(s: dict) -> str:
    lines = [HEADER, "# 读者已知（正文可以自由引用）\n"]
    items = s.get("timeline", {}).get("reader_known", [])
    lines += [
        f"- {t['id']}｜{t['content']}｜读者自第{t.get('known_since_chapter', '?')}章起知晓"
        for t in items
    ] or ["- （无）"]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="从 _tracking-state.json 生成追踪视图")
    ap.add_argument("--state", default="追踪/_tracking-state.json")
    ap.add_argument("--out-dir", default="追踪")
    args = ap.parse_args()
    state = load_state(Path(args.state))
    out = Path(args.out_dir)
    (out / "时间线").mkdir(parents=True, exist_ok=True)
    outputs = {
        out / "上下文.md": render_context(state),
        out / "伏笔.md": render_foreshadowing(state),
        out / "角色状态.md": render_characters(state),
        out / "时间线" / "作者真相.md": render_author_truth(state),
        out / "时间线" / "读者已知.md": render_reader_known(state),
    }
    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8")
        print(f"已生成 {path}")


if __name__ == "__main__":
    main()
