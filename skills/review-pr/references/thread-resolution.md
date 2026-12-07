# 线程检查、回复与关闭

仅在原 review thread 回复依据后 resolve conversation（不关闭 PR/issue），授权遵循 [入口的模式与授权](../SKILL.md#模式与授权)；只读或禁用评论处理时仅 collect 与报告。脚本不校验语义证据真实性，须由 Agent 逐条阅读评论、回复与准确远程代码判定。

## 收集与判定

已通过 `review_snapshot.py collect` 取得完整 threads/comments/`fingerprint`/`headRefOid` 时直接复用；否则运行：

```bash
python3 "<review-pr-skill-dir>/scripts/review_threads.py" collect --repo OWNER/REPO --pr NUMBER
```

必须评估全部 `isResolved == false` 线程（含 outdated、bot 与有回复线程）。只有以下两类可列入 apply plan：

- `fixed`：当前远程代码已消除原问题，附路径、逻辑/行号与实际验证情况。
- `not_applicable`：代码/需求实质变化使原问题不再存在且无未答复实质追问。

禁止仅凭 `isOutdated`、CI 绿色、作者声称已修、主观不同意、本地未推送修复或 latest-base 本地合并关闭线程；合理、部分合理、需产品决策或证据不足者保持开放并给出建议/问题。

## 回复内容

使用当前请求语言简明说明如何消除或为何不再适用，附修复提交或准确远程代码链接并区分已执行与未执行验证；不得仅写“已解决”或虚构验证。

## Plan 与 apply

用本次收集的真实字段生成 version 2 JSON（禁止猜测 thread ID、SHA 或 fingerprint，`evidence_head` 须等于远程 `headRefOid` 且 `reply_body` 非空）：

```json
{
  "version": 2,
  "repo": "OWNER/REPO",
  "number": 123,
  "id": "PR_ID",
  "headRefOid": "REMOTE_HEAD_SHA",
  "decisions": [{
    "thread_id": "THREAD_ID",
    "fingerprint": "COLLECTED_FINGERPRINT",
    "assessment": "fixed",
    "evidence_head": "REMOTE_HEAD_SHA",
    "evidence": "path:line 的实际远程代码如何消除原问题；相关验证结果",
    "permalink": "评论的实际 URL",
    "reply_body": "已在 <实际提交链接> 修复：<当前逻辑如何消除原问题>。验证：<实际结果或未执行情况>。"
  }]
}
```

按任务授权运行（不要直接修改旧 fingerprint 绕过复核，再次执行前须重新 collect 并确认既有回复仍准确应对全部追问）：

```bash
python3 "<review-pr-skill-dir>/scripts/review_threads.py" apply --plan PLAN.json --allow-reply --allow-resolve
```

- 脚本在每条操作前定向核验 PR 身份/状态/head、线程内容指纹与 `viewerCanResolve`，确认回复状态为 `SUBMITTED` 后再 resolve 并复验；若登录用户已有完全相同 `SUBMITTED` 回复则复用，已关闭线程直接跳过。
- GitHub `resolveReviewThread` 没有 expected-head CAS 且分页非原子事务：若发生异常、head/回复漂移或部分失败（返回非零退出码），保留结果与失败细节并先重新 collect 核实实际状态，不盲目重试或自动 unresolve。apply 后仍须执行最终全量刷新并统计本轮回复数、resolve 数与最终开放线程数。
- 测试禁止访问真实 PR，须使用 fake API 验证守卫与部分失败。
