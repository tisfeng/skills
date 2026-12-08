# GitHub Release 说明

每个发布版本必须提供 `release/changelog/X.Y.Z.md`（不带 `v`），作为 GitHub Release 正文的唯一来源。

## 内容规范

- 以 `## 更新内容` 开头，用中文列出主要结果（默认 1–3 条，同类合并）；每条以“新增、修复、优化、补齐”等动词开头，简明写清变化即可（不兼容变更须说明影响与操作）。
- 省略实现步骤、校验过程、无变化声明、提交清单、CI 日志与 plan/history 内容。
- 末尾保留 `**Full Changelog**: https://github.com/tisfeng/skills/compare/v<prev>...vX.Y.Z`。
- 不在正文重复版本标题（GitHub Release 标题固定为 `vX.Y.Z`）。

示例（参考已发布的 `0.7.1.md`）：

```markdown
## 更新内容

- 统一使用版本 changelog 生成 GitHub Release，并校验正文一致性。
- 补齐 v0.6.2、v0.6.3 和 v0.7.0 的更新日志。

**Full Changelog**: https://github.com/tisfeng/skills/compare/v0.7.0...v0.7.1
```

## 校验与历史补录

- Release workflow 由 `.github/workflows/` 校验日志存在、非空且比较链接指向当前 tag，并核对创建后的 Release 标题与全文。
- 既有历史文件保留原貌；补录历史文件仅提交到当前分支而不改写旧 tag，线上正文回填边界见 [发布流程](../README.md)。
