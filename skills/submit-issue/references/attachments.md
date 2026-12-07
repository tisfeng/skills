# Issue 附件交付与补传恢复

仅当 Issue 涉及截图、录屏或日志文件时读取（支持的图片/视频格式及最多 50 个附件限制由 [`submit_issue.py`](../scripts/submit_issue.py) 校验）。

1. 预览前先检查当前对话中与本次 Issue 对应的已脱敏图片、录屏与链接：
   - 已有可用 HTTPS URL：传 `--has-screenshots` 与 `--screenshot '描述' URL`。
   - 需要截图但尚缺（或部分缺图）：传 `--has-screenshots`（及必要时 `--screenshots-incomplete`）保留补图提示；无需求时渲染为 `N/A`。
2. 压缩包或纯文本日志（如 `.zip`/`.log`/`.txt`）无法通过 `gh issue create --attach` 上传：将脱敏后的关键错误摘要写入 `--logs`，如需完整日志包则说明并请用户在 GitHub 网页编辑器拖放上传。
3. 获准新建且持有本地截图或录屏文件时，在 `apply` 阶段传 `--screenshot-file '描述' PATH`。
4. **建后补传与部分失败恢复**：若需要建后补充或 `gh issue create --attach` 部分失败（脚本返回 `issue_url` 与 `attachment_warning`），禁止重复新建第二个 Issue；先 `gh issue view` 确认当前正文，在 GitHub 网页上传附件取得 URL 后，用 `gh issue edit <number> --repo <owner/repo> --body-file <file>` 更新正文并确认页面渲染正常。
