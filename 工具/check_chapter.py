#!/usr/bin/env python3
"""写后自动检查。零依赖，仅用 Python 3 标准库。

用法:
    python3 工具/check_chapter.py 正文/第001章.md
    python3 工具/check_chapter.py 正文/第001章.md --min 2000 --max 2800

阻断（退出码 1）：半截断章、大纲词泄漏进正文、字数严重偏离。
警告（退出码 0）：重复句、常见 AI 腔词、标点不规范。
检查只是守卫，不代替作者判断；警告可以保留，但要心里有数。
"""
import argparse
import re
import sys
from collections import Counter
from pathlib import Path

OUTLINE_LEAKS = ["细纲", "情节点", "爽点设计", "章末钩子", "本章功能", "下一章承诺", "作者真相", "读者已知"]
AI_CLICHES = ["不禁", "仿佛", "宛如", "心中一震", "嘴角勾起", "眼中闪过一丝", "深吸一口气", "缓缓说道", "与此同时", "值得一提的是", "总而言之", "不由自主地"]


def main() -> None:
    ap = argparse.ArgumentParser(description="章节写后检查")
    ap.add_argument("chapter", help="正文文件路径")
    ap.add_argument("--min", type=int, default=1800, help="最少中文字数")
    ap.add_argument("--max", type=int, default=3200, help="最多中文字数")
    args = ap.parse_args()

    path = Path(args.chapter)
    if not path.exists():
        print(f"阻断：正文文件不存在 {path}")
        sys.exit(1)
    text = path.read_text(encoding="utf-8")
    body = re.sub(r"^#.*$", "", text, flags=re.M)  # 去掉标题行
    blocks, warns = [], []

    # 字数
    count = len(re.findall(r"[一-鿿]", body))
    if count < args.min or count > args.max:
        blocks.append(f"中文字数 {count}，不在 {args.min}–{args.max} 区间")
    else:
        print(f"字数：{count}（达标）")

    # 半截断章：正文以未完结的句子结尾
    tail = body.strip()
    if tail and tail[-1] not in "。！？…」』”’）】":
        blocks.append(f"疑似半截断章：正文结尾是「…{tail[-15:]}」，没有正常收束标点")
    if tail.count("「") != tail.count("」") or tail.count("“") != tail.count("”"):
        warns.append("引号不配对，检查对话是否写完")

    # 大纲词泄漏
    for w in OUTLINE_LEAKS:
        if w in body:
            blocks.append(f"大纲词泄漏进正文：「{w}」")
    if re.search(r"\bF\d{2,}\b", body):
        blocks.append("伏笔编号（如 F001）泄漏进正文")

    # 重复句
    sentences = [s.strip() for s in re.split(r"[。！？\n]", body) if len(s.strip()) >= 10]
    for sent, n in Counter(sentences).items():
        if n > 1:
            warns.append(f"重复句出现 {n} 次：「{sent[:30]}…」")

    # AI 腔词频
    for w in AI_CLICHES:
        n = body.count(w)
        if n >= 3:
            warns.append(f"AI 腔词「{w}」出现 {n} 次，考虑替换或删减")

    # 标点规范：中文正文里混入半角标点
    half = re.findall(r"[一-鿿][,.!?;:]", body)
    if half:
        warns.append(f"半角标点混入中文正文 {len(half)} 处，改成全角")
    if re.search(r"。{2,}|，，|！！！", body):
        warns.append("连续重复标点，检查是否手误")

    for b in blocks:
        print(f"阻断：{b}")
    for w in warns:
        print(f"警告：{w}")
    if blocks:
        print(f"结果：不通过（{len(blocks)} 个阻断、{len(warns)} 个警告），先修阻断项。")
        sys.exit(1)
    print("结果：通过。" + (f"（{len(warns)} 个警告，可酌情处理）" if warns else "无警告。"))


if __name__ == "__main__":
    main()
