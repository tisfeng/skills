# 完整快照的分页、复用与差量传输

仅改变本地证据传输（小 PR 可直接用 JSON 输出），不授权 Git 准备、远程 mutation 或未获准的临时文件写入。

## 初始采集和分页

需分页或复用元数据时，在获准任务临时目录选择尚不存在的文件（0600 独占写入）：

```bash
python3 "<review-pr-skill-dir>/scripts/review_snapshot.py" collect \
  --repo OWNER/REPO --pr NUMBER --snapshot-out <task-temp>/initial.json --page-chars 24000
```

先核对返回身份与 `storage_sha256`，再按 `page.next_offset` 只读续页（输出截断时缩小 `--chars`）：

```bash
python3 "<review-pr-skill-dir>/scripts/review_snapshot.py" page \
  --snapshot-file <task-temp>/initial.json --expected-storage-sha256 <storage-sha256> \
  --offset <next-offset> --chars 24000
```

只有各页 `page.sha256` 一致、长度一致且连续覆盖 `[0, total_chars)` 才算读完（`complete` 仅表示单页覆盖整份报告）；不可凭存储成功或 `summary` 声称已完成语义审查。

## 复用准备元数据

已完整接受初始快照时，准备 helper 可复用其元数据减少 `gh pr view`（仍强制实时 fetch、检查 head/base 与本地状态）：

```bash
bash "<review-pr-skill-dir>/scripts/prepare-pr-branch.sh" \
  --expected-head <remote-head-sha> --json \
  --snapshot-file <task-temp>/initial.json --snapshot-sha256 <storage-sha256> \
  OWNER/REPO#NUMBER
```

须传明确 `OWNER/REPO#NUMBER` 且文件和哈希成对传入；身份/head 不匹配或损坏时停止并重新采集，不要去掉守卫重试（内部比较对 GitHub owner/repo 忽略大小写，对分支、SHA 和文件哈希精确比较）。

## 最终刷新与线程差量

初始快照完整且自身上下文未丢失时，可为 `refresh` 追加 `--previous-snapshot <task-temp>/initial.json --previous-storage-sha256 <initial-storage-sha256> --snapshot-out <task-temp>/refresh-1.json`（同时传全部 expected fingerprint 与 base 名称/SHA；每次刷新写新完整文件，问题来源沿用见 [问题背景与功能核对](problem-review.md)）。

- `threads_delta` / `context_delta`：分别返回 `changed`（完整变更条目）、`removed_ids` 与当前全量 `index`；须对照映射逐项复核变更与移除（线程消失不等于本轮已 resolve，旧问题 ID 与覆盖限制继续保留）。
- head 变化或发生 `evidence_reset`（文件损坏/与 expected 不一致）时返回全量 sections，须完整重读并重建覆盖；base 变化通过 `changed_fields` 中的 `"base"`（未传 base 参数时 `base_comparison: not_provided` 不代表未变）触发增量复核。
