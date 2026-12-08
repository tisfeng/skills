# Skill 源码与发现

宿主规则只约定本仓库的验证、计划与历史记录、自动提交、发布和资产边界；通用取证、Git 状态保护、执行与恢复契约由各 Skill 自行维护。发现链接与 `README` 目录由 [`scripts/validate-skills.py`](../../scripts/validate-skills.py) 校验。

- `skills/` 是唯一公开并随 tag 发布的 Skill 源码（`npx skills` 直接读取，不发布 npm 包）；增删 Skill 时同步维护 `.agents/skills/<name> -> ../../skills/<name>` 软链。
- 不向本仓库安装自身 Skill 或提交消费方 lock 文件；消费方的 lock、来源选择与哈希属下游治理。
- 本仓库任务直接使用当前 checkout 下的 Skill 源码；与全局安装同名 Skill 并存时，核对实际加载路径。
- 修改 Skill 行为、脚本、必需资源或依赖时，同步更新受影响的测试与文档，并按 [`build-and-test.md`](build-and-test.md#本仓库验证) 验证。
