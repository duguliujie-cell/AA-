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
    # 基本校验：编号唯一、伏笔回收章不早于埋设章
    for key in ("characters", "foreshadowing"):
        ids = [x.get("id") for x in state.get(key, [])]
        if len(ids) != len(set(ids)):
            sys.exit(f"{key} 中存在重复编号: {ids}")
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
