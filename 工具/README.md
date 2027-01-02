# 工具（零依赖 Python 3）

在仓库根目录运行，只需 Python 3，无第三方包。

| 脚本 | 用途 | 命令 |
|------|------|------|
| `generate_tracking.py` | 从状态 JSON 生成追踪视图 | `python3 工具/generate_tracking.py` |
| `check_outline.py` | 写前守卫：校验细纲契约 | `python3 工具/check_outline.py 细纲/第001章.md --state 追踪/_tracking-state.json` |
| `check_chapter.py` | 写后检查：字数/断章/泄漏/重复/AI腔/标点 | `python3 工具/check_chapter.py 正文/第001章.md` |

状态结构约束见 `schema/tracking-state.schema.json`。回归测试：

```bash
python3 -m unittest discover -s tests -v
```

统一管理入口：

```bash
python3 工具/novel.py init --title "书名" --volume "第一卷"
python3 工具/novel.py validate
python3 工具/novel.py status
python3 工具/novel.py generate
python3 工具/novel.py finalize --chapter 1 --status reviewed --word-count 2300
python3 工具/novel.py migrate
python3 工具/novel.py snapshot --reason "卷首备份"
python3 工具/novel.py snapshots
python3 工具/novel.py rollback --snapshot <snapshot-id>
```

退出码：0 通过（可带警告），1 有阻断项必须先修。

自带示例在 `examples/`，可用来验证脚本：

```bash
python3 工具/check_outline.py examples/示例细纲.md --state 追踪/_tracking-state.json
python3 工具/check_chapter.py examples/示例章节.md --min 100 --max 3000
```
