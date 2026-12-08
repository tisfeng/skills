# 发布流程

本仓库通过推送 annotated `vX.Y.Z` tag 触发 GitHub Actions 创建 GitHub Release。Release 标题固定为 `vX.Y.Z`，正文唯一来源为该 tag 中的 `release/changelog/X.Y.Z.md`。

## 请求语义

- “规划版本更新”“检查发布”“预检版本 X.Y.Z”：仅做只读预检并报告，不修改 Git 或 GitHub。
- “实施发布流程”：仅调整发布文档或 workflow，不触发版本发布。
- “发布版本 X.Y.Z”：完整发布授权，覆盖提交、push `main`、创建并 push annotated tag、等待 Release workflow 完成验收及提交 push 发布记录。

## 准备与预检

只读预检核对以下条件后停止并报告：

- 工作树和索引干净，完整 `v<上一版本>..HEAD` 范围已审阅，目标 remote 与 `gh`/GitHub 认证可用。
- 目标版本为稳定 `X.Y.Z`，且目标 tag 与 GitHub Release 均未占用（续办时先核验既有产物身份；网络或权限报错不视为未占用）。
- `release/changelog/X.Y.Z.md` 已按 [Release 说明策略](changelog/README.md) 准备（只读预检报告缺失；正式发布须在冻结候选前补齐）。

## 发布执行

1. 按完整版本范围编写 `release/changelog/X.Y.Z.md`，并运行本仓库全量验证冻结候选。
2. 按 `git-commit` 创建 Angular-style 发布提交并记录完整 SHA；复验远程无漂移后 push `main`，等待该 SHA 的普通 CI 成功。
3. 复验 tag/Release 未占用后，在该发布提交创建并 push annotated `vX.Y.Z` tag（不移动或覆盖已有公开 tag）。
4. 等待 tag workflow 完成，核验三项线上产物：
   - tag peeled SHA 与发布提交一致；
   - GitHub Release 标题等于 `vX.Y.Z`，且正文与该 tag 内 changelog 一致；
   - 固定 tag 的 Skills 隔离安装正常。
5. 补全验证记录，按需在 `docs/histories/` 或提交记录中保留验收结果并 push（记录提交可晚于 tag，不为容纳记录移动 tag）。

## 故障恢复

- **main CI 失败**：停止建 tag；修复后重新验证、提交并 push。
- **公开 tag 校验失败且需改源码**：递进到下一版本号，不移动公开 tag。
- **GitHub Release 阶段失败**：仅恢复 Release 创建或补齐同步，仍使用精确 tag 标题与该 tag 的 changelog（查错/网络失败时不盲目视为不存在）。
- **已有 Release 标题或正文不一致**：不静默覆盖；明确获准后用已核验 changelog 同步并复验。
- **历史补录**：日志提交到当前分支而不移动旧 tag；仅在明确授权后用已提交补录文件回填线上 Release。
- **隔离安装失败**：如实报告缺口，修复后发新版本。
