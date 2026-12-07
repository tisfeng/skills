# Issue 附件交付与补传恢复

仅当 Issue 涉及截图、录屏或日志文件时读取（支持的图片/视频格式及最多 50 个附件限制由 [`submit_issue.py`](../scripts/submit_issue.py) 校验）。

1. 预览前先检查当前对话中与本次 Issue 对应的已脱敏图片、录屏与链接：
   - 已有可用 HTTPS URL：传 `--has-screenshots` 与 `--screenshot '描述' URL`。
   - 需要截图但尚缺（或部分缺图）：传 `--has-screenshots`（及必要时 `--screenshots-incomplete`）保留补图提示；无需求时渲染为 `N/A`。
2. 压缩包或纯文本日志（如 `.zip`/`.log`/`.txt`）无法通过 `gh issue create --attach` 上传：将脱敏后的关键错误摘要写入 `--logs`，如需完整日志包则说明并请用户在 GitHub 网页编辑器拖放上传。
3. 获准新建且持有本地截图或录屏文件时，在 `apply` 阶段传 `--screenshot-file '描述' PATH`（图片带 `#label` 渲染为 Markdown 图像，视频无 `#alt` 渲染为独立 asset URL；全部附件本次上传时无需传 `--screenshots-incomplete`）。
4. 创建后需补传时：保存 `apply` JSON 回执至仓库外临时文件并保留原始非截图参数；在 GitHub 网页编辑器上传取得 `user-attachments` URL（暂不覆盖保存）；用 `--apply-receipt <file>`、全部原非截图参数及 `--screenshot '描述' URL` 运行 `plan` 生成更新后正文，并在 `gh issue edit <number> --repo <owner/repo> --body-file <file>` 前运行 `plan --apply-receipt <file> --verify-issue <number>`（传入上次已验证参数）核对远程无并发编辑后再保存。
5. 保存后以最终参数再次运行 `plan --apply-receipt <file> --verify-issue <number>`，确认 `issue_verification.status == "passed"` 后再交付。

## 部分成功恢复

若 `gh issue create --attach` 部分上传失败，脚本会读回新建 Issue 正文并返回 `uploaded_attachments`、`missing_attachments` 与 `needs_screenshots: true`。恢复时禁止重复新建第二个 Issue，应按第 4 步基于回执补传缺失文件并复验。
