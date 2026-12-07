# Commit/range 只读快照

仅在审查 commit 或 range 时读取。`<review-skill-dir>` 指实际加载的本 Skill 目录。

## 收集

按输入选择一条只读命令（`merge commit` 须指定 `--parent <1-based>`；`--path` 可重复但仅接受字面相对路径，PR 编排器可传入 `--range '<base-sha>...<remote-head-sha>'`）：

```bash
python3 "<review-skill-dir>/scripts/collect_review_snapshot.py" --repo <repo-root> --commit <ref>
python3 "<review-skill-dir>/scripts/collect_review_snapshot.py" --repo <repo-root> --range '<A>..<B>'
python3 "<review-skill-dir>/scripts/collect_review_snapshot.py" --repo <repo-root> --range '<A>...<B>'
```

核对 `schema_version: 1`、冻结端点与 `fingerprint`，完整审查 `changes` 与 `patch`；遇缺失对象、parent 歧义或多重 merge-base 时停止，不静默选基线。helper 不可用时用等价只读 Git 命令冻结端点并完整读取 diff（不以摘要或失败输出充当完整证据）。

## 分页与完整性

默认单页上限为 24000 字符；大快照可通过 `--patch-offset` / `--patch-chars` 与 `--changes-offset` / `--changes-limit` 分页（续读 patch 时可传 `--changes-limit 0` 跳过重复文件清单），分页期间不传 `--expected-fingerprint`。只有各页 `fingerprint` 与 `patch.sha256` 一致且区间连续覆盖 `[0, total_chars)` 才算读完；`patch.complete` 仅表示单页包含完整 patch。二进制 patch、删除、rename 与 mode 变化均属证据，语义/视觉受限时明确说明。

## 复验与验证归属

结论前以原输入、parent 及 `--path` 参数再次传入 `--expected-fingerprint <initial-fingerprint>`：`state: unchanged` 可复用原审查，`changed` 则检查增量（分支引用随最新解析更新，固定 SHA 不随 `HEAD` 移动；补读历史源码用 `git show <frozen-sha>:<path>`）。

运行当前 checkout 测试前须证明相关源码、测试及配置匹配所审查提交，否则不得归属给该提交；检查历史提交空白错误使用 `git diff --check <base-sha> <target-sha>`（不可用裸 `git diff --check`）。
