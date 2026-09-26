# 预期桥 · Expectation Bridge

**在 Agent 开始工作前，对齐“做到什么才算完成”，并在任务变化时持续让这份约定可见。**

[English](plugins/expectation-bridge/README.md) · [在线演示](https://liulinlin718-netizen.github.io/expectation-bridge/) · [版本下载](https://github.com/liulinlin718-netizen/expectation-bridge/releases) · [架构](plugins/expectation-bridge/docs/ARCHITECTURE.md) · [参与贡献](plugins/expectation-bridge/CONTRIBUTING.md)

[![CI](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml/badge.svg?branch=codex/public-release)](https://github.com/liulinlin718-netizen/expectation-bridge/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](plugins/expectation-bridge/LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)

预期桥是一个可按对话开启的 Codex 插件，解决一种常见的 Agent 体验问题：用户与 Agent 对同一项任务的工作量判断经常不同。“简单修一下”可能演变成重构；“做完整功能”也可能只交付一个看起来不错的预览。工作本身未必有问题，但范围、完成深度和时间预期没有被说清楚，最终体验仍然会很差。

插件把 Agent 已有的理解与计划整理成一份轻量的预期约定：预期结果、范围、完成深度、里程碑、有依据时的时间区间，以及完成时的验收证据。当真实意图不够明确时，它只追问一个关键问题，不假装已经理解。

![预期桥面板：范围、里程碑与修订后的时间估计](plugins/expectation-bridge/assets/demo.png)

## 开始工作前，你会看到什么

> 这次修复登录流程，并验证正常和错误输入。预计 8–15 分钟，依据是局部修复加相关回归检查。现在开始。

这是交互示例，不是默认估时。范围不清楚时，先追问一个关键选择；耗时不确定时，先说明原因与下一步调查内容。明确任务不增加确认或审批。

预算在原有规划中形成，并在主体工作前告知。结束记录只为可选的后续预算学习提供反馈，不要求用户阅读结算报告。

## 为什么需要这个项目

多数 Agent 界面能显示“正在运行”，但运行状态不等于双方拥有相同预期。一个加载动画无法说明 Agent 如何理解“简单”，正在做原型还是完整功能，也无法解释预计时间为什么发生变化。

预期桥聚焦三个落差：

| 落差 | 插件让什么变得可见 |
|---|---|
| **意图** | 想要的结果、任务边界与完成深度 |
| **执行** | 真实里程碑、当前时间估计及其变化原因 |
| **交付** | 说明约定结果已经完成的具体证据 |

项目的目标是对齐预期。它不试图让所有任务更快，不会用经过时间伪造完成百分比，也不会在缺少依据时硬给一个精确 ETA。

## 工作方式

```mermaid
flowchart LR
    A[用户请求] --> B{意图明确吗？}
    B -- 否 --> C[只追问一个关键问题]
    B -- 是 --> D[扩展 Agent 的现有计划]
    C --> D
    D --> E[对齐结果、范围与深度]
    E --> F[展示里程碑和时间区间]
    F --> G{范围或证据变化了吗？}
    G -- 是 --> H[解释原因并修订]
    H --> F
    G -- 否 --> J{达到验收标准了吗？}
    J -- 否 --> F
    J -- 是 --> I[用证据完成交付]
```

预期桥复用 Agent 自身的理解与原生计划，不增加第二套规划器、单独的分类器、API Key 或额外模型调用。

插件采用克制的判断方式：

- 交付目标明确时，登记约定并沿用已有计划。
- 仍有会改变交付结果的关键选择时，只提出一个简短问题。
- 暂时无法可靠估时，就保留“未知”，并说明先要确认什么。
- 范围、风险或证据变化时，更新估计并记录原因。
- 预览、回合中断或时间到期都不会自动变成“已完成”。

## 项目包含什么

| 组件 | 作用 |
|---|---|
| **预期对齐 Skill** | 引导意图识别、聚焦追问和基于计划的估时 |
| **生命周期 Hooks** | 将新请求、计划变化、停止与中断同步到当前对话 |
| **本地控制器** | 保存带版本的记录、防止旧写入覆盖，并支持安全迁移备份 |
| **只读面板** | 用时间轴展示预算区间、实际阶段、已知等待与估计变化 |
| **本地预算学习** | 比较事前估计与实际结果，按选择的范围校准后续任务预算 |
| **离线演示** | 无需安装 Codex 或运行 Agent，也能体验完整交互 |

运行时只使用 Python 标准库与原生 HTML、CSS、JavaScript。安装插件后记录仍默认关闭，必须在目标对话中明确开启。

## 让预算从实际使用中学习

Agent 制定原计划时顺带给出粗略预算，插件登记并展示时间区间、已进行时间与真实阶段。已知的用户等待单独计时；超出预算会提示更新估计，时间到期不会自动变成完成。

可选的学习模块只做本地统计，不增加模型调用。先积累可比任务，再用后续任务验证候选修正；观察到改善后才采用。样本不足或时间记录不可靠时继续使用原始估计。首次预测始终保留，后续修订不能抹掉早期偏差。

例如在对话中说：`$expectation-bridge 为当前项目开启本地预算学习。` 作用域可选当前对话、项目或本机。任务状态继续按对话隔离，共享学习范围会明确影响后续已启用任务的预算。学习可单独关闭或清理，旧安装不会自动开启共享。详见[学习控制与数据规则](plugins/expectation-bridge/skills/expectation-bridge/references/calibration.md)。

学习库保存数值预测、实际结果、时间戳及不含原文的分组标识，不复制用户提示或源码。时间不完整、范围变更和未成功交付的记录单独统计。记录更多不保证一定更准，是否采用校准由事前预测对照决定。

只有明确声明在主体工作前形成、且实际计时完整的预算才能用于后续校准。事后补估、时点不明及旧版缺少事前声明的记录保留，但不进入新校准样本。插件记录 Agent 的声明，不能独立证明对话中的执行顺序。

## 先体验再安装

打开[在线浏览器演示](https://liulinlin718-netizen.github.io/expectation-bridge/)，或从[版本发布页](https://github.com/liulinlin718-netizen/expectation-bridge/releases)下载单文件 HTML。下载版无需 Python、网络连接或 API Key。

可以按下面的顺序体验：

1. 输入含糊需求，先选择真正想要的交付结果。
2. 执行开始前，看到交付范围和时间预算。
3. 可选体验历史校准，查看首次预算如何变化。
4. 开始模拟执行，推进阶段并体验超时更新。
5. 完成任务；保存记录是可选功能，学习用于下一次事前预算。

演示使用明确标注的示例数据，不运行 Agent，也不会执行真实任务。

## 安装

需要：

- 支持插件的 Codex 版本
- Codex 与 hooks 都能以 `python` 调用的 Python 3.10+

安装 GitHub marketplace 与插件：

```sh
codex plugin marketplace add liulinlin718-netizen/expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

然后：

1. 新建一个 Codex 对话，让新安装的 Skill 被加载。
2. 在安装插件的同一个 Codex CLI profile 中打开 `/hooks`。
3. 审阅预期桥的四条 hook 定义，并信任你接受的内容。
4. 只在需要预期跟踪的对话中开启插件。

新增或发生变化的非托管 hooks 在完成审阅前会被 Codex 跳过。参见 [OpenAI 官方 hooks 信任说明](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks)。

若使用本地仓库或解压后的源码包，请先在仓库根目录运行 `codex plugin marketplace add .`，再运行相同的 `codex plugin add` 命令。源码包是完整 marketplace，较小的插件包只包含插件本体。

## 使用方式

在新对话中直接调用 Skill：

```text
$expectation-bridge 开启本对话的预期对齐。
$expectation-bridge 查看状态。
$expectation-bridge 关闭本对话的预期对齐。
```

也可以用自然语言：

```text
为这个任务开启预期桥。
打开本对话的预期面板。
关闭这里的预期跟踪。
```

插件安装后可供 Codex 使用，但记录开关按当前对话隔离。关闭只会停止后续记录与提示，不会停止原任务。

### 一份约定的示例

| 字段 | 示例 |
|---|---|
| 结果 | 恢复密码登录 |
| 范围 | 用户报告的登录失败 |
| 深度 | 修复问题并完成相关回归检查 |
| 估时 | 复现失败路径之前暂时未知 |
| 修订 | 同时影响会话续期；增加一个里程碑并修改时间区间 |
| 完成 | 测试通过，约定的登录流程已经验证 |

### 打开面板

对 Codex 说：

```text
打开本对话的预期桥面板。
```

面板只读；可以在浏览器窗口打开，在支持时使用画中画，并导出便于审阅的回执。打开面板不会自动开启记录。

## 数据与隐私

- 记录默认只保存在本机的 `~/.expectation-bridge`，Windows 对应 `%USERPROFILE%\.expectation-bridge`。
- 面板服务只监听 `127.0.0.1`，并要求访问凭据。
- 插件不增加遥测、外部模型服务或 API Key。
- 实时面板 URL 包含访问凭据，请勿分享；分享导出回执前也应检查内容。
- 卸载插件不会删除已保存记录；只有在确实希望清除数据时才删除数据目录。

若希望使用其他持久目录，请在 Codex 与 hooks 共用的环境中把 `EXPECTATION_BRIDGE_DATA` 设为绝对路径。`status`、`doctor` 和 `panel` 会报告或复用实际选择的目录。

记录迁移默认先预览，并保留来源文件：

```sh
python <插件目录>/scripts/expectation.py migrate --from <旧记录或备份目录>
python <插件目录>/scripts/expectation.py migrate --from <旧记录或备份目录> --apply
```

目标目录中已有的不同记录会被标记为冲突，绝不会直接覆盖。

## 设计原则与边界

- **沿用原计划：** 扩展 Agent 已有计划，不与它争夺规划权。
- **诚实表达未知：** 没有依据时，未知比虚假的精确更有价值。
- **解释变化：** 范围和时间变化时记录原因，不用进度百分比掩盖偏移。
- **对话级隔离：** 开关与记录依赖宿主提供的独立对话身份。
- **基于证据交付：** 保存 Agent 提交的验收说明，但不声称插件亲自执行或独立证明了这些检查。
- **明确开启：** 安装插件并不等于在所有对话中自动记录。

时间估计仅供参考，可能出错，也应在出现新证据时改变。宿主需要为自动同步提供稳定且独立的对话身份；身份缺失时，hook 会跳过事件，避免把不同对话的记录混在一起。

## 仓库结构

```text
plugins/expectation-bridge/
├── .codex-plugin/   插件清单
├── skills/          Agent 指令与示例
├── hooks/           Codex 生命周期集成
├── scripts/         控制器、存储与面板服务
├── web/             面板与离线演示
├── tests/           运行时、持久化与打包检查
└── docs/            架构与兼容性说明
```

数据模型与运行流程见[架构说明](plugins/expectation-bridge/docs/ARCHITECTURE.md)。

## 参与贡献

欢迎提交 Issue 和 Pull Request。一个有价值的问题报告应包含：原始请求、期望交付物、Agent 看起来如何理解任务，以及体验从哪里开始偏离。

在公开仓库中进入 `plugins/expectation-bridge` 后运行：

```sh
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/demo.js
python tools/package.py
```

提交修改前请阅读 [CONTRIBUTING.md](plugins/expectation-bridge/CONTRIBUTING.md)。安全问题请按 [SECURITY.md](plugins/expectation-bridge/SECURITY.md) 私下报告，不要创建公开 Issue。

## 许可证

[MIT](plugins/expectation-bridge/LICENSE)
