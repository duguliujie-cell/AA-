#!/usr/bin/env python3
"""细纲契约校验（写前守卫）。零依赖，仅用 Python 3 标准库。

用法:
    python3 工具/check_outline.py 细纲/第001章.md
    python3 工具/check_outline.py 细纲/第001章.md --state 追踪/_tracking-state.json

阻断（退出码 1）：缺必填项、情节点少于 3 个、字数目标不是数字、
细纲引用的伏笔编号在状态文件里不存在。
警告（退出码 0）：爽点/钩子写得太笼统等。
"""
import argparse
import json
import re
import sys
from pathlib import Path

REQUIRED = ["本章功能", "出场角色", "情节点", "爽点", "章末钩子", "字数目标", "触碰伏笔"]


def section(text: str, name: str) -> str:
    """取某个标题/字段后面的内容，直到下一个同级标题。"""
    m = re.search(rf"^#{{1,4}}\s*{re.escape(name)}\s*$", text, re.M)
    if m:
        rest = text[m.end():]
        nxt = re.search(r"^#{1,4}\s", rest, re.M)
        return rest[: nxt.start()] if nxt else rest
    m = re.search(rf"{re.escape(name)}[：:]\s*(.+)", text)
    return m.group(1).strip() if m else ""


def main() -> None:
    ap = argparse.ArgumentParser(description="校验细纲契约")
    ap.add_argument("outline", help="细纲文件路径")
    ap.add_argument("--state", default=None, help="可选：_tracking-state.json 路径，校验伏笔编号")
    args = ap.parse_args()

    path = Path(args.outline)
    if not path.exists():
        print(f"阻断：细纲文件不存在 {path}（缺细纲不许开写）")
        sys.exit(1)
    text = path.read_text(encoding="utf-8")
    blocks, warns = [], []

    for name in REQUIRED:
        if not section(text, name).strip():
            blocks.append(f"缺必填项：{name}")

    points = [ln for ln in section(text, "情节点").splitlines() if re.match(r"\s*(?:[-*]|\d+[.、])\s*\S", ln)]
    if section(text, "情节点").strip() and len(points) < 3:
        blocks.append(f"情节点只有 {len(points)} 个，至少 3 个（起、承/转、钩）")

    target = section(text, "字数目标")
    if target.strip() and not re.search(r"\d{3,5}", target):
        blocks.append("字数目标必须是具体数字，如 2300")

    hook = section(text, "章末钩子").strip()
    if hook and len(hook) < 8:
        warns.append("章末钩子太笼统，写清读者为什么必须点下一章")

    touched = re.findall(r"F\d{2,}", section(text, "触碰伏笔"))
    if args.state:
        try:
            state = json.loads(Path(args.state).read_text(encoding="utf-8"))
        except Exception as e:
            blocks.append(f"状态文件读不了：{e}（状态异常先修复再开写）")
            state = {}
        known = {f.get("id") for f in state.get("foreshadowing", [])}
        for fid in touched:
            if fid not in known:
                blocks.append(f"细纲引用的伏笔 {fid} 不在状态文件中")

    for b in blocks:
        print(f"阻断：{b}")
    for w in warns:
        print(f"警告：{w}")
    if blocks:
        print(f"结果：不通过（{len(blocks)} 个阻断），补齐细纲再开写。")
        sys.exit(1)
    print("结果：通过，可以开写。" + (f"（{len(warns)} 个警告）" if warns else ""))


if __name__ == "__main__":
    main()
