# 预期桥 · Expectation Bridge

**在 Agent 开始工作前，对齐“做到什么才算完成”。**

[English](plugins/expectation-bridge/README.md) · [浏览器演示](https://liulinlin718-netizen.github.io/expectation-bridge/) · [下载](https://github.com/liulinlin718-netizen/expectation-bridge/releases/tag/v0.3.0) · [架构](plugins/expectation-bridge/docs/ARCHITECTURE.md) · [兼容性与验证](plugins/expectation-bridge/docs/COMPATIBILITY.md)

可手动开启的 Codex 插件：复用原有理解和计划，让交付范围、真实阶段、时间估计及其变化更清楚。

你说“简单修一下”，Agent 却开始重构；你要完整功能，却只收到预览。预期桥把这些差异变成执行前和过程中的具体讨论。

![预期桥演示面板](plugins/expectation-bridge/assets/demo.png)

## 它做什么

- 提取范围与完成深度；有实质歧义时，只问一个聚焦的问题。
- 在原计划上补充预期，不新增分类器、规划器或模型服务。
- 显示实际里程碑；有依据才估时，重估时解释原因。
- 用验收证据说明完成；预览、回合结束、时间耗尽都不自动等于完成。
- 手动开启、关闭和查看状态；面板只读、本地运行。

目标是减少预期落差。本早期版本不保证节省时间、预测准确或自动阻止范围变化。

## 先试用

直接打开[在线演示](https://liulinlin718-netizen.github.io/expectation-bridge/)，或下载 [expectation-bridge-demo.html](https://github.com/liulinlin718-netizen/expectation-bridge/releases/download/v0.3.0/expectation-bridge-demo.html) 后用浏览器打开。下载版无需 Python、联网或 API Key。也可以下载仓库后打开 [web/index.html](plugins/expectation-bridge/web/index.html)；GitHub 文件预览不会运行 HTML。

依次体验：模糊需求 → 选择交付范围 → 推进阶段 → 修改估计 → 完成并导出回执。右上角可切换中文与英文，并打开浮窗。

演示使用明确标注的示例数据，不运行 Agent，也不执行真实任务。

## 安装到 Codex

需要支持插件的 Codex，以及 Agent 和 hooks 都能以 `python` 调用的 Python 3.10+。

在终端运行：

```sh
codex plugin marketplace add liulinlin718-netizen/expectation-bridge
codex plugin add expectation-bridge@expectation-bridge
```

使用本地仓库或解压后的**源码 ZIP** 时，改为在其根目录运行 `codex plugin marketplace add .`。源码包包含 marketplace 和 `plugins/expectation-bridge/`。较小的插件 ZIP 仅包含插件本身。原生安装不要求用户另装 `plugin-creator`。

从旧的个人 marketplace 原型迁移时，先在 Codex 移除 `expectation-bridge@personal`，再安装新的 marketplace 条目，避免加载两份插件。任务记录与插件安装文件分开保存。

新建对话后输入：

```text
$expectation-bridge 开启预期桥。
$expectation-bridge 查看状态。
$expectation-bridge 关闭预期桥。
```

插件全局安装，记录默认关闭。手动开关控制当前对话的记录和后续提示；关闭不会停止原任务，也不能清除已经进入上下文的文字。未启用对话的 hook 仍存在启动开销。

需要持续可见时，说“打开本对话的预期桥面板”。浮窗由浏览器实现；支持时使用画中画，否则使用独立窗口。

## 边界

- 时间从首次登记起计算，包括之后的等待；无依据时保留未知。阶段数量和经过时间不是完成百分比。
- 记录留在本地，实时面板需要访问凭据。不要分享实时 URL；导出回执前也请检查内容。
- 本插件不增加遥测或模型服务；原 Agent 的服务处理规则仍然适用。
- 自动 hooks 依赖宿主提供独立对话身份；缺失或出错时静默跳过。完整宿主事件、实际分叉和用户体验收益仍待验证。

## 参与开发

公开仓库中先进入 `plugins/expectation-bridge`，再运行：

```sh
python -m unittest discover -s tests -v
python tools/package.py
```

运行时只有 Python 标准库和原生网页代码。见[贡献指南](plugins/expectation-bridge/CONTRIBUTING.md)、[已验证范围](plugins/expectation-bridge/docs/COMPATIBILITY.md)、[发布实验](plugins/expectation-bridge/docs/LAUNCH.md)。采用 [MIT 许可证](plugins/expectation-bridge/LICENSE)。
