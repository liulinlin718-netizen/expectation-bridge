"use strict";

// An explicit language wins over browser preferences. Live records keep their original text.
window.BridgeLanguage = (() => {
  const preferred = new URLSearchParams(location.search).get("lang") || navigator.language;
  let language = /^zh\b/i.test(preferred) ? "zh" : "en";
  const t = (en, zh) => language === "zh" ? zh : en;
  function apply() {
    document.documentElement.lang = language === "zh" ? "zh-CN" : "en";
    document.querySelectorAll("[data-zh]").forEach((node) => {
      node.dataset.en ??= node.textContent;
      node.textContent = t(node.dataset.en, node.dataset.zh);
    });
    document.querySelectorAll("[data-title-zh]").forEach((node) => {
      node.dataset.titleEn ??= node.title;
      node.title = t(node.dataset.titleEn, node.dataset.titleZh);
    });
    const button = document.getElementById("language-button");
    button.textContent = t("中文", "EN");
    button.setAttribute("aria-label", t("Switch to Chinese", "切换到英文"));
  }
  document.getElementById("language-button").onclick = () => {
    language = language === "en" ? "zh" : "en";
    const url = new URL(location.href);
    url.searchParams.set("lang", language);
    history.replaceState(null, "", url);
    apply();
    window.dispatchEvent(new Event("bridge-languagechange"));
  };
  apply();
  return { t, get locale() { return language === "zh" ? "zh-CN" : "en-US"; } };
})();

// Preset examples, not a classifier. Bilingual sample fields become plain strings
// before the shared renderer sees them; live records keep the agent's original text.
window.ExpectationDemo = {
  mount(paint, openPrompt) {
    const el = (id) => document.getElementById(id);
    const { t } = window.BridgeLanguage;
    const pair = (en, zh) => ({ en, zh });
    const localize = (value) => {
      if (Array.isArray(value)) return value.map(localize);
      if (!value || typeof value !== "object") return value;
      if ("en" in value && "zh" in value) return t(value.en, value.zh);
      return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, localize(item)]));
    };
    const now = () => new Date().toISOString();
    const plan = (labels) => labels.map((label, i) => ({ id: String(i), label, status: "pending" }));
    let view, scenario, explanation, answerText;
    let elapsed = 0;
    let paused = 0;
    let connected = true;
    let learningStep = 0;
    let started = false;
    let tick = Date.now();
    const explanations = {
      clear: pair("See the estimate now. Start the demo to watch the remaining time.", "开工前先看总预算。开始演示后，重点看还要等多久。"),
      trip: pair("The duration changes the route. Ask about it before picking an itinerary.", "行程天数会改变路线，先问清楚再做攻略。"),
      unclear: pair("Agree on the finish line first. The choice changes both scope and time.", "先确认做到哪一步。不同选择会改变任务范围和预计时间。"),
      unknown: pair("The outcome is clear. Inspect the payment paths before estimating.", "交付目标明确。先看支付链路，再决定是否能给出估计。"),
      preview: pair("Show a preview first and keep the agreed delivery in view.", "先看预览，再继续完成约定的交付。")
    };
    const menu = el("demo-more");
    const controls = el("demo-menu");
    const resetButton = el("demo-reset");
    document.addEventListener("click", event => {
      if (!menu.contains(event.target) || event.target.closest("button")) menu.open = false;
    });
    menu.addEventListener("keydown", event => {
      if (event.key === "Escape") {
        menu.open = false;
        menu.querySelector("summary").focus();
      }
    });

    function actions(task) {
      const running = started && task.clock.mode === "running";
      const expired = task.forecast && elapsed >= task.forecast.max_seconds;
      const needsTime = expired || task.clock.needs_refresh || !task.forecast;
      const next = !connected ? "disconnect" : !view.enabled ? "toggle" :
        task.clarification || task.finished_at ? null : !started ? "start" :
        task.clock.mode === "waiting" ? "wait" : task.status === "interrupted" ? "interrupt" :
        needsTime && (task.forecast || task.plan.some(step => step.status === "completed")) ? "revise" : "advance";
      const available = {
        start: !started && !task.clarification,
        advance: running, revise: running, overrun: running && !needsTime,
        wait: started && ["waiting", "running"].includes(task.clock.mode),
        interrupt: running || task.status === "interrupted",
        learning: !started && !!task.budget.initial_raw,
        disconnect: true, toggle: true
      };
      const last = task.plan.filter(step => step.status !== "completed").length === 1;
      el("demo-advance").textContent = last ? t("Verify and deliver", "验证并交付") : t("Next step →", "推进一步 →");
      el("demo-wait").textContent = running ? t("Wait for a reply", "等待用户") : t("Reply received", "用户已回复");
      el("demo-interrupt").textContent = running ? t("Interrupt", "中断任务") : t("Resume", "恢复任务");
      el("demo-disconnect").textContent = connected ? t("Disconnect", "模拟断连") : t("Reconnect", "重新连接");
      el("demo-toggle").textContent = view.enabled ? t("Turn off for this chat", "停用本对话") : t("Enable this chat", "启用本对话");
      let extra = 0;
      for (const [name, allowed] of Object.entries(available)) {
        const button = el("demo-" + name);
        const primary = name === next;
        button.classList.toggle("primary", primary);
        button.hidden = !primary && (!connected || !view.enabled || !allowed);
        if (primary) resetButton.before(button);
        else {
          controls.append(button);
          if (!button.hidden) extra++;
        }
      }
      menu.hidden = !extra;
      if (!extra) menu.open = false;
    }

    function syncTime() {
      const delta = Math.max(0, Date.now() - tick) / 1000;
      if (started && view.enabled && connected && !view.task.finished_at) {
        if (view.task.clock.mode === "running") elapsed += delta;
        if (["waiting", "paused"].includes(view.task.clock.mode)) paused += delta;
      }
      tick = Date.now();
      view.elapsed_seconds = elapsed;
      view.paused_seconds = paused;
      view.clock_mode = view.task.clock.mode;
      view.clock_running = view.enabled && connected && view.clock_mode === "running" && !view.task.finished_at;
      view.needs_refresh = view.task.clock.needs_refresh;
    }

    function show() {
      syncTime();
      view.before_work = !started && !view.task.clarification;
      const translated = localize(view);
      paint(view.enabled ? translated : { ...translated, task: null });
      if (!connected) window.dispatchEvent(new Event("bridge-demo-disconnect"));
      const task = translated.task;
      actions(task);
      el("demo-explanation").textContent = view.enabled ? localize(explanation) : t("Off for this conversation. Start another scenario or re-enable it.", "本对话已停用。可切换场景或重新启用。");
      el("mode-label").textContent = t("Demo", "互动演示");
      el("answer-help").textContent = t("Select an answer to see its effect on the plan and time range.", "选择一个答案，查看对应的计划与时间区间。");
      if (view.enabled && task.clarification) {
        el("clarification-options").replaceChildren(...task.clarification.options.map((label, index) => {
          const item = document.createElement("li");
          const button = document.createElement("button");
          button.type = "button";
          button.textContent = label;
          button.disabled = !connected;
          button.onclick = () => { choose(index); el("demo-start").focus({ preventScroll: true }); };
          item.append(button);
          return item;
        }));
      }
      window.dispatchEvent(new Event("bridge-view-rendered"));
    }

    function revise(reason) {
      const task = view.task;
      task.updated_at = now();
      task.revision += 1;
      if (!started && !task.initial_forecast && task.forecast) task.initial_forecast = { ...task.forecast };
      task.revisions.push({ revision: task.revision, at: task.updated_at, reason, forecast: task.forecast && { ...task.forecast } });
      view.activity_state = task.status === "completed" ? "completed" : task.status === "interrupted" ? "interrupted" : "active";
      show();
    }

    function reset() {
      scenario = el("demo-scenario").value;
      answerText = null;
      elapsed = 0;
      paused = 0;
      connected = true;
      learningStep = 0;
      started = false;
      tick = Date.now();
      const option = el("demo-scenario").selectedOptions[0];
      const prompt = pair(option.dataset.en, option.dataset.zh);
      const task = {
        task_id: "browser-demo", title: pair("Fix the login flow", "修复登录故障"), status: "running",
        started_at: now(), updated_at: now(), finished_at: null, timing_basis: "first_record",
        expectation: { outcome: pair("Restore login and verify valid and invalid inputs", "恢复登录，并验证正常与错误输入的处理"), scope: pair("The current login flow", "当前登录流程"), depth: pair("A targeted fix with relevant regression checks", "局部修复和相关回归验证"), evidence: [prompt], unresolved: [] },
        clarification: null, plan: plan([pair("Locate the login failure", "定位登录故障"), pair("Apply a targeted fix", "完成局部修复"), pair("Verify login and error messages", "验证登录与错误提示")]),
        forecast: { min_seconds: 480, max_seconds: 900, basis: pair("Includes one round of regression tests and a follow-up fix.", "计划包含定位、修复，并预留一轮回归验证和返修。") },
        initial_forecast: null, revision: 0, revisions: [], completion_evidence: []
      };
      if (scenario === "trip") {
        Object.assign(task, { title: pair("Yueyang & Changsha", "岳阳和长沙行程"), status: "needs_clarification", forecast: null, plan: [] });
        Object.assign(task.expectation, { outcome: pair("A day-by-day route between two cities", "规划两地每天的路线与转场"), scope: "", depth: "" });
        task.clarification = {
          question: pair("Do you mean two days total or two days in each city?", "你说的两天，是两地合计两天，还是每个城市各两天？"),
          options: [pair("Two days total", "两地合计两天"), pair("Two days in each city", "每城两天，共四天")]
        };
      } else if (scenario === "unclear") {
        Object.assign(task, { title: pair("Define “good shape”", "明确“弄好”的范围"), status: "needs_clarification", forecast: null, plan: [] });
        Object.assign(task.expectation, { outcome: pair("Improve the project", "改善项目"), scope: "", depth: "", unresolved: [pair("A working first version or a broader review and repair?", "可运行的初版还是整体排查与修复")] });
        task.clarification = { question: pair("How far should this task go?", "这次你希望做到哪一步？"), options: [pair("Get the main flow working first", "先让主要流程能运行"), pair("Review, repair, and add verification", "整体排查、修复并补充验证")] };
      } else if (scenario === "unknown") {
        Object.assign(task, { title: pair("Investigate payments", "调查支付流程"), status: "estimating", forecast: null, plan: plan([pair("Inspect payment paths and existing tests", "调查支付链路与测试现状"), pair("Develop an actionable repair plan", "形成可执行修复方案"), pair("Check the plan and test coverage", "核对方案与测试覆盖")]) });
        Object.assign(task.expectation, { outcome: pair("An evidence-based plan to repair the payment flow", "有依据的支付流程修复方案"), scope: pair("The payment flow", "支付流程"), depth: pair("Investigate thoroughly, then deliver a repair plan", "先全面调查，再交付修复方案") });
      } else if (scenario === "preview") {
        Object.assign(task, { title: pair("Show a preview first", "先看页面效果"), plan: plan([pair("Show the current page preview", "展示已有页面预览"), pair("Complete interactions and content", "补齐交互与内容"), pair("Finish relevant verification", "完成相关验证")]) });
        Object.assign(task.expectation, { outcome: pair("Show a preview, then continue the agreed delivery", "先展示预览，再继续原定页面交付"), scope: pair("The originally agreed page scope", "原定页面范围保持不变"), depth: pair("Preview first, then finish interactions and verification", "先提供预览，后续仍需完成交互和验证"), evidence: [pair("Previously agreed: finish the page and verify its interactions.", "先前已确认：完成页面并验证相关交互。"), prompt] });
        task.expectation.requirements = [pair("Working page", "可用的页面"), pair("Verified interactions", "验证页面交互")];
        task.forecast = { min_seconds: 360, max_seconds: 720, basis: pair("Includes the preview, interaction fixes and checks.", "包括展示预览、补齐交互和检查页面。") };
      }
      if (scenario === "unknown") task.expectation.evidence.unshift(pair("First check the payment paths and existing tests.", "下一步先检查支付链路与现有测试。"));
      task.clock = { mode: "waiting", needs_refresh: false, reason: "" };
      task.budget = { estimate_timing: "before_work", initial_raw: task.forecast && { ...task.forecast }, learning: { mode: "off", sample_count: 0 } };
      task.timing_basis = "recorded_execution_v1";
      view = { schema_version: 2, enabled: true, thread_id: "browser-demo", elapsed_seconds: 0, activity_state: "active", task,
        timing_complete: true, learning_settings: { enabled: false, scope: "project" }, learning_summary: { counts: {}, min_samples: 8, min_comparisons: 10 } };
      explanation = explanations[scenario];
      revise(pair("Initial sample task recorded", "首次登记演示场景"));
    }

    function choose(index) {
      const task = view.task;
      const answer = task.clarification.options[index];
      answerText = index
        ? pair("Review the project, fix confirmed issues and add checks.", "请整体排查这个项目，修复确认的问题并补充验证。")
        : pair("Get the main project flow working and verify it.", "请先让项目的主要流程能运行，并验证这个流程。");
      Object.assign(task.expectation, { outcome: answer, scope: index ? pair("Main project flows and related issues", "项目主要流程与相关问题") : pair("The current main flow", "当前主要流程"), depth: answer, unresolved: [] });
      task.expectation.evidence.push(pair(`Sample user choice: ${answer.en}`, `演示用户选择：${answer.zh}`));
      task.clarification = null;
      task.plan = plan(index ? [pair("Review the current state and issues", "梳理现状与问题"), pair("Fix confirmed issues", "修复确认的问题"), pair("Add verification and deliver", "补充验证并交付")] : [pair("Locate startup or main flow issues", "定位启动或主流程问题"), pair("Fix and verify the main flow", "修复并验证主要流程")]);
      task.forecast = { min_seconds: index ? 1200 : 300, max_seconds: index ? 2400 : 600, basis: pair("Sample estimate: the scope choice changes the work in the original plan.", "演示估计：范围选择改变了原计划涉及的工作。") };
      if (scenario === "trip") {
        answerText = index
          ? pair("Plan a four-day trip to Yueyang and Changsha, two days in each city. Include the transfer.", "请规划岳阳和长沙四天游，每城两天，安排好两地转场。")
          : pair("Plan two days total in Yueyang and Changsha, including the transfer.", "请规划岳阳和长沙合计两天的行程，安排好两地转场。");
        task.expectation.outcome = pair("A daily itinerary with transfers", "交付按天划分的行程与转场建议");
        task.expectation.scope = answer;
        task.expectation.depth = index ? pair("Two day plans per city", "分别安排每个城市的两天行程") : pair("A compact route with one day per city", "每城一天的紧凑路线");
        task.plan = plan([pair("Choose sights for each day", "按天安排景点"), pair("Plan the transfer", "安排两地转场"), pair("Check the pace", "检查行程节奏")]);
        task.forecast = { min_seconds: index ? 240 : 120, max_seconds: index ? 420 : 240, basis: pair("Includes a transfer and a review of the daily pace.", "包括两地转场和每日节奏检查。") };
      }
      task.status = "running";
      task.clock.mode = "waiting";
      task.budget.initial_raw = { ...task.forecast };
      explanation = pair(`Scope confirmed: ${answer.en}. Announce the budget before starting work.`, `范围已确认：${answer.zh}。现在先告知预算，再开始执行。`);
      revise(pair(`Scope updated from user choice: ${answer.en}`, `根据用户选择更新范围：${answer.zh}`));
    }

    el("demo-panel").hidden = false;
    document.body.classList.add("demo");
    el("demo-scenario").onchange = () => {
      reset();
      const url = new URL(location.href);
      url.searchParams.set("scenario", scenario);
      history.replaceState(null, "", url);
    };
    el("try-button").hidden = false;
    el("try-button").onclick = () => {
      openPrompt(answerText ? localize(answerText) : el("demo-scenario").selectedOptions[0].textContent);
    };
    el("demo-reset").onclick = reset;
    el("demo-start").onclick = () => {
      tick = Date.now();
      started = true;
      view.task.clock.mode = "running";
      view.task.clock.needs_refresh = false;
      if (view.task.plan.length) view.task.plan[0].status = "in_progress";
      explanation = pair("Advance a step or try waiting, revising and going over budget in More.", "点击推进一步，或在“更多”里模拟等待、重估和超时。");
      revise(pair("Simulated execution started after the briefing", "已告知预期，开始模拟执行"));
    };
    el("demo-advance").onclick = () => {
      const task = view.task;
      const step = task.plan.find((item) => item.status !== "completed");
      step.status = "completed";
      const next = task.plan.find((item) => item.status !== "completed");
      if (next && !task.forecast) explanation = pair("The investigation uncovered more work. Estimate the remaining checks.", "已找到需要补查的异常情况，现在可以估计剩余时间。");
      if (next) next.status = "in_progress";
      else {
        syncTime();
        task.status = "completed";
        task.finished_at = now();
        explanation = pair("Verification is complete. Reset to replay the example.", "验证完成，点击重置可再次体验。");
        task.clock.mode = "finished";
        task.completion_evidence = scenario === "preview"
          ? [pair("The page opens with the agreed content.", "页面能打开并展示约定内容。"), pair("The buttons and form passed interaction checks.", "按钮和表单交互已验证。")]
          : task.plan.map(item => pair("Checked · " + item.label.en, "已核对 · " + item.label.zh));
      }
      revise(next ? pair(`Sample milestone completed: ${step.label.en}`, `演示里程碑完成：${step.label.zh}`) : pair("Sample verification submitted; completion confirmed", "演示验收结果已提交，确认完成"));
    };
    el("demo-overrun").onclick = () => {
      elapsed = view.task.forecast.max_seconds + 60;
      tick = Date.now();
      explanation = pair("The demo clock has passed the estimate. A revision is needed; the task is still unfinished.", "演示时钟已跳到区间之外：提示需要重估，任务仍未完成。");
      show();
    };
    el("demo-revise").onclick = () => {
      syncTime();
      view.task.forecast = { min_seconds: elapsed + 300, max_seconds: elapsed + 600, basis: pair("Sample finding: one additional failure case needs verification.", "演示：调查发现还需补充一种异常情况的验证。") };
      view.task.budget.remaining = { range: { min_seconds: 300, max_seconds: 600 } };
      view.task.status = "running";
      view.task.clock.needs_refresh = false;
      explanation = view.task.initial_forecast
        ? pair("The estimate changed. The original range remains available.", "已更新剩余预算，保留原估计供对照。")
        : pair("The first estimate follows the investigation.", "排查后首次给出剩余时间。");
      revise(pair("An additional check needs 5–10 more minutes.", "发现额外验证工作，预计还需 5–10 分钟。"));
    };
    el("demo-interrupt").onclick = () => {
      syncTime();
      view.task.status = view.task.status === "interrupted" ? view.task.forecast ? "running" : "estimating" : "interrupted";
      view.task.clock.mode = view.task.status === "interrupted" ? "paused" : "running";
      view.task.clock.needs_refresh = true;
      revise(view.task.status === "interrupted" ? pair("User interrupted the sample task; it is not complete", "用户中断了演示任务，尚未完成") : pair("Sample task resumed with the same scope", "恢复演示任务，沿用原范围"));
    };
    el("demo-toggle").onclick = () => {
      syncTime();
      view.enabled = !view.enabled;
      if (view.enabled && started) view.task.clock.needs_refresh = true;
      show();
    };
    el("demo-wait").onclick = () => {
      syncTime();
      const waiting = view.task.clock.mode !== "waiting";
      view.task.clock.mode = waiting ? "waiting" : "running";
      view.task.clock.reason = waiting ? pair("Waiting for your choice in the original conversation.", "等待你在原对话中确认选择。") : "";
      view.task.clock.needs_refresh = true;
      if (!waiting) paused += 120; // Explicit demonstration jump; never presented as measured data.
      explanation = waiting ? pair("Execution time pauses here. Reply in the original conversation for a real task.", "执行计时在这里暂停；真实任务请在原对话回复。") : pair("Sample: 2 minutes of waiting were added. Revise the estimate to continue the countdown.", "演示加入了 2 分钟等待，请更新估计后继续显示剩余时间。");
      revise(explanation);
    };
    el("demo-learning").onclick = () => {
      learningStep = (learningStep + 1) % 4;
      const modes = ["off", "collecting", "observing", "applied"];
      const count = [0, 4, 12, 24][learningStep];
      view.learning_settings.enabled = learningStep !== 0;
      view.learning_summary.counts = { eligible: count, excluded: learningStep ? 2 : 0, pending: 1 };
      view.task.budget.learning = { mode: modes[learningStep], scope: "project", sample_count: count, factor: learningStep >= 2 ? 1.2 : 1, comparisons: Math.max(0, count - 8) };
      if (learningStep >= 2) Object.assign(view.task.budget.learning, {
        baseline_metrics: { coverage: .5, relative_width: .7, interval_score: 2.8 },
        candidate_metrics: { coverage: .8, relative_width: .84, interval_score: 1.1 }
      });
      const raw = view.task.budget.initial_raw;
      view.task.forecast = { ...raw, min_seconds: raw.min_seconds * (learningStep === 3 ? 1.2 : 1), max_seconds: raw.max_seconds * (learningStep === 3 ? 1.2 : 1) };
      view.task.initial_forecast = { ...view.task.forecast };
      explanation = [
        pair("Learning off. The original estimate is shown.", "学习已关闭，展示原始估计。"),
        pair("4 simulated results. Keep collecting and use the original range.", "已模拟 4 条样本，继续积累，保留原估计。"),
        pair("12 simulated results. Evaluate the candidate without changing the estimate.", "已模拟 12 条样本，比较校准效果，暂不调整预算。"),
        pair("24 simulated results. Apply the example correction before work starts.", "已模拟 24 条样本，示例校准通过对比，在开工前调整预算。")
      ][learningStep];
      revise(pair("Demo learning state changed", "切换演示学习状态"));
    };
    el("demo-disconnect").onclick = () => {
      syncTime();
      connected = !connected;
      if (connected && started) view.task.clock.needs_refresh = true;
      show();
    };
    window.addEventListener("bridge-languagechange", show);
    const preset = new URLSearchParams(location.search).get("scenario");
    if (Object.hasOwn(explanations, preset)) el("demo-scenario").value = preset;
    reset();
  }
};
