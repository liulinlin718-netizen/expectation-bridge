# 预期桥 · Expectation Bridge

**在 Codex 开工前，先知道它准备做到哪一步、大概要等多久。**

[English](README.md) · [中文互动演示](https://liulinlin718-netizen.github.io/expectation-bridge/?lang=zh) · [下载](https://github.com/liulinlin718-netizen/expectation-bridge/releases/latest) · [使用指南](plugins/expectation-bridge/docs/LAUNCH.md) · [参与贡献](CONTRIBUTING.md)

[![CI](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml/badge.svg?branch=codex/public-release)](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![MIT](https://img.shields.io/badge/License-MIT-0a755e.svg)](LICENSE)

你以为只是改个配置，等了半小时才发现还要迁移数据、补回归测试。你要的是完整功能，几秒后却只拿到一张静态预览。预期桥把这种差异提前到规划阶段，让你在投入大量时间之前就有机会纠正方向。

预期桥是一个按对话开启的 Codex 插件。它复用主 Agent 已有的理解和计划。交付目标明确时，先说明会做什么、预计多久和估计依据。关键选择会改变工作量时，先问最有用的一个问题。暂时估不准时，说明原因和下一步检查内容。无需额外规划模型、API Key 或改动 Codex 运行时。

> **你**　修复登录故障，并验证登录流程。
>
> **Codex**　我会修复密码登录，并验证正确和错误密码两种情况。预计 8–15 分钟，包含一轮回归测试和必要的返修。

**先试 30 秒。** 打开[两城行程演示](https://liulinlin718-netizen.github.io/expectation-bridge/?lang=zh&scenario=trip)，选“两地合计两天”或“每城两天，共四天”，比较计划和时间。点“在 Codex 中用”可以改写任务，选择单次使用或跟进本对话，再复制到 Codex。演示时间来自样例，网页不会发送你的任务。

![开工前展示时间区间、预算依据、交付范围和验证步骤](plugins/expectation-bridge/assets/demo-zh.png)

## 安装和第一次验收

使用支持插件的 Codex CLI。本地记录功能需要能够通过 `python` 调用 Python 3.10 或更高版本。在终端执行以下两行。

```sh
codex plugin marketplace add liulinlin718-netizen/expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

安装后，在同一配置下**新建一个 Codex 对话**，将下面整行发到聊天框，保留开头的完整技能名。

```text
$expectation-bridge:expectation-bridge 帮我规划岳阳和长沙两天游。
```

Codex 应先问“两地合计两天，还是每城各两天？”等你确认后，再规划路线。单次使用不会自动打开本地记录。

## 按需开启

| 你的目标 | 在 Codex 对话中发送 |
| --- | --- |
| 确认记录、提醒和学习是否可用 | `$expectation-bridge:expectation-bridge 开启本对话，并告诉我下次是否还要带技能名。` |
| 开启当前对话并开始任务 | `$expectation-bridge:expectation-bridge 开启当前对话。修复登录故障，验证正确和错误密码两种情况。` |
| 查询当前任务、剩余时间和提醒状态 | `$expectation-bridge:expectation-bridge 查看本对话状态。` |
| 打开只读面板 | `$expectation-bridge:expectation-bridge 打开当前任务的进度面板。` |
| 让同一项目的任务共享统计 | `$expectation-bridge:expectation-bridge 为当前项目开启本地预算学习。` |
| 停止学习 | `$expectation-bridge:expectation-bridge 关闭本地学习。` |
| 停止本对话的跟进 | `$expectation-bridge:expectation-bridge 关闭本对话的预期桥。` |

也可以直接选插件提供的开启、状态、关闭三个默认入口。**保留完整技能名**。部分客户端只点插件标签时不会带入技能正文。手动调用不依赖 Hook 授权。希望在后续消息里自动提醒，可以在同一 Codex 配置的 `/hooks` 中查看[四条可选命令](plugins/expectation-bridge/hooks/hooks.json)，仅信任你认可的内容。升级后可能需要重新审阅。[兼容性与限制](plugins/expectation-bridge/docs/COMPATIBILITY.md)

每个新对话默认关闭记录。单独开启或查询设置时，预期桥会检查本对话的记录开关、自动提醒是否就绪、是否收到过消息事件，以及学习设置。普通任务不会额外执行这次宿主检查。

## 工作过程中能看到什么

- **规划时**，在对话中说明交付内容、预计总用时和依据。关键范围没定时，先问一个会影响结果的问题。
- **执行中**，当前轮次可确认时，只读面板显示剩余时间、按本地时钟计算的预计完成时段和当前步骤。首次开启或缺少活动信号时，显示最近一次登记的区间和时间，暂停倒计时。可打开画中画或独立浮窗。
- **计划有变**，在原对话说明原因，更新剩余时间。等待回复、断线或超出预算时，面板收起倒计时。可复制答案或进度询问，回到原对话发送。
- **交付时**，“先看预览”只改变先后顺序。登记过的交付要求在合并步骤后仍保留，Agent 需要逐项提交验收依据。插件检查是否齐全，实际测试由 Agent 执行。

## 预算怎样从实际使用中学习

学习默认关闭。你可以选择当前对话、当前本地项目或本机。只有明确选择同一范围的对话才会共享统计，任务内容仍按对话分开保存。

1. Agent 制定原计划时顺带给出时间区间。插件可在首次告知前做一次本地校准。
2. 积累 8 个可比样本后，插件开始保留候选估计，后续任务仍显示原计划预算。
3. 至少完成 10 次事前对照，且中位误差改善、覆盖率未降低、区间评分未变差时，才会采用校准结果。如果相近时长的任务校准后反而更差，仍显示原估计。

面板显示最近一次任务是否计入、排除原因，以及何时可以开始验证。模型未知、开工后补估、范围变化或计时不完整的任务不参与校准。准确度取决于具体任务和记录质量。[学习规则与开关](plugins/expectation-bridge/skills/expectation-bridge/references/calibration.md)

## 隐私与控制

本地目录 `~/.expectation-bridge/` 可能包含任务摘要、范围、步骤和验收依据。可选的 SQLite 库只保存统计信息和分组标识。插件没有遥测，不读取对话记录文件内容。Codex 本身仍按你的配置使用模型服务。请保管好面板链接，关闭记录会保留已有数据。[数据与安全说明](SECURITY.md)

## 升级和排查

如果通过 GitHub 市场安装过，可以仅刷新预期桥的来源并重新安装。

```sh
codex plugin marketplace upgrade expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

遇到“插件没有提供工具”时，分别检查插件和**独立的技能开关**，在新对话里试用完整技能名。在解压后的插件目录运行 `python scripts/expectation.py doctor --host` 可以检查插件发现、技能启用和 Hook 信任状态。卸载命令为 `codex plugin remove expectation-bridge@expectation-bridge`。[本地安装与排查指南](plugins/expectation-bridge/docs/LAUNCH.md)

## 项目资料

[架构](plugins/expectation-bridge/docs/ARCHITECTURE.md) · [交互约定](plugins/expectation-bridge/docs/STARTUP.md) · [版本记录](plugins/expectation-bridge/CHANGELOG.md) · [反馈问题](https://github.com/liulinlin718-netizen/expectation-bridge/issues/new/choose) · [MIT 许可证](LICENSE)
