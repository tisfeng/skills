# 支持 PR 验证截图与录屏

- 状态：completed
- 创建日期：2026-12-05
- 负责人：Codex
- 关联 Issue/PR：[Easydict #1434](https://github.com/tisfeng/Easydict/pull/1434)（案例）

## 执行上下文

- **Agent Name:** `Codex`
- **Model:** `GPT-6`
- **Environment:** `macOS 27.2.1 / Xcode 27.2 (27B52)`

## 背景

截图能展示划词窗口的几个状态，录屏能验证窗口两次上移、固定顶边和继续滚动的时间顺序。
现有 `submit-pr` 只处理截图，但 GitHub CLI 允许同时上传图片和视频。

## 目标与范围

- 目标结果：按验收场景选择既有的脱敏截图或录屏，支持文件与 URL 输入和补传复验。
- 允许修改路径：`skills/submit-pr/`，以及本任务的 plan 和 history。
- 同任务 history：`docs/histories/2026-12/2026-12-05-submit-pr-verification-media.md`
- 用户限制：保留截图调用和 PR 身份、head 与正文核对。
- 非目标：修改 Easydict、创建远程 PR 或发布技能。
- 验收标准：覆盖纯截图、纯视频、混合附件和部分成功后的补传，验证 GitHub 播放器所需正文格式。

## 工作计划

1. 核对 GitHub CLI 的图片、视频及部分上传契约。
2. 扩展输入、固定模板、附件读回和补传规则，更新相应测试。
3. 执行仓库验证和代码审查，归档记录并本地提交。

## 风险与决策

- 当前工作树以快进方式同步到包含现有截图上传修复的 `origin/main`。
- 用独立段落中的 GitHub 视频附件 URL 触发播放器。保留截图的 Markdown 和旧回执兼容性。
- 补传继续冻结原 PR 身份、head 和附件区域以外的正文。

## 进度

- [x] 核对 GitHub CLI 附件契约并同步基线。
- [x] 更新技能、脚本和测试。
- [x] 验证并审查最终变更。

## 验证

- `submit-pr` 38 项测试和跨项目安装 3 项测试通过，Skill 校验、Python 编译检查及
  `git diff --check` 通过。
- 模拟 GitHub CLI 覆盖图片、视频、混合上传、部分失败、重试和补传前后回读，并断言播放器所需
  独占段落的 URL 格式。本轮没有线上上传或浏览器实播。
- 审查了上传参数、按顺序核对上传结果、旧回执兼容和补传正文保护，无待修复问题。

## 完成条件

- 验证和审查通过，归档计划并同任务 history 一并提交。
