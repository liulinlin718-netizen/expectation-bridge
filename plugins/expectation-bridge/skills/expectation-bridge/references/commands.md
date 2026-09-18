# 控制器命令

Python 3.10+，仅标准库。`<plugin-root>` 是 SKILL.md 所在技能目录的上两级目录，运行时使用其绝对路径。

```text
python "<plugin-root>/scripts/expectation.py" activate
python "<plugin-root>/scripts/expectation.py" status
python "<plugin-root>/scripts/expectation.py" record --input "<temporary-json-file>"
python "<plugin-root>/scripts/expectation.py" finish --input "<temporary-json-file>"
python "<plugin-root>/scripts/expectation.py" off
python "<plugin-root>/scripts/expectation.py" panel
python "<plugin-root>/scripts/expectation.py" doctor
```

`doctor` 的 `automatic_hooks.status: not_checked` 表示没有读取宿主信任状态；有 `CODEX_THREAD_ID` 只证明本次命令收到该变量，不证明自动 hook 的身份传递。若显式调用正常而自动记录没有变化，在同一 Codex CLI profile 的 `/hooks` 审阅四条预期桥 hook。安装和 enabled 不等于 trusted。缺少真实独立任务身份时保持显式调用，不能用 session_id 代替；不要绕过宿主信任审阅。

参数 `--data-dir PATH` 与 `--thread ID` 位于子命令之前。实际对话由 `CODEX_THREAD_ID` 自动识别；`CODEX_SESSION_ID`、目录和父任务 ID 不能替代。`--thread` 仅用于独立演示或测试。

控制命令返回实际数据目录；诊断时可运行 `doctor`。0.3.1 默认 `~/.expectation-bridge`（Windows 为 `%USERPROFILE%\.expectation-bridge`），独立于临时目录、插件缓存与 Codex profile。`EXPECTATION_BRIDGE_DATA` 可指定持久目录的绝对路径；若用 `--data-dir` 覆盖，CLI、面板与 hooks 必须指向同一目录。插件不修改全局环境。

旧临时记录可用 `migrate --from <旧数据目录>` 预览，已有升级／恢复请求授权复制时加 `--apply` 执行。迁移无需对话 ID，不删除源文件、不覆盖目标已有的不同记录；逐项冲突或无效记录返回退出码 2，已复制项重试不会重复覆盖。迁移前暂停旧插件写入。旧回合活动绑定会清除，其余预期、版本、历史、完成证据和启用开关保留。`status` 的 `storage.legacy_records_available` 为真时，应说明可迁移旧记录，不能把新位置的空状态误报为旧记录不存在。已经清理的临时文件无法恢复。

## 输入 JSON

在允许的临时目录写 UTF-8 JSON 后传入文件路径，不将用户文本拼进 shell 命令。

```json
{
  "task_id": "login-fix",
  "title": "修复登录故障",
  "expectation": {
    "outcome": "恢复登录",
    "scope": "当前登录故障",
    "depth": "修复并完成相关验证",
    "evidence": ["用户明确要求修复当前登录故障并完成相关验证"],
    "unresolved": []
  },
  "clarification": null,
  "plan": [
    {"id": "locate", "label": "定位", "status": "completed"},
    {"id": "fix", "label": "修复", "status": "in_progress"},
    {"id": "verify", "label": "验证", "status": "pending"}
  ],
  "forecast": {"min_seconds": 480, "max_seconds": 900, "basis": "原计划涉及局部修复与相关验证，定位已完成"},
  "reason": "首次粗估"
}
```

示例数字不是通用估时。`forecast` 是从该任务首次 `record` 起算的总经过时间区间；同一任务重估保留起点，首次记录前的规划不计入，之后等待计入。没有依据时设为 `null`。

- **预期不明确：** 不知道的字段留空，`unresolved` 写关键歧义，`clarification` 为 `{"question":"一个范围或深度问题","options":["具体交付 A","具体交付 B"]}`，`forecast: null`。当前协议要求两个不同选项，仅用于交付取舍；事实定位问题沿用原生问答。控制器验证结构，agent 判断语义。
- **更新：** 未完成任务沿用 `task_id`，完整提交当前原计划并带 `expected_revision`，值取最近 `status` 或写入结果的 `task.revision`。已有任务缺少版本号也会被拒绝。冲突时读回当前记录并对照用户最新需求再决定，不原样重试旧计划。计时自行刷新，无需为此重复写入。
- **范围变化：** 用户确认缩小最终交付时更新 scope、depth 和计划；`reason` 说明移出的步骤，不把取消项写成 completed。旧修订保留原范围。
- **后续任务：** 已完成记录不改写；复查或补漏使用新 `task_id`，在 `reason` 关联旧任务。未完成任务的一次追问或补充不更换 ID。
- **完成：** 先在 `record` 中更新实际完成的步骤，再提交 `finish` 输入：`{"task_id":"login-fix","expected_revision":2,"evidence":["相关回归测试通过"]}`。修订号取实际最新值。当前有效计划须全部完成；无分步计划的简单任务允许 `plan: []`。

## 本地面板

```text
python "<plugin-root>/scripts/expectation.py" panel
```

用宿主后台/终端能力运行长驻进程，打开它返回的 URL。Windows 用 `Start-Process` 时带 `-WindowStyle Hidden`。面板浮窗由用户点击触发，浏览器支持时使用画中画，否则独立窗口。关闭服务不停止 Codex 任务。

`panel` 复用控制命令的数据目录和已核实的 CODEX_THREAD_ID，不需要再次手工抄写。也支持统一前置参数 `--data-dir` 与 `--thread`（后者仅独立测试）；端口可用 `panel --port 0` 指定。服务只显示该对话，不会自动启用记录。URL fragment 的 token 是本机访问凭据，导出不含 token。

## Hooks 能力边界

hooks 缺少独立身份或未激活时零输出、失败放行；宿主是否透传身份、是否信任 hooks 需真实安装验证，手动脚本测试不代表宿主端到端通过。
