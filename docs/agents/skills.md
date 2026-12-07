# Skill 源码与发现

宿主规则只表达本项目的验证、history、自动交付、发布和资产边界；Skill 自行维护通用取证、Git 状态保护、执行、恢复和结果校验契约。发现链接、位置约束与 `README` 目录由 [`scripts/validate-skills.py`](../../scripts/validate-skills.py) 校验。

- `skills/` 是由本仓库直接维护并随 tag 发布的唯一公开 Skill 源码（`npx skills` 直接读取，不发布 npm 包）；新增或删除公开 Skill 时同步维护 `.agents/skills/<name> -> ../../skills/<name>` 链接。
- 不向本仓库复制自身 Skill 或创建消费方 lock；下游的 lock、来源选择与哈希属于消费方治理。
- 本仓库任务使用当前 checkout 的 Skill 源码；同名全局 Skill 并存时核对实际加载路径，运行时未刷新时重启 Agent。
- 修改 Skill 行为、脚本、必需资源或依赖时同步源码、相关测试和必要文档；验证范围见 [`build-and-test.md`](build-and-test.md#本仓库验证)。
- 发布 tag 不自动授权 GitHub Release、push 或用户全局安装；这些外部动作仍需明确要求。
