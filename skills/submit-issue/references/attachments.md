# Issue 附件交付与补传恢复

仅当 Issue 涉及截图、录屏或日志文件，需要复用已有链接、通过 CLI 上传附件，或创建后补传恢复时读取。

1. 生成预览前，先检查当前对话中的图片、录屏、链接和本地产物，确认其与本次 Issue 对应且可访问。
   - 已有可用 HTTPS 图片 URL 时，传入 `--has-screenshots` 与 `--screenshot '描述' URL`。
   - 确认需要截图但尚未取得可用 URL（或仍有缺图）时，传入 `--has-screenshots`（及必要时的
     `--screenshots-incomplete`），由模板保留补图提示。
   - 无截图需求时，截图区域自动渲染为 `N/A`。
2. `gh issue create --attach` 只支持图片（`.png`、`.jpg`、`.jpeg`、`.gif`、`.webp`、`.svg`）和视频
   （`.mp4`、`.mov`、`.webm`），单次最多 50 个文件。
   - 压缩包或纯文本日志（如 `.zip`、`.tar`、`.gz`、`.log`、`.txt`）不能通过 `gh` CLI 上传：
     将脱敏后的关键错误摘要写入 `--logs`（或相关上下文），若确需完整日志包，在 `logs` 字段说明
     并提示用户在 GitHub Issue 网页编辑器中拖放上传 `.zip`。
3. 获准新建且持有本地截图或录屏文件时，可在 `apply` 阶段传入 `--screenshot-file '描述' PATH`：
   - 图片文件会以 `<staged-path>#<label>` 传入 `gh issue create --attach`，在正文末尾生成
     `![<label>](https://github.com/user-attachments/assets/...)`。
   - 视频文件会以 `<staged-path>`（不带 `#alt`）传入 `gh issue create --attach`，在正文末尾生成
     独立的 GitHub asset URL。
   - 全部本地媒体文件都在本次上传时无需再加 `--screenshots-incomplete`；仍有缺图时保留该标记。
4. 需要在创建后补传截图时：
   - 先用 `apply` 创建并验证 Issue，将输出的 JSON 回执保存至仓库外的临时任务文件，同时保留本轮
     非截图字段参数。
   - 通过 GitHub 网页 Issue 编辑器上传附件取得 `https://github.com/user-attachments/assets/...`
     URL，暂不直接覆盖保存；或先读回远程正文，确认无并发编辑。
   - 使用原始 `--apply-receipt <file>` 与全部原始非截图参数，加上新的 `--screenshot '描述' URL` 运行
     `plan` 生成更新后正文（helper 会校验 `non_screenshot_sha256`、标题、类型与标签未漂移）。
   - 用 `gh issue edit <number> --repo <owner/repo> --body-file <file>` 更新正文前，先执行一次
     `plan --apply-receipt <file> --verify-issue <number>`（传入上次已验证参数）核对远程未发生并发
     编辑；发现并发编辑时停止保存。
5. 更新完成后，使用最终截图参数运行同一个 `plan --apply-receipt <file> --verify-issue <number>`
   命令进行只读复验，确认 `issue_verification.status == "passed"` 后再报告最终结果。

## 部分成功与重试恢复

若 `gh issue create --attach` 出现部分附件上传失败，命令可能返回非零退出码但仍在 stdout 输出新建
Issue URL。helper 会读回该 Issue 正文，记录已成功匹配的 `uploaded_attachments` 和尚未上传的
`missing_attachments`，并设置 `needs_screenshots: true`。恢复时不得重复创建第二个 Issue，而应按
第 4 步基于回执补传缺失文件并复验。
